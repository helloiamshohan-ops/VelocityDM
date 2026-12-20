"use strict";
const api = globalThis.browser ?? globalThis.chrome;
const DEFAULT_EXTENSIONS = [
  "zip", "rar", "7z", "tar", "gz", "bz2", "xz", "iso", "dmg",
  "exe", "msi", "apk", "deb", "rpm", "appimage",
  "pdf", "epub", "mobi", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
  "mp4", "mkv", "avi", "mov", "webm", "wmv", "flv", "m4v", "ts",
  "mp3", "flac", "wav", "ogg", "m4a", "aac"
];

const $ = id => document.getElementById(id);

async function load() {
  const stored = await api.storage.local.get(
    ["velocityEnabled", "velocityExtensions", "velocityToken",
     "velocityAllowlist", "velocityBlocklist", "velocitySendCookies"]);
  $("allowlist").value = (stored.velocityAllowlist || []).join("\n");
  $("blocklist").value = (stored.velocityBlocklist || []).join("\n");
  $("cookies").checked = stored.velocitySendCookies === true;
  $("enabled").checked = stored.velocityEnabled !== false;
  $("extensions").value = (Array.isArray(stored.velocityExtensions) && stored.velocityExtensions.length
    ? stored.velocityExtensions : DEFAULT_EXTENSIONS).join(", ");
  $("token").value = stored.velocityToken || "";
}

async function save() {
  const extensions = $("extensions").value
    .split(/[\s,]+/)
    .map(e => e.trim().toLowerCase().replace(/^\./, ""))
    .filter(Boolean);
  const hosts = id => [...new Set($(id).value.split(/[\s,]+/)
    .map(h => h.trim().toLowerCase()).filter(Boolean))];
  let sendCookies = $("cookies").checked;
  if (sendCookies && api.permissions) {
    // Cookies are an optional permission: request only on opt-in.
    sendCookies = await api.permissions.request(
      { permissions: ["cookies"], origins: ["*://*/*"] }).catch(() => false);
    $("cookies").checked = sendCookies;
    if (!sendCookies) $("status").textContent = "Cookie permission declined; authenticated downloads stay off.";
  }
  await api.storage.local.set({
    velocityEnabled: $("enabled").checked,
    velocityExtensions: [...new Set(extensions)],
    velocityToken: $("token").value.trim(),
    velocityAllowlist: hosts("allowlist"),
    velocityBlocklist: hosts("blocklist"),
    velocitySendCookies: sendCookies
  });
  $("status").textContent = "Settings saved.";
  setTimeout(() => { $("status").textContent = ""; }, 2500);
}

async function testConnection() {
  $("conn").textContent = "Connection: testing…";
  const token = $("token").value.trim();
  try {
    const headers = {};
    if (token) headers["X-Velocity-Token"] = token;
    const r = await fetch("http://127.0.0.1:17999/ping", { headers });
    $("conn").textContent = r.ok
      ? "Connection: VelocityDM is running and reachable. Interception is ready."
      : `Connection: app responded with HTTP ${r.status}. Check the security token matches.`;
  } catch (e) {
    $("conn").textContent =
      "Connection: VelocityDM is not reachable. Start the desktop app; until then the browser downloads normally.";
  }
}

$("save").addEventListener("click", save);
$("test").addEventListener("click", testConnection);
load();
