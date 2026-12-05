"""The vision rung's bookkeeping (locator/seen.py), with the screen and the model faked."""
from PIL import Image

from gnomon.brain.vision import Hit, _around, _scale_box
from gnomon.core.types import AppInfo, Target
from gnomon.locator import seen as seen_mod
from gnomon.locator.seen import MAX_PER_STEP, Seen, SeenBoxes, key_of, sig_diff, signature

APP = AppInfo(exe="FL64.exe", pid=42, hwnd=7)
T = Target(label="Slot 3", role="slot", within="mixer.slots", describe="empty slot 3")


def boxes(monkeypatch, win_rect=(100, 100, 900, 700), cursor=(0, 0), screen_sig=None):
    monkeypatch.setattr(seen_mod.win, "rect_of", lambda h: win_rect)
    monkeypatch.setattr(seen_mod.win, "on_screen", lambda r: True)
    monkeypatch.setattr(seen_mod.win, "cursor", lambda: cursor)
    sb = SeenBoxes(find=None, wake=lambda: None, path=None)
    monkeypatch.setattr(sb, "_grab_sig", lambda rect: screen_sig)
    return sb


def test_signature_matches_itself_and_not_a_different_image():
    a = Image.new("RGB", (40, 20), (200, 200, 200))
    b = Image.new("RGB", (40, 20), (20, 20, 20))
    assert sig_diff(signature(a), signature(a)) == 0
    assert sig_diff(signature(a), signature(b)) > 100


def test_kept_box_is_a_ring_while_its_pixels_match(monkeypatch):
    sig = [100] * 96
    sb = boxes(monkeypatch, screen_sig=sig)
    sb.seen[key_of(APP, T)] = Seen(rel=(10, 20, 60, 40), win_size=(800, 600), sig=sig, sure=True)
    loc = sb.lookup(APP, T, seq=1)
    assert loc.rect == (110, 120, 160, 140) and loc.confidence >= 0.75 and loc.source == "vision"


def test_unsure_answer_is_not_a_ring(monkeypatch):
    sig = [100] * 96
    sb = boxes(monkeypatch, screen_sig=sig)
    sb.seen[key_of(APP, T)] = Seen(rel=(10, 20, 60, 40), win_size=(800, 600), sig=sig, sure=False)
    assert sb.lookup(APP, T, seq=1).confidence < 0.75


def test_changed_pixels_drop_a_kept_box(monkeypatch):
    sb = boxes(monkeypatch, screen_sig=[250] * 96)
    sb.seen[key_of(APP, T)] = Seen(rel=(10, 20, 60, 40), win_size=(800, 600), sig=[10] * 96, sure=True)
    assert sb.lookup(APP, T, seq=1) is None
    assert key_of(APP, T) not in sb.seen


def test_a_resized_window_drops_it(monkeypatch):
    sb = boxes(monkeypatch, win_rect=(100, 100, 1000, 700), screen_sig=[10] * 96)
    sb.seen[key_of(APP, T)] = Seen(rel=(10, 20, 60, 40), win_size=(800, 600), sig=[10] * 96, sure=True)
    assert sb.lookup(APP, T, seq=1) is None


def test_hovering_skips_the_pixel_check(monkeypatch):
    """The button's own hover glow changes its pixels: that mustn't drop the ring."""
    sb = boxes(monkeypatch, cursor=(130, 130), screen_sig=[250] * 96)
    sb.seen[key_of(APP, T)] = Seen(rel=(10, 20, 60, 40), win_size=(800, 600), sig=[10] * 96, sure=True)
    assert sb.lookup(APP, T, seq=1) is not None


def test_a_remembered_box_survives_a_temporary_change(monkeypatch):
    sb = boxes(monkeypatch, screen_sig=[250] * 96)
    k = key_of(APP, T)
    sb.seen[k] = Seen(rel=(10, 20, 60, 40), win_size=(800, 600), sig=[10] * 96, sure=True, confirmed=True)
    assert sb.lookup(APP, T, seq=1) is None
    assert k in sb.seen and k in sb._stale


def test_asks_are_limited_per_step_and_not_repeated_while_one_runs(monkeypatch):
    sb = boxes(monkeypatch)
    sb.find = lambda *a, **k: Hit(None)
    put = []
    monkeypatch.setattr(sb._jobs, "put", put.append)
    sb.want(APP, 1, T, None, current=True)
    sb.want(APP, 1, T, None, current=True)                 # still in flight
    assert len(put) == 1
    for _ in range(MAX_PER_STEP + 2):
        sb._inflight.clear()
        sb.want(APP, 1, T, None, current=True)
    assert len(put) == MAX_PER_STEP


