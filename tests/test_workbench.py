import unittest
from unittest.mock import patch

from agentpilot.workbench import Session


class SessionTests(unittest.TestCase):
    def test_start_rejects_bad_host_and_empty_task(self):
        session = Session()
        for body in [
            {"url": "http://example.com", "hosts": ["example.com"], "task": "read"},
            {"url": "https://other.example", "hosts": ["example.com"], "task": "read"},
            {"url": "https://example.com", "hosts": ["example.com"], "task": ""},
        ]:
            with self.assertRaises(ValueError):
                session.start(body)

    def test_approval_requires_current_run_and_step(self):
        session = Session()
        session.run_id = 4
        session.state.update(status="approval", step=3)
        with self.assertRaises(ValueError):
            session.decide(True, 3, 2)
        with self.assertRaises(ValueError):
            session.decide(True, 2, 4)
        session.decide(True, 3, 4)
        with self.assertRaises(ValueError):
            session.decide(True, 3, 4)

    def test_cannot_start_a_second_session(self):
        session = Session()
        with patch("threading.Thread.start"):
            session.start({"url": "https://example.com", "hosts": ["example.com"], "task": "read"})
            with self.assertRaises(ValueError):
                session.start({"url": "https://example.com", "hosts": ["example.com"], "task": "read"})
