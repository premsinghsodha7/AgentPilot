"""Ephemeral, loopback-only local model chat state."""
from __future__ import annotations

import threading
import secrets

from .model import chat_text


class ChatSession:
    def __init__(self):
        self.lock = threading.Lock()
        self.messages = []
        self.status = 'idle'
        self.message = 'Ready to chat with a local model.'
        self.busy = False
        self.generation = 0
        self.first_prompt = ''

    def snapshot(self):
        with self.lock:
            return {'status': self.status, 'message': self.message, 'messages': list(self.messages), 'first_prompt': self.first_prompt}

    def send(self, model, text):
        if not isinstance(model, str) or not 1 <= len(model.strip()) <= 100:
            raise ValueError('Choose a local model name of up to 100 characters.')
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 4000:
            raise ValueError('Enter a message of up to 4000 characters.')
        with self.lock:
            if self.busy:
                raise ValueError('A local chat request is already running.')
            if not self.first_prompt:
                self.first_prompt = ' '.join(text.split())[:60]
            self.messages = self.messages[-48:] + [{'role': 'user', 'content': text.strip()}]
            messages, generation = self._begin()
        threading.Thread(target=self.run, args=(model.strip(), messages, generation), daemon=True).start()

    def _begin(self):
        """Prepare a model request while holding the session lock."""
        self.status, self.message, self.busy = 'thinking', 'The local model is responding.', True
        self.generation += 1
        messages, remaining = [], 20_000
        for row in reversed(self.messages[-19:]):
            if len(row['content']) > remaining:
                break
            messages.append(dict(row))
            remaining -= len(row['content'])
        messages.reverse()
        return messages, self.generation

    def retry(self, model):
        if not isinstance(model, str) or not 1 <= len(model.strip()) <= 100:
            raise ValueError('Choose a local model name of up to 100 characters.')
        with self.lock:
            if self.busy:
                raise ValueError('A local chat request is already running.')
            if not self.messages or self.messages[-1]['role'] != 'user':
                raise ValueError('There is no unanswered message to retry.')
            messages, generation = self._begin()
        threading.Thread(target=self.run, args=(model.strip(), messages, generation), daemon=True).start()

    def stop_response(self):
        with self.lock:
            if not self.busy or self.status != 'thinking':
                raise ValueError('There is no active response to stop.')
            self.generation += 1
            self.status = 'discarding'
            self.message = 'Response stopped. Waiting for the local model request to finish; its result will be discarded.'

    def run(self, model, messages, generation):
        try:
            reply = chat_text(model, messages)
        except Exception as exc:
            with self.lock:
                self.busy = False
                if generation == self.generation:
                    self.status, self.message = 'error', str(exc)[:300]
                else:
                    self.status, self.message = 'idle', 'Response stopped. You can retry.' if self.messages else 'Chat cleared.'
            return
        with self.lock:
            self.busy = False
            if generation == self.generation:
                self.messages.append({'role': 'assistant', 'content': reply})
                self.status, self.message = 'idle', 'Ready to chat with a local model.'
            else:
                self.status, self.message = 'idle', 'Response stopped. You can retry.' if self.messages else 'Chat cleared.'

    def clear(self):
        with self.lock:
            self.generation += 1
            self.messages = []
            self.first_prompt = ''
            if self.busy:
                self.status, self.message = 'discarding', 'Chat cleared. Waiting for the previous model request to finish.'
            else:
                self.status, self.message = 'idle', 'Chat cleared.'


class ChatWorkspace:
    """Bounded, in-memory conversations; IDs always select a specific session."""
    MAX_CONVERSATIONS = 20

    def __init__(self, initial=None):
        self.lock = threading.Lock()
        self.sessions = {}
        self.initial_id = self._create(initial or ChatSession())

    def _create(self, session):
        conversation_id = secrets.token_urlsafe(16)
        self.sessions[conversation_id] = {'session': session, 'title': None}
        return conversation_id

    def create(self):
        with self.lock:
            if len(self.sessions) >= self.MAX_CONVERSATIONS:
                raise ValueError('Conversation limit reached. Delete a conversation first.')
            return self._create(ChatSession())

    def get(self, conversation_id):
        with self.lock:
            row = self.sessions.get(conversation_id) if isinstance(conversation_id, str) else None
            if row is None:
                raise ValueError('Conversation not found.')
            return row['session']

    def list(self):
        with self.lock:
            result = []
            for conversation_id, row in reversed(list(self.sessions.items())):
                snapshot = row['session'].snapshot()
                title = row['title'] or snapshot['first_prompt'] or 'New conversation'
                result.append({'id': conversation_id, 'title': title, 'status': snapshot['status']})
            return result

    def rename(self, conversation_id, title):
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 80:
            raise ValueError('Enter a title of up to 80 characters.')
        with self.lock:
            row = self.sessions.get(conversation_id) if isinstance(conversation_id, str) else None
            if row is None:
                raise ValueError('Conversation not found.')
            row['title'] = ' '.join(title.split())

    def delete(self, conversation_id):
        with self.lock:
            row = self.sessions.pop(conversation_id, None) if isinstance(conversation_id, str) else None
            if row is None:
                raise ValueError('Conversation not found.')
            row['session'].clear()
            if not self.sessions:
                self._create(ChatSession())
            return next(reversed(self.sessions))

    def clear_all(self):
        with self.lock:
            for row in self.sessions.values():
                row['session'].clear()
            self.sessions.clear()
            self.initial_id = self._create(ChatSession())
