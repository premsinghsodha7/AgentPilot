"""Private local SQLite history; one companion owns a history store at a time."""
from __future__ import annotations

import os
import secrets
import sqlite3
import threading
import time
from pathlib import Path


def default_history_path():
    root = os.environ.get('AGENTPILOT_HOME')
    if not root:
        root = os.path.join(os.environ.get('LOCALAPPDATA', str(Path.home())), 'AgentPilot') if os.name == 'nt' else str(Path.home() / '.agentpilot')
    return Path(root) / 'conversations.sqlite3'


class HistoryStore:
    def __init__(self, path):
        self.lock = threading.RLock()
        self.lock_file = None
        self.path = str(path)
        if self.path != ':memory:':
            target = Path(path)
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if target.is_symlink():
                raise RuntimeError('The conversation history path cannot be a symbolic link.')
            self._lock_path(target.parent / 'conversations.lock')
            flags = os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0)
            try:
                fd = os.open(target, flags, 0o600)
                try:
                    if os.name != 'nt': os.fchmod(fd, 0o600)
                finally:
                    os.close(fd)
            except OSError as exc:
                self.close()
                raise RuntimeError('Unable to open local conversation history. Check permissions; existing history was not reset.') from exc
        try:
            self.db = sqlite3.connect(self.path, timeout=10, check_same_thread=False)
            self.db.execute('PRAGMA foreign_keys = ON')
            self.db.execute('PRAGMA secure_delete = ON')
            with self.db:
                self.db.execute('CREATE TABLE IF NOT EXISTS conversations (id TEXT PRIMARY KEY, title TEXT, first_prompt TEXT NOT NULL DEFAULT "", updated INTEGER NOT NULL)')
                self.db.execute('CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE, role TEXT NOT NULL, content TEXT NOT NULL)')
                # Existing databases are upgraded in place without rewriting messages.
                if 'preferred_model' not in {row[1] for row in self.db.execute('PRAGMA table_info(conversations)')}:
                    self.db.execute('ALTER TABLE conversations ADD COLUMN preferred_model TEXT')
                if 'instructions' not in {row[1] for row in self.db.execute('PRAGMA table_info(conversations)')}:
                    self.db.execute('ALTER TABLE conversations ADD COLUMN instructions TEXT NOT NULL DEFAULT ""')
                if 'model' not in {row[1] for row in self.db.execute('PRAGMA table_info(messages)')}:
                    self.db.execute('ALTER TABLE messages ADD COLUMN model TEXT')
                self.db.execute('CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages(conversation_id, id)')
                self.db.execute('CREATE TABLE IF NOT EXISTS task_recipes (id TEXT PRIMARY KEY, name TEXT NOT NULL, instructions TEXT NOT NULL, updated INTEGER NOT NULL)')
        except (sqlite3.Error, OSError) as exc:
            self.close()
            raise RuntimeError('Unable to open local conversation history. The existing file was not reset.') from exc

    def _lock_path(self, path):
        flags = os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0)
        fd = os.open(path, flags, 0o600)
        self.lock_file = os.fdopen(fd, 'r+b', buffering=0)
        try:
            if os.name == 'nt':
                import msvcrt
                if os.fstat(fd).st_size == 0: self.lock_file.write(b'0')
                self.lock_file.seek(0); msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.lock_file.close(); self.lock_file = None
            raise RuntimeError('Another AgentPilot companion is already using this local history. Open its workspace or stop it before starting another.') from exc

    def close(self):
        with self.lock:
            if getattr(self, 'db', None) is not None:
                self.db.close(); self.db = None
            if self.lock_file is not None:
                self.lock_file.close(); self.lock_file = None

    def create(self):
        conversation_id = secrets.token_urlsafe(16)
        with self.lock, self.db:
            self.db.execute('INSERT INTO conversations(id, updated) VALUES (?, ?)', (conversation_id, time.time_ns()))
        return conversation_id

    def fork(self, source_id, through):
        new_id = secrets.token_urlsafe(16)
        with self.lock, self.db:
            source = self.db.execute('SELECT title, first_prompt, preferred_model, instructions FROM conversations WHERE id = ?', (source_id,)).fetchone()
            if source is None: raise ValueError('Conversation not found.')
            rows = self.db.execute('SELECT role, content, model FROM messages WHERE conversation_id = ? ORDER BY id LIMIT ?', (source_id, through + 1)).fetchall()
            if len(rows) != through + 1: raise ValueError('Message no longer exists.')
            title = ('Branch: ' + (source[0] or source[1] or 'Conversation'))[:80]
            first_prompt = next((' '.join(content.split())[:60] for role, content, _model in rows if role == 'user'), '')
            self.db.execute('INSERT INTO conversations(id, title, first_prompt, updated, preferred_model, instructions) VALUES (?, ?, ?, ?, ?, ?)', (new_id, title, first_prompt, time.time_ns(), source[2], source[3]))
            self.db.executemany('INSERT INTO messages(conversation_id, role, content, model) VALUES (?, ?, ?, ?)', [(new_id, role, content, model) for role, content, model in rows])
        return new_id

    def list(self):
        with self.lock:
            return [{'id': row[0], 'title': row[1] or row[2] or 'New conversation'} for row in self.db.execute('SELECT id, title, first_prompt FROM conversations ORDER BY updated DESC')]

    def read(self, conversation_id):
        with self.lock:
            row = self.db.execute('SELECT first_prompt, preferred_model, instructions FROM conversations WHERE id = ?', (conversation_id,)).fetchone()
            if row is None: raise ValueError('Conversation not found.')
            messages = [{'role': role, 'content': content, **({'model': model} if model else {})} for role, content, model in self.db.execute('SELECT role, content, model FROM messages WHERE conversation_id = ? ORDER BY id', (conversation_id,))]
            return row[0], messages, row[1], row[2]

    def search(self, query):
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 100:
            raise ValueError('Enter a search of up to 100 characters.')
        term = query.strip()
        with self.lock:
            rows = self.db.execute('''SELECT c.id FROM conversations c
                WHERE instr(lower(COALESCE(c.title, '')), lower(?)) > 0
                   OR instr(lower(c.first_prompt), lower(?)) > 0
                   OR EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id AND instr(lower(m.content), lower(?)) > 0)
                ORDER BY c.updated DESC''', (term, term, term))
            return [row[0] for row in rows]

    def append(self, conversation_id, role, content, first_prompt='', model=None, preferred_model=None):
        with self.lock, self.db:
            updated = self.db.execute('UPDATE conversations SET first_prompt = CASE WHEN first_prompt = "" THEN ? ELSE first_prompt END, preferred_model = COALESCE(?, preferred_model), updated = ? WHERE id = ?', (first_prompt, preferred_model, time.time_ns(), conversation_id))
            if not updated.rowcount: raise ValueError('Conversation not found.')
            self.db.execute('INSERT INTO messages(conversation_id, role, content, model) VALUES (?, ?, ?, ?)', (conversation_id, role, content, model))

    def set_model(self, conversation_id, model):
        with self.lock, self.db:
            updated = self.db.execute('UPDATE conversations SET preferred_model = ? WHERE id = ?', (model, conversation_id))
            if not updated.rowcount: raise ValueError('Conversation not found.')

    def set_instructions(self, conversation_id, instructions):
        with self.lock, self.db:
            updated = self.db.execute('UPDATE conversations SET instructions = ? WHERE id = ?', (instructions, conversation_id))
            if not updated.rowcount: raise ValueError('Conversation not found.')

    def rename(self, conversation_id, title):
        with self.lock, self.db:
            updated = self.db.execute('UPDATE conversations SET title = ?, updated = ? WHERE id = ?', (title, time.time_ns(), conversation_id))
            if not updated.rowcount: raise ValueError('Conversation not found.')

    def clear_messages(self, conversation_id):
        with self.lock, self.db:
            updated = self.db.execute('UPDATE conversations SET first_prompt = "", updated = ? WHERE id = ?', (time.time_ns(), conversation_id))
            if not updated.rowcount: raise ValueError('Conversation not found.')
            self.db.execute('DELETE FROM messages WHERE conversation_id = ?', (conversation_id,))

    def delete(self, conversation_id):
        with self.lock, self.db:
            deleted = self.db.execute('DELETE FROM conversations WHERE id = ?', (conversation_id,))
            if not deleted.rowcount: raise ValueError('Conversation not found.')

    def clear(self):
        with self.lock, self.db:
            self.db.execute('DELETE FROM conversations')

    def recipes(self):
        with self.lock:
            return [{'id': row[0], 'name': row[1], 'instructions': row[2]} for row in self.db.execute('SELECT id, name, instructions FROM task_recipes ORDER BY updated DESC')]

    def save_recipe(self, name, instructions):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ValueError('Enter a recipe name of up to 80 characters.')
        if not isinstance(instructions, str) or not 1 <= len(instructions.strip()) <= 4000:
            raise ValueError('Enter task instructions of up to 4000 characters.')
        recipe_id = secrets.token_urlsafe(16)
        with self.lock, self.db:
            self.db.execute('INSERT INTO task_recipes VALUES (?, ?, ?, ?)', (recipe_id, ' '.join(name.split()), instructions.strip(), time.time_ns()))
        return recipe_id

    def delete_recipe(self, recipe_id):
        if not isinstance(recipe_id, str): raise ValueError('Recipe not found.')
        with self.lock, self.db:
            deleted = self.db.execute('DELETE FROM task_recipes WHERE id = ?', (recipe_id,))
            if not deleted.rowcount: raise ValueError('Recipe not found.')

    def backup(self):
        with self.lock:
            conversations = []
            for row in self.db.execute('SELECT id, title, preferred_model, instructions FROM conversations ORDER BY updated'):
                messages = [{'role': role, 'content': content, **({'model': model} if model else {})} for role, content, model in self.db.execute('SELECT role, content, model FROM messages WHERE conversation_id = ? ORDER BY id', (row[0],))]
                conversations.append({'title': row[1], 'preferred_model': row[2], 'instructions': row[3], 'messages': messages})
            recipes = [{'name': row[0], 'instructions': row[1]} for row in self.db.execute('SELECT name, instructions FROM task_recipes ORDER BY updated')]
            return {'format': 'agentpilot-history', 'version': 1, 'conversations': conversations, 'recipes': recipes}

    def restore(self, backup):
        if not isinstance(backup, dict) or backup.get('format') != 'agentpilot-history' or backup.get('version') != 1:
            raise ValueError('This is not a supported AgentPilot backup.')
        conversations, recipes = backup.get('conversations'), backup.get('recipes')
        if not isinstance(conversations, list) or not isinstance(recipes, list) or len(conversations) > 10000 or len(recipes) > 10000:
            raise ValueError('The backup has an invalid structure.')
        cleaned = []
        for conversation in conversations:
            if not isinstance(conversation, dict): raise ValueError('Invalid conversation in backup.')
            title, messages, preferred_model, instructions = conversation.get('title'), conversation.get('messages'), conversation.get('preferred_model'), conversation.get('instructions', '')
            if title is not None and (not isinstance(title, str) or len(title) > 80): raise ValueError('Invalid conversation title in backup.')
            if preferred_model is not None and (not isinstance(preferred_model, str) or not 1 <= len(preferred_model.strip()) <= 100): raise ValueError('Invalid model in backup.')
            if not isinstance(instructions, str) or len(instructions) > 1000: raise ValueError('Invalid instructions in backup.')
            if not isinstance(messages, list) or len(messages) > 100000: raise ValueError('Invalid messages in backup.')
            checked = []
            for row in messages:
                if not isinstance(row, dict) or row.get('role') not in ('user', 'assistant') or not isinstance(row.get('content'), str) or len(row['content']) > 6000:
                    raise ValueError('Invalid message in backup.')
                model = row.get('model')
                if model is not None and (row['role'] != 'assistant' or not isinstance(model, str) or not 1 <= len(model.strip()) <= 100):
                    raise ValueError('Invalid message model in backup.')
                checked.append((row['role'], row['content'], model))
            cleaned.append((title, checked, preferred_model, instructions))
        clean_recipes = []
        for recipe in recipes:
            if not isinstance(recipe, dict): raise ValueError('Invalid recipe in backup.')
            name, instructions = recipe.get('name'), recipe.get('instructions')
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or not isinstance(instructions, str) or not 1 <= len(instructions.strip()) <= 4000:
                raise ValueError('Invalid recipe in backup.')
            clean_recipes.append((' '.join(name.split()), instructions.strip()))
        with self.lock, self.db:
            for title, messages, preferred_model, instructions in cleaned:
                conversation_id = secrets.token_urlsafe(16)
                first = next((' '.join(content.split())[:60] for role, content, _model in messages if role == 'user'), '')
                self.db.execute('INSERT INTO conversations(id, title, first_prompt, updated, preferred_model, instructions) VALUES (?, ?, ?, ?, ?, ?)', (conversation_id, title, first, time.time_ns(), preferred_model, instructions))
                self.db.executemany('INSERT INTO messages(conversation_id, role, content, model) VALUES (?, ?, ?, ?)', [(conversation_id, role, content, model) for role, content, model in messages])
            for name, instructions in clean_recipes:
                self.db.execute('INSERT INTO task_recipes VALUES (?, ?, ?, ?)', (secrets.token_urlsafe(16), name, instructions, time.time_ns()))
        return {'conversations': len(cleaned), 'recipes': len(clean_recipes)}
