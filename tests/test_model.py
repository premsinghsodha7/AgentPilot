import unittest

from agentpilot.model import history_context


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


if __name__ == "__main__":
    unittest.main()
