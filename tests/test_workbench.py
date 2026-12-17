import unittest
import threading
import time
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

    def test_revised_and_executed_actions_are_in_next_model_history(self):
        from types import SimpleNamespace
        class Page:
            url = "https://example.com/"
            def is_closed(self): return False
            def goto(self, *args, **kwargs): pass
            def screenshot(self, **kwargs): return b"unchanged"
            def wait_for_timeout(self, value): pass
        page = Page()
        class Context:
            pages = [page]
            def route(self, *args): pass
            def on(self, *args): pass
            def close(self): pass
        class Driver:
            def __enter__(self): return SimpleNamespace(chromium=SimpleNamespace(launch_persistent_context=lambda *a, **kw: Context()))
            def __exit__(self, *args): pass
        seen = []
        def model(_base, _model, _task, _image, history, **kwargs):
            seen.append(([dict(row) for row in history], kwargs.get("feedback", "")))
            if len(seen) == 1: return {"action": "scroll", "delta": -100}
            if len(seen) == 2: return {"action": "scroll", "delta": 100}
            return {"action": "finish", "summary": "Done"}
        session = Session()
        def wait_for(predicate):
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                if predicate(): return
                time.sleep(.01)
            self.fail("Session did not reach expected state")
        modules = {"playwright": SimpleNamespace(), "playwright.sync_api": SimpleNamespace(sync_playwright=lambda: Driver())}
        with patch.dict("sys.modules", modules), patch("agentpilot.workbench.propose", side_effect=model), patch("agentpilot.workbench.execute") as execute:
            session.start({"url": "https://example.com", "hosts": ["example.com"], "task": "Scroll down once"})
            wait_for(lambda: session.snapshot()["status"] == "approval")
            session.decide(False, 1, session.run_id, "Scroll down")
            wait_for(lambda: session.snapshot()["status"] == "approval" and session.snapshot()["step"] == 2)
            session.decide(True, 2, session.run_id)
            wait_for(lambda: session.snapshot()["status"] == "finished")
            self.assertEqual(execute.call_count, 1)
            self.assertIn("not executed", seen[1][0][0]["outcome"])
            self.assertIn("Scroll down", seen[1][1])
            self.assertEqual(seen[2][0][-1]["outcome"], "executed")
            self.assertEqual(seen[2][0][-1]["action"]["delta"], 100)
