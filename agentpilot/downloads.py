"""User-initiated Ollama model pulls with bounded progress and cancellation."""
import json
import re
import threading
import urllib.error
import urllib.request

MODEL = re.compile(r'^[a-z0-9][a-z0-9._-]*(?:/[a-z0-9][a-z0-9._-]*)?(?::[a-z0-9][a-z0-9._-]*)?$', re.IGNORECASE)


def validate_model(name):
    if not isinstance(name, str) or len(name) > 100 or not MODEL.fullmatch(name):
        raise ValueError('Enter a valid Ollama library model name and optional tag.')
    name = name.lower()
    if name.endswith('cloud') or '..' in name:
        raise ValueError('Cloud models and invalid names are not supported.')
    return name


class ModelDownload:
    def __init__(self):
        self.lock = threading.Lock()
        self.cancelled = False
        self.state = {'status': 'idle', 'model': '', 'message': 'No download in progress.', 'completed': 0, 'total': 0}

    def snapshot(self):
        with self.lock:
            return dict(self.state)

    def start(self, model):
        model = validate_model(model)
        with self.lock:
            if self.state['status'] in {'starting', 'downloading', 'cancelling'}:
                raise ValueError('A model download is already running.')
            self.cancelled = False
            self.state = {'status': 'starting', 'model': model, 'message': 'Connecting to local Ollama.', 'completed': 0, 'total': 0}
        threading.Thread(target=self.run, args=(model,), daemon=True).start()

    def cancel(self):
        with self.lock:
            if self.state['status'] in {'starting', 'downloading'}:
                self.cancelled = True
                self.state.update(status='cancelling', message='Stopping the progress stream; Ollama may finish its current operation.')

    def run(self, model):
        try:
            request = urllib.request.Request('http://127.0.0.1:11434/api/pull', data=json.dumps({'model': model, 'stream': True}).encode(), headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(request, timeout=120) as response:
                status = ''
                for line in response:
                    if len(line) > 65_536:
                        raise ValueError('Unexpected download progress response.')
                    with self.lock:
                        if self.cancelled:
                            break
                    data = json.loads(line)
                    if not isinstance(data, dict):
                        raise ValueError('Unexpected download progress response.')
                    if data.get('error'):
                        raise RuntimeError(str(data['error'])[:250])
                    status = data.get('status', 'Downloading')
                    done = data.get('completed', 0)
                    total = data.get('total', 0)
                    with self.lock:
                        if self.cancelled:
                            break
                        self.state.update(status='downloading', message=str(status)[:160], completed=done if type(done) is int and done >= 0 else 0, total=total if type(total) is int and total >= 0 else 0)
                else:
                    if status != 'success':
                        raise RuntimeError('Ollama ended the stream without reporting success.')
                    with self.lock:
                        if not self.cancelled:
                            self.state.update(status='finished', message='Model downloaded. Refresh installed models to use it.')
                            return
            with self.lock:
                self.state.update(status='cancelled', message='Download stream stopped. Ollama may retain partial files.')
        except Exception as exc:
            with self.lock:
                if self.cancelled:
                    self.state.update(status='cancelled', message='Download stream stopped. Ollama may retain partial files.')
                else:
                    self.state.update(status='error', message=f'Download failed: {str(exc)[:250]}')
