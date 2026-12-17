"""Ephemeral, loopback-only local model chat state."""
from __future__ import annotations

import threading

from .model import chat_text


class ChatSession:
    def __init__(self):
        self.lock = threading.Lock()
        self.messages = []
        self.status = 'idle'
        self.message = 'Ready to chat with a local model.'
        self.busy = False
        self.generation = 0

    def snapshot(self):
        with self.lock:
            return {'status': self.status, 'message': self.message, 'messages': list(self.messages)}

    def send(self, model, text):
        if not isinstance(model, str) or not 1 <= len(model.strip()) <= 100:
            raise ValueError('Choose a local model name of up to 100 characters.')
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 4000:
            raise ValueError('Enter a message of up to 4000 characters.')
        with self.lock:
            if self.busy:
                raise ValueError('A local chat request is already running.')
            self.messages = self.messages[-18:] + [{'role': 'user', 'content': text.strip()}]
            self.status, self.message, self.busy = 'thinking', 'The local model is responding.', True
            self.generation += 1
            generation = self.generation
            messages = []
            remaining = 20_000
            for row in reversed(self.messages):
                if len(row['content']) > remaining:
                    break
                messages.append(dict(row))
                remaining -= len(row['content'])
            messages.reverse()
        threading.Thread(target=self.run, args=(model.strip(), messages, generation), daemon=True).start()

    def run(self, model, messages, generation):
        try:
            reply = chat_text(model, messages)
        except Exception as exc:
            with self.lock:
                self.busy = False
                if generation == self.generation:
                    self.status, self.message = 'error', str(exc)[:300]
                else:
                    self.status, self.message = 'idle', 'Chat cleared.'
            return
        with self.lock:
            self.busy = False
            if generation == self.generation:
                self.messages.append({'role': 'assistant', 'content': reply})
                self.status, self.message = 'idle', 'Ready to chat with a local model.'
            else:
                self.status, self.message = 'idle', 'Chat cleared.'

    def clear(self):
        with self.lock:
            self.generation += 1
            self.messages = []
            if self.busy:
                self.status, self.message = 'discarding', 'Chat cleared. Waiting for the previous model request to finish.'
            else:
                self.status, self.message = 'idle', 'Chat cleared.'