def test_a_rejected_box_is_not_asked_again_in_that_step(monkeypatch):
    sb = boxes(monkeypatch)
    sb.find = lambda *a, **k: Hit(None)
    put = []
    monkeypatch.setattr(sb._jobs, "put", put.append)
    sb.seen[key_of(APP, T)] = Seen(rel=(10, 20, 60, 40), win_size=(800, 600), sig=[10] * 96, sure=True)
    sb.reject(APP, T, seq=3)
    assert key_of(APP, T) not in sb.seen
    sb.want(APP, 3, T, None, current=True)
    assert put == []
    sb.want(APP, 4, T, None, current=True)                 # the next step may ask
    assert len(put) == 1


def test_cells_and_text_are_never_sent_to_vision(monkeypatch):
    sb = boxes(monkeypatch)
    sb.find = lambda *a, **k: Hit(None)
    put = []
    monkeypatch.setattr(sb._jobs, "put", put.append)
    sb.want(APP, 1, Target(label="A1:B7", role="range"), None, current=True)
    assert put == []


def test_box_scaling_and_zoom_crop():
    assert _scale_box((10, 10, 20, 20), 2.0, (100, 100)) == (20, 20, 40, 40)
    assert _scale_box((10, 10, 80, 80), 2.0, (100, 100)) == (20, 20, 100, 100)     # clipped to the image
    c = _around((500, 500, 520, 510), (2000, 1000))
    assert c[0] < 500 and c[2] > 520 and c[2] - c[0] >= 320


def test_hover_only_drops_a_vision_ring_on_clear_evidence(monkeypatch):
    from gnomon.locator import locator as L
    from gnomon.core.types import Location
    loc = L.Locator(post=lambda *a: None, memory=None)
    loc.app = APP
    dropped = []
    loc.seen = type("S", (), {"reject": lambda self, app, t, seq: dropped.append(t.label),
                              "lookup": lambda self, *a: None, "want": lambda self, *a, **k: None,
                              "status": lambda self, *a: ""})()
    loc._req = (5, T)
    loc._last["ring"] = Location((100, 100, 140, 120), "exact", 0.9, "vision")
    monkeypatch.setattr(L.win, "cursor", lambda: (120, 110))
    loc.hovered(T, "Mixer slot 3 - empty", False, None)                 # FL hint bar: never drops
    loc.hovered(T, "Track 2", False, (0, 0, 1000, 800))                 # a big pane: says nothing
    loc.hovered(T, "Slot 3 options", False, (100, 100, 140, 120))       # shares a word
    assert dropped == []
    loc.hovered(T, "Undo", False, (100, 100, 140, 120))                 # a different control
    assert dropped == ["Slot 3"]


# ── anchored to the panel (live, 2026-12-05: a FLEX box kept against FL's main window was
#    drawn off target after the FLEX window moved) ──────────────────────────
def test_a_box_found_in_a_panel_moves_with_the_panel(monkeypatch):
    sig = [10] * 96
    sb = boxes(monkeypatch, screen_sig=sig)
    sb.seen[key_of(APP, T)] = Seen(rel=(10, 20, 60, 40), win_size=(400, 300), sig=sig, sure=True, anchor="panel")
    assert sb.lookup(APP, T, 1, region=(500, 100, 900, 400)).rect == (510, 120, 560, 140)
    assert sb.lookup(APP, T, 1, region=(200, 50, 600, 350)).rect == (210, 70, 260, 90)   # dragged
    assert sb.lookup(APP, T, 1, region=None) is None                                      # closed


def test_a_sure_not_found_clears_a_remembered_box(monkeypatch, tmp_path):
    from gnomon.locator.seen import _Job
    sb = boxes(monkeypatch)
    sb.path = tmp_path / "seen.json"
    k = key_of(APP, T)
    sb.seen[k] = Seen(rel=(10, 20, 60, 40), win_size=(800, 600), sig=[10] * 96, sure=True, confirmed=True)
    sb.find = lambda *a, **kw: Hit(None, sure=True)
    monkeypatch.setattr(seen_mod.win, "pid_of", lambda h: APP.pid)
    monkeypatch.setattr(seen_mod.win, "foreground", lambda: 1)
    import gnomon.brain.capture as cap
    monkeypatch.setattr(cap, "grab", lambda *a, **kw: (Image.new("RGB", (800, 600)), (100, 100, 900, 700), 1.0))
    sb._run(_Job(1, k, T, None, True, APP))
    assert k not in sb.seen


