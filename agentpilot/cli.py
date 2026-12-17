from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from .audit import Audit
from .model import propose
from .policy import allowed_url, validate_action

WIDTH, HEIGHT = 1280, 800


def execute(page, action: dict):
    kind = action["action"]
    if kind == "click":
        page.mouse.click(action["x"], action["y"])
    elif kind == "type":
        page.mouse.click(action["x"], action["y"])
        page.keyboard.insert_text(action["text"])
    elif kind == "press":
        if "x" in action:
            page.mouse.click(action["x"], action["y"])
        page.keyboard.press(action["key"])
    elif kind == "scroll":
        page.mouse.move(action["x"], action["y"])
        page.mouse.wheel(0, action["delta"])
    elif kind == "navigate":
        page.goto(action["url"], wait_until="domcontentloaded", timeout=30000)


def main():
    parser = argparse.ArgumentParser(description="Run a local vision model over an isolated browser with per-action approval.")
    parser.add_argument("--url", required=True, help="Starting HTTPS page")
    parser.add_argument("--allow-host", action="append", required=True, help="Exact allowed hostname; repeat for more sites")
    parser.add_argument("--task", required=True, help="Task to perform; do not include secrets")
    parser.add_argument("--model", default="qwen3.5:4b", help="Installed Ollama vision model")
    parser.add_argument("--ollama", default="http://127.0.0.1:11434", help="Ollama server URL")
    parser.add_argument("--max-steps", type=int, default=12)
    parser.add_argument("--audit", type=Path, default=Path("agentpilot-audit.jsonl"))
    args = parser.parse_args()
    hosts = {host.lower().rstrip(".") for host in args.allow_host}
    if not allowed_url(args.url, hosts):
        parser.error("Start URL must be HTTPS and match an exact --allow-host")
    endpoint = urlsplit(args.ollama)
    if endpoint.scheme != "http" or endpoint.hostname not in ("localhost", "127.0.0.1", "::1"):
        parser.error("Ollama must use a loopback HTTP endpoint")
    if not 1 <= args.max_steps <= 50:
        parser.error("--max-steps must be between 1 and 50")
    try:
        from playwright.sync_api import sync_playwright, Error as PlaywrightError
    except ImportError:
        parser.error("Playwright is missing. Install the project and run: python -m playwright install chromium")
    audit = Audit(args.audit)
    history: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="agentpilot-") as profile, sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(profile, headless=False, viewport={"width": WIDTH, "height": HEIGHT}, accept_downloads=False, service_workers="block")
        def route_request(route):
            # Restrict main-frame documents and redirects, not CDNs needed by the page.
            request = route.request
            if request.is_navigation_request() and not allowed_url(request.url, hosts):
                route.abort()
            else:
                route.continue_()
        context.route("**/*", route_request)
        page = context.pages[0] if context.pages else context.new_page()
        context.on("page", lambda new_page: new_page.close())
        try:
            page.goto(args.url, wait_until="domcontentloaded", timeout=30000)
            audit.record("session_started", 0)
            print("Dedicated browser opened. Review the page and each proposed action. Type y to approve, n to stop.")
            for step in range(1, args.max_steps + 1):
                if page.is_closed():
                    print("Browser page closed; stopping.")
                    break
                if not allowed_url(page.url, hosts):
                    print("Current page is outside the allowlist; stopping.")
                    break
                screenshot = page.screenshot(type="png", animations="disabled")
                try:
                    feedback = ""
                    for attempt in range(3):
                        try:
                            action = validate_action(propose(args.ollama, args.model, args.task, screenshot, history, feedback=feedback), hosts, WIDTH, HEIGHT)
                            break
                        except ValueError as exc:
                            if attempt == 2:
                                raise
                            feedback = f"The previous proposal was rejected: {exc}. Return a corrected action."
                except (ValueError, RuntimeError) as exc:
                    audit.record("proposal_rejected", step, outcome="invalid_or_model_error")
                    print(f"Stopped: {exc}", file=sys.stderr)
                    break
                print(f"\nStep {step}: {json.dumps(action, ensure_ascii=False, indent=2)}")
                if action["action"] == "finish":
                    audit.record("finished", step, "finish")
                    print("Model summary above is unverified; inspect the browser to confirm the task.")
                    break
                try:
                    reply = input("Approve this exact action? [y/N] ").strip().lower()
                except EOFError:
                    reply = "n"
                if reply != "y":
                    audit.record("action_denied", step, action["action"])
                    print("Stopped by user.")
                    break
                try:
                    if page.screenshot(type="png", animations="disabled") != screenshot:
                        history.append({"action": action, "outcome": "not executed; page changed while awaiting approval"})
                        audit.record("action_cancelled", step, action["action"], "page_changed")
                        print("Page changed; requesting a fresh proposal.")
                        continue
                    execute(page, action)
                    page.wait_for_timeout(600)
                    after = page.screenshot(type="png", animations="disabled")
                    history.append({"action": action, "outcome": "executed", "visual_change": after != screenshot})
                    audit.record("action_executed", step, action["action"], "executed")
                except PlaywrightError as exc:
                    audit.record("action_failed", step, action["action"], "browser_error")
                    print(f"Browser action failed: {exc}", file=sys.stderr)
                    break
            else:
                print("Step limit reached; stopped.")
        except PlaywrightError as exc:
            print(f"Browser failed: {exc}", file=sys.stderr)
        finally:
            audit.record("session_ended", len(history))
            context.close()


if __name__ == "__main__":
    main()
