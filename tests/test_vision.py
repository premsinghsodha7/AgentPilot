import io
import json
import unittest
from unittest.mock import patch

from agentpilot.vision import ask_snapshots

PNG = b'\x89PNG\r\n\x1a\nsynthetic'


class SnapshotTests(unittest.TestCase):
    def test_validation_precedes_model_access(self):
        with patch('agentpilot.vision.require_downloaded_model') as check:
            for images in ([], [b'not an image'], [PNG] * 3, [PNG, b'bad']):
                with self.assertRaises(ValueError): ask_snapshots('local', 'Describe', images)
            check.assert_not_called()

    def test_pair_is_ordered_and_sends_only_to_loopback(self):
        seen = []
        def respond(request, timeout):
            seen.append(request)
            return io.BytesIO(json.dumps({'message': {'content': 'Visible difference'}}).encode())
        with patch('agentpilot.vision.require_downloaded_model') as check, patch('urllib.request.urlopen', side_effect=respond):
            self.assertEqual(ask_snapshots('local', 'What changed?', [PNG, PNG + b'after']), 'Visible difference')
        check.assert_called_once_with('local')
        self.assertEqual(seen[0].full_url, 'http://127.0.0.1:11434/api/chat')
        message = json.loads(seen[0].data)['messages'][-1]
        self.assertEqual(len(message['images']), 2)
        self.assertIn('before, then after', message['content'])
        self.assertIn('does not prove', message['content'])
