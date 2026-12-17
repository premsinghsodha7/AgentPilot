"""Loopback-only supervised browser workbench."""
from __future__ import annotations

import argparse
import base64
import json
import secrets
import tempfile
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .cli import HEIGHT, WIDTH, execute
from .controls import resolve_target, visible_controls
from .model import propose
from .policy import allowed_url, validate_action

WEB = Path(__file__).parent / "web"
MAX_BODY = 16_384


def repeats_last_execution(proposal, history):
    """Flag a repeated discrete action for human review, without forbidding it."""
    last = next((entry["action"] for entry in reversed(history) if entry.get("outcome") == "executed"), None)
    kind = proposal.get("action")
    if not last or kind not in {"click", "type", "press"} or last.get("action") != kind:
        return False
    fields = {"click": ("x", "y"), "type": ("x", "y", "text"), "press": ("key",)}[kind]
    return all(proposal.get(field) == last.get(field) for field in fields)


class Session:
    def __init__(self):
        self.lock = threading.Condition()
        self.state = {"status": "idle", "message": "Ready to start.", "step": 0, "max_steps": 12, "action": None, "controls": [], "screenshot": None, "url": None, "events": []}
        self.answer = None
        self.cancelled = False
        self.run_id = 0

    def snapshot(self):
        with self.lock:
            return dict(self.state)

    def update(self, **fields):
        with self.lock:
            self.state.update(fields)

    def event(self, text):
        with self.lock:
            self.state["events"] = (self.state["events"] + [text])[-30:]

    def start(self, body):
        url, task = body.get("url", ""), body.get("task", "")
        hosts = body.get("hosts", [])
        model = body.get("model", "qwen3.5:4b")
        max_steps = body.get("max_steps", 12)
        control_hints = body.get("control_hints", True)
        if not isinstance(hosts, list) or not 1 <= len(hosts) <= 10 or any(not isinstance(h, str) or not h or len(h) > 253 for h in hosts):
            raise ValueError("Provide one to ten exact allowed hosts.")
        hosts = {h.lower().strip().rstrip(".") for h in hosts}
        if not isinstance(url, str) or not allowed_url(url, hosts):
            raise ValueError("The starting URL must be HTTPS and match an allowed host.")
        if not isinstance(task, str) or not 1 <= len(task.strip()) <= 4000:
            raise ValueError("Provide a task of up to 4000 characters.")
        if not isinstance(model, str) or not 1 <= len(model) <= 100:
            raise ValueError("Invalid model name.")
        if type(max_steps) is not int or not 1 <= max_steps <= 50:
            raise ValueError("Step limit must be between 1 and 50.")
        if type(control_hints) is not bool:
            raise ValueError("Control hints setting must be true or false.")
        with self.lock:
            if self.state["status"] in {"starting", "thinking", "approval", "executing", "stopping"}:
                raise ValueError("A session is already active.")
            self.cancelled, self.answer = False, None
            self.run_id += 1
            self.state = {"status": "starting", "message": "Opening an isolated browser.", "step": 0, "max_steps": max_steps, "action": None, "controls": [], "screenshot": None, "url": None, "events": []}
        threading.Thread(target=self.run, args=(url, task, hosts, model, max_steps, control_hints), daemon=True).start()

    def decide(self, approved, step, run_id, guidance="", target_id=None):
        if not isinstance(guidance, str) or len(guidance) > 500:
            raise ValueError("Guidance must be text of at most 500 characters.")
        with self.lock:
            if self.state["status"] != "approval" or self.state["step"] != step or self.run_id != run_id or self.answer is not None:
                raise ValueError("This proposal is no longer pending.")
            action = self.state["action"]
            if target_id is not None:
                if not approved:
                    raise ValueError("A target override requires approval.")
                action = validate_action(resolve_target({**action, "target": target_id}, self.state["controls"]), set(), WIDTH, HEIGHT)
            self.answer = (approved, guidance.strip(), action)
            self.lock.notify_all()

    def stop(self):
        with self.lock:
            self.cancelled = True
            if self.state["status"] in {"starting", "thinking", "approval", "executing"}:
                self.state["status"] = "stopping"
                self.state["message"] = "Stopping after the current operation."
            self.lock.notify_all()

    def run(self, url, task, hosts, model, max_steps, control_hints):
        try:
            from playwright.sync_api import sync_playwright
            history = []
            next_feedback = ""
            with tempfile.TemporaryDirectory(prefix="agentpilot-") as profile, sync_playwright() as playwright:
                context = playwright.chromium.launch_persistent_context(profile, headless=False, viewport={"width": WIDTH, "height": HEIGHT}, accept_downloads=False, service_workers="block")
                try:
                    def route_request(route):
                        request = route.request
                        if request.is_navigation_request() and not allowed_url(request.url, hosts):
                            route.abort()
                        else:
                            route.continue_()
                    context.route("**/*", route_request)
                    page = context.pages[0] if context.pages else context.new_page()
                    context.on("page", lambda new_page: new_page.close())
                    page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    self.event("Opened a separate temporary browser profile.")
                    for step in range(1, max_steps + 1):
                        if self.cancelled:
                            break
                        if page.is_closed() or not allowed_url(page.url, hosts):
                            raise RuntimeError("Browser closed or navigated outside the allowlist.")
                        image = page.screenshot(type="png", animations="disabled")
                        controls = visible_controls(page) if control_hints else []
                        self.update(status="thinking", message="The local model is inspecting the page.", step=step, screenshot=base64.b64encode(image).decode(), url=page.url, action=None, controls=controls)
                        feedback = next_feedback
                        next_feedback = ""
                        for attempt in range(3):
                            try:
                                raw = propose("http://127.0.0.1:11434", model, task, image, history, feedback=feedback, controls=controls)
                                proposal = validate_action(resolve_target(raw, controls), hosts, WIDTH, HEIGHT)
                                break
                            except ValueError as exc:
                                if attempt == 2:
                                    raise
                                feedback += f" The previous proposal was rejected: {exc}. Return a corrected action."
                                self.event("Invalid proposal rejected; asking the model to correct it.")
                        if self.cancelled:
                            break
                        with self.lock:
                            self.answer = None
                            message = "Review the model's completion claim against the page. Accept it or request more work." if proposal["action"] == "finish" else "Review the exact action and approve or request a revision."
                            if repeats_last_execution(proposal, history):
                                message = "This repeats the last executed action. Check whether repeating it is intended before approving."
                            self.state.update(status="approval", message=message, action=proposal)
                            while self.answer is None and not self.cancelled:
                                self.lock.wait()
                            if self.cancelled:
                                break
                            approved, guidance, chosen_action = self.answer
                            if not approved:
                                history.append({"action": proposal, "outcome": "not executed; user requested a different proposal"})
                                if not guidance:
                                    guidance = "Reconsider the previous action and propose a different next step."
                                next_feedback = f"The user declined the previous proposal and says: {guidance}"
                                self.state.update(status="thinking", message="Requesting a revised proposal.", action=None)
                                self.event(f"Step {step}: proposal declined; requesting a revision.")
                                continue
                            proposal = chosen_action
                            self.state.update(status="executing", message="Executing the approved action.", action=None)
                        if page.url != url and not allowed_url(page.url, hosts):
                            raise RuntimeError("Page navigated outside the allowlist while waiting for approval.")
                        if page.screenshot(type="png", animations="disabled") != image:
                            self.event("The page changed while waiting for approval; action cancelled and a fresh proposal requested.")
                            history.append({"action": proposal, "outcome": "not executed; page changed while awaiting approval"})
                            next_feedback = "The last action was cancelled because the page changed. It was not executed. Reassess the current page and any unfinished work before moving on."
                            continue
                        if proposal["action"] == "finish":
                            self.update(status="finished", message=proposal["summary"], action=None)
                            self.event("Completion accepted by the user; model summary is unverified.")
                            return
                        execute(page, proposal)
                        page.wait_for_timeout(600)
                        after = page.screenshot(type="png", animations="disabled")
                        history.append({"action": proposal, "outcome": "executed", "visual_change": after != image})
                        self.event(f"Step {step}: approved {proposal['action']} executed.")
                    message = "Session stopped. The temporary browser has closed." if self.cancelled else "Step limit reached. The temporary browser has closed."
                    self.update(status="stopped", message=message, action=None, screenshot=None)
                finally:
                    context.close()
        except Exception as exc:
            self.update(status="error", message=f"Session stopped: {exc}", action=None, screenshot=None)


