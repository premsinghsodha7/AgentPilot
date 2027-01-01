"""Interactive setup for an explicitly installed local companion."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request


def ollama_ready():
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open('http://127.0.0.1:11434/api/tags', timeout=2) as response:
            return response.status == 200
    except (OSError, ValueError): return False


def chromium_ready():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as playwright:
            return Path(playwright.chromium.executable_path).is_file()
    except Exception: return False


def confirm(question):
    try: return input(question + ' [y/N] ').strip().lower() in ('y', 'yes')
    except (EOFError, KeyboardInterrupt): print(); return False


def main(argv=None):
    parser = argparse.ArgumentParser(description='Inspect local prerequisites and start AgentPilot.')
    parser.add_argument('--check', action='store_true', help='Check prerequisites without starting services or downloading')
    parser.add_argument('--no-open', action='store_true', help='Do not open a browser page')
    parser.add_argument('--port', type=int, default=None, help='Choose a loopback port; 0 selects a free port')
    parser.add_argument('--desktop', action='store_true', help='Enable optional supervised macOS desktop mode; dependencies and permissions are separate')
    args = parser.parse_args(argv)
    if args.port is not None and not 0 <= args.port <= 65535: parser.error('--port must be between 0 and 65535')
    print('AgentPilot setup — this runs on your computer. No model or browser is downloaded without your choice.', flush=True)
    print('macOS or security software may show warnings; review them. AgentPilot is not notarized.', flush=True)
    print('[1/3] Checking Ollama…', flush=True)
    ready = ollama_ready(); binary = shutil.which('ollama'); owned = None
    print('Ollama: ' + ('responding on 127.0.0.1:11434' if ready else 'not responding' + ('; executable found' if binary else '; executable not found')), flush=True)
    print('[2/3] Checking the optional Chromium browser for browser tasks…', flush=True)
    browser = chromium_ready()
    print('Chromium: ' + ('installed' if browser else 'not detected; chat can still work'), flush=True)
    if args.check:
        print('[3/3] Check complete. No services were started and no software was installed.', flush=True)
        return 0 if ready else 1
    try:
        if not ready and binary and confirm('Start the installed Ollama service locally for this session?'):
            env = os.environ.copy(); env['OLLAMA_HOST'] = '127.0.0.1:11434'
            try:
                owned = subprocess.Popen([binary, 'serve'], env=env)
                print('Waiting for Ollama on loopback…', flush=True)
                for _ in range(40):
                    if ollama_ready(): ready = True; break
                    if owned.poll() is not None: break
                    time.sleep(.25)
            except OSError: print('Could not start Ollama.', flush=True)
        if not ready:
            print('Ollama is not reachable. Install or start it, then run agentpilot-setup again. See https://ollama.com/download', flush=True)
            return 1
        if not browser:
            print('Browser tasks need Playwright Chromium. It downloads from Playwright’s configured browser download source; download and disk sizes vary and are not known here.', flush=True)
            if confirm('Download and install Playwright Chromium now?'):
                print('Downloading Chromium; Playwright will show progress below…', flush=True)
                result = subprocess.run([sys.executable, '-m', 'playwright', 'install', '--no-shell', 'chromium'], check=False)
                if result.returncode != 0 or not chromium_ready():
                    print('Chromium setup failed. Chat remains available; browser tasks may not work.', flush=True)
            else: print('Skipped Chromium. Chat remains available; browser tasks need it later.', flush=True)
        print('[3/3] Starting the local companion' + (' without opening a browser…' if args.no_open else ' and opening the website…'), flush=True)
        print('Keep this terminal open. Pair using the private code shown by the companion. Models are selected or downloaded separately with your consent.', flush=True)
        print('Requests go to local Ollama; configure Ollama local-only mode if cloud routing must be disabled.', flush=True)
        command = [sys.executable, '-m', 'agentpilot.workbench', '--website']
        if args.desktop:
            print('Desktop mode is opt-in and needs separate desktop dependencies and macOS permissions. Review every action.', flush=True)
            command.append('--desktop')
        if args.no_open: command.append('--no-open')
        if args.port is not None: command.extend(['--port', str(args.port)])
        return subprocess.run(command, check=False).returncode
    except KeyboardInterrupt:
        print('\nSetup stopped.', flush=True); return 130
    finally:
        if owned and owned.poll() is None:
            owned.terminate()
            try: owned.wait(timeout=5)
            except subprocess.TimeoutExpired: owned.kill(); owned.wait()


if __name__ == '__main__':
    raise SystemExit(main())
