"""Cloud vision pointing (docs/ARCHITECTURE.md): "where on this screenshot is X?" -> a box.

One call on the app's image (downscaled like the planner's screenshot), optionally followed by a
zoomed second look: a full-resolution crop around the first answer, asked again. The box comes
back in the given image's own pixels; the caller maps it to the screen.

The model is asked for a tight box and whether it is sure. Gnomon shows the precise ring only
when it is sure (and, in the locator, when a second signal agrees); otherwise the soft region.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass

from PIL import Image

from gnomon.brain.capture import MAX_SIDE, encode
from gnomon.brain.context import Context
from gnomon.brain.planner import MODELS, PlanResult, Planner, _cost

# Haiku first; Sonnet only when Haiku isn't sure (research/m3-vision-pointing.md: on 42 Office
# targets this pointed at 32 with 1 wrong, median 1.3 s, ~0.09 cents a target; Haiku alone 28 / 0
# wrong; Sonnet alone 35 / 1 wrong at 1.8 s and 0.26 cents). The zoomed look didn't help: off.
VISION_MODELS = ("haiku", "sonnet")
VISION_MODEL = VISION_MODELS[0]
ZOOM_SIDE = 900             # the zoomed look is sent at up to this size, usually native pixels
ZOOM_PAD = 160              # full-resolution pixels around the first box, at least

SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["found", "x0", "y0", "x1", "y1", "sure"],
          "properties": {"found": {"type": "boolean"}, "x0": {"type": "integer"}, "y0": {"type": "integer"},
                         "x1": {"type": "integer"}, "y1": {"type": "integer"}, "sure": {"type": "boolean"}}}
SYSTEM = (
    "You locate one control in a screenshot of a Windows app, for a guide that draws a ring around "
    "it. The control is given by its name (its accessible name or tooltip: it may be an icon with no "
    "visible text) and sometimes its kind and what the user is about to do. Answer with the tight "
    "bounding box of that control in this image's pixels (x0,y0 top-left, x1,y1 bottom-right, origin "
    "at the image's top-left corner). found=false if it isn't visible in this image. sure=false if "
    "you are guessing or two controls fit equally well; a wrong ring is worse than none.")
ZOOM_NOTE = ("This image is a close-up crop of the app. Coordinates are in this crop's pixels.")


@dataclass
class Hit:
    box: tuple[int, int, int, int] | None    # in the input image's pixels; None if not found
    sure: bool = False
    ms: float = 0.0
    cost: float = 0.0
    passes: int = 0
    error: str | None = None
    first: tuple[int, int, int, int] | None = None   # the first look's box, before the zoom (for scoring)
    first_sure: bool = False
    first_ms: float = 0.0


def describe(label: str, role: str = "", context: str = "") -> str:
    s = f'The control named "{label}"'
    if role:
        s += f" (a {role.replace('_', ' ')})"
    if context:
        s += f". The user is about to: {context}"
    return s + "."


class Cascade:
    """Ask the first model; ask the next only when the answer isn't sure."""

    def __init__(self, names=VISION_MODELS, budget: float | None = None):
        self.steps = [Vision(n, budget) for n in names]

    def find(self, img: Image.Image, label: str, role: str = "", context: str = "") -> Hit:
        ms = cost = 0.0
        hit = Hit(None)
        for v in self.steps:
            hit = v.find(img, label, role, context)
            ms, cost = ms + hit.ms, cost + hit.cost
            if hit.sure and (hit.box is not None or hit.error is None):
                break
        hit.ms, hit.cost = ms, cost
        return hit


