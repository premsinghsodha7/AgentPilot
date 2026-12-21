"""Experimental isolated Ollama process for future bounded memory measurements.

This helper is not wired into the product. It accepts only a pre-existing library
model, never calls a download endpoint, and keeps temporary manifest metadata.
"""
import json
import os
from pathlib import Path
import re
import signal
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

_NAME = re.compile(r'^[a-z0-9][a-z0-9._-]*:[a-z0-9][a-z0-9._-]*$')
_DIGEST = re.compile(r'^sha256:[0-9a-f]{64}$')


class IsolatedOllama:
    def __init__(self, model, model_store=None):
        if not isinstance(model, str) or not _NAME.fullmatch(model):
            raise ValueError('Use a local library model name with an explicit tag.')
        self.model = model
        self.store = Path(model_store or os.environ.get('OLLAMA_MODELS', Path.home() / '.ollama' / 'models')).expanduser()
        self.temp = None; self.process = None; self.url = None

    def __enter__(self):
        binary = shutil.which('ollama')
        if not binary: raise RuntimeError('Installed Ollama executable not found.')
        name, tag = self.model.split(':')
        source = self.store / 'manifests' / 'registry.ollama.ai' / 'library' / name / tag
        try:
            raw = source.read_bytes()
            if len(raw) > 1_000_000: raise ValueError('Model manifest is too large.')
            manifest = json.loads(raw)
            digests = [manifest['config']['digest']] + [layer['digest'] for layer in manifest['layers']]
            if not digests or any(not isinstance(d, str) or not _DIGEST.fullmatch(d) for d in digests): raise ValueError('Invalid manifest digest.')
        except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError('Installed model manifest is unavailable or invalid.') from exc
        blobs = [self.store / 'blobs' / d.replace(':', '-', 1) for d in set(digests)]
        if any(not blob.is_file() for blob in blobs): raise ValueError('Installed model blobs are missing; no download was attempted.')
        self.temp = tempfile.TemporaryDirectory(prefix='agentpilot-ollama-')
        try:
            root = Path(self.temp.name); destination = root / 'manifests' / 'registry.ollama.ai' / 'library' / name / tag
            destination.parent.mkdir(parents=True); destination.write_bytes(raw)
            (root / 'blobs').mkdir()
            for blob in blobs: (root / 'blobs' / blob.name).symlink_to(blob.resolve())
            with socket.socket() as listener:
                listener.bind(('127.0.0.1', 0)); port = listener.getsockname()[1]
            self.url = f'http://127.0.0.1:{port}'
            env = os.environ.copy(); env.update(OLLAMA_HOST=f'127.0.0.1:{port}', OLLAMA_MODELS=str(root), OLLAMA_NOPRUNE='1', OLLAMA_NO_CLOUD='1', OLLAMA_MAX_LOADED_MODELS='1', OLLAMA_NUM_PARALLEL='1')
            self.process = subprocess.Popen([binary, 'serve'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=(os.name == 'posix'))
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if self.process.poll() is not None: raise RuntimeError('Isolated Ollama failed to start.')
                try:
                    with opener.open(self.url + '/api/tags', timeout=1) as response:
                        tags = json.load(response).get('models', [])
                    if {row.get('name') for row in tags} == {self.model}: return self
                except (OSError, urllib.error.URLError, ValueError): pass
                time.sleep(.1)
            raise RuntimeError('Isolated Ollama did not become ready with the selected model.')
        except BaseException:
            self.__exit__(None, None, None); raise

    def __exit__(self, *args):
        if self.process and self.process.poll() is None:
            if os.name == 'posix':
                try: os.killpg(self.process.pid, signal.SIGTERM)
                except ProcessLookupError: pass
            else: self.process.terminate()
            try: self.process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                if os.name == 'posix':
                    try: os.killpg(self.process.pid, signal.SIGKILL)
                    except ProcessLookupError: pass
                else: self.process.kill()
                self.process.wait()
        if self.temp: self.temp.cleanup()
