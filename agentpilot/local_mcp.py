"""Explicit local MCP HTTP connections with per-call review, no process launch."""
import hashlib
import json
import re
import secrets
import threading
import urllib.error
import urllib.request
from urllib.parse import urlsplit

PROTOCOL = '2025-06-18'


def validate_endpoint(value):
    if not isinstance(value, str): raise ValueError('Enter a local MCP endpoint.')
    try:
        parsed = urlsplit(value.strip()); port = parsed.port
    except ValueError as exc: raise ValueError('Invalid local MCP endpoint.') from exc
    if (parsed.scheme != 'http' or parsed.hostname != '127.0.0.1' or port is None or not 1 <= port <= 65535
            or parsed.username or parsed.password or parsed.path != '/mcp' or parsed.query or parsed.fragment
            or parsed.netloc != f'127.0.0.1:{port}'):
        raise ValueError('Use http://127.0.0.1:PORT/mcp with no credentials or query.')
    return f'http://127.0.0.1:{port}/mcp'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl): return None


def rpc(endpoint, origin, message, session=None):
    headers = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream', 'Origin': origin}
    if session: headers['Mcp-Session-Id'] = session
    if message.get('method') != 'initialize': headers['MCP-Protocol-Version'] = PROTOCOL
    request = urllib.request.Request(endpoint, data=json.dumps(message).encode(), headers=headers)
    with urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect).open(request, timeout=20) as response:
        session_id = response.headers.get('Mcp-Session-Id')
        if session_id and (len(session_id) > 200 or not re.fullmatch(r'[\x21-\x7e]+', session_id)):
            raise ValueError('Invalid MCP session identifier.')
        if 'id' not in message: return {}, session_id
        kind = response.headers.get_content_type()
        if kind == 'application/json':
            raw = response.read(1_000_001)
            if len(raw) > 1_000_000: raise ValueError('MCP response too large.')
            data = json.loads(raw)
        elif kind == 'text/event-stream':
            lines, total, data = [], 0, None
            while total <= 1_000_000:
                line = response.readline(65537); total += len(line)
                if not line: break
                if line in (b'\n', b'\r\n'):
                    if lines:
                        candidate = json.loads(b'\n'.join(lines)); lines = []
                        if candidate.get('id') == message['id']: data = candidate; break
                elif line.startswith(b'data:'): lines.append(line[5:].lstrip().rstrip(b'\r\n'))
            if data is None: raise ValueError('No bounded MCP response received.')
        else: raise ValueError('Unsupported MCP response type.')
    if not isinstance(data, dict) or data.get('id') != message['id'] or 'error' in data or not isinstance(data.get('result'), dict):
        raise ValueError('MCP server returned an invalid or error response.')
    return data['result'], session_id