def test_look_ahead_has_its_own_queue_so_the_current_target_never_waits(monkeypatch):
    sb = boxes(monkeypatch)
    sb.find = lambda *a, **k: Hit(None)
    now, ahead = [], []
    monkeypatch.setattr(sb._jobs, "put", now.append)
    monkeypatch.setattr(sb._ahead_jobs, "put", ahead.append)
    sb.want(APP, 1, Target(label="Next", role="button", within="mixer"), None, current=False)
    sb.want(APP, 1, T, None, current=True)
    assert len(now) == 1 and len(ahead) == 1


def test_boxes_saved_before_anchoring_are_not_loaded(tmp_path):
    import json
    p = tmp_path / "seen.json"
    p.write_text(json.dumps({"fl|general midi library|list_item|plugin:FLEX": {
        "rel": [431, 223, 600, 245], "win_size": [1874, 981], "sig": [36] * 96, "sure": True, "t": 1.0,
        "checked": 1.0, "confirmed": True, "source": "vision"}}), encoding="utf-8")
    assert SeenBoxes(find=None, wake=lambda: None, path=p).seen == {}


# ── G (12-05): the card's locating line ─────────────────────────────────────
def test_status_says_searching_then_missed_once_the_tries_are_used(monkeypatch):
    sb = boxes(monkeypatch)
    sb.find = lambda *a, **k: Hit(None)
    monkeypatch.setattr(sb._jobs, "put", lambda job: None)
    assert sb.status(APP, T, 1) == ""                          # not asked yet: nothing to say
    sb.want(APP, 1, T, None, current=True)
    assert sb.status(APP, T, 1) == "searching"                 # in flight
    sb._inflight.clear()
    assert sb.status(APP, T, 1) == "searching"                 # a retry is due
    for _ in range(MAX_PER_STEP):
        sb.want(APP, 1, T, None, current=True)
        sb._inflight.clear()
    assert sb.status(APP, T, 1) == "missed"
    assert sb.status(APP, T, 2) == ""                          # a new step starts clean


def test_status_is_quiet_once_a_box_is_found_and_for_cells(monkeypatch):
    sb = boxes(monkeypatch)
    sb.find = lambda *a, **k: Hit(None)
    monkeypatch.setattr(sb._jobs, "put", lambda job: None)
    sb.want(APP, 1, T, None, current=True)
    sb._inflight.clear()
    sb.seen[key_of(APP, T)] = Seen(rel=(10, 20, 60, 40), win_size=(800, 600), sig=[10] * 96, sure=True)
    assert sb.status(APP, T, 1) == ""
    assert sb.status(APP, Target(label="B2", role="cell"), 1) == ""


def test_the_card_gets_the_locating_line_only_without_a_ring():
    from gnomon.core.types import Change, Location
    from gnomon.engine.engine import Engine
    from gnomon.engine.recipe import parse

    class Stage:
        views = []

        def show(self, v):
            self.views.append(v)
    st = Stage()
    eng = Engine(st, clock=lambda: 100.0)
    eng.on_change(Change(t=100.0, changed={"window.foreground_app": "fl", "menu.open": False}))
    eng.on_start(parse({"id": "p", "app": "fl", "title": "t", "steps": [
        {"id": "plus", "caption": "Click the +", "done_when": "menu.open == True",
         "target": {"label": "+", "role": "button", "within": "channel_rack"}}]}, "test"))
    eng.on_located(eng.step_seq, "searching", "looking")
    v = st.views[-1]
    assert v["looking"] == "searching" and v["looking_for"] == "+" and v["looking_in"] == "the Channel Rack"
    eng.on_located(eng.step_seq - 1, "missed", "looking")            # an old step's news: ignored
    assert st.views[-1]["looking"] == "searching"
    eng.on_located(eng.step_seq, Location(rect=(1, 2, 30, 20), precision="exact", source="vision"), "ring")
    assert st.views[-1]["looking"] == ""                              # the ring is the answer