class Vision:
    def __init__(self, name: str = VISION_MODEL, budget: float | None = None):
        self.p = Planner(name, budget=budget)          # same client, ledger and budget rules

    def find(self, img: Image.Image, label: str, role: str = "", context: str = "",
             zoom: bool = False, max_side: int = MAX_SIDE) -> Hit:
        what = describe(label, role, context)
        jpeg, size, scale = encode(img, max_side)
        first = self._ask(jpeg, size, what, "")
        hit = Hit(None, False, first.ms, first.cost, 1, first.error)
        if first.box is None:
            hit.sure = first.sure
            return hit
        box = _scale_box(first.box, 1 / scale, img.size)
        hit.box, hit.sure = box, first.sure
        hit.first, hit.first_sure, hit.first_ms = box, first.sure, first.ms
        if not zoom:
            return hit
        crop = _around(box, img.size)
        cj, csize, cscale = encode(img.crop(crop), ZOOM_SIDE)
        second = self._ask(cj, csize, what, ZOOM_NOTE)
        hit.ms += second.ms
        hit.cost += second.cost
        hit.passes = 2
        if second.box is None:                        # the close look can't find it: don't trust the first
            hit.sure = False
            return hit
        b = _scale_box(second.box, 1 / cscale, (crop[2] - crop[0], crop[3] - crop[1]))
        hit.box = (b[0] + crop[0], b[1] + crop[1], b[2] + crop[0], b[3] + crop[1])
        hit.sure = first.sure and second.sure
        return hit

    def _ask(self, jpeg: bytes, size: tuple[int, int], what: str, note: str) -> Hit:
        import base64
        from gnomon.brain.planner import spent
        if self.p.budget is not None and spent() >= self.p.budget:
            return Hit(None, error="budget reached")
        cfg = MODELS[self.p.name]
        text = (note + "\n" if note else "") + f"Image size: {size[0]}x{size[1]} pixels.\nFind: {what}"
        req = {"model": cfg["model"], "max_tokens": 200, "system": SYSTEM,
               "messages": [{"role": "user", "content": [
                   {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                "data": base64.b64encode(jpeg).decode()}},
                   {"type": "text", "text": text}]}],
               "output_config": {"effort": cfg.get("effort", "low"),
                                 "format": {"type": "json_schema", "schema": SCHEMA}}}
        if cfg.get("thinking"):
            req["thinking"] = cfg["thinking"]
        api = self.p.client.messages
        if cfg.get("fallbacks"):
            req["fallbacks"], req["betas"] = cfg["fallbacks"], ["server-side-fallback-2026-07-01"]
            api = self.p.client.beta.messages
        t0 = time.perf_counter()
        try:
            msg = api.create(**req)
        except self.p.anthropic.APIError as e:
            return Hit(None, error=repr(e)[:200], ms=round((time.perf_counter() - t0) * 1000))
        ms = round((time.perf_counter() - t0) * 1000)
        res = PlanResult(model=cfg["model"], served_by=getattr(msg, "model", None))
        u = msg.usage
        res.usage = {k: getattr(u, k, 0) or 0 for k in ("input_tokens", "output_tokens",
                                                        "cache_read_input_tokens", "cache_creation_input_tokens")}
        res.cost = round(_cost(res.served_by or cfg["model"], u), 6)
        self.p._log(res, Context(app="", title="", request=f"[locate] {what[:80]}"))
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        try:
            d = json.loads(text)
        except ValueError:
            return Hit(None, error="bad answer", ms=ms, cost=res.cost)
        if not d.get("found"):
            return Hit(None, bool(d.get("sure")), ms, res.cost, 1)
        box = (int(d["x0"]), int(d["y0"]), int(d["x1"]), int(d["y1"]))
        if box[2] < box[0]:
            box = (box[2], box[1], box[0], box[3])
        if box[3] < box[1]:
            box = (box[0], box[3], box[2], box[1])
        return Hit(box, bool(d.get("sure")), ms, res.cost, 1)


def _scale_box(b, k: float, size) -> tuple[int, int, int, int]:
    w, h = size
    return (max(0, min(w, round(b[0] * k))), max(0, min(h, round(b[1] * k))),
            max(0, min(w, round(b[2] * k))), max(0, min(h, round(b[3] * k))))


def _around(box, size) -> tuple[int, int, int, int]:
    """A crop around a box: at least ZOOM_PAD on each side, or twice the box's size."""
    w, h = size
    pad_x = max(ZOOM_PAD, 2 * (box[2] - box[0]))
    pad_y = max(ZOOM_PAD, 2 * (box[3] - box[1]))
    return (max(0, box[0] - pad_x), max(0, box[1] - pad_y), min(w, box[2] + pad_x), min(h, box[3] + pad_y))


def inside(box, point) -> bool:
    return box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]


def centre(box) -> tuple[float, float]:
    return ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
