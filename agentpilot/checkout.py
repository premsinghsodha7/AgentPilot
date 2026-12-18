"""Explicit, public GitHub checkout; never invokes a shell or credential helper."""
import os
import re
import secrets
import shutil
import subprocess
import threading
from pathlib import Path

GITHUB = re.compile(r'https://github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?)/([A-Za-z0-9_.-]{1,100})/?\Z', re.I | re.ASCII)


class Checkout:
    def __init__(self):
        self.lock = threading.Lock()
        self.plan = None
        self.status = 'idle'
        self.message = ''

    def prepare(self, url, parent):
        if not isinstance(url, str) or not isinstance(parent, str) or not Path(parent).is_absolute():
            raise ValueError('Enter a GitHub HTTPS repository URL and an absolute destination folder.')
        match = GITHUB.fullmatch(url.strip())
        if not match: raise ValueError('Use a repository URL such as https://github.com/owner/project.')
        owner, repo = match.groups()
        if repo.lower().endswith('.git'): repo = repo[:-4]
        if not repo or repo in ('.', '..') or repo.startswith('-'): raise ValueError('Invalid repository name.')
        try: directory = Path(parent).expanduser().resolve(strict=True)
        except (OSError, RuntimeError) as exc: raise ValueError('The destination parent must be an existing folder.') from exc
        if not directory.is_dir(): raise ValueError('The destination parent must be an existing folder.')
        target = directory / repo
        if target.exists() or target.is_symlink(): raise ValueError('The destination already exists; choose a different parent folder.')
        with self.lock:
            if self.status == 'running': raise ValueError('A checkout is already running.')
            self.plan = {'id': secrets.token_urlsafe(24), 'url': f'https://github.com/{owner}/{repo}.git', 'destination': str(target)}
            self.status, self.message = 'ready', 'Review the source and destination before checkout.'
            return dict(self.plan)

    def start(self, plan_id, consent):
        if consent is not True: raise ValueError('Confirm the repository and destination first.')
        with self.lock:
            if not self.plan or self.plan['id'] != plan_id or self.status != 'ready': raise ValueError('This checkout plan is no longer active.')
            plan = self.plan; self.plan = None; self.status = 'running'; self.message = 'Checking out the public repository.'
        threading.Thread(target=self._run, args=(plan,), daemon=True).start()

    def _run(self, plan):
        try:
            git = shutil.which('git')
            if not git: raise RuntimeError('Git is not installed.')
            target = Path(plan['destination'])
            target.mkdir(mode=0o700)
            env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
            env.update(GIT_TERMINAL_PROMPT='0', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
            args = [git, '-c', 'credential.helper=', '-c', f'core.hooksPath={os.devnull}', '-c', 'http.followRedirects=false', '-c', 'protocol.file.allow=never', '-c', 'protocol.ext.allow=never', 'clone', '--', plan['url'], str(target)]
            subprocess.run(args, cwd='/', env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=180, check=True)
            status, message = 'finished', f"Checked out to {target}. Review the project before running its code."
        except Exception as exc:
            status, message = 'error', f'Checkout failed ({type(exc).__name__}). A partial destination may remain; inspect it before retrying.'
        with self.lock: self.status, self.message = status, message

    def snapshot(self):
        with self.lock: return {'status': self.status, 'message': self.message}

    def revoke(self):
        with self.lock:
            self.plan = None
            if self.status == 'ready': self.status, self.message = 'idle', 'Checkout plan cleared.'
