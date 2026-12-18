import threading
import time
import tempfile
import os
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch

from agentpilot.chat import ChatSession, ChatWorkspace
from agentpilot.history import HistoryStore


class ChatTests(unittest.TestCase):
    def workspace(self):
        workspace = ChatWorkspace()
        self.addCleanup(workspace.store.close)
        return workspace

    def wait_for(self, predicate):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if predicate(): return
            time.sleep(.01)
        self.fail('Chat did not reach expected state')

    def test_conversation_uses_selected_model_and_retains_context(self):
        chat, calls = ChatSession(), []
        def respond(model, messages):
            calls.append((model, messages))
            return 'Answer ' + str(len(calls))
        with patch('agentpilot.chat.chat_text', side_effect=respond):
            chat.send('local-model', 'Hello')
            self.wait_for(lambda: len(chat.snapshot()['messages']) == 2)
            chat.send('local-model', 'Follow up')
            self.wait_for(lambda: len(chat.snapshot()['messages']) == 4)
        self.assertEqual(calls[0][0], 'local-model')
        self.assertEqual([row['role'] for row in calls[1][1]], ['user', 'assistant', 'user'])
        self.assertTrue(all(set(row) == {'role', 'content'} for row in calls[1][1]))
        self.assertEqual(chat.snapshot()['messages'][-1]['model'], 'local-model')
        self.assertEqual(chat.snapshot()['messages'][-1]['content'], 'Answer 2')

    def test_clear_discards_inflight_reply_and_blocks_overlapping_requests(self):
        chat, started, release = ChatSession(), threading.Event(), threading.Event()
        def respond(model, messages):
            started.set()
            release.wait(timeout=3)
            return 'Old response'
        with patch('agentpilot.chat.chat_text', side_effect=respond):
            chat.send('local', 'Private text')
            self.assertTrue(started.wait(timeout=1))
            chat.clear()
            self.assertEqual(chat.snapshot()['messages'], [])
            with self.assertRaises(ValueError): chat.send('local', 'New request')
            release.set()
            self.wait_for(lambda: chat.snapshot()['status'] == 'idle')
        self.assertEqual(chat.snapshot()['messages'], [])

    def test_validation_and_model_errors(self):
        chat = ChatSession()
        for model, message in [('', 'hello'), ('local', ''), ('local', 'x' * 4001)]:
            with self.assertRaises(ValueError): chat.send(model, message)
        with patch('agentpilot.chat.chat_text', side_effect=RuntimeError('offline')):
            chat.send('local', 'hello')
            self.wait_for(lambda: chat.snapshot()['status'] == 'error')
        self.assertIn('offline', chat.snapshot()['message'])

    def test_conversations_remain_isolated_when_reply_finishes_after_switch(self):
        workspace = self.workspace()
        first, second = workspace.initial_id, workspace.create()
        started, release = threading.Event(), threading.Event()
        def respond(model, messages):
            if messages[-1]['content'] == 'First question':
                started.set(); release.wait(timeout=3)
                return 'First answer'
            return 'Second answer'
        with patch('agentpilot.chat.chat_text', side_effect=respond):
            workspace.get(first).send('local', 'First question')
            self.assertTrue(started.wait(timeout=1))
            workspace.get(second).send('local', 'Second question')
            self.wait_for(lambda: len(workspace.get(second).snapshot()['messages']) == 2)
            release.set()
            self.wait_for(lambda: len(workspace.get(first).snapshot()['messages']) == 2)
        self.assertEqual(workspace.get(first).snapshot()['messages'][-1]['content'], 'First answer')
        self.assertEqual(workspace.get(second).snapshot()['messages'][-1]['content'], 'Second answer')

    def test_delete_discards_pending_reply_and_reset_clears_every_session(self):
        workspace = self.workspace()
        first, second = workspace.initial_id, workspace.create()
        old, started, release = workspace.get(first), threading.Event(), threading.Event()
        def respond(*_args):
            started.set(); release.wait(timeout=3); return 'Must not be restored'
        with patch('agentpilot.chat.chat_text', side_effect=respond):
            old.send('local', 'Private message')
            self.assertTrue(started.wait(timeout=1))
            self.assertEqual(workspace.delete(first), second)
            release.set(); self.wait_for(lambda: old.snapshot()['status'] == 'idle')
        self.assertEqual(old.snapshot()['messages'], [])
        with self.assertRaises(ValueError): workspace.get(first)
        workspace.clear_all()
        with self.assertRaises(ValueError): workspace.get(second)
        self.assertEqual(len(workspace.list()), 1)

    def test_many_conversations_and_title_validation(self):
        workspace = self.workspace()
        workspace.rename(workspace.initial_id, '  My project  ')
        self.assertEqual(workspace.list()[0]['title'], 'My project')
        for title in ('', 'x' * 81, None):
            with self.assertRaises(ValueError): workspace.rename(workspace.initial_id, title)
        for _ in range(25): workspace.create()
        self.assertEqual(len(workspace.list()), 26)

    def test_history_retention_and_model_context_are_bounded(self):
        workspace = self.workspace()
        chat, calls = workspace.get(workspace.initial_id), []
        def respond(_model, messages):
            calls.append(messages)
            return 'Answer'
        with patch('agentpilot.chat.chat_text', side_effect=respond):
            for index in range(27):
                chat.send('local', f'Question {index}')
                self.wait_for(lambda: chat.snapshot()['status'] == 'idle')
        self.assertEqual(len(chat.snapshot()['messages']), 54)
        self.assertLessEqual(len(calls[-1]), 19)
        self.assertEqual(workspace.list()[0]['title'], 'Question 0')

    def test_history_survives_restart_and_delete_is_durable(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'history.sqlite3'
            store = HistoryStore(path); workspace = ChatWorkspace(store=store)
            first, second = workspace.initial_id, workspace.create()
            with patch('agentpilot.chat.chat_text', return_value='Persisted answer'):
                workspace.get(first).send('local', 'Persisted question')
                self.wait_for(lambda: len(workspace.get(first).snapshot()['messages']) == 2)
            workspace.rename(first, 'Saved project')
            store.close()
            reopened = HistoryStore(path); restored = ChatWorkspace(store=reopened)
            self.assertEqual(restored.get(first).snapshot()['messages'][-1]['content'], 'Persisted answer')
            self.assertTrue(any(row['title'] == 'Saved project' for row in restored.list()))
            restored.delete(first); reopened.close()
            reopened = HistoryStore(path); restored = ChatWorkspace(store=reopened)
            with self.assertRaises(ValueError): restored.get(first)
            self.assertEqual(restored.list()[0]['id'], second)
            restored.clear_all(); reopened.close()
            reopened = HistoryStore(path); restored = ChatWorkspace(store=reopened)
            self.assertEqual(len(restored.list()), 1)
            self.assertEqual(restored.get(restored.initial_id).snapshot()['messages'], [])
            reopened.close()

    def test_legacy_history_upgrade_model_preferences_branch_and_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'history.sqlite3'
            db = sqlite3.connect(path)
            db.execute('CREATE TABLE conversations (id TEXT PRIMARY KEY, title TEXT, first_prompt TEXT NOT NULL DEFAULT "", updated INTEGER NOT NULL)')
            db.execute('CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE, role TEXT NOT NULL, content TEXT NOT NULL)')
            db.execute('INSERT INTO conversations VALUES (?, ?, ?, ?)', ('legacy', 'Old chat', 'Question', 1))
            db.executemany('INSERT INTO messages(conversation_id, role, content) VALUES (?, ?, ?)', [('legacy', 'user', 'Question'), ('legacy', 'assistant', 'Old answer')])
            db.commit(); db.close()
            store = HistoryStore(path); workspace = ChatWorkspace(store=store)
            chat = workspace.get('legacy'); self.assertIsNone(chat.snapshot()['preferred_model'])
            self.assertEqual(chat.snapshot()['messages'][-1], {'role': 'assistant', 'content': 'Old answer'})
            chat.set_model('model-a')
            with patch('agentpilot.chat.chat_text', return_value='New answer'):
                chat.send('model-a', 'Follow up')
                self.wait_for(lambda: chat.snapshot()['status'] == 'idle')
            branch = workspace.fork('legacy', 3)
            workspace.get(branch).set_model('model-b')
            self.assertEqual(chat.snapshot()['preferred_model'], 'model-a')
            backup = store.backup()
            store.restore(backup)
            legacy_backup = {'format': 'agentpilot-history', 'version': 1, 'conversations': [{'title': None, 'messages': [{'role': 'user', 'content': 'Older backup'}]}], 'recipes': []}
            store.restore(legacy_backup)
            store.close(); store = HistoryStore(path); workspace = ChatWorkspace(store=store)
            self.assertEqual(workspace.get(branch).snapshot()['preferred_model'], 'model-b')
            self.assertEqual(workspace.get(branch).snapshot()['messages'][-1]['model'], 'model-a')
            self.assertEqual(workspace.get('legacy').snapshot()['preferred_model'], 'model-a')
            restored = [workspace.get(row['id']).snapshot() for row in workspace.list()]
            self.assertTrue(any(item['messages'] and item['messages'][0]['content'] == 'Older backup' for item in restored))
            self.assertTrue(any(item['preferred_model'] == 'model-a' and item['messages'][-1].get('model') == 'model-a' for item in restored))
            store.close()

    def test_conversation_instructions_are_isolated_saved_and_sent_on_future_requests(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'history.sqlite3'
            store = HistoryStore(path); workspace = ChatWorkspace(store=store)
            first, second = workspace.initial_id, workspace.create()
            chat = workspace.get(first); chat.set_instructions('Use concise bullet points.')
            self.assertEqual(workspace.get(second).snapshot()['instructions'], '')
            calls = []
            def respond(model, messages):
                calls.append(messages)
                return 'Answer'
            with patch('agentpilot.chat.chat_text', side_effect=respond):
                chat.send('local', 'Question')
                self.wait_for(lambda: chat.snapshot()['status'] == 'idle')
            self.assertEqual(calls[0][0], {'role': 'system', 'content': 'Conversation instructions from the user:\nUse concise bullet points.'})
            self.assertEqual(chat.snapshot()['context_messages'], 2)
            branch = workspace.fork(first, 1)
            self.assertEqual(workspace.get(branch).snapshot()['instructions'], 'Use concise bullet points.')
            backup = store.backup(); store.restore(backup)
            with self.assertRaises(ValueError): chat.set_instructions('x' * 1001)
            bad = {'format': 'agentpilot-history', 'version': 1, 'conversations': [{'instructions': 'x' * 1001, 'messages': []}], 'recipes': []}
            with self.assertRaises(ValueError): store.restore(bad)
            store.close(); store = HistoryStore(path); workspace = ChatWorkspace(store=store)
            self.assertEqual(workspace.get(first).snapshot()['instructions'], 'Use concise bullet points.')
            self.assertTrue(any(row['instructions'] == 'Use concise bullet points.' for row in store.backup()['conversations']))
            self.assertEqual(workspace.get(second).snapshot()['instructions'], '')
            store.close()

    def test_context_indicator_matches_bounded_model_history(self):
        chat = ChatSession()
        chat.messages = [{'role': 'user', 'content': str(i)} for i in range(25)]
        self.assertEqual(chat.snapshot()['context_messages'], 19)
        chat.messages[-1]['content'] = 'x' * 20001
        self.assertEqual(chat.snapshot()['context_messages'], 0)

    def test_history_refuses_two_companions_using_same_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'history.sqlite3'
            first = HistoryStore(path)
            try:
                with self.assertRaisesRegex(RuntimeError, 'already using'):
                    HistoryStore(path)
            finally:
                first.close()

    def test_history_file_is_private_and_corruption_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'history.sqlite3'
            store = HistoryStore(path); store.close()
            if os.name != 'nt': self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            corrupted = b'not a sqlite database'
            path.write_bytes(corrupted)
            with self.assertRaisesRegex(RuntimeError, 'not reset'): HistoryStore(path)
            self.assertEqual(path.read_bytes(), corrupted)

    def test_branch_copies_only_the_requested_prefix_and_survives_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'history.sqlite3'
            store = HistoryStore(path); workspace = ChatWorkspace(store=store)
            original = workspace.initial_id
            with patch('agentpilot.chat.chat_text', side_effect=['First answer', 'Second answer']):
                workspace.get(original).send('local', 'First question')
                self.wait_for(lambda: len(workspace.get(original).snapshot()['messages']) == 2)
                workspace.get(original).send('local', 'Second question')
                self.wait_for(lambda: len(workspace.get(original).snapshot()['messages']) == 4)
            branch = workspace.fork(original, 1)
            self.assertEqual(len(workspace.get(branch).snapshot()['messages']), 2)
            with self.assertRaises(ValueError): workspace.fork(original, 100)
            store.close(); store = HistoryStore(path); workspace = ChatWorkspace(store=store)
            self.assertEqual(workspace.get(branch).snapshot()['messages'][-1]['content'], 'First answer')
            self.assertEqual(len(workspace.get(original).snapshot()['messages']), 4)
            store.close()

    def test_backup_restore_merges_and_validates_before_writing(self):
        workspace = self.workspace()
        recipe_id = workspace.store.save_recipe('Research', 'Summarize the page')
        self.assertTrue(recipe_id)
        with patch('agentpilot.chat.chat_text', return_value='Answer'):
            workspace.get(workspace.initial_id).send('local', 'Question')
            self.wait_for(lambda: len(workspace.get(workspace.initial_id).snapshot()['messages']) == 2)
        backup = workspace.store.backup()
        counts = workspace.store.restore(backup)
        self.assertEqual(counts, {'conversations': 1, 'recipes': 1})
        self.assertEqual(len(workspace.store.recipes()), 2)
        self.assertEqual(len(workspace.list()), 2)
        invalid = {'format': 'agentpilot-history', 'version': 1, 'conversations': backup['conversations'] + [{'messages': [{'role': 'system', 'content': 'bad'}]}], 'recipes': []}
        with self.assertRaises(ValueError): workspace.store.restore(invalid)
        self.assertEqual(len(workspace.list()), 2)
        workspace.clear_all()
        self.assertEqual(len(workspace.store.recipes()), 2)

    def test_search_matches_titles_and_message_text(self):
        workspace = self.workspace(); first = workspace.initial_id; second = workspace.create()
        workspace.rename(second, 'Project Atlas')
        workspace.store.append(first, 'user', 'Find the 100% result', 'Question')
        workspace.store.append(first, 'assistant', 'A rare quasar result')
        self.assertEqual(workspace.store.search('QUASAR'), [first])
        self.assertEqual(workspace.store.search('atlas'), [second])
        self.assertEqual(workspace.store.search('100%'), [first])
        self.assertEqual(workspace.store.search('does not exist'), [])

    def test_unchanged_snapshot_avoids_retransmitting_history(self):
        chat = ChatSession()
        self.assertTrue(chat.snapshot(since=0)['unchanged'])
        with patch('agentpilot.chat.chat_text', return_value='Answer'):
            chat.send('local', 'Question')
            self.wait_for(lambda: chat.snapshot()['status'] == 'idle')
        current = chat.snapshot()
        self.assertEqual(chat.snapshot(since=current['revision']), {'unchanged': True, 'revision': current['revision']})
        self.assertEqual(len(chat.snapshot(since=0)['messages']), 2)

    def test_failed_answer_save_is_visible_and_cannot_be_silently_followed(self):
        workspace = self.workspace(); chat = workspace.get(workspace.initial_id)
        append = workspace.store.append
        def fail_answer(conversation_id, role, content, first_prompt='', **kwargs):
            if role == 'assistant': raise sqlite3.OperationalError('disk full')
            return append(conversation_id, role, content, first_prompt, **kwargs)
        with patch.object(workspace.store, 'append', side_effect=fail_answer), patch('agentpilot.chat.chat_text', return_value='Unsaved answer'):
            chat.send('local', 'Question')
            self.wait_for(lambda: chat.snapshot()['status'] == 'error')
        self.assertEqual(chat.snapshot()['messages'][-1]['content'], 'Unsaved answer')
        self.assertIn('Could not save', chat.snapshot()['message'])
        with self.assertRaisesRegex(ValueError, 'not saved'): chat.send('local', 'Follow up')
        self.assertEqual(len(workspace.store.read(workspace.initial_id)[1]), 1)

    def test_stop_discards_only_pending_reply_and_retry_does_not_duplicate_prompt(self):
        chat, started, release, calls = ChatSession(), threading.Event(), threading.Event(), []
        def respond(model, messages):
            calls.append((model, messages))
            if len(calls) == 1:
                started.set(); release.wait(timeout=3)
                return 'Discard this answer'
            return 'Retried answer'
        with patch('agentpilot.chat.chat_text', side_effect=respond):
            chat.send('model-one', 'Question')
            self.assertTrue(started.wait(timeout=1))
            chat.stop_response()
            self.assertEqual(chat.snapshot()['status'], 'discarding')
            with self.assertRaises(ValueError): chat.retry('model-two')
            release.set(); self.wait_for(lambda: chat.snapshot()['status'] == 'idle')
            self.assertEqual([m['content'] for m in chat.snapshot()['messages']], ['Question'])
            chat.retry('model-two')
            self.wait_for(lambda: len(chat.snapshot()['messages']) == 2)
        self.assertEqual([m['content'] for m in chat.snapshot()['messages']], ['Question', 'Retried answer'])
        self.assertEqual(calls[-1][0], 'model-two')
        self.assertEqual(len(calls[-1][1]), 1)
        with self.assertRaises(ValueError): chat.retry('model-two')


if __name__ == '__main__':
    unittest.main()