def get_tools(endpoint, origin, session):
    result, _ = rpc(endpoint, origin, {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list', 'params': {}}, session)
    if result.get('nextCursor'): raise ValueError('Paginated MCP tool lists are not supported yet.')
    tools = result.get('tools')
    if not isinstance(tools, list) or len(tools) > 40: raise ValueError('Invalid or oversized MCP tool list.')
    cleaned = []
    for item in tools:
        if not isinstance(item, dict) or not isinstance(item.get('name'), str) or not 1 <= len(item['name']) <= 100:
            raise ValueError('Invalid MCP tool name.')
        description, schema = item.get('description', ''), item.get('inputSchema', {})
        if not isinstance(description, str) or len(description) > 4000 or not isinstance(schema, dict) or len(json.dumps(schema)) > 8000:
            raise ValueError('Invalid MCP tool definition.')
        cleaned.append({'name': item['name'], 'description': description, 'schema': schema})
    if len({item['name'] for item in cleaned}) != len(cleaned): raise ValueError('Duplicate MCP tool names.')
    return cleaned


def fingerprint(tool):
    return hashlib.sha256(json.dumps(tool, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class LocalMCP:
    def __init__(self, origin):
        self.origin = origin; self.lock = threading.Lock(); self.generation = 0
        self.endpoint = None; self.session = None; self.tools = []; self.plan = None
        self.status = 'idle'; self.message = 'No MCP server connected.'; self.result = ''

    def snapshot(self):
        with self.lock:
            return {'status': self.status, 'message': self.message, 'endpoint': self.endpoint, 'tools': list(self.tools), 'result': self.result}

    def connect(self, endpoint, consent):
        if consent is not True: raise ValueError('Confirm the local server connection first.')
        endpoint = validate_endpoint(endpoint)
        with self.lock:
            if self.status in ('connecting', 'calling'): raise ValueError('An MCP request is already running.')
            self.generation += 1; generation = self.generation
            self.status, self.message, self.result = 'connecting', 'Connecting to the local MCP server.', ''
            self.endpoint, self.session, self.tools, self.plan = None, None, [], None
        threading.Thread(target=self._connect, args=(generation, endpoint), daemon=True).start()

    def _connect(self, generation, endpoint):
        try:
            result, session = rpc(endpoint, self.origin, {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': PROTOCOL, 'capabilities': {}, 'clientInfo': {'name': 'AgentPilot', 'version': '0.1.0'}}})
            if result.get('protocolVersion') != PROTOCOL: raise ValueError('Unsupported MCP protocol version.')
            with self.lock:
                if self.generation != generation: return
            rpc(endpoint, self.origin, {'jsonrpc': '2.0', 'method': 'notifications/initialized'}, session)
            with self.lock:
                if self.generation != generation: return
            tools = get_tools(endpoint, self.origin, session)
            with self.lock:
                if self.generation != generation: return
                self.endpoint, self.session, self.tools = endpoint, session, tools
                self.status, self.message = 'ready', 'Connected. Tool descriptions are untrusted; review every call.'
        except Exception:
            with self.lock:
                if self.generation == generation: self.status, self.message = 'error', 'Could not connect or list tools. Check the local server, origin policy, protocol version and transport.'

    def prepare(self, name, arguments):
        if not isinstance(name, str) or not isinstance(arguments, dict): raise ValueError('Choose a tool and enter a JSON object of arguments.')
        encoded = json.dumps(arguments, ensure_ascii=True, sort_keys=True)
        if len(encoded) > 8000: raise ValueError('Tool arguments are too large.')
        with self.lock:
            if self.status != 'ready': raise ValueError('Connect a local MCP server first.')
            tool = next((item for item in self.tools if item['name'] == name), None)
            if not tool: raise ValueError('Tool not found.')
            self.plan = {'id': secrets.token_urlsafe(24), 'name': name, 'arguments': encoded, 'fingerprint': fingerprint(tool)}
            return {'id': self.plan['id'], 'name': name, 'arguments': arguments, 'description': tool['description'], 'schema': tool['schema'], 'endpoint': self.endpoint}

    def call(self, plan_id, consent):
        if consent is not True: raise ValueError('Confirm the exact tool call first.')
        with self.lock:
            if self.status != 'ready' or not self.plan or self.plan['id'] != plan_id: raise ValueError('This tool call is no longer pending.')
            plan, endpoint, session, generation = self.plan, self.endpoint, self.session, self.generation
            self.plan = None; self.status, self.message, self.result = 'calling', 'Calling the approved tool. Disconnect cannot undo a dispatched call.', ''
        threading.Thread(target=self._call, args=(generation, endpoint, session, plan), daemon=True).start()

    def _call(self, generation, endpoint, session, plan):
        try:
            tools = get_tools(endpoint, self.origin, session)
            tool = next((item for item in tools if item['name'] == plan['name']), None)
            if tool is None or fingerprint(tool) != plan['fingerprint']: raise ValueError('Tool definition changed.')
            with self.lock:
                if self.generation != generation: return
            result, _ = rpc(endpoint, self.origin, {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': plan['name'], 'arguments': json.loads(plan['arguments'])}}, session)
            content = result.get('content', [])
            if not isinstance(content, list): raise ValueError('Invalid MCP result.')
            text = '\n\n'.join(item.get('text', '') for item in content if isinstance(item, dict) and item.get('type') == 'text' and isinstance(item.get('text'), str))[:10000]
            with self.lock:
                if self.generation != generation: return
                self.result = text or '(No text content returned.)'
                self.status = 'ready'; self.message = 'Tool returned an error; inspect its output.' if result.get('isError') else 'Tool returned. Output is untrusted; review before using it.'
        except Exception:
            with self.lock:
                if self.generation == generation: self.status, self.message = 'ready', 'Tool call failed or its definition changed. Reconnect and review before retrying; its outcome may be unknown.'

    def disconnect(self):
        with self.lock:
            self.generation += 1; self.endpoint = None; self.session = None; self.tools = []; self.plan = None; self.result = ''
            self.status, self.message = 'idle', 'Disconnected. A previously dispatched tool call may still complete.'
