import http.client
import json
import threading
import unittest
from unittest.mock import patch

from agentpilot.workbench import Handler, WorkbenchServer


class HttpSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = WorkbenchServer(("127.0.0.1", 0), Handler)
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

    def test_revoke_rotates_token_and_invalidates_old_access(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        old = self.server.token
        with patch('builtins.print'):
            self.assertEqual(self.request("POST", "/api/revoke", {"Origin": origin, "X-AgentPilot-Token": old}, '{}'), 200)
        self.assertNotEqual(old, self.server.token)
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
            self.assertIn("frame-ancestors 'self' https://agentpilot-prem.premsinghsodha7.chatgpt.site", response.getheader("Content-Security-Policy"))
            response.read(); connection.close()
        finally:
            self.server.website_enabled = False
