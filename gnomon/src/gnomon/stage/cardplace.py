"""Where the user put the card, per app, and whether they shrank it (F, live test 12-05: the card
was "in the way and I can't minimize or move it").

Saved in %LOCALAPPDATA%\\Gnomon\\card.json: {"pins": {"fl": [x, y], ...}, "mini": false}. Positions
are overlay coordinates (the overlay covers the virtual desktop), so they hold across runs on the
same screens; the QML clamps them to the screen in case the screens changed.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

PATH = Path(os.environ.get("LOCALAPPDATA", ".")) / "Gnomon" / "card.json"


class CardPlace:
    def __init__(self, path: Path = PATH):
        self.path = path
        self.pins: dict[str, list[int]] = {}
        self.mini = False
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            self.pins = {k: [int(v[0]), int(v[1])] for k, v in (d.get("pins") or {}).items()
                         if isinstance(v, list) and len(v) == 2}
            self.mini = bool(d.get("mini", False))
        except (OSError, ValueError, TypeError):
            pass

    def pin_for(self, app: str | None) -> list[int] | None:
        return self.pins.get(app or "")

    def set_pin(self, app: str | None, xy: tuple | None) -> None:
        if not app:
            return
        if xy:
            self.pins[app] = [int(xy[0]), int(xy[1])]
        else:
            self.pins.pop(app, None)
        self._save()

    def set_mini(self, on: bool) -> None:
        self.mini = bool(on)
        self._save()

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"pins": self.pins, "mini": self.mini}), encoding="utf-8")
        except OSError:
            pass                                       # a lost card position is never worth an error
