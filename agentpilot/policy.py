from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit

ALLOWED_ACTIONS = {"click", "type", "press", "scroll", "navigate", "finish"}
ALLOWED_KEYS = {"Enter", "Tab", "Escape", "Backspace", "ArrowUp", "ArrowDown"}


def allowed_url(url: str, hosts: set[str]) -> bool:
    try:
        p = urlsplit(url)
        host = (p.hostname or "").lower().rstrip(".")
        if p.scheme != "https" or not host or p.username or p.password:
            return False
        try:
            ipaddress.ip_address(host)
            return False
        except ValueError:
            pass
        return host in hosts and p.port in (None, 443)
    except ValueError:
        return False


def validate_action(action: object, hosts: set[str], width: int, height: int) -> dict:
    if not isinstance(action, dict) or action.get("action") not in ALLOWED_ACTIONS:
        raise ValueError("Unknown or malformed action")
    kind = action["action"]
    reason = action.get("reason", "")
    if not isinstance(reason, str) or len(reason) > 500:
        raise ValueError("Invalid reason")
    clean = {"action": kind, "reason": reason}
    if kind in {"click", "type", "scroll"} or (kind == "press" and ("x" in action or "y" in action)):
        x, y = action.get("x"), action.get("y")
        # A wheel action can safely use the center when a model omits its position.
        if kind == "scroll" and x is None and y is None:
            x, y = width // 2, height // 2
        if type(x) is not int or type(y) is not int or not (0 <= x < width and 0 <= y < height):
            raise ValueError("Coordinates must be integers inside the viewport")
        clean.update(x=x, y=y)
    if kind == "type":
        text = action.get("text")
        if not isinstance(text, str) or not text or len(text) > 2000:
            raise ValueError("Text must be non-empty and at most 2000 characters")
        clean["text"] = text
    elif kind == "press":
        key = action.get("key")
        if key not in ALLOWED_KEYS:
            raise ValueError("Key is not allowlisted")
        clean["key"] = key
    elif kind == "scroll":
        delta = action.get("delta")
        if type(delta) is not int or not -1200 <= delta <= 1200 or delta == 0:
            raise ValueError("Scroll delta must be between -1200 and 1200, excluding zero")
        clean["delta"] = delta
    elif kind == "navigate":
        url = action.get("url")
        if not isinstance(url, str) or not allowed_url(url, hosts):
            raise ValueError("Navigation URL is outside the HTTPS allowlist")
        clean["url"] = url
    elif kind == "finish":
        summary = action.get("summary")
        if not isinstance(summary, str) or len(summary) > 2000:
            raise ValueError("Finish summary is invalid")
        clean["summary"] = summary
    return clean
