import unittest
import io
import json
from unittest.mock import patch

from agentpilot.model import downloaded_models, history_context, require_downloaded_model


class HistoryContextTests(unittest.TestCase):
    def test_older_actions_are_compact_and_recent_actions_keep_detail(self):
        history = [{"action": {"action": "type", "text": str(i) * 200, "reason": "detail"},
                    "outcome": "executed", "visual_change": True} for i in range(12)]
        context = history_context(history)
        self.assertEqual(len(context["earlier_summaries"]), 4)
        self.assertEqual(len(context["earlier_summaries"][0]["action"]["text"]), 120)
        self.assertNotIn("reason", context["earlier_summaries"][0]["action"])
        self.assertEqual(context["recent_details"], history[-8:])

    def test_history_is_bounded(self):
        history = [{"action": {"action": "click", "x": n, "y": 0}, "outcome": "executed"} for n in range(60)]
        context = history_context(history)
        self.assertEqual(len(context["earlier_summaries"]), 42)
        self.assertEqual(context["earlier_summaries"][0]["action"]["x"], 10)

    def test_model_filter_rejects_advertised_remote_and_unknown_models(self):
        data = {"models": [{"name": "local:latest", "size": 100},
                           {"name": "remote:cloud", "size": 100},
                           {"name": "alias:latest", "size": 100, "remote_host": "https://example.test"},
                           {"name": "empty:latest", "size": 0}]}
        def response(*args, **kwargs): return io.BytesIO(json.dumps(data).encode())
        with patch('urllib.request.urlopen', side_effect=response):
            self.assertEqual([row['name'] for row in downloaded_models()], ['local:latest'])
            require_downloaded_model('local')
            for name in ['remote:cloud', 'alias', 'unknown']:
                with self.assertRaises(RuntimeError): require_downloaded_model(name)


if __name__ == "__main__":
    unittest.main()
