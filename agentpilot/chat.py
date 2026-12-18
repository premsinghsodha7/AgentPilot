"""Loopback-only local model chat state and locally stored history."""
from __future__ import annotations

import threading
import sqlite3

from .model import chat_text
from .history import HistoryStore


class ChatSession:
    def __init__(self, store=None, conversation_id=None):
        self.lock = threading.Lock()
        self.messages = []
        self.status = 'idle'
        self.message = 'Ready to chat with a local model.'
        self.busy = False
        self.generation = 0
        self.revision = 0
        self.first_prompt = ''
        self.preferred_model = None
        self.instructions = ''
        self.unsaved_response = False
        self.store, self.conversation_id = store, conversation_id
        if store is not None:
            self.first_prompt, self.messages, self.preferred_model, self.instructions = store.read(conversation_id)

    def bind(self, store, conversation_id):
        self.store, self.conversation_id = store, conversation_id
        self.first_prompt, self.messages, self.preferred_model, self.instructions = store.read(conversation_id)

    def snapshot(self, since=None):
        with self.lock:
            if type(since) is int and since == self.revision:
                return {'unchanged': True, 'revision': self.revision}
            return {'status': self.status, 'message': self.message, 'messages': list(self.messages), 'first_prompt': self.first_prompt, 'preferred_model': self.preferred_model, 'instructions': self.instructions, 'context_messages': len(self._recent_messages()), 'revision': self.revision}

    def set_instructions(self, instructions):
        if not isinstance(instructions, str) or len(instructions) > 1000:
            raise ValueError('Instructions must be at most 1,000 characters.')
        with self.lock:
            if self.store is not None: self.store.set_instructions(self.conversation_id, instructions.strip())
            self.instructions = instructions.strip()
            self.revision += 1

    def set_model(self, model):
        if not isinstance(model, str) or not 1 <= len(model.strip()) <= 100:
            raise ValueError('Choose a local model name of up to 100 characters.')
        with self.lock:
            model = model.strip()
            if self.store is not None: self.store.set_model(self.conversation_id, model)
            self.preferred_model = model
            self.revision += 1

    def send(self, model, text):
        if not isinstance(model, str) or not 1 <= len(model.strip()) <= 100:
            raise ValueError('Choose a local model name of up to 100 characters.')
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 4000:
            raise ValueError('Enter a message of up to 4000 characters.')
        with self.lock:
            if self.busy:
                raise ValueError('A local chat request is already running.')
            if self.unsaved_response:
                raise ValueError('The previous answer is not saved. Copy it or export this chat as Markdown before continuing elsewhere.')
            prompt = ' '.join(text.split())[:60]
            if self.store is not None:
                self.store.append(self.conversation_id, 'user', text.strip(), prompt, preferred_model=model.strip())
            self.preferred_model = model.strip()
            if not self.first_prompt: self.first_prompt = prompt
            self.messages.append({'role': 'user', 'content': text.strip()})
            messages, generation = self._begin()
        threading.Thread(target=self.run, args=(model.strip(), messages, generation), daemon=True).start()

    def _begin(self):
        """Prepare a model request while holding the session lock."""
        self.status, self.message, self.busy = 'thinking', 'The local model is responding.', True
        self.generation += 1
        self.revision += 1
        messages = self._recent_messages()
        if self.instructions:
            messages.insert(0, {'role': 'system', 'content': 'Conversation instructions from the user:\n' + self.instructions})
        return messages, self.generation

    def _recent_messages(self):
        messages, remaining = [], 20_000
        for row in reversed(self.messages[-19:]):
            if len(row['content']) > remaining:
                break
            messages.append({'role': row['role'], 'content': row['content']})
            remaining -= len(row['content'])
        messages.reverse()
        return messages

    def retry(self, model):
        if not isinstance(model, str) or not 1 <= len(model.strip()) <= 100:
            raise ValueError('Choose a local model name of up to 100 characters.')
        with self.lock:
            if self.busy:
                raise ValueError('A local chat request is already running.')
            if not self.messages or self.messages[-1]['role'] != 'user':
                raise ValueError('There is no unanswered message to retry.')
            if self.store is not None: self.store.set_model(self.conversation_id, model.strip())
            self.preferred_model = model.strip()
            messages, generation = self._begin()
        threading.Thread(target=self.run, args=(model.strip(), messages, generation), daemon=True).start()

    def stop_response(self):
        with self.lock:
            if not self.busy or self.status != 'thinking':
                raise ValueError('There is no active response to stop.')
            self.generation += 1
            self.revision += 1
            self.status = 'discarding'
            self.message = 'Response stopped. Waiting for the local model request to finish; its result will be discarded.'

    def run(self, model, messages, generation):
        try:
            reply = chat_text(model, messages)
        except Exception as exc:
            with self.lock:
                self.busy = False
                self.revision += 1
                if generation == self.generation:
                    self.status, self.message = 'error', str(exc)[:300]
                else:
                    self.status, self.message = 'idle', 'Response stopped. You can retry.' if self.messages else 'Chat cleared.'
            return
        with self.lock:
            self.busy = False
            self.revision += 1
            if generation == self.generation:
                self.messages.append({'role': 'assistant', 'content': reply, 'model': model})
                try:
                    if self.store is not None: self.store.append(self.conversation_id, 'assistant', reply, model=model)
                    self.status, self.message = 'idle', 'Ready to chat with a local model.'
                except (sqlite3.Error, OSError, ValueError):
                    self.unsaved_response = True
                    self.status, self.message = 'error', 'Could not save this answer locally. Copy it or export this chat as Markdown before closing the companion.'
            else:
                self.status, self.message = 'idle', 'Response stopped. You can retry.' if self.messages else 'Chat cleared.'

    def clear(self, persist=True):
        with self.lock:
            if persist and self.store is not None: self.store.clear_messages(self.conversation_id)
            self.generation += 1
            self.revision += 1
            self.messages = []
            self.first_prompt = ''
            self.unsaved_response = False
            if self.busy:
                self.status, self.message = 'discarding', 'Chat cleared. Waiting for the previous model request to finish.'
            else:
                self.status, self.message = 'idle', 'Chat cleared.'


