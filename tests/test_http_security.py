import http.client
import json
import threading
import unittest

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

    def test_mutation_requires_token_and_matching_origin(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        token = self.server.token
        body = json.dumps({})
        self.assertEqual(self.request("POST", "/api/stop", {"Origin": origin}, body), 403)
        self.assertEqual(self.request("POST", "/api/stop", {"Origin": "https://evil.example", "X-AgentPilot-Token": token}, body), 403)
        self.assertEqual(self.request("POST", "/api/stop", {"Origin": origin, "X-AgentPilot-Token": token}, body), 200)