class WorkbenchServer(ThreadingHTTPServer):
    def __init__(self, address, handler):
        super().__init__(address, handler)
        self.token = secrets.token_urlsafe(32)
        self.session = Session()


class Handler(BaseHTTPRequestHandler):
    server: WorkbenchServer
    def log_message(self, *_args):
        pass

    def valid_host(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def send(self, status, content, content_type="application/json; charset=utf-8"):
        data = content if isinstance(content, bytes) else json.dumps(content).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.valid_host():
            self.send(403, {"error": "Invalid host"}); return
        path = urlsplit(self.path).path
        assets = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"), "/style.css": ("style.css", "text/css; charset=utf-8")}
        if path in assets:
            name, mime = assets[path]
            self.send(200, (WEB / name).read_bytes(), mime); return
        if path == "/api/state" and secrets.compare_digest(self.headers.get("X-AgentPilot-Token", ""), self.server.token):
            state = self.server.session.snapshot()
            state["run_id"] = self.server.session.run_id
            self.send(200, state); return
        if path == "/api/models" and secrets.compare_digest(self.headers.get("X-AgentPilot-Token", ""), self.server.token):
            try:
                with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3) as response:
                    data = json.loads(response.read())
                models = [{"name": row.get("name", ""), "size": row.get("size", 0)} for row in data.get("models", []) if isinstance(row, dict)]
                self.send(200, {"models": models})
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
                self.send(503, {"error": "Cannot reach local Ollama. Start Ollama and try again."})
            return
        self.send(404, {"error": "Not found"})

    def do_POST(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        if not self.valid_host() or self.headers.get("Origin") != origin or not secrets.compare_digest(self.headers.get("X-AgentPilot-Token", ""), self.server.token):
            self.send(403, {"error": "Unauthorized request"}); return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                raise ValueError("Invalid request size.")
            body = json.loads(self.rfile.read(length))
            path = urlsplit(self.path).path
            if path == "/api/start":
                self.server.session.start(body)
            elif path == "/api/decision":
                if type(body.get("approved")) is not bool or type(body.get("step")) is not int or type(body.get("run_id")) is not int:
                    raise ValueError("Invalid decision.")
                self.server.session.decide(body["approved"], body["step"], body["run_id"], body.get("guidance", ""), body.get("target_id"))
            elif path == "/api/stop":
                self.server.session.stop()
            else:
                self.send(404, {"error": "Not found"}); return
            self.send(200, {"ok": True})
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self.send(400, {"error": str(exc)})


def main():
    parser = argparse.ArgumentParser(description="Run the local AgentPilot workbench.")
    parser.add_argument("--port", type=int, default=0, help="Loopback port; default chooses a free port")
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    server = WorkbenchServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{server.server_port}/#{server.token}"
    print(f"Open this private local URL: {url}", flush=True)
    if not args.no_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.session.stop()
        server.server_close()

if __name__ == "__main__":
    main()
