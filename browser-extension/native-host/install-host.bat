@echo off
rem Register the VelocityDM native messaging host for Chrome, Edge, Brave, Firefox.
rem Run from the folder containing com.velocitydm.host.json (edit its "path"
rem and allowed_origins first). Uses HKCU: no admin rights needed.
setlocal
set "HOST_JSON=%~dp0com.velocitydm.host.json"
set "HOST_JSON_FF=%~dp0com.velocitydm.host.firefox.json"

reg add "HKCU\Software\Google\Chrome\NativeMessagingHosts\com.velocitydm.host" /ve /t REG_SZ /d "%HOST_JSON%" /f
reg add "HKCU\Software\Microsoft\Edge\NativeMessagingHosts\com.velocitydm.host" /ve /t REG_SZ /d "%HOST_JSON%" /f
reg add "HKCU\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\com.velocitydm.host" /ve /t REG_SZ /d "%HOST_JSON%" /f
reg add "HKCU\Software\Mozilla\NativeMessagingHosts\com.velocitydm.host" /ve /t REG_SZ /d "%HOST_JSON_FF%" /f

echo VelocityDM native host registered for Chrome, Edge, Brave, and Firefox.
endlocal
