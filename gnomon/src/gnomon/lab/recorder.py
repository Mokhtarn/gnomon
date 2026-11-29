"""Every run is recorded: one JSON line per change, step, view, timing and mistake."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from gnomon.core.types import now

RUNS = Path(__file__).resolve().parents[3] / "runs"


class Recorder:
    def __init__(self, folder: Path | None = None):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        self.dir = (folder or RUNS) / stamp
        self.dir.mkdir(parents=True, exist_ok=True)
        self._f = open(self.dir / "events.jsonl", "a", encoding="utf-8")
        self._lock = threading.Lock()

    def record(self, kind: str, **data) -> None:
        line = json.dumps({"t": data.pop("t", None) or now(), "kind": kind, **data}, default=str)
        with self._lock:
            self._f.write(line + "\n")
            self._f.flush()

    def close(self) -> None:
        with self._lock:
            self._f.close()
