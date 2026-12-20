"use strict";
const api = globalThis.browser ?? globalThis.chrome;
const status = document.getElementById("status");

async function refreshStatus() {
  const stored = await api.storage.local.get(["velocityEnabled"]).catch(() => ({}));
  document.getElementById("capture").checked = stored.velocityEnabled !== false;
  try {
    const reply = await api.runtime.sendMessage({ type: "status" });
    if (reply && reply.ok) {
      status.textContent = "Connected — interception ready.";
      status.className = "ok";
      const bits = [];
      if (reply.active != null) bits.push(`${reply.active} active`);
      if (reply.queued != null) bits.push(`${reply.queued} queued`);
      if (reply.speed_bps != null)
        bits.push(`${(reply.speed_bps / 1048576).toFixed(2)} MB/s`);
      document.getElementById("detail").textContent = bits.join(" · ");
    } else {
      const ping = await api.runtime.sendMessage({ type: "ping" }).catch(() => null);
      status.textContent = ping && ping.ok
        ? "Connected — interception ready."
        : "VelocityDM is not running. Browser downloads normally.";
      status.className = ping && ping.ok ? "ok" : "";
    }
  } catch (e) {
    status.textContent = "VelocityDM is not running. Browser downloads normally.";
    status.className = "";
  }
}

document.getElementById("capture").addEventListener("change", async (e) => {
  await api.runtime.sendMessage({ type: "set-enabled", enabled: e.target.checked });
});

document.getElementById("all-links").addEventListener("click", async () => {
  status.textContent = "Collecting links…";
  status.className = "";
  try {
    const reply = await api.runtime.sendMessage({ type: "download-all-links" });
    status.textContent = reply && reply.sent
      ? `Sent ${reply.sent} link(s) to VelocityDM.`
      : "No downloadable links sent. Is VelocityDM running?";
  } catch (e) {
    status.textContent = "Could not collect links on this page.";
  }
});

document.getElementById("options").addEventListener("click", () => {
  api.runtime.openOptionsPage();
});

refreshStatus();
