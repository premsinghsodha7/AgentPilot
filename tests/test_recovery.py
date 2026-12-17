import base64
import copy
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from agentpilot.workbench import Session


class FakePage:
    def __init__(self):
        self.url = 'https://example.com/'
        self.closed = False
        self.visits = []
        self.image = b'stable page'

    def goto(self, url, **kwargs):
        self.url = url
        self.visits.append(url)

    def is_closed(self):
        return self.closed

    def wait_for_timeout(self, value):
        if self.closed:
            raise RuntimeError('Target page, context or browser has been closed')

    def screenshot(self, **kwargs):
        if self.closed:
            raise RuntimeError('Target page, context or browser has been closed')
        return self.image


class FakeContext:
    def __init__(self, page): self.pages, self.closed = [page], False
    def route(self, *args): pass
    def on(self, *args): pass
    def close(self): self.closed = True


class FakeDriver:
    def __init__(self):
        self.pages = []
        self.contexts = []
    def launch(self, *args, **kwargs):
        page = FakePage()
        self.pages.append(page)
        context = FakeContext(page)
        self.contexts.append(context)
        return context
    def __enter__(self): return SimpleNamespace(chromium=SimpleNamespace(launch_persistent_context=self.launch))
    def __exit__(self, *args): pass


class RecoveryTests(unittest.TestCase):
    def wait_for(self, predicate):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            if predicate(): return
            time.sleep(.01)
        self.fail('Session did not reach expected state')

    def test_completed_task_keeps_browser_open_for_followup_until_stopped(self):
        driver, calls = FakeDriver(), []
        def model(_base, _model, task, _image, history, **kwargs):
            calls.append(task)
            return {'action': 'click', 'x': 10, 'y': 20} if len(calls) == 2 else {'action': 'finish', 'summary': 'Reviewed'}
        session = Session()
        modules = {'playwright': SimpleNamespace(), 'playwright.sync_api': SimpleNamespace(sync_playwright=lambda: driver)}
        with patch.dict('sys.modules', modules), patch('agentpilot.workbench.propose', side_effect=model), patch('agentpilot.workbench.execute') as execute:
            session.start({'url': 'https://example.com', 'hosts': ['example.com'], 'task': 'First', 'control_hints': False})
            self.wait_for(lambda: session.snapshot()['status'] == 'approval')
            self.assertEqual(session.snapshot()['task'], 'First')
            self.assertEqual(session.snapshot()['model'], 'qwen3.5:4b')
            session.decide(True, 1, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'finished')
            self.assertFalse(driver.contexts[0].closed)
            with self.assertRaises(ValueError): session.start({'url': 'https://example.com', 'hosts': ['example.com'], 'task': 'New'})
            with self.assertRaises(ValueError): session.followup('Next', 0)
            session.followup('Next', session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'approval' and session.run_id == 2)
            self.assertEqual(session.snapshot()['task'], 'Next')
            self.assertEqual(session.snapshot()['step'], 1)
            session.decide(True, 1, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'approval' and session.snapshot()['step'] == 2)
            session.decide(True, 2, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'finished')
            self.assertEqual(len(driver.contexts), 1)
            self.assertEqual(execute.call_count, 1)
            session.stop()
            self.wait_for(lambda: session.snapshot()['status'] == 'stopped')
            self.assertTrue(driver.contexts[0].closed)

    def test_closed_completed_browser_reopens_without_rerunning_task(self):
        driver, calls = FakeDriver(), []
        def model(_base, _model, task, _image, history, **kwargs):
            calls.append(task)
            return {'action': 'finish', 'summary': 'Reviewed'}
        session = Session()
        modules = {'playwright': SimpleNamespace(), 'playwright.sync_api': SimpleNamespace(sync_playwright=lambda: driver)}
        with patch.dict('sys.modules', modules), patch('agentpilot.workbench.propose', side_effect=model), patch('agentpilot.workbench.execute') as execute:
            session.start({'url': 'https://example.com', 'hosts': ['example.com'], 'task': 'First', 'control_hints': False, 'max_steps': 1})
            self.wait_for(lambda: session.snapshot()['status'] == 'approval')
            session.decide(True, 1, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'finished')
            driver.pages[0].closed = True
            self.wait_for(lambda: session.snapshot()['status'] == 'recovering')
            session.resume(1, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'finished' and len(driver.pages) == 2)
            self.assertEqual(calls, ['First'])
            execute.assert_not_called()
            session.stop()
            self.wait_for(lambda: session.snapshot()['status'] == 'stopped')

    def test_proposal_limit_keeps_browser_open_for_a_new_task(self):
        driver, calls = FakeDriver(), []
        def model(_base, _model, task, _image, history, **kwargs):
            calls.append(task)
            return {'action': 'click', 'x': 10, 'y': 20} if len(calls) == 1 else {'action': 'finish', 'summary': 'Reviewed'}
        session = Session()
        modules = {'playwright': SimpleNamespace(), 'playwright.sync_api': SimpleNamespace(sync_playwright=lambda: driver)}
        with patch.dict('sys.modules', modules), patch('agentpilot.workbench.propose', side_effect=model), patch('agentpilot.workbench.execute') as execute:
            execute.side_effect = lambda page, action: setattr(page, 'image', b'after action')
            session.start({'url': 'https://example.com', 'hosts': ['example.com'], 'task': 'First', 'control_hints': False, 'max_steps': 1})
            self.wait_for(lambda: session.snapshot()['status'] == 'approval')
            session.decide(True, 1, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'limit_reached')
            self.assertFalse(driver.contexts[0].closed)
            self.assertEqual(base64.b64decode(session.snapshot()['screenshot']), b'after action')
            self.assertIn('may be incomplete', session.snapshot()['message'])
            session.followup('Continue', session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'approval' and session.run_id == 2)
            session.decide(True, 1, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'finished')
            self.assertEqual(execute.call_count, 1)
            self.assertEqual(len(driver.contexts), 1)
            audit = session.snapshot()['audit']
            self.assertTrue(any(row['outcome'] == 'executed' for row in audit))
            self.assertTrue(any(row['outcome'] == 'completion accepted' for row in audit))
            self.assertTrue(all(set(row) == {'run', 'step', 'action', 'outcome', 'time'} for row in audit))
            session.stop()
            self.wait_for(lambda: session.snapshot()['status'] == 'stopped')

    def test_page_closes_while_waiting_for_approval_then_reopens_without_replay(self):
        driver, calls = FakeDriver(), []
        def model(_base, _model, _task, _image, history, **kwargs):
            calls.append((copy.deepcopy(history), kwargs['feedback']))
            return {'action': 'click', 'x': 10, 'y': 20} if len(calls) == 1 else {'action': 'finish', 'summary': 'Reviewed'}
        session = Session()
        modules = {'playwright': SimpleNamespace(), 'playwright.sync_api': SimpleNamespace(sync_playwright=lambda: driver)}
        with patch.dict('sys.modules', modules), patch('agentpilot.workbench.propose', side_effect=model), patch('agentpilot.workbench.execute') as execute:
            session.start({'url': 'https://example.com', 'hosts': ['example.com'], 'task': 'Review', 'control_hints': False})
            self.wait_for(lambda: session.snapshot()['status'] == 'approval')
            driver.pages[0].closed = True
            self.wait_for(lambda: session.snapshot()['status'] == 'recovering')
            self.assertIn('No pending action was executed', session.snapshot()['message'])
            with self.assertRaises(ValueError): session.decide(True, 1, session.run_id)
            with self.assertRaises(ValueError): session.resume(2, session.run_id)
            session.resume(1, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'approval' and session.snapshot()['step'] == 2)
            self.assertIn('not executed', calls[1][0][-1]['outcome'])
            self.assertIn('reloaded', calls[1][1])
            self.assertEqual(driver.pages[1].visits, ['https://example.com'])
            execute.assert_not_called()
            session.decide(True, 2, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'finished')
            session.stop()
            self.wait_for(lambda: session.snapshot()['status'] == 'stopped')

    def test_browser_loss_during_action_reports_unknown_and_does_not_replay(self):
        driver, calls = FakeDriver(), []
        def model(_base, _model, _task, _image, history, **kwargs):
            calls.append(copy.deepcopy(history))
            return {'action': 'click', 'x': 10, 'y': 20} if len(calls) == 1 else {'action': 'finish', 'summary': 'Reviewed'}
        def lost(page, action):
            page.closed = True
            raise RuntimeError('Target page, context or browser has been closed')
        session = Session()
        modules = {'playwright': SimpleNamespace(), 'playwright.sync_api': SimpleNamespace(sync_playwright=lambda: driver)}
        with patch.dict('sys.modules', modules), patch('agentpilot.workbench.propose', side_effect=model), patch('agentpilot.workbench.execute', side_effect=lost) as execute:
            session.start({'url': 'https://example.com', 'hosts': ['example.com'], 'task': 'Review', 'control_hints': False})
            self.wait_for(lambda: session.snapshot()['status'] == 'approval')
            session.decide(True, 1, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'recovering')
            self.assertIn('outcome of the last approved action is unknown', session.snapshot()['message'])
            session.resume(1, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'approval' and session.snapshot()['step'] == 2)
            self.assertIn('unknown', calls[1][-1]['outcome'])
            self.assertEqual(execute.call_count, 1)
            session.decide(True, 2, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'finished')
            session.stop()
            self.wait_for(lambda: session.snapshot()['status'] == 'stopped')

    def test_repeated_proposal_is_reconsidered_without_execution(self):
        driver, calls = FakeDriver(), []
        def model(_base, _model, _task, _image, history, **kwargs):
            calls.append(kwargs['feedback'])
            if len(calls) < 3: return {'action': 'click', 'x': 10, 'y': 20}
            return {'action': 'finish', 'summary': 'Done'}
        session = Session()
        modules = {'playwright': SimpleNamespace(), 'playwright.sync_api': SimpleNamespace(sync_playwright=lambda: driver)}
        with patch.dict('sys.modules', modules), patch('agentpilot.workbench.propose', side_effect=model), patch('agentpilot.workbench.execute') as execute:
            session.start({'url': 'https://example.com', 'hosts': ['example.com'], 'task': 'Review', 'control_hints': False})
            self.wait_for(lambda: session.snapshot()['status'] == 'approval')
            session.decide(True, 1, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'approval' and session.snapshot()['step'] == 2)
            self.assertEqual(session.snapshot()['action']['action'], 'finish')
            self.assertIn('repeats the last executed action', calls[2])
            self.assertEqual(execute.call_count, 1)
            session.decide(True, 2, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'finished')
            session.stop()
            self.wait_for(lambda: session.snapshot()['status'] == 'stopped')

    def test_intentional_repeat_is_still_offered_for_approval(self):
        driver, calls = FakeDriver(), []
        def model(_base, _model, _task, _image, history, **kwargs):
            calls.append(kwargs['feedback'])
            return {'action': 'click', 'x': 10, 'y': 20}
        session = Session()
        modules = {'playwright': SimpleNamespace(), 'playwright.sync_api': SimpleNamespace(sync_playwright=lambda: driver)}
        with patch.dict('sys.modules', modules), patch('agentpilot.workbench.propose', side_effect=model), patch('agentpilot.workbench.execute') as execute:
            session.start({'url': 'https://example.com', 'hosts': ['example.com'], 'task': 'Click twice', 'control_hints': False})
            self.wait_for(lambda: session.snapshot()['status'] == 'approval')
            session.decide(True, 1, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'approval' and session.snapshot()['step'] == 2)
            self.assertIn('repeats the last executed action', session.snapshot()['message'])
            self.assertEqual(len(calls), 3)
            self.assertEqual(execute.call_count, 1)
            session.stop()
            self.wait_for(lambda: session.snapshot()['status'] == 'stopped')

    def test_model_failure_keeps_browser_open_until_retry(self):
        driver, calls = FakeDriver(), []
        def model(_base, _model, _task, _image, history, **kwargs):
            calls.append(kwargs['feedback'])
            if len(calls) == 1: raise RuntimeError('Ollama unavailable')
            return {'action': 'finish', 'summary': 'Reviewed'}
        session = Session()
        modules = {'playwright': SimpleNamespace(), 'playwright.sync_api': SimpleNamespace(sync_playwright=lambda: driver)}
        with patch.dict('sys.modules', modules), patch('agentpilot.workbench.propose', side_effect=model), patch('agentpilot.workbench.execute') as execute:
            session.start({'url': 'https://example.com', 'hosts': ['example.com'], 'task': 'Review', 'control_hints': False, 'max_steps': 1})
            self.wait_for(lambda: session.snapshot()['status'] == 'model_error')
            self.assertFalse(driver.pages[0].closed)
            session.resume(1, session.run_id, 'Use the focused control')
            self.wait_for(lambda: session.snapshot()['status'] == 'approval' and session.snapshot()['step'] == 1)
            self.assertEqual(len(driver.pages), 1)
            self.assertIn('no action was proposed or executed', calls[1])
            self.assertIn('Use the focused control', calls[1])
            execute.assert_not_called()
            session.decide(True, 1, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'finished')
            session.stop()
            self.wait_for(lambda: session.snapshot()['status'] == 'stopped')

    def test_invalid_proposals_pause_without_closing_or_consuming_last_step(self):
        driver, calls = FakeDriver(), []
        def model(_base, _model, _task, _image, history, **kwargs):
            calls.append(kwargs['feedback'])
            return {'action': 'unrecognized'} if len(calls) <= 4 else {'action': 'finish', 'summary': 'Reviewed'}
        session = Session()
        modules = {'playwright': SimpleNamespace(), 'playwright.sync_api': SimpleNamespace(sync_playwright=lambda: driver)}
        with patch.dict('sys.modules', modules), patch('agentpilot.workbench.propose', side_effect=model), patch('agentpilot.workbench.execute') as execute:
            session.start({'url': 'https://example.com', 'hosts': ['example.com'], 'task': 'Review', 'control_hints': False, 'max_steps': 1})
            self.wait_for(lambda: session.snapshot()['status'] == 'model_error')
            self.assertEqual(len(calls), 4)
            self.assertFalse(driver.pages[0].closed)
            session.resume(1, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'approval')
            self.assertEqual(session.snapshot()['step'], 1)
            self.assertEqual(len(driver.pages), 1)
            execute.assert_not_called()
            session.decide(True, 1, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'finished')
            session.stop()
            self.wait_for(lambda: session.snapshot()['status'] == 'stopped')

    def test_revision_guidance_survives_a_model_failure_and_retry(self):
        driver, calls = FakeDriver(), []
        def model(_base, _model, _task, _image, history, **kwargs):
            calls.append(kwargs['feedback'])
            if len(calls) == 1: return {'action': 'click', 'x': 10, 'y': 20}
            if len(calls) == 2: raise RuntimeError('Ollama unavailable')
            return {'action': 'finish', 'summary': 'Reviewed'}
        session = Session()
        modules = {'playwright': SimpleNamespace(), 'playwright.sync_api': SimpleNamespace(sync_playwright=lambda: driver)}
        with patch.dict('sys.modules', modules), patch('agentpilot.workbench.propose', side_effect=model), patch('agentpilot.workbench.execute') as execute:
            session.start({'url': 'https://example.com', 'hosts': ['example.com'], 'task': 'Review', 'control_hints': False})
            self.wait_for(lambda: session.snapshot()['status'] == 'approval')
            session.decide(False, 1, session.run_id, 'Use the other control')
            self.wait_for(lambda: session.snapshot()['status'] == 'model_error')
            session.resume(2, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'approval' and session.snapshot()['step'] == 2)
            self.assertIn('Use the other control', calls[2])
            self.assertIn('no action was proposed or executed', calls[2])
            execute.assert_not_called()
            session.decide(True, 2, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'finished')
            session.stop()
            self.wait_for(lambda: session.snapshot()['status'] == 'stopped')

    def test_revision_guidance_survives_browser_loss_during_inference(self):
        driver, calls = FakeDriver(), []
        def model(_base, _model, _task, _image, history, **kwargs):
            calls.append(kwargs['feedback'])
            if len(calls) == 1: return {'action': 'click', 'x': 10, 'y': 20}
            if len(calls) == 2:
                driver.pages[0].closed = True
                return {'action': 'click', 'x': 30, 'y': 40}
            return {'action': 'finish', 'summary': 'Reviewed'}
        session = Session()
        modules = {'playwright': SimpleNamespace(), 'playwright.sync_api': SimpleNamespace(sync_playwright=lambda: driver)}
        with patch.dict('sys.modules', modules), patch('agentpilot.workbench.propose', side_effect=model), patch('agentpilot.workbench.execute') as execute:
            session.start({'url': 'https://example.com', 'hosts': ['example.com'], 'task': 'Review', 'control_hints': False})
            self.wait_for(lambda: session.snapshot()['status'] == 'approval')
            session.decide(False, 1, session.run_id, 'Use the other control')
            self.wait_for(lambda: session.snapshot()['status'] == 'recovering')
            session.resume(2, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'approval' and session.snapshot()['step'] == 3)
            self.assertIn('Use the other control', calls[2])
            self.assertIn('page was reloaded', calls[2])
            execute.assert_not_called()
            session.decide(True, 3, session.run_id)
            self.wait_for(lambda: session.snapshot()['status'] == 'finished')
            session.stop()
            self.wait_for(lambda: session.snapshot()['status'] == 'stopped')


if __name__ == '__main__':
    unittest.main()
