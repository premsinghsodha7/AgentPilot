import threading
import time
import unittest
from unittest.mock import patch

from agentpilot.chat import ChatSession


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


if __name__ == '__main__':
    unittest.main()
