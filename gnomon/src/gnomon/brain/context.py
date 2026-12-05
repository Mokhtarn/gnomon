"""What the planner sees: request, screenshot, facts, fact catalogue, pointing help, controls.

Gathered while you type (docs/ARCHITECTURE.md, "What the model sees"), and saved as a recording so
planner runs can be replayed without the apps open: <dir>/context.json + <dir>/screen.jpg.
Nothing here says which adapter a fact came from.

Two texts (decision 69):
  catalog_text()  what each fact means, how to point, the app's recipes. The same on every
                  request for an app, so the planner sends it as a cached system block.
  to_text()       this request's values: facts now, the app's contents (details, read once,
                  not facts), controls on screen.
"""
from __future__ import annotations

import base64
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from gnomon.brain.capture import capture

APP_NAMES = {"excel": "Microsoft Excel", "word": "Microsoft Word", "fl": "FL Studio 2025"}


@dataclass
class Context:
    app: str                                   # app key: excel, word, fl
    title: str                                 # window title
    request: str = ""
    facts: dict[str, Any] = field(default_factory=dict)
    catalog: list[dict] = field(default_factory=list)      # {key, type, meaning, exact}
    pointing: list[str] = field(default_factory=list)
    controls: list[list[str]] = field(default_factory=list)  # [name, kind]
    recipes: list[dict] = field(default_factory=list)      # {id, title, params}
    details: dict[str, Any] = field(default_factory=dict)  # read once per request, not facts
    reads_help: list[str] = field(default_factory=list)    # how a plan declares extra facts (reads)
    image: bytes | None = None                 # JPEG of the app window
    image_size: tuple[int, int] | None = None
    window_rect: tuple[int, int, int, int] | None = None
    image_scale: float = 1.0
    gather_ms: dict[str, float] = field(default_factory=dict)
    hwnd: int = 0                              # the app window asked about (follow-up memory's scope)
    earlier: str = ""                          # this window's last few requests (brain/memory.py)
    # knowledge (decision 105): what's installed (stable: cached block), the app's know-how
    # (stable: cached block) and the installed items matching this request (per request)
    content: list[str] = field(default_factory=list)
    primer: str = ""
    knowledge: list[str] = field(default_factory=list)

    # ── what the model reads ───────────────────────────────────────────────
    def catalog_text(self) -> str:
        """Stable per app (no values), so it can be cached: keep it deterministic."""
        name = APP_NAMES.get(self.app, self.app)
        lines = [f"# Facts in {name}",
                 "State keys you can use in conditions: key (type): meaning. Their values now come with "
                 "each request."]
        for spec in sorted(self.catalog, key=lambda s: s["key"]):
            if spec["key"].startswith("hover."):        # changes on every mouse move: not for conditions
                continue
            mark = "" if spec.get("exact", True) else " [not well-defined]"
            lines.append(f"- {spec['key']} ({spec['type']}){mark}: {spec['meaning']}")
        lines += ["", f"# Reads: extra facts a plan can declare in {name}"]
        lines += ([f"- {r}" for r in self.reads_help] if self.reads_help else
                  [f"- {name} has no object model to read: leave reads empty."])
        lines += ["", f"# Pointing in {name} (how to write a step's target)"] + [f"- {p}" for p in self.pointing]
        if self.recipes:
            lines += ["", f"# Hand-verified recipes for {name} (prefer one when it does exactly what's asked)"]
            lines += [f"- {r['id']}: {r['title']}" for r in sorted(self.recipes, key=lambda r: r["id"])]
        if self.content:
            lines += ["", f"# Installed content in {name} on this machine"] + [f"- {c}" for c in self.content]
        if self.primer:
            lines += ["", f"# How {name} works (know-how for planning and explaining)", self.primer.strip()]
        return "\n".join(lines)

    def to_text(self) -> str:
        lines = [f"App: {APP_NAMES.get(self.app, self.app)} (window title: {self.title!r})", ""]
        lines.append("Facts now (key = value; meanings are in the fact list):")
        known = set()
        for spec in sorted(self.catalog, key=lambda s: s["key"]):
            k = spec["key"]
            known.add(k)
            if k.startswith("hover.") or "<" in k:     # families: their members are listed below
                continue
            lines.append(f"- {k} = {_short(self.facts.get(k))}")
        extra = [k for k in self.facts if k not in known and not k.startswith("hover.")]
        for k in sorted(extra):
            lines.append(f"- {k} = {_short(self.facts[k])}")
        shown = {k: v for k, v in self.details.items() if k != "read_ms"}
        if shown:
            lines += ["", "The app's contents (read once, when the user opened Gnomon; for planning only, "
                          "NOT facts: never use these names in conditions):"]
            lines += [f"- {k}: {_short(v, 4000)}" for k, v in shown.items()]
        if self.controls:
            lines += ["", "Controls on screen now (exact name [kind]), for targets and hover labels:",
                      "; ".join(f"{_clean(n)} [{k}]" for n, k in self.controls)]
        if self.knowledge:
            lines += ["", "Installed content matching this request (exact names on this machine, with where "
                          "the app shows them; name only these, or what's on screen):"] + self.knowledge
        if self.earlier:
            lines += ["", self.earlier]
        return "\n".join(lines)

    # ── recordings ─────────────────────────────────────────────────────────
    def save(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        d = asdict(self)
        d.pop("image")
        (folder / "context.json").write_text(json.dumps(d, indent=1, ensure_ascii=False, default=str),
                                              encoding="utf-8")
        if self.image:
            (folder / "screen.jpg").write_bytes(self.image)

    @classmethod
    def load(cls, folder: Path) -> "Context":
        d = json.loads((folder / "context.json").read_text(encoding="utf-8"))
        img = folder / "screen.jpg"
        d["image"] = img.read_bytes() if img.exists() else None
        for k in ("image_size", "window_rect"):
            if d.get(k) is not None:
                d[k] = tuple(d[k])
        return cls(**d)

    def image_b64(self) -> str | None:
        return base64.standard_b64encode(self.image).decode() if self.image else None


_BIDI = dict.fromkeys(map(ord, "‎‏‪‫‬‭‮⁦⁧⁨⁩"))


def _clean(name: str) -> str:
    """Drop the invisible text-direction marks some apps put around names."""
    return name.translate(_BIDI).strip()


def _short(v: Any, limit: int = 300) -> str:
    s = json.dumps(v, ensure_ascii=False, default=str)
    return s if len(s) <= limit else s[:limit] + "...]"


_NOT_TAKEN = object()


def gather(app_key: str, hwnd: int, title: str, adapters: list, facts: dict[str, Any],
           recipes: list[dict] | None = None, request: str = "", shot=_NOT_TAKEN) -> Context:
    """Build a context from running adapters. `facts` is the engine's current state. `shot` is
    a screenshot already taken (at hotkey time, while the app was still in front)."""
    t0 = time.perf_counter()
    ms = {}
    if shot is _NOT_TAKEN:
        shot = capture(hwnd)
    ms["screenshot"] = round((time.perf_counter() - t0) * 1000, 1)
    catalog, pointing, controls, details, reads_help = [], [], [], {}, []
    content, primers = [], []
    for a in adapters:
        for s in a.describe():
            catalog.append({"key": s.key, "type": s.type, "meaning": s.meaning, "exact": s.exact})
        pointing += a.pointing()
        if hasattr(a, "reads_help"):
            reads_help += a.reads_help()
        if hasattr(a, "content"):
            content += a.content()
            p = a.primer()
            if p:
                primers.append(p)
        if hasattr(a, "digest"):
            t1 = time.perf_counter()
            controls = [list(c) for c in a.digest()]
            ms["controls"] = round((time.perf_counter() - t1) * 1000, 1)
        t1 = time.perf_counter()
        got = a.details() if hasattr(a, "details") else {}
        if got:
            details.update(got)
            ms["details"] = round((time.perf_counter() - t1) * 1000, 1)
    # one entry per key (two adapters may describe the same key)
    catalog = list({c["key"]: c for c in catalog}.values())
    ctx = Context(app=app_key, title=title, request=request, hwnd=hwnd or 0,
                  facts={k: v for k, v in facts.items() if not k.startswith("hover.")},
                  catalog=catalog, pointing=pointing, controls=controls, recipes=recipes or [], details=details,
                  reads_help=reads_help, content=content, primer="\n\n".join(primers),
                  image=shot.jpeg if shot else None, image_size=shot.size if shot else None,
                  window_rect=shot.window_rect if shot else None, image_scale=shot.scale if shot else 1.0)
    ms["total"] = round((time.perf_counter() - t0) * 1000, 1)
    ctx.gather_ms = ms
    return ctx


def add_knowledge(ctx: Context, adapters: list, text: str) -> Context:
    """The installed items matching `text` (a request, or a question plus the plan it's about),
    from every adapter that knows its app's content (decision 105). Local and fast."""
    t0 = time.perf_counter()
    lines: list[str] = []
    for a in adapters:
        if hasattr(a, "knowledge"):
            try:
                lines += a.knowledge(text)
            except Exception:                       # knowledge is a help, never a failure
                pass
    ctx.knowledge = lines
    ctx.gather_ms["knowledge"] = round((time.perf_counter() - t0) * 1000, 1)
    return ctx
