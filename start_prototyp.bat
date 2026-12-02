@echo off
REM ============================================================
REM  Incident-Triage-Agent: startet Ollama, Mock-Systeme und n8n
REM  Programme liegen unter %TOOLS% (Standard D:\KI-Tools, vorher mit "set TOOLS=..." aenderbar)
REM  Laeuft ein Dienst schon, wird er nicht doppelt gestartet.
REM ============================================================
if not defined TOOLS set TOOLS=D:\KI-Tools
set TEMP=%TOOLS%\tmp
set TMP=%TOOLS%\tmp

REM --- Ollama (Sprachmodell, GPU) ---
set OLLAMA_MODELS=%TOOLS%\ollama-models
set OLLAMA_HOST=127.0.0.1:11434
set OLLAMA_KEEP_ALIVE=30m
netstat -ano | findstr /R /C:"127.0.0.1:11434 .*LISTENING" >nul
if errorlevel 1 (
  start "Ollama" cmd /k "%TOOLS%\ollama\ollama.exe serve"
) else (
  echo  Ollama laeuft bereits.
)

REM --- Mock-Systeme (Matrix42, CMDB, KB, Archiv, Stoerungen) ---
set PYTHONIOENCODING=utf-8
netstat -ano | findstr /R /C:"127.0.0.1:8765 .*LISTENING" >nul
if errorlevel 1 (
  start "Mock-Systeme" cmd /k "cd /d %~dp0 && python mock_systeme.py"
) else (
  echo  Mock-Systeme laufen bereits.
)

REM --- n8n ---
set PATH=%TOOLS%\node;%TOOLS%\n8n\node_modules\.bin;%PATH%
set N8N_USER_FOLDER=%TOOLS%\n8n-data
set N8N_PORT=5678
set N8N_SECURE_COOKIE=false
set N8N_DIAGNOSTICS_ENABLED=false
set N8N_PERSONALIZATION_ENABLED=false
set N8N_VERSION_NOTIFICATIONS_ENABLED=false
set GENERIC_TIMEZONE=Europe/Berlin
netstat -ano | findstr /R /C:":5678 .*LISTENING" >nul
if errorlevel 1 (
  start "n8n" cmd /k "cd /d %TOOLS% && n8n start"
) else (
  echo  n8n laeuft bereits.
)

echo.
echo  n8n-Editor:     http://localhost:5678   (beim ersten Aufruf Owner-Konto anlegen)
echo  Webhook:        http://localhost:5678/webhook/triage
echo  Mock-Systeme:   http://127.0.0.1:8765/health
echo.
echo  Self-Service-Portal (Mitarbeitende):  http://127.0.0.1:8765/portal
echo  Service-Desk-Ansicht:                 http://127.0.0.1:8765/servicedesk
echo  API-Uebersicht:                       http://127.0.0.1:8765/api
echo.
echo  Testlauf (nach ca. 30 Sekunden):   python testlauf.py
echo  Beenden: die drei Fenster schliessen.
echo.