class ChatWorkspace:
    """Persistent conversations; IDs always select a specific session."""

    def __init__(self, initial=None, store=None):
        self.lock = threading.Lock()
        self.sessions = {}
        self.store = store or HistoryStore(':memory:')
        rows = self.store.list()
        self.initial_id = rows[0]['id'] if rows else self.store.create()
        session = initial or ChatSession()
        session.bind(self.store, self.initial_id)
        self.sessions[self.initial_id] = session

    def create(self):
        with self.lock:
            conversation_id = self.store.create()
            self.sessions[conversation_id] = ChatSession(self.store, conversation_id)
            return conversation_id

    def get(self, conversation_id):
        with self.lock:
            if not isinstance(conversation_id, str): raise ValueError('Conversation not found.')
            if conversation_id not in self.sessions:
                self.sessions[conversation_id] = ChatSession(self.store, conversation_id)
            return self.sessions[conversation_id]

    def list(self):
        with self.lock:
            result = self.store.list()
            for row in result:
                session = self.sessions.get(row['id'])
                if session:
                    with session.lock: row['status'] = session.status
                else: row['status'] = 'idle'
            return result

    def rename(self, conversation_id, title):
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 80:
            raise ValueError('Enter a title of up to 80 characters.')
        with self.lock:
            if not isinstance(conversation_id, str): raise ValueError('Conversation not found.')
            self.store.rename(conversation_id, ' '.join(title.split()))

    def fork(self, conversation_id, through):
        if not isinstance(conversation_id, str) or type(through) is not int or not 0 <= through <= 2_147_483_646:
            raise ValueError('Choose a message to branch from.')
        with self.lock:
            return self.store.fork(conversation_id, through)

    def delete(self, conversation_id):
        with self.lock:
            if not isinstance(conversation_id, str): raise ValueError('Conversation not found.')
            self.store.delete(conversation_id)
            session = self.sessions.pop(conversation_id, None)
            if session: session.clear(persist=False)
            rows = self.store.list()
            if not rows:
                conversation_id = self.store.create()
                self.sessions[conversation_id] = ChatSession(self.store, conversation_id)
                return conversation_id
            return rows[0]['id']

    def clear_all(self):
        with self.lock:
            self.store.clear()
            for session in self.sessions.values(): session.clear(persist=False)
            self.sessions.clear()
            self.initial_id = self.store.create()
            self.sessions[self.initial_id] = ChatSession(self.store, self.initial_id)

    def stop_all(self):
        with self.lock:
            for session in self.sessions.values():
                try: session.stop_response()
                except ValueError: pass  # The request may have just finished.
