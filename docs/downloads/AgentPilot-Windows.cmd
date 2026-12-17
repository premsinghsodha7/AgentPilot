@echo off
setlocal
set "AP_RELEASE=59c09dfe4dafa276c92bb2029acf54810d75f004"
set "AP_ROOT=%LOCALAPPDATA%\AgentPilot"
if defined AGENTPILOT_HOME set "AP_ROOT=%AGENTPILOT_HOME%"
set "AP_VENV=%AP_ROOT%\companion-venv"
set "AP_MARKER=%AP_ROOT%\companion-version"
echo.
echo AgentPilot companion
py -3 -c "import sys; sys.exit(not sys.version_info >= (3,10))" >nul 2>&1
if errorlevel 1 goto missingpython
if not exist "%AP_ROOT%" mkdir "%AP_ROOT%"
if not exist "%AP_MARKER%" goto install
findstr /x /c:"%AP_RELEASE%" "%AP_MARKER%" >nul 2>&1
if errorlevel 1 goto install
if not exist "%AP_VENV%\Scripts\agentpilot-workbench.exe" goto install
"%AP_VENV%\Scripts\python.exe" -c "import agentpilot, playwright" >nul 2>&1
if errorlevel 1 goto install
echo Companion is installed. Starting without reinstalling dependencies.
goto start
:install
echo First-time setup: preparing the companion environment...
py -3 -m venv "%AP_VENV%"
if errorlevel 1 goto failed
echo Installing AgentPilot and its Python dependencies. This can take a few minutes...
"%AP_VENV%\Scripts\python.exe" -m pip install --upgrade --force-reinstall "https://github.com/premsinghsodha7/AgentPilot/archive/%AP_RELEASE%.zip"
if errorlevel 1 goto failed
echo Installing the browser used for supervised tasks...
"%AP_VENV%\Scripts\python.exe" -m playwright install --no-shell chromium
if errorlevel 1 goto failed
>"%AP_MARKER%" echo %AP_RELEASE%
:start
echo Starting AgentPilot. Keep this window open and enter the private code after # into the website companion frame.
echo Start Ollama separately if it is not running.
if defined AGENTPILOT_PORT goto customport
if "%AGENTPILOT_NO_OPEN%"=="1" goto noopen
"%AP_VENV%\Scripts\agentpilot-workbench.exe" --website
goto end
:noopen
"%AP_VENV%\Scripts\agentpilot-workbench.exe" --website --no-open
goto end
:customport
if "%AGENTPILOT_NO_OPEN%"=="1" goto customnoopen
"%AP_VENV%\Scripts\agentpilot-workbench.exe" --website --port "%AGENTPILOT_PORT%"
goto end
:customnoopen
"%AP_VENV%\Scripts\agentpilot-workbench.exe" --website --port "%AGENTPILOT_PORT%" --no-open
goto end
:missingpython
echo Install Python 3.10 or newer from https://www.python.org/downloads/ and open this launcher again.
pause
exit /b 1
:failed
echo Setup could not finish. Check the error above and try again.
pause
exit /b 1
:end
endlocal
