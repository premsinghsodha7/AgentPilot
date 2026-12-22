import http.client
import json
import threading
import time
import unittest
from unittest.mock import patch

from agentpilot.workbench import Handler, WorkbenchServer, validate_mobile_origin


class HttpSecurityTests(unittest.TestCase):
    def test_memory_probe_requires_local_token_origin_and_explicit_consent(self):
        origin = f'http://127.0.0.1:{self.server.server_port}'
        token = self.server.token
        body = json.dumps({'model': 'qwen2.5:0.5b', 'consent': True})
        self.assertEqual(self.request('GET', '/api/memory-probe'), 404)
        self.assertEqual(self.request('GET', '/api/memory-probe', {'X-AgentPilot-Token': token}), 200)
        with patch.object(self.server.memory_probe, 'start') as start:
            self.assertEqual(self.request('POST', '/api/memory-probe/start', {'Origin': origin}, body), 403)
            self.assertEqual(self.request('POST', '/api/memory-probe/start', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': token}, body), 403)
            start.assert_not_called()
            self.assertEqual(self.request('POST', '/api/memory-probe/start', {'Origin': origin, 'X-AgentPilot-Token': token}, body), 200)
            start.assert_called_once_with('qwen2.5:0.5b', True)
        with patch('agentpilot.isolated_memory_probe.IsolatedOllama') as isolated:
            with self.assertRaises(ValueError): self.server.memory_probe.start('qwen2.5:0.5b', False)
            isolated.assert_not_called()
    def test_pixel_difference_script_is_served(self):
        self.assertEqual(self.request('GET', '/pixel-diff.js'), 200)
        self.assertEqual(self.request('GET', '/ocr-diff.js'), 200)
        self.assertEqual(self.request('GET', '/window-capture.js'), 200)

    def test_snapshots_require_token_origin_and_local_host(self):
        origin = f'http://127.0.0.1:{self.server.server_port}'
        token = self.server.token
        body = json.dumps({'slot': 'before', 'consent': True})
        self.assertEqual(self.request('GET', '/api/snapshots'), 404)
        self.assertEqual(self.request('GET', '/api/snapshots', {'X-AgentPilot-Token': token}), 200)
        with patch.object(self.server.snapshots, 'capture') as capture:
            self.assertEqual(self.request('POST', '/api/snapshots/capture', {'Origin': origin}, body), 403)
            self.assertEqual(self.request('POST', '/api/snapshots/capture', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': token}, body), 403)
            capture.assert_not_called()
            self.assertEqual(self.request('POST', '/api/snapshots/capture', {'Origin': origin, 'X-AgentPilot-Token': token}, body), 200)
            capture.assert_called_once_with('before', True)
        with patch.object(self.server.snapshots, 'recognize') as recognize:
            self.assertEqual(self.request('POST', '/api/snapshots/ocr', {'Origin': origin}, body), 403)
            self.assertEqual(self.request('POST', '/api/snapshots/ocr', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': token}, body), 403)
            recognize.assert_not_called()
            self.assertEqual(self.request('POST', '/api/snapshots/ocr', {'Origin': origin, 'X-AgentPilot-Token': token}, body), 200)
            recognize.assert_called_once_with('before', True)
        with patch('agentpilot.vision.ask_snapshots') as ask:
            payload = json.dumps({'model': 'local', 'question': 'Describe', 'mode': 'before', 'consent': False})
            self.assertEqual(self.request('POST', '/api/snapshots/ask', {'Origin': origin, 'X-AgentPilot-Token': token}, payload), 400)
            ask.assert_not_called()
        with patch.object(self.server.snapshots, 'prepare_window', return_value={'id': 'plan'}) as prepare:
            self.assertEqual(self.request('POST', '/api/snapshots/window/prepare', {'Origin': origin}, body), 403)
            self.assertEqual(self.request('POST', '/api/snapshots/window/prepare', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': token}, body), 403)
            prepare.assert_not_called()
            self.assertEqual(self.request('POST', '/api/snapshots/window/prepare', {'Origin': origin, 'X-AgentPilot-Token': token}, body), 200)
        with patch.object(self.server.snapshots, 'import_window') as upload:
            payload = json.dumps({'id': 'plan', 'image': 'abc'})
            self.assertEqual(self.request('POST', '/api/snapshots/window/import', {'Origin': origin}, payload), 403)
            self.assertEqual(self.request('POST', '/api/snapshots/window/import', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': token}, payload), 403)
            upload.assert_not_called()
            self.assertEqual(self.request('POST', '/api/snapshots/window/import', {'Origin': origin, 'X-AgentPilot-Token': token}, payload), 200)
            upload.assert_called_once_with('plan', 'abc')
        with patch.object(self.server.snapshots, 'list_native_windows', return_value=[]) as listing:
            self.assertEqual(self.request('POST', '/api/snapshots/native-windows/list', {'Origin': origin}, body), 403)
            self.assertEqual(self.request('POST', '/api/snapshots/native-windows/list', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': token}, body), 403)
            listing.assert_not_called()
            self.assertEqual(self.request('POST', '/api/snapshots/native-windows/list', {'Origin': origin, 'X-AgentPilot-Token': token}, body), 200)
        with patch.object(self.server.snapshots, 'capture_native_window') as capture_window:
            payload = json.dumps({'id': 'window', 'slot': 'before', 'consent': True})
            self.assertEqual(self.request('POST', '/api/snapshots/native-windows/capture', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': token}, payload), 403)
            capture_window.assert_not_called()
            self.assertEqual(self.request('POST', '/api/snapshots/native-windows/capture', {'Origin': origin, 'X-AgentPilot-Token': token}, payload), 200)

    def test_checkout_requires_token_and_matching_origin(self):
        origin = f'http://127.0.0.1:{self.server.server_port}'
        token = self.server.token
        body = json.dumps({'url': 'https://github.com/example/project', 'parent': '/tmp'})
        self.assertEqual(self.request('GET', '/api/checkout'), 404)
        with patch.object(self.server.checkout, 'prepare', return_value={'id': 'test'}) as prepare:
            self.assertEqual(self.request('POST', '/api/checkout/prepare', {'Origin': origin}, body), 403)
            self.assertEqual(self.request('POST', '/api/checkout/prepare', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': token}, body), 403)
            prepare.assert_not_called()
            self.assertEqual(self.request('POST', '/api/checkout/prepare', {'Origin': origin, 'X-AgentPilot-Token': token}, body), 200)
            prepare.assert_called_once()

    def test_speech_routes_require_local_token_and_origin(self):
        origin = f'http://127.0.0.1:{self.server.server_port}'
        token = self.server.token
        body = json.dumps({'audio': 'YQ==', 'consent': True})
        self.assertEqual(self.request('GET', '/api/speech'), 404)
        with patch.object(self.server.speech, 'start') as start:
            self.assertEqual(self.request('POST', '/api/speech/transcribe', {'Origin': origin}, body), 403)
            self.assertEqual(self.request('POST', '/api/speech/transcribe', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': token}, body), 403)
            start.assert_not_called()
            self.assertEqual(self.request('POST', '/api/speech/transcribe', {'Origin': origin, 'X-AgentPilot-Token': token}, body), 200)
            start.assert_called_once_with('YQ==', True)
        self.assertEqual(self.request('GET', '/api/voice'), 404)
        with patch.object(self.server.voice, 'start') as speak:
            voice_body = json.dumps({'text': 'Hello', 'consent': True})
            self.assertEqual(self.request('POST', '/api/voice/start', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': token}, voice_body), 403)
            speak.assert_not_called()
            self.assertEqual(self.request('POST', '/api/voice/start', {'Origin': origin, 'X-AgentPilot-Token': token}, voice_body), 200)
            speak.assert_called_once_with('Hello', True)

    def test_model_comparison_requires_local_token_and_origin(self):
        origin = f'http://127.0.0.1:{self.server.server_port}'
        token = self.server.token; body = json.dumps({'models': ['a', 'b'], 'consent': True})
        self.assertEqual(self.request('GET', '/api/comparison'), 404)
        with patch.object(self.server.comparison, 'start') as start:
            self.assertEqual(self.request('POST', '/api/comparison/start', {'Origin': origin}, body), 403)
            self.assertEqual(self.request('POST', '/api/comparison/start', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': token}, body), 403)
            start.assert_not_called()
            self.assertEqual(self.request('POST', '/api/comparison/start', {'Origin': origin, 'X-AgentPilot-Token': token}, body), 200)
        start.assert_called_once_with(['a', 'b'], True, 'text')
        with patch.object(self.server.comparison, 'resolve_review') as resolve:
            review = json.dumps({'id': 'test-id', 'choice': 'keep'})
            self.assertEqual(self.request('POST', '/api/comparison/review', {'Origin': origin}, review), 403)
            self.assertEqual(self.request('POST', '/api/comparison/review', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': token}, review), 403)
            resolve.assert_not_called()
            self.assertEqual(self.request('POST', '/api/comparison/review', {'Origin': origin, 'X-AgentPilot-Token': token}, review), 200)
            resolve.assert_called_once_with('test-id', 'keep')

    def test_mcp_requires_local_token_and_matching_origin(self):
        origin = f'http://127.0.0.1:{self.server.server_port}'
        token = self.server.token
        body = json.dumps({'endpoint': 'http://127.0.0.1:9999/mcp', 'consent': True})
        self.assertEqual(self.request('GET', '/api/mcp'), 404)
        with patch.object(self.server.local_mcp, 'connect') as connect:
            self.assertEqual(self.request('POST', '/api/mcp/connect', {'Origin': origin}, body), 403)
            self.assertEqual(self.request('POST', '/api/mcp/connect', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': token}, body), 403)
            connect.assert_not_called()
            self.assertEqual(self.request('POST', '/api/mcp/connect', {'Origin': origin, 'X-AgentPilot-Token': token}, body), 200)
            connect.assert_called_once_with('http://127.0.0.1:9999/mcp', True)

    @classmethod
    def setUpClass(cls):
        cls.server = WorkbenchServer(("127.0.0.1", 0), Handler, history_path=':memory:')
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def request(self, method, path, headers=None, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        response.read()
        status = response.status
        connection.close()
        return status

    def test_state_requires_session_token_and_correct_host(self):
        self.assertEqual(self.request("GET", "/api/state"), 404)
        token = self.server.token
        self.assertEqual(self.request("GET", "/api/state", {"X-AgentPilot-Token": token}), 200)
        self.assertEqual(self.request("GET", "/api/state", {"Host": "evil.example", "X-AgentPilot-Token": token}), 403)
        self.assertEqual(self.request("GET", "/api/system"), 404)
        self.assertEqual(self.request("GET", "/api/system", {"X-AgentPilot-Token": token}), 200)
        self.assertEqual(self.request("GET", "/api/catalog?search=qwen"), 404)

    def test_mutation_requires_token_and_matching_origin(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        token = self.server.token
        body = json.dumps({})
        self.assertEqual(self.request("POST", "/api/stop", {"Origin": origin}, body), 403)
        self.assertEqual(self.request("POST", "/api/stop", {"Origin": "https://evil.example", "X-AgentPilot-Token": token}, body), 403)
        self.assertEqual(self.request("POST", "/api/stop", {"Origin": origin, "X-AgentPilot-Token": token}, body), 200)

    def test_chat_is_local_token_and_origin_protected(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        token = self.server.token
        body = json.dumps({"model": "local", "message": "hello"})
        self.assertEqual(self.request("GET", "/api/chat"), 404)
        self.assertEqual(self.request("GET", "/api/chat", {"X-AgentPilot-Token": token}), 200)
        with patch.object(self.server.chat, "send") as send:
            self.assertEqual(self.request("POST", "/api/chat/send", {"Origin": "https://evil.example", "X-AgentPilot-Token": token}, body), 403)
            send.assert_not_called()
            self.assertEqual(self.request("POST", "/api/chat/send", {"Origin": origin, "X-AgentPilot-Token": token}, body), 200)
            send.assert_called_once_with("local", "hello")

    def test_conversation_routes_require_token_and_matching_origin(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        headers = {"Origin": origin, "X-AgentPilot-Token": self.server.token}
        self.assertEqual(self.request("GET", "/api/conversations"), 404)
        self.assertEqual(self.request("GET", "/api/conversations/backup"), 404)
        self.assertEqual(self.request("GET", "/api/recipes"), 404)
        self.assertEqual(self.request("GET", "/api/conversations", headers), 200)
        self.assertEqual(self.request("POST", "/api/conversation/create", {"Origin": "https://evil.example", "X-AgentPilot-Token": self.server.token}, '{}'), 403)
        self.assertEqual(self.request("POST", "/api/conversation/create", headers, '{}'), 200)
        self.assertEqual(self.request("POST", "/api/conversation/delete", headers, '{"id":"missing"}'), 400)

    def test_cancelling_download_does_not_stop_desktop_session(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        headers = {"Origin": origin, "X-AgentPilot-Token": self.server.token}
        with patch.object(self.server.download, "cancel") as cancel, patch.object(self.server.desktop, "stop") as stop:
            self.assertEqual(self.request("POST", "/api/download/cancel", headers, '{}'), 200)
            cancel.assert_called_once()
            stop.assert_not_called()

    def test_model_preference_requires_authorized_origin(self):
        origin = f'http://127.0.0.1:{self.server.server_port}'
        chat = self.server.conversations.get(self.server.conversations.initial_id)
        body = json.dumps({'id': self.server.conversations.initial_id, 'model': 'local-test'})
        self.assertEqual(self.request('POST', '/api/conversation/model', {'Origin': origin}, body), 403)
        self.assertEqual(self.request('POST', '/api/conversation/model', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': self.server.token}, body), 403)
        self.assertNotEqual(chat.snapshot()['preferred_model'], 'local-test')
        self.assertEqual(self.request('POST', '/api/conversation/model', {'Origin': origin, 'X-AgentPilot-Token': self.server.token}, body), 200)
        self.assertEqual(chat.snapshot()['preferred_model'], 'local-test')

    def test_checklist_review_requires_token_origin_and_current_run(self):
        origin = f'http://127.0.0.1:{self.server.server_port}'
        session = self.server.session
        original, old_run = session.state.copy(), session.run_id
        session.run_id = 88
        session.state.update(status='approval', criteria=[{'text': 'Review title', 'reviewed': False}])
        body = json.dumps({'run_id': 88, 'index': 0, 'reviewed': True})
        headers = {'Origin': origin, 'X-AgentPilot-Token': self.server.token}
        try:
            self.assertEqual(self.request('POST', '/api/criterion/review', {'Origin': origin}, body), 403)
            self.assertEqual(self.request('POST', '/api/criterion/review', {**headers, 'Origin': 'https://evil.example'}, body), 403)
            self.assertFalse(session.snapshot()['criteria'][0]['reviewed'])
            self.assertEqual(self.request('POST', '/api/criterion/review', headers, json.dumps({'run_id': 87, 'index': 0, 'reviewed': True})), 400)
            self.assertEqual(self.request('POST', '/api/criterion/review', headers, body), 200)
            self.assertTrue(session.snapshot()['criteria'][0]['reviewed'])
            self.assertIsNone(session.answer)
        finally:
            session.state, session.run_id = original, old_run

    def test_conversation_instructions_require_authorized_origin(self):
        origin = f'http://127.0.0.1:{self.server.server_port}'
        chat = self.server.conversations.get(self.server.conversations.initial_id)
        body = json.dumps({'id': self.server.conversations.initial_id, 'instructions': 'Use a checklist.'})
        self.assertEqual(self.request('POST', '/api/conversation/instructions', {'Origin': origin}, body), 403)
        self.assertEqual(self.request('POST', '/api/conversation/instructions', {'Origin': 'https://evil.example', 'X-AgentPilot-Token': self.server.token}, body), 403)
        self.assertEqual(chat.snapshot()['instructions'], '')
        self.assertEqual(self.request('POST', '/api/conversation/instructions', {'Origin': origin, 'X-AgentPilot-Token': self.server.token}, body), 200)
        self.assertEqual(chat.snapshot()['instructions'], 'Use a checklist.')

    def test_revoke_rotates_token_and_invalidates_old_access(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        old = self.server.token
        conversation_id = self.server.conversations.initial_id
        self.server.conversations.store.append(conversation_id, 'user', 'Keep history', 'Keep history')
        with patch('builtins.print'):
            self.assertEqual(self.request("POST", "/api/revoke", {"Origin": origin, "X-AgentPilot-Token": old}, '{}'), 200)
        self.assertNotEqual(old, self.server.token)
        self.assertTrue(self.server.conversations.store.read(conversation_id)[1])
        self.assertEqual(self.request("GET", "/api/state", {"X-AgentPilot-Token": old}), 404)
        self.assertEqual(self.request("GET", "/api/state", {"X-AgentPilot-Token": self.server.token}), 200)

    def test_framing_is_disabled_unless_website_mode_is_enabled(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        connection.request("GET", "/")
        response = connection.getresponse()
        self.assertIn("frame-ancestors 'none'", response.getheader("Content-Security-Policy"))
        response.read(); connection.close()
        self.server.website_enabled = True
        try:
            connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
            connection.request("GET", "/")
            response = connection.getresponse()
            self.assertIn("frame-ancestors 'self' https://premsinghsodha7.github.io", response.getheader("Content-Security-Policy"))
            self.assertIn('https://premsinghsodha7.github.io', response.getheader('Content-Security-Policy'))
            framing = response.getheader('Content-Security-Policy').split('frame-ancestors ', 1)[1]
            self.assertEqual(framing, "'self' https://premsinghsodha7.github.io")
            response.read(); connection.close()
            # Trusting a framing origin does not grant it API access or a pairing token.
            origin = 'https://premsinghsodha7.github.io'
            self.assertEqual(self.request('POST', '/api/stop', {'Origin': origin, 'X-AgentPilot-Token': self.server.token}, '{}'), 403)
        finally:
            self.server.website_enabled = False

    def test_mobile_requires_explicit_exact_origin_and_separate_code(self):
        server = WorkbenchServer(('127.0.0.1', 0), Handler, history_path=':memory:', mobile_origin='https://computer.test-tail.ts.net')
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        def request(method, path, headers, body=None):
            connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse(); result = (response.status, response.read()); connection.close(); return result
        try:
            remote = {'Host': 'computer.test-tail.ts.net', 'Origin': 'https://computer.test-tail.ts.net', 'X-AgentPilot-Token': server.mobile_token, 'Tailscale-User-Login': 'test@example.com'}
            self.assertEqual(request('GET', '/api/state', remote)[0], 200)
            self.assertEqual(request('GET', '/api/memory-probe', remote)[0], 404)
            self.assertEqual(request('POST', '/api/memory-probe/start', remote, json.dumps({'model': 'qwen2.5:0.5b', 'consent': True}))[0], 400)
            self.assertEqual(request('GET', '/api/snapshots', remote)[0], 404)
            self.assertEqual(request('POST', '/api/snapshots/capture', remote, json.dumps({'slot': 'before', 'consent': True}))[0], 400)
            self.assertEqual(request('POST', '/api/snapshots/ocr', remote, json.dumps({'slot': 'before', 'consent': True}))[0], 400)
            self.assertEqual(request('POST', '/api/snapshots/window/prepare', remote, json.dumps({'slot': 'before', 'consent': True}))[0], 400)
            self.assertEqual(request('POST', '/api/snapshots/window/import', remote, json.dumps({'id': 'plan', 'image': 'abc'}))[0], 400)
            self.assertEqual(request('POST', '/api/snapshots/native-windows/list', remote, json.dumps({'consent': True}))[0], 400)
            self.assertEqual(request('POST', '/api/snapshots/native-windows/capture', remote, json.dumps({'id': 'x', 'slot': 'before', 'consent': True}))[0], 400)
            self.assertEqual(request('GET', '/api/checkout', remote)[0], 404)
            self.assertEqual(request('GET', '/api/speech', remote)[0], 404)
            self.assertEqual(request('GET', '/api/voice', remote)[0], 404)
            self.assertEqual(request('GET', '/api/comparison', remote)[0], 404)
            self.assertEqual(request('GET', '/api/mcp', remote)[0], 404)
            self.assertEqual(request('POST', '/api/mcp/connect', remote, json.dumps({'endpoint': 'http://127.0.0.1:9999/mcp', 'consent': True}))[0], 400)
            self.assertEqual(request('POST', '/api/checkout/prepare', remote, json.dumps({'url': 'https://github.com/example/project', 'parent': '/tmp'}))[0], 400)
            self.assertEqual(request('POST', '/api/stop', remote, '{}')[0], 200)
            with patch.object(server.desktop, 'start') as start, patch.object(server.desktop, 'decide') as decide:
                body = json.dumps({'task': 'Test only', 'model': 'local', 'consent': True})
                self.assertEqual(request('POST', '/api/desktop/start', remote, body)[0], 200)
                start.assert_called_once()
                self.assertEqual(request('POST', '/api/desktop/decision', remote, json.dumps({'approved': True, 'run_id': 1, 'step': 1}))[0], 200)
                decide.assert_called_once_with(True, 1, 1)
            self.assertEqual(request('POST', '/api/stop', {**remote, 'Origin': 'https://evil.example'}, '{}')[0], 403)
            self.assertEqual(request('GET', '/api/state', {**remote, 'Tailscale-User-Login': ''})[0], 403)
            self.assertEqual(request('GET', '/api/state', {**remote, 'X-AgentPilot-Token': server.token})[0], 404)
            self.assertEqual(request('POST', '/api/mobile/code', remote, '{}')[0], 400)
            self.assertEqual(request('GET', '/api/mobile', remote)[0], 404)
            local = {'Host': f'127.0.0.1:{server.server_port}', 'Origin': f'http://127.0.0.1:{server.server_port}', 'X-AgentPilot-Token': server.token}
            status, body = request('POST', '/api/mobile/code', local, '{}')
            self.assertEqual(status, 200); self.assertEqual(json.loads(body)['code'], server.mobile_token)
            old = server.mobile_token
            self.assertEqual(request('POST', '/api/mobile/revoke', local, '{}')[0], 200)
            self.assertNotEqual(old, server.mobile_token)
            self.assertEqual(request('GET', '/api/state', remote)[0], 404)
        finally:
            server.shutdown(); thread.join(); server.server_close()

    def test_mobile_origin_rejects_insecure_and_unrelated_hosts(self):
        self.assertEqual(validate_mobile_origin('https://computer.test-tail.ts.net/'), 'https://computer.test-tail.ts.net')
        for value in ('http://computer.test-tail.ts.net', 'https://evil.example', 'https://ts.net', 'https://computer.test-tail.ts.net/path', 'https://user@computer.test-tail.ts.net', 'https://computer.test-tail.ts.net?x=1'):
            with self.subTest(value=value), self.assertRaises(ValueError): validate_mobile_origin(value)

    def test_simulated_phone_approval_controls_only_the_fake_desktop(self):
        class FakeDesktop:
            def __init__(self): self.executed = []
            def capture(self): return b'synthetic screen', (1280, 800)
            def execute(self, action, _size): self.executed.append(action)
        fake = FakeDesktop()
        allowed = {'supported': True, 'screen': True, 'accessibility': True, 'dependency': True}
        server = WorkbenchServer(('127.0.0.1', 0), Handler, history_path=':memory:', desktop_enabled=True, mobile_origin='https://computer.test-tail.ts.net')
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        headers = {'Host': 'computer.test-tail.ts.net', 'Origin': 'https://computer.test-tail.ts.net', 'X-AgentPilot-Token': server.mobile_token, 'Tailscale-User-Login': 'test@example.com'}
        def post(path, body):
            connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
            connection.request('POST', path, body=json.dumps(body), headers=headers)
            response = connection.getresponse(); status = response.status; response.read(); connection.close(); return status
        def wait_for(predicate):
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                if predicate(): return
                time.sleep(.01)
            self.fail('Fake desktop did not reach expected state')
        try:
            proposals = [{'action': 'click', 'x': 10, 'y': 20}, {'action': 'finish', 'summary': 'Done'}]
            with patch('agentpilot.desktop.permissions', return_value=allowed), patch('agentpilot.desktop.NativeDesktop', return_value=fake), patch('agentpilot.desktop.propose_desktop', side_effect=proposals), patch('agentpilot.desktop.target_unchanged', return_value=True):
                self.assertEqual(post('/api/desktop/start', {'task': 'Synthetic task', 'model': 'local', 'consent': True}), 200)
                wait_for(lambda: server.desktop.snapshot()['status'] == 'approval')
                self.assertEqual(fake.executed, [])
                self.assertEqual(post('/api/desktop/decision', {'approved': True, 'run_id': server.desktop.run_id, 'step': 1}), 200)
                wait_for(lambda: server.desktop.snapshot()['status'] == 'approval' and server.desktop.snapshot()['step'] == 2)
                self.assertEqual(len(fake.executed), 1)
                self.assertEqual(post('/api/desktop/decision', {'approved': True, 'run_id': server.desktop.run_id, 'step': 2}), 200)
                wait_for(lambda: server.desktop.snapshot()['status'] == 'finished')
        finally:
            server.shutdown(); thread.join(); server.server_close()
