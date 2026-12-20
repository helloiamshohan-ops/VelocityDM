// VelocityDM: intercept clicks on downloadable file links so a single
// click starts the download in VelocityDM directly. If VelocityDM does
// not accept (not running / rejected), the browser download proceeds.
"use strict";
const EXT = /\.(zip|rar|7z|tar|gz|bz2|xz|iso|dmg|exe|msi|apk|deb|rpm|appimage|pdf|epub|mobi|docx?|xlsx?|pptx?|mp4|mkv|avi|mov|webm|wmv|flv|m4v|ts|mp3|flac|wav|ogg|m4a|aac)(\?|#|$)/i;
document.addEventListener("click", (event) => {
  if (event.defaultPrevented || event.button !== 0 ||
      event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  const a = event.target.closest ? event.target.closest("a[href]") : null;
  if (!a) return;
  const url = a.href;
  if (!/^https?:|^ftp:/i.test(url)) return;
  const isFile = EXT.test(url) || a.hasAttribute("download");
  if (!isFile) return;
  event.preventDefault();
  const api = globalThis.browser ?? globalThis.chrome;
  api.runtime.sendMessage(
    { type: "velocity-link-click", url, filename: a.getAttribute("download") || "" },
    (resp) => {
      if (api.runtime.lastError || !resp || !resp.handled) {
        // VelocityDM unavailable/rejected: browser downloads normally.
        const tmp = document.createElement("a");
        tmp.href = url;
        tmp.download = a.getAttribute("download") || "";
        document.body.appendChild(tmp);
        tmp.click();
        tmp.remove();
      }
    });
}, true);
