from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class Audit:
    """Write metadata only; prompts, typed text, screenshots and URLs stay out."""

    def __init__(self, path: Path):
        self.path = path

    def record(self, event: str, step: int, action: str | None = None, outcome: str | None = None):
        record = {"time": datetime.now(timezone.utc).isoformat(), "event": event, "step": step}
        if action:
            record["action"] = action
        if outcome:
            record["outcome"] = outcome
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record) + "\n")
