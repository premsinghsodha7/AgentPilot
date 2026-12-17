import threading
import time
import unittest
from unittest.mock import patch

from agentpilot.chat import ChatSession, ChatWorkspace


class ChatTests(unittest.TestCase):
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
        workspace = ChatWorkspace()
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
        workspace = ChatWorkspace()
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

    def test_conversation_limit_and_title_validation(self):
        workspace = ChatWorkspace()
        workspace.rename(workspace.initial_id, '  My project  ')
        self.assertEqual(workspace.list()[0]['title'], 'My project')
        for title in ('', 'x' * 81, None):
            with self.assertRaises(ValueError): workspace.rename(workspace.initial_id, title)
        for _ in range(workspace.MAX_CONVERSATIONS - 1): workspace.create()
        with self.assertRaises(ValueError): workspace.create()

    def test_history_retention_and_model_context_are_bounded(self):
        workspace = ChatWorkspace()
        chat, calls = workspace.get(workspace.initial_id), []
        def respond(_model, messages):
            calls.append(messages)
            return 'Answer'
        with patch('agentpilot.chat.chat_text', side_effect=respond):
            for index in range(27):
                chat.send('local', f'Question {index}')
                self.wait_for(lambda: chat.snapshot()['status'] == 'idle')
        self.assertEqual(len(chat.snapshot()['messages']), 50)
        self.assertLessEqual(len(calls[-1]), 19)
        self.assertEqual(workspace.list()[0]['title'], 'Question 0')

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
