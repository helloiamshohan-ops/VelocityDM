// VelocityDM browser integration v3 — Chrome/Edge/Brave (MV3 service
// worker) and Firefox (MV3 event page) share this file. The `browser`
// namespace is promise-based in Firefox; `chrome` is promise-based in MV3
// Chromium, so one code path serves both.
"use strict";

const api = globalThis.browser ?? globalThis.chrome;
const API_BASE = "http://127.0.0.1:17999";
const DEFAULT_EXTENSIONS = [
  "zip", "rar", "7z", "tar", "gz", "bz2", "xz", "iso", "dmg",
  "exe", "msi", "apk", "deb", "rpm", "appimage",
  "pdf", "epub", "mobi", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
  "mp4", "mkv", "avi", "mov", "webm", "wmv", "flv", "m4v", "ts",
  "mp3", "flac", "wav", "ogg", "m4a", "aac"
];
const MAX_BATCH_LINKS = 100;

let settings = { enabled: true, extensions: DEFAULT_EXTENSIONS, token: "",
                 allowlist: [], blocklist: [], sendCookies: false };
const NATIVE_HOST = "com.velocitydm.host";
let nativePort = null;
let nativeWaiters = [];

async function loadSettings() {
  try {
    const stored = await api.storage.local.get(
      ["velocityEnabled", "velocityExtensions", "velocityToken",
       "velocityAllowlist", "velocityBlocklist", "velocitySendCookies"]);
    const hosts = v => Array.isArray(v)
      ? v.map(h => String(h).trim().toLowerCase()).filter(Boolean) : [];
    settings = {
      enabled: stored.velocityEnabled !== false,
      extensions: Array.isArray(stored.velocityExtensions) && stored.velocityExtensions.length
        ? stored.velocityExtensions.map(e => String(e).toLowerCase().replace(/^\./, ""))
        : DEFAULT_EXTENSIONS,
      token: typeof stored.velocityToken === "string" ? stored.velocityToken : "",
      allowlist: hosts(stored.velocityAllowlist),
      blocklist: hosts(stored.velocityBlocklist),
      sendCookies: stored.velocitySendCookies === true
    };
  } catch (e) { /* keep defaults */ }
  return settings;
}

api.storage.onChanged.addListener(() => { loadSettings(); });
loadSettings();

function extensionOf(url) {
  try {
    const path = new URL(url).pathname.toLowerCase();
    const dot = path.lastIndexOf(".");
    return dot >= 0 ? path.slice(dot + 1) : "";
  } catch (e) {
    return "";
  }
}

const DOWNLOADABLE_MIME = [
  "application/octet-stream", "application/zip", "application/x-rar",
  "application/x-7z-compressed", "application/pdf", "application/x-msdownload",
  "application/x-executable", "application/vnd.android.package-archive",
  "video/", "audio/", "image/", "application/epub+zip"
];
function isDownloadable(url, mime, fileSize) {
  if (!/^https?:|^ftp:/i.test(url)) return false;
  if (settings.extensions.includes(extensionOf(url))) return true;
  // Extensionless / query-string downloads: decide by MIME type.
  if (typeof mime === "string" && mime &&
      DOWNLOADABLE_MIME.some(m => mime.toLowerCase().startsWith(m))) {
    // Avoid hijacking small inline images unless extension matched above.
    if (mime.startsWith("image/") && !(fileSize > 1024 * 1024)) return false;
    return true;
  }
  return false;
}
const handledDownloadIds = new Set();  // duplicate-event protection

