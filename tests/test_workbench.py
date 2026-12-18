import unittest
import threading
import time
from unittest.mock import patch

from agentpilot.workbench import Session, repeats_last_execution, remember_task, task_memory_feedback, validate_criteria


class SessionTests(unittest.TestCase):
    def test_checklist_validation_and_stale_review(self):
        for bad in (None, [''], ['x' * 161], ['ok'] * 9, [1], 'not a list'):
            with self.subTest(bad=bad), self.assertRaises(ValueError): validate_criteria(bad)
        self.assertEqual(validate_criteria(['  Review the title  ']), [{'text': 'Review the title', 'reviewed': False}])
        session = Session(); session.run_id = 3
        session.state.update(status='approval', criteria=validate_criteria(['Review the title']))
        for run, index, checked in [(2, 0, True), (3, 1, True), (3, 0, 1)]:
            with self.assertRaises(ValueError): session.review_criterion(run, index, checked)
        session.review_criterion(3, 0, True)
        self.assertTrue(session.snapshot()['criteria'][0]['reviewed'])
        self.assertIsNone(session.answer)
        session.review_criterion(3, 0, False)
        self.assertFalse(session.snapshot()['criteria'][0]['reviewed'])

    def test_followup_memory_is_bounded_and_marked_unverified(self):
        memory = []
        for index in range(8):
            memory = remember_task(memory, str(index) + 'x' * 800, 'y' * 1200, 'limit_reached')
        self.assertEqual(len(memory), 5)
        self.assertTrue(memory[0]['task'].startswith('3'))
        self.assertEqual(len(memory[0]['task']), 600)
        self.assertEqual(len(memory[0]['summary']), 1000)
        self.assertIn('untrusted context', task_memory_feedback(memory))
        self.assertIn('incomplete work', task_memory_feedback(memory))
        self.assertEqual(task_memory_feedback([]), '')

    def test_followup_model_receives_previous_unverified_result_on_same_page(self):
        from types import SimpleNamespace
        class Page:
            url = 'https://example.com/'
            def is_closed(self): return False
            def goto(self, *args, **kwargs): pass
            def wait_for_timeout(self, value): pass
            def screenshot(self, **kwargs): return b'unchanged'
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
        def model(_base, _model, task, _image, history, **kwargs):
            seen.append((task, list(history), kwargs['feedback']))
            return {'action': 'finish', 'summary': 'Initial claim' if len(seen) == 1 else 'Checked claim'}
        session = Session()
        def wait_for(predicate):
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                if predicate(): return
                time.sleep(.01)
            self.fail('Session did not reach expected state')
        modules = {'playwright': SimpleNamespace(), 'playwright.sync_api': SimpleNamespace(sync_playwright=lambda: Driver())}
        with patch.dict('sys.modules', modules), patch('agentpilot.workbench.propose', side_effect=model):
            session.start({'url': 'https://example.com', 'hosts': ['example.com'], 'task': 'Read the page', 'control_hints': False, 'criteria': ['Find the title']})
            wait_for(lambda: session.snapshot()['status'] == 'approval')
            self.assertIn('Find the title', seen[0][2])
            self.assertIn('"reviewed": false', seen[0][2])
            session.decide(True, 1, session.run_id)
            wait_for(lambda: session.snapshot()['status'] == 'finished')
            session.review_criterion(session.run_id, 0, True)
            session.followup('Verify the report', session.run_id)
            wait_for(lambda: len(seen) == 2 and session.snapshot()['status'] == 'approval')
            self.assertIn('Read the page', seen[1][2])
            self.assertIn('Initial claim', seen[1][2])
            self.assertIn('untrusted context', seen[1][2])
            self.assertIn('"reviewed": true', seen[1][2])
            self.assertIn('not proof of completion', seen[1][2])
            self.assertEqual(session.snapshot()['previous_tasks'][0]['status'], 'finished')
            session.decide(True, 1, session.run_id)
            wait_for(lambda: session.snapshot()['status'] == 'finished')
            session.stop(); wait_for(lambda: session.snapshot()['status'] == 'stopped')

    def test_repeated_executed_action_is_flagged_even_after_a_decline(self):
        click = {"action": "click", "x": 10, "y": 20}
        history = [{"action": click, "outcome": "executed"}, {"action": {"action": "navigate"}, "outcome": "not executed"}]
        self.assertTrue(repeats_last_execution(click, history))
        self.assertFalse(repeats_last_execution({**click, "y": 21}, history))
        self.assertFalse(repeats_last_execution({"action": "scroll", "x": 10, "y": 20}, history))

    def test_start_rejects_bad_host_and_empty_task(self):
        session = Session()
        for body in [
            {"url": "http://example.com", "hosts": ["example.com"], "task": "read"},
            {"url": "https://other.example", "hosts": ["example.com"], "task": "read"},
            {"url": "https://example.com", "hosts": ["example.com"], "task": ""},
            {"url": "https://example.com", "hosts": ["example.com"], "task": "read", "max_steps": 51},
            {"url": "https://example.com", "hosts": ["example.com"], "task": "read", "max_steps": True},
            {"url": "https://example.com", "hosts": ["example.com"], "task": "read", "control_hints": "yes"},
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

    def test_user_target_override_is_bound_to_pending_proposal(self):
        session = Session()
        session.run_id = 7
        session.state.update(status="approval", step=2, action={"action": "click", "x": 1, "y": 1, "reason": "test"},
                             controls=[{"id": 1, "x": 163, "y": 195}])
        with self.assertRaises(ValueError):
            session.decide(True, 2, 7, target_id=99)
        with self.assertRaises(ValueError):
            session.decide(False, 2, 7, target_id=1)
        session.decide(True, 2, 7, target_id=1)
        self.assertEqual((session.answer[2]["x"], session.answer[2]["y"]), (163, 195))

    def test_changed_page_cancels_action_and_warns_next_model_call(self):
        from types import SimpleNamespace
        class Page:
            url = "https://example.com/"
            shots = 0
            def is_closed(self): return False
            def goto(self, *args, **kwargs): pass
            def wait_for_timeout(self, value): pass
            def screenshot(self, **kwargs):
                self.shots += 1
                return b"before" if self.shots == 1 else b"after"
        page = Page()
        class Context:
            pages = [page]
            def route(self, *args): pass
            def on(self, *args): pass
            def close(self): pass
        class Driver:
            def __enter__(self): return SimpleNamespace(chromium=SimpleNamespace(launch_persistent_context=lambda *a, **kw: Context()))
            def __exit__(self, *args): pass
        calls = []
        def model(_base, _model, _task, _image, history, **kwargs):
            calls.append((list(history), kwargs["feedback"]))
            return {"action": "click", "x": 2, "y": 3} if len(calls) == 1 else {"action": "finish", "summary": "Stopped"}
        session = Session()
        def wait_for(predicate):
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                if predicate(): return
                time.sleep(.01)
            self.fail("Session did not reach expected state")
        modules = {"playwright": SimpleNamespace(), "playwright.sync_api": SimpleNamespace(sync_playwright=lambda: Driver())}
        with patch.dict("sys.modules", modules), patch("agentpilot.workbench.propose", side_effect=model), patch("agentpilot.workbench.execute") as execute:
            session.start({"url": "https://example.com", "hosts": ["example.com"], "task": "Click", "control_hints": False})
            wait_for(lambda: session.snapshot()["status"] == "approval")
            session.decide(True, 1, session.run_id)
            wait_for(lambda: session.snapshot()["status"] == "approval" and session.snapshot()["step"] == 2)
            self.assertIn("not executed", calls[1][0][0]["outcome"])
            self.assertIn("not executed", calls[1][1])
            execute.assert_not_called()
            session.decide(True, 2, session.run_id)
            wait_for(lambda: session.snapshot()["status"] == "finished")
            session.stop()
            wait_for(lambda: session.snapshot()["status"] == "stopped")

    def test_revised_and_executed_actions_are_in_next_model_history(self):
        from types import SimpleNamespace
        class Page:
            url = "https://example.com/"
            def is_closed(self): return False
            def goto(self, *args, **kwargs): pass
            def screenshot(self, **kwargs): return b"unchanged"
            def wait_for_timeout(self, value): pass
            def evaluate(self, script): return [{"kind": "checkbox", "label": "First", "x": 12, "y": 15, "checked": False}]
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
            self.assertEqual(kwargs["controls"][0]["label"], "First")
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
            wait_for(lambda: session.snapshot()["status"] == "approval" and session.snapshot()["step"] == 3)
            self.assertEqual(session.snapshot()["action"]["action"], "finish")
            session.decide(False, 3, session.run_id, "Check the page again")
            wait_for(lambda: session.snapshot()["status"] == "approval" and session.snapshot()["step"] == 4)
            session.decide(True, 4, session.run_id)
            wait_for(lambda: session.snapshot()["status"] == "finished")
            session.stop()
            wait_for(lambda: session.snapshot()["status"] == "stopped")
            self.assertEqual(execute.call_count, 1)
            self.assertIn("not executed", seen[1][0][0]["outcome"])
            self.assertIn("Scroll down", seen[1][1])
            self.assertEqual(seen[2][0][-1]["outcome"], "executed")
            self.assertEqual(seen[2][0][-1]["action"]["delta"], 100)
            self.assertIn("not executed", seen[3][0][-1]["outcome"])
            self.assertIn("Check the page again", seen[3][1])
