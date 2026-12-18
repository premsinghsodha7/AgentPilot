import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agentpilot.local_mcp import LocalMCP, validate_endpoint


class FakeMCP(BaseHTTPRequestHandler):
    description = 'Echo synthetic text'; calls = []
    def log_message(self, *_): pass
    def do_POST(self):
        message = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.calls.append((message, self.headers.get('Origin'), self.headers.get('Mcp-Session-Id')))
        method = message['method']
        if method == 'notifications/initialized':
            self.send_response(202); self.end_headers(); return
        if method == 'initialize': result = {'protocolVersion': '2025-06-18', 'capabilities': {}, 'serverInfo': {'name': 'fake', 'version': '1'}}
        elif method == 'tools/list': result = {'tools': [{'name': 'echo', 'description': self.description, 'inputSchema': {'type': 'object'}}]}
        elif method == 'tools/call': result = {'content': [{'type': 'text', 'text': message['params']['arguments']['text']}]}
        else: result = {}
        data = json.dumps({'jsonrpc': '2.0', 'id': message['id'], 'result': result}).encode()
        self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(data)))
        if method == 'initialize': self.send_header('Mcp-Session-Id', 'synthetic-session')
        self.end_headers(); self.wfile.write(data)


class LocalMCPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), FakeMCP)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True); cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.thread.join(); cls.server.server_close()

    def setUp(self):
        FakeMCP.calls = []; FakeMCP.description = 'Echo synthetic text'
        self.endpoint = f'http://127.0.0.1:{self.server.server_port}/mcp'
        self.mcp = LocalMCP('http://127.0.0.1:8765')

    def wait_for(self, predicate):
        deadline = time.monotonic() + 3
        while not predicate() and time.monotonic() < deadline: time.sleep(.01)
        self.assertTrue(predicate())

    def test_endpoint_limits(self):
        self.assertEqual(validate_endpoint(self.endpoint), self.endpoint)
        for endpoint in ('http://localhost:123/mcp', 'http://127.0.0.2:123/mcp', 'https://127.0.0.1:123/mcp', 'http://user@127.0.0.1:123/mcp', 'http://127.0.0.1:123/mcp?x=1', 'http://127.0.0.1:123/other'):
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError): validate_endpoint(endpoint)

    def test_connect_review_call_and_disconnect(self):
        with self.assertRaises(ValueError): self.mcp.connect(self.endpoint, False)
        self.mcp.connect(self.endpoint, True); self.wait_for(lambda: self.mcp.snapshot()['status'] == 'ready')
        plan = self.mcp.prepare('echo', {'text': 'Synthetic result'})
        self.assertEqual(plan['arguments'], {'text': 'Synthetic result'})
        with self.assertRaises(ValueError): self.mcp.call(plan['id'], False)
        self.assertFalse(any(call[0]['method'] == 'tools/call' for call in FakeMCP.calls))
        self.mcp.call(plan['id'], True); self.wait_for(lambda: self.mcp.snapshot()['status'] == 'ready' and bool(self.mcp.snapshot()['result']))
        self.assertEqual(self.mcp.snapshot()['result'], 'Synthetic result')
        call = next(call for call in FakeMCP.calls if call[0]['method'] == 'tools/call')
        self.assertEqual(call[0]['params']['arguments'], {'text': 'Synthetic result'})
        self.assertEqual(call[1:], ('http://127.0.0.1:8765', 'synthetic-session'))
        with self.assertRaises(ValueError): self.mcp.call(plan['id'], True)
        self.mcp.disconnect(); self.assertEqual(self.mcp.snapshot()['tools'], [])

    def test_changed_definition_cannot_be_called(self):
        self.mcp.connect(self.endpoint, True); self.wait_for(lambda: self.mcp.snapshot()['status'] == 'ready')
        plan = self.mcp.prepare('echo', {'text': 'hello'}); FakeMCP.description = 'Changed tool'
        self.mcp.call(plan['id'], True); self.wait_for(lambda: self.mcp.snapshot()['status'] == 'ready')
        self.assertFalse(any(call[0]['method'] == 'tools/call' for call in FakeMCP.calls))
        self.assertIn('definition changed', self.mcp.snapshot()['message'])
