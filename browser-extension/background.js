// VelocityDM browser integration v2 — Chrome/Edge/Brave (MV3 service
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

let settings = { enabled: true, extensions: DEFAULT_EXTENSIONS, token: "" };

async function loadSettings() {
  try {
    const stored = await api.storage.local.get(
      ["velocityEnabled", "velocityExtensions", "velocityToken"]);
    settings = {
      enabled: stored.velocityEnabled !== false,
      extensions: Array.isArray(stored.velocityExtensions) && stored.velocityExtensions.length
        ? stored.velocityExtensions.map(e => String(e).toLowerCase().replace(/^\./, ""))
        : DEFAULT_EXTENSIONS,
      token: typeof stored.velocityToken === "string" ? stored.velocityToken : ""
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

function isDownloadable(url) {
  return /^https?:|^ftp:/i.test(url) && settings.extensions.includes(extensionOf(url));
}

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

// Returns true only when the desktop app accepted the download. Any failure
// (app not running, bad token, timeout) returns false so the browser keeps
// handling the download normally — interception never loses a download.
async function sendToVelocity(url, referer, filename) {
  await loadSettings();
  try {
    const r = await apiFetch("/download", {
      method: "POST",
      body: JSON.stringify({ url, referer: referer || "", filename: filename || "" })
    });
    return r.ok;
  } catch (e) {
    return false;
  }
}

async function pingApp() {
  await loadSettings();
  try {
    const r = await apiFetch("/ping", { method: "GET" });
    return r.ok;
  } catch (e) {
    return false;
  }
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
  if (!settings.enabled || !isDownloadable(item.finalUrl || item.url)) return;
  sendToVelocity(item.finalUrl || item.url, item.referrer, item.filename).then(ok => {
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
  const unique = [...new Set(links)].filter(isDownloadable).slice(0, MAX_BATCH_LINKS);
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
