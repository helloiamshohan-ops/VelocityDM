# VelocityDM v4.3.4 — Single-Link Click Capture + mime Crash Fix
Developed by Shohan Khan (helloiamshohan@gmail.com)

- Fixed TypeError: mime.toLowerCase is not a function (Array.filter was
  passing the index as the mime argument).
- New content script: clicking a downloadable file link in the browser
  sends that single file directly to VelocityDM. If VelocityDM is not
  running or rejects it, the browser downloads normally — no lost files.
- After installing, reload the extension (brave://extensions / 
  chrome://extensions -> reload) so the new content script loads, or
  reinstall from the updated extension ZIP.
