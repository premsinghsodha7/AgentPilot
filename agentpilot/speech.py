"""Opt-in local transcription through an explicitly configured isolated worker."""
import base64
import binascii
import json
import os
from pathlib import Path
import subprocess
import sys
import threading


class SpeechSession:
    def __init__(self, python=None, model=None):
        self.python, self.model = python, model
        self.lock = threading.Lock()
        self.generation = 0
        self.process = None
        self.status, self.message, self.text = 'idle', 'Ready for local transcription.', ''

    def configured(self):
        return bool(self.python and self.model and Path(self.python).is_absolute() and Path(self.python).is_file()
                    and Path(self.model).is_absolute() and (Path(self.model) / 'model.bin').is_file())

    def snapshot(self):
        with self.lock:
            return {'configured': self.configured(), 'status': self.status, 'message': self.message, 'text': self.text}

    def start(self, encoded, consent):
        if consent is not True: raise ValueError('Confirm the recording may be transcribed locally.')
        if not self.configured(): raise ValueError('Local speech is not configured in this companion.')
        if not isinstance(encoded, str) or len(encoded) > 10_666_668: raise ValueError('Recording is too large.')
        try: audio = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as exc: raise ValueError('Invalid recording.') from exc
        if not 1 <= len(audio) <= 8_000_000: raise ValueError('Recording is empty or too large.')
        with self.lock:
            if self.status == 'thinking': raise ValueError('A transcription is already running.')
            self.generation += 1; generation = self.generation
            self.status, self.message, self.text = 'thinking', 'Transcribing locally.', ''
        threading.Thread(target=self._run, args=(generation, audio), daemon=True).start()

    def _run(self, generation, audio):
        worker = str(Path(__file__).with_name('speech_worker.py'))
        env = os.environ.copy()
        for key in ('HF_TOKEN', 'HUGGING_FACE_HUB_TOKEN', 'HUGGINGFACEHUB_API_TOKEN', 'PYTHONPATH', 'PYTHONHOME'):
            env.pop(key, None)
        env.update(AGENTPILOT_SPEECH_MODEL=self.model, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
        process = None
        try:
            process = subprocess.Popen([self.python, '-I', worker], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
            with self.lock:
                if generation != self.generation:
                    process.terminate(); process.communicate(timeout=5); return
                self.process = process
            output, _error = process.communicate(input=audio, timeout=180)
            if process.returncode != 0 or len(output) > 100_000: raise RuntimeError('Worker failed.')
            data = json.loads(output); text = data.get('text')
            if not isinstance(text, str) or not text.strip() or len(text) > 4000: raise ValueError('No speech was recognized.')
            status, message = 'finished', 'Transcription ready. Review it before adding it to your draft.'
        except Exception:
            if process is not None and process.poll() is None:
                process.kill(); process.communicate()
            text, status, message = '', 'error', 'Transcription failed. Check the local speech installation, model and recording.'
        with self.lock:
            if generation != self.generation: return
            self.process = None; self.text, self.status, self.message = text, status, message

    def cancel(self):
        with self.lock:
            self.generation += 1; process, self.process = self.process, None
            self.status, self.message, self.text = 'idle', 'Transcription cleared.', ''
        if process is not None and process.poll() is None:
            try: process.terminate()
            except OSError: pass


class SystemVoice:
    """Optional user-invoked macOS voice; separate from open-source transcription."""
    def __init__(self):
        self.lock = threading.Lock(); self.process = None; self.generation = 0; self.status = 'idle'

    def snapshot(self):
        with self.lock: return {'available': sys.platform == 'darwin' and Path('/usr/bin/say').is_file(), 'status': self.status}

    def start(self, text, consent):
        if consent is not True or not isinstance(text, str) or not 1 <= len(text.strip()) <= 6000:
            raise ValueError('Choose a reply of up to 6,000 characters to read aloud.')
        if not self.snapshot()['available']: raise ValueError('The macOS system voice is unavailable.')
        with self.lock:
            if self.status == 'speaking': raise ValueError('Stop the current spoken reply first.')
            self.generation += 1; generation = self.generation; self.status = 'speaking'
        threading.Thread(target=self._run, args=(generation, text), daemon=True).start()

    def _run(self, generation, text):
        process = None
        try:
            process = subprocess.Popen(['/usr/bin/say'], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with self.lock:
                if generation != self.generation:
                    process.terminate(); process.communicate(timeout=5); return
                self.process = process
            process.communicate(input=text.encode('utf-8'), timeout=300)
            status = 'idle' if process.returncode == 0 else 'error'
        except Exception:
            if process is not None and process.poll() is None:
                process.kill(); process.communicate()
            status = 'error'
        with self.lock:
            if generation == self.generation: self.process = None; self.status = status

    def stop(self):
        with self.lock:
            self.generation += 1; process, self.process = self.process, None; self.status = 'idle'
        if process is not None and process.poll() is None:
            try: process.terminate()
            except OSError: pass