async function apiFetch(path, options = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 3000);
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (settings.token) headers["X-Velocity-Token"] = settings.token;
  try {
    return await fetch(API_BASE + path, { ...options, headers, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

function hostMatches(host, patterns) {
  return patterns.some(p => host === p || host.endsWith("." + p.replace(/^\*\./, "")));
}

// Per-site rules: blocklist always wins; a non-empty allowlist means only
// those sites are intercepted. Applies to the download URL's host and,
// when known, the referring page host.
function siteAllowed(url, referer) {
  let host = "";
  try { host = new URL(url).hostname.toLowerCase(); } catch (e) { return false; }
  let refHost = "";
  try { refHost = referer ? new URL(referer).hostname.toLowerCase() : ""; } catch (e) {}
  if (hostMatches(host, settings.blocklist) ||
      (refHost && hostMatches(refHost, settings.blocklist))) return false;
  if (settings.allowlist.length &&
      !hostMatches(host, settings.allowlist) &&
      !(refHost && hostMatches(refHost, settings.allowlist))) return false;
  return true;
}

// Opt-in only: cookies for the download URL's origin, fetched per download
// and never stored. Requires the optional "cookies" permission, granted
// from the options page when the user enables this.
async function cookiesFor(url) {
  if (!settings.sendCookies || !api.cookies) return "";
  try {
    const list = await api.cookies.getAll({ url });
    return list.map(c => `${c.name}=${c.value}`).join("; ");
  } catch (e) {
    return "";
  }
}

// ---- Native Messaging (preferred transport) ----
function nativeSend(message) {
  return new Promise(resolve => {
    try {
      if (!nativePort) {
        nativePort = api.runtime.connectNative(NATIVE_HOST);
        nativePort.onMessage.addListener(reply => {
          const waiter = nativeWaiters.shift();
          if (waiter) waiter(reply);
        });
        nativePort.onDisconnect.addListener(() => {
          nativePort = null;
          const pending = nativeWaiters;
          nativeWaiters = [];
          pending.forEach(w => w(null));
        });
      }
    } catch (e) {
      resolve(null);
      return;
    }
    const timer = setTimeout(() => resolve(null), 4000);
    nativeWaiters.push(reply => { clearTimeout(timer); resolve(reply); });
    try {
      nativePort.postMessage(message);
    } catch (e) {
      clearTimeout(timer);
      resolve(null);
    }
  });
}

// Returns true only when the desktop app accepted the download. Any failure
// (app not running, bad token, timeout) returns false so the browser keeps
// handling the download normally — interception never loses a download.
async function sendToVelocity(url, referer, filename) {
  await loadSettings();
  const cookies = await cookiesFor(url);
  const payload = { type: "download", url, referer: referer || "",
                    filename: filename || "",
                    request_id: (crypto.randomUUID ? crypto.randomUUID()
                                 : String(Date.now()) + Math.random()) };
  if (cookies) payload.cookies = cookies;
  const ack = await nativeSend(payload);
  if (ack) return ack.ok === true;
  // Native host unavailable: fall back to the loopback HTTP API.
  try {
    const { type, ...body } = payload;
    const r = await apiFetch("/download", {
      method: "POST",
      body: JSON.stringify(body)
    });
    return r.ok;
  } catch (e) {
    return false;
  }
}

async function pingApp() {
  await loadSettings();
  const ack = await nativeSend({ type: "ping" });
  if (ack) return ack.ok === true;
  try {
    const r = await apiFetch("/ping", { method: "GET" });
    return r.ok;
  } catch (e) {
    return false;
  }
}

async function appStatus() {
  await loadSettings();
  const ack = await nativeSend({ type: "status" });
  if (ack && ack.ok) return ack;
  try {
    const r = await apiFetch("/status", { method: "GET" });
    if (r.ok) return { ok: true, ...(await r.json()) };
  } catch (e) { /* app not running */ }
  return { ok: false };
}

function notify(title, message) {
  try {
    api.notifications.create({
      type: "basic",
      iconUrl: "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII=",
      title, message
    });
  } catch (e) { /* notifications are best-effort */ }
}

// ---- download interception ----
api.downloads.onDeterminingFilename.addListener((item, suggest) => {
  suggest();
  const target = item.finalUrl || item.url;
  if (handledDownloadIds.has(item.id)) return;
  handledDownloadIds.add(item.id);
  if (!settings.enabled || !isDownloadable(target, item.mime, item.fileSize) ||
      !siteAllowed(target, item.referrer)) return;
  sendToVelocity(target, item.referrer, item.filename).then(ok => {
    if (ok) {
      // App accepted it: stop the browser copy and remove it from the list.
      api.downloads.cancel(item.id).catch(() => {});
      api.downloads.erase({ id: item.id }).catch(() => {});
    }
    // Not accepted: browser download continues untouched (graceful fallback).
  });
});

// ---- context menus ----
function createMenus() {
  api.contextMenus.removeAll(() => {
    api.contextMenus.create({
      id: "velocitydm-link",
      title: "Download with VelocityDM",
      contexts: ["link"]
    });
    api.contextMenus.create({
      id: "velocitydm-media",
      title: "Download media with VelocityDM",
      contexts: ["video", "audio", "image"]
    });
    api.contextMenus.create({
      id: "velocitydm-all-links",
      title: "Download all links on this page with VelocityDM",
      contexts: ["page"]
    });
  });
}
api.runtime.onInstalled.addListener(createMenus);
if (api.runtime.onStartup) api.runtime.onStartup.addListener(createMenus);
createMenus();

api.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId === "velocitydm-all-links") {
    if (tab) await downloadAllLinks(tab);
    return;
  }
  const url = info.linkUrl || info.srcUrl;
  if (!url) return;
  const ok = await sendToVelocity(url, tab ? tab.url : "", "");
  if (!ok) notify("VelocityDM not reachable",
    "Start Velocity Download Manager, then try again. The browser can still download this file.");
});

