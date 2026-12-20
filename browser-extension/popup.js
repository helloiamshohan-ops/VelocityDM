"use strict";
const api = globalThis.browser ?? globalThis.chrome;
const status = document.getElementById("status");

async function refreshStatus() {
  try {
    const reply = await api.runtime.sendMessage({ type: "ping" });
    if (reply && reply.ok) {
      status.textContent = "Connected — interception ready.";
      status.className = "ok";
    } else {
      status.textContent = "VelocityDM is not running. Browser downloads normally.";
      status.className = "";
    }
  } catch (e) {
    status.textContent = "VelocityDM is not running. Browser downloads normally.";
    status.className = "";
  }
}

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
