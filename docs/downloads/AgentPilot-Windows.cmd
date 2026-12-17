@echo off
setlocal
 echo.
 echo AgentPilot companion setup
 echo.
 echo This installs AgentPilot, Playwright and Chromium in your user account.
 echo Python 3.10+ and Ollama are required. Network access and disk space are needed.
 echo Each run fetches and reinstalls the current public AgentPilot main branch and Python packages.
 echo.
 echo Press any key to continue, or close this window to cancel.
 pause >nul
 py -3 -c "import sys; sys.exit(not sys.version_info >= (3,10))" >nul 2>&1
 if errorlevel 1 goto missingpython
 set "AP_VENV=%LOCALAPPDATA%\AgentPilot\companion-venv"
 py -3 -m venv "%AP_VENV%"
 if errorlevel 1 goto failed
 "%AP_VENV%\Scripts\python.exe" -m pip install --upgrade --force-reinstall --no-cache-dir "https://github.com/premsinghsodha7/AgentPilot/archive/refs/heads/main.zip"
 if errorlevel 1 goto failed
 "%AP_VENV%\Scripts\python.exe" -m playwright install --no-shell chromium
 if errorlevel 1 goto failed
 echo.
 echo Starting AgentPilot. Keep this window open and paste the private code after # into the website companion frame.
 "%AP_VENV%\Scripts\agentpilot-workbench.exe" --website
 goto end
:missingpython
 echo Install Python 3.10 or newer from https://www.python.org/downloads/ and run this again.
 pause
 exit /b 1
:failed
 echo Setup could not finish. Check the error above and try again.
 pause
 exit /b 1
:end
endlocal