// ---- download all links on page ----
async function collectLinks(tabId) {
  const results = await api.scripting.executeScript({
    target: { tabId },
    func: () => Array.from(document.querySelectorAll("a[href]"))
      .map(a => a.href)
      .filter(href => /^https?:|^ftp:/i.test(href))
  });
  return results && results[0] ? results[0].result || [] : [];
}

async function downloadAllLinks(tab) {
  await loadSettings();
  let links = [];
  try {
    links = await collectLinks(tab.id);
  } catch (e) {
    notify("VelocityDM", "Could not read links on this page.");
    return 0;
  }
  const unique = [...new Set(links)].filter(u => isDownloadable(u)).slice(0, MAX_BATCH_LINKS);
  if (!unique.length) {
    notify("VelocityDM", "No downloadable links found on this page.");
    return 0;
  }
  let sent = 0;
  for (const url of unique) {
    if (await sendToVelocity(url, tab.url, "")) sent++;
    else break; // app went away; stop rather than hammering a dead port
  }
  notify("VelocityDM",
    sent ? `Sent ${sent} of ${unique.length} links to VelocityDM.`
         : "VelocityDM is not running; no links were sent.");
  return sent;
}

// ---- popup messaging ----
api.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!message || typeof message.type !== "string") return false;
  (async () => {
    if (message.type === "ping") {
      sendResponse({ ok: await pingApp() });
    } else if (message.type === "status") {
      sendResponse(await appStatus());
    } else if (message.type === "set-enabled") {
      await api.storage.local.set({ velocityEnabled: !!message.enabled });
      await loadSettings();
      sendResponse({ ok: true, enabled: settings.enabled });
    } else if (message.type === "download-all-links") {
      const [tab] = await api.tabs.query({ active: true, currentWindow: true });
      sendResponse({ sent: tab ? await downloadAllLinks(tab) : 0 });
    } else if (message.type === "download-url") {
      sendResponse({ ok: await sendToVelocity(message.url, message.referer || "", "") });
    } else {
      sendResponse({ ok: false, error: "unknown message" });
    }
  })();
  return true; // async sendResponse
});

// ---- Heartbeat + reconnect (service-worker lifecycle safe) ----
// The MV3 service worker may be suspended; any browser event revives it and
// nativeSend() reconnects on demand. While alive, a heartbeat keeps the
// connection status honest (never claims Connected when unreachable).
let lastKnownConnected = false;
async function heartbeat() {
  lastKnownConnected = await pingApp();
  try {
    await api.storage.local.set({ velocityConnected: lastKnownConnected,
                                  velocityLastCheck: Date.now() });
  } catch (e) { /* storage best-effort */ }
}
setInterval(heartbeat, 30000);
heartbeat();
if (api.runtime.onStartup) api.runtime.onStartup.addListener(heartbeat);

// ---- Single-link click capture (from content.js) ----
api.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg && msg.type === "velocity-link-click") {
    (async () => {
      await loadSettings();
      if (!settings.enabled || !isDownloadable(msg.url) ||
          !siteAllowed(msg.url, sender.tab ? sender.tab.url : "")) {
        sendResponse({ handled: false });
        return;
      }
      const ok = await sendToVelocity(msg.url,
        sender.tab ? sender.tab.url : "", msg.filename || "");
      sendResponse({ handled: ok });
    })();
    return true;  // async response
  }
});
