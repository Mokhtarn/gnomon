"""Side questions, version 2 (decisions 99-100): the popup's questions go to Sonnet as plain
text, streamed. Offline: a fake streaming client, no key, no apps."""
from types import SimpleNamespace

import pytest

from gnomon.brain import ask as askmod
from gnomon.brain.ask import Asker, MarkerFilter, Turn, plan_text, question_text
from gnomon.brain.context import Context
from gnomon.brain.memory import SessionMemory


# ── the marker filter: SHOW:/GUIDE: never reach the screen ─────────────────
def run(chunks):
    f = MarkerFilter()
    shown = "".join(f.feed(c) for c in chunks) + f.close()
    return shown, f.markers


def test_markers_are_hidden_and_parsed_even_when_split_across_chunks():
    shown, m = run(["Reverb goes on the mixer ", "track so every sound routed there gets it.\nSH",
                    "OW: Insert 1\nGUI", "DE: add reverb to the drums\n"])
    assert shown == "Reverb goes on the mixer track so every sound routed there gets it.\n"
    assert m == {"show": "Insert 1", "guide": "add reverb to the drums"}


def test_text_streams_at_once_unless_the_line_could_still_be_a_marker():
    f = MarkerFilter()
    assert f.feed("Because") == "Because"            # 'B' can't start a marker: shown at once
    assert f.feed(" the") == " the"
    f2 = MarkerFilter()
    assert f2.feed("S") == ""                         # could be SHOW: held back
    assert f2.feed("o the") == "So the"               # no longer could: flushed
    assert f2.close() == ""


def test_a_last_line_without_newline_is_kept_or_hidden_correctly():
    assert run(["It's the wet/dry mix.\nSHOW: Wet"]) == ("It's the wet/dry mix.\n", {"show": "Wet"})
    assert run(["Short answer"])[0] == "Short answer"


# ── what Sonnet is sent ────────────────────────────────────────────────────
def test_plan_text_marks_the_current_step():
    t = plan_text({"request": "add reverb", "steps": [("Open the Mixer", "effects live there"),
                                                       ("Click slot 1", "")], "at": 1, "state": "step"})
    assert "1. Open the Mixer (why: effects live there)  (done)" in t
    assert "2. Click slot 1  <- they are on this step now" in t
    assert plan_text(None) == "No plan is running now."


def test_the_question_carries_facts_plan_thread_and_asks_for_more_when_told():
    ctx = Context(app="fl", title="Project_4", facts={"mixer.selected": 3})
    thread = [Turn(q="what's a send?", a="A route to another track.", done=True), Turn(q="pending")]
    text = question_text(ctx, "why not on the channel?", {"request": "add reverb", "steps": [("A", "")],
                                                            "at": 0, "state": "step"}, thread, more=True)
    assert "mixer.selected = 3" in text and "add reverb" in text
    assert "Q: what's a send?\nA: A route to another track." in text and "pending" not in text
    assert text.index("Their question: why not on the channel?") > text.index("Earlier questions")
    assert "up to 200 words" in text


# ── the call, with a fake streaming client ─────────────────────────────────
class FakeStream:
    def __init__(self, pieces, log):
        self.pieces, self.log = pieces, log

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        for p in self.pieces:
            self.log.append(p)
            yield SimpleNamespace(type="content_block_delta", delta=SimpleNamespace(type="text_delta", text=p))

    def get_final_message(self):
        return SimpleNamespace(model="claude-sonnet-5-5", usage=SimpleNamespace(
            input_tokens=1200, output_tokens=60, cache_read_input_tokens=3000, cache_creation_input_tokens=0))


def fake_asker(pieces, log, logged):
    a = Asker.__new__(Asker)
    a.cfg = askmod.MODELS["sonnet"]
    api = SimpleNamespace(stream=lambda **req: (log.append(("req", req)), FakeStream(pieces, log))[1])
    a.p = SimpleNamespace(budget=None, anthropic=SimpleNamespace(APIError=RuntimeError),
                          client=SimpleNamespace(messages=api, beta=SimpleNamespace(messages=api)),
                          _log=lambda res, ctx: logged.append((res, ctx.request)))
    return a


def test_the_answer_streams_in_pieces_markers_parsed_cost_logged_as_a_question():
    log, logged, got = [], [], []
    a = fake_asker(["It sends ", "a copy of the sound.", "\nSHOW: Send 1\n"], log, logged)
    ans = a.ask(Context(app="fl", title="x"), "what is a send?", on_text=got.append)
    assert got == ["It sends ", "a copy of the sound.", "\n"]
    assert ans.text == "It sends a copy of the sound." and ans.show == "Send 1" and ans.guide == ""
    req = log[0][1]
    assert req["model"] == "claude-sonnet-5-5" and req["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "format" not in req["output_config"]                   # plain text, not the plan's JSON
    assert ans.cost == pytest.approx((1200 * 2 + 60 * 10 + 3000 * 0.10) / 1e6, abs=1e-5)
    assert logged[0][1] == "[question] what is a send?"
    assert "first_shown" in ans.timings_ms


def test_a_cancelled_question_stops_reading_and_logs_nothing_more():
    log, logged, got = [], [], []
    a = fake_asker(["one ", "two ", "three "], log, logged)
    stop = {"now": False}

    def on_text(p):
        got.append(p)
        stop["now"] = True
    ans = a.ask(Context(app="fl", title="x"), "q", on_text=on_text, cancelled=lambda: stop["now"])
    assert ans.cancelled and got == ["one "] and "three " not in log and logged == []


# ── follow-up memory: a popup question is a note, not an episode ───────────
def test_a_popup_question_is_a_note_on_the_last_task_in_that_window():
    t = [0.0]
    m = SessionMemory(clock=lambda: t[0])
    m.begin("fl", 7, "add reverb to the piano", {"mixer.slots_used": 0})
    m.end("finished", {"mixer.slots_used": 1})
    t[0] = 30
    m.note("fl", 7, "why not put it on the channel?", "Then only that channel would get it.")
    assert len(m.episodes) == 1
    text = m.for_request("fl", 7)
    assert "asked in the question popup: 'why not put it on the channel?'" in text
    assert "Then only that channel would get it." in text


def test_a_question_before_any_task_is_kept_as_a_question_only_entry_and_never_opens_a_task():
    m = SessionMemory(clock=lambda: 5.0)
    m.note("excel", 1, "what does $B$2 mean?", "An absolute reference.")
    assert m.current is None and m.episodes[0].outcome.startswith("a question in the popup")
    assert "An absolute reference." in m.for_request("excel", 1)
    assert m.for_request("excel", 2) == ""                       # another window: nothing


def test_a_note_during_a_running_task_leaves_it_running_and_shows_once_it_ends():
    m = SessionMemory(clock=lambda: 1.0)
    m.begin("excel", 1, "make a chart", {})
    m.note("excel", 1, "why a column chart?", "It compares categories.")
    assert m.current is not None and m.current.notes
    m.begin("excel", 1, "now make it red", {})
    assert "why a column chart?" in m.for_request("excel", 1)


# ── the app: a question never touches the engine; a closed popup drops its answer ──
class SyncThread:
    def __init__(self, target=None, args=(), **kw):
        self.target, self.args = target, args

    def start(self):
        self.target(*self.args)


def app_harness(monkeypatch, answer):
    app = pytest.importorskip("gnomon.app")
    monkeypatch.setattr(app, "threading", SimpleNamespace(Thread=SyncThread, Lock=app.threading.Lock))
    monkeypatch.setattr(app, "capture", lambda *a, **k: None)
    monkeypatch.setattr(app, "gather", lambda *a, **k: Context(app="fl", title="t"))
    posted, live, turns, records = [], [], [], []
    fake = SimpleNamespace(
        _q_seq=0, _turns=[], _q_app=("fl", 7), _brain_error=None, adapters=[],
        popup=SimpleNamespace(set_live=live.append, set_turns=turns.append),
        stage=SimpleNamespace(set_extras=lambda **kw: None),
        engine=SimpleNamespace(state={"view.focused": "Mixer"}, post=lambda *a: posted.append(a)),
        followups=SessionMemory(), _connect=lambda key, hwnd: True, _recipes_for=lambda key: [],
        _record=lambda kind, **d: records.append(kind), _plan_snapshot=lambda: None,
        _app_label=lambda key, hwnd: "FL Studio")
    fake.asker = SimpleNamespace(ask=answer(fake))
    return app, fake, posted, live, turns


def test_a_popup_question_is_answered_without_touching_the_engine(monkeypatch):
    def answer(fake):
        def ask(ctx, q, plan, thread, more, on_text, cancelled):
            on_text("Because ")
            on_text("sends share one reverb.")
            return askmod.Answer(text="Because sends share one reverb.", show="Send 1")
        return ask
    app, fake, posted, live, turns = app_harness(monkeypatch, answer)
    app.Gnomon._ask_question(fake, "why a send?")
    assert posted == []                                          # the running task is never touched
    assert live[1]["a"] == "Because " and live[-1] == {}
    assert fake._turns[0].a == "Because sends share one reverb." and fake._turns[0].show == "Send 1"
    assert "why a send?" in fake.followups.for_request("fl", 7)


def test_closing_the_popup_meanwhile_drops_the_answer(monkeypatch):
    def answer(fake):
        def ask(ctx, q, plan, thread, more, on_text, cancelled):
            fake._q_seq += 1                                     # the popup closed while streaming
            on_text("late words")
            assert cancelled()
            return askmod.Answer(text="late words", cancelled=True)
        return ask
    app, fake, posted, live, turns = app_harness(monkeypatch, answer)
    app.Gnomon._ask_question(fake, "q")
    assert fake._turns == [] and turns == [] and all(not l.get("a") for l in live)


# ── the Screen toggle (decision 103): a screenshot only when the user attaches one ──
def test_without_screen_the_question_says_no_screenshot_came_and_with_one_it_doesnt():
    ctx = Context(app="excel", title="t", facts={"selection.range": "A1"})
    assert "No screenshot with this question" in question_text(ctx, "q", None, [], False)
    ctx.image = b"jpeg"
    assert "No screenshot" not in question_text(ctx, "q", None, [], False)


def test_the_app_captures_the_screen_only_when_screen_was_on(monkeypatch):
    def answer(fake):
        return lambda ctx, q, plan, thread, more, on_text, cancelled: askmod.Answer(text="ok")
    app, fake, posted, live, turns = app_harness(monkeypatch, answer)
    shots = []
    monkeypatch.setattr(app, "capture", lambda *a, **k: shots.append(a) or "SHOT")
    seen = []
    monkeypatch.setattr(app, "gather", lambda *a, **k: seen.append(k.get("shot")) or Context(app="fl", title="t"))
    app.Gnomon._ask_question(fake, "what's this knob?")
    app.Gnomon._ask_question(fake, "and now?", shot=True)
    assert len(shots) == 1 and seen == [None, "SHOT"]
    assert [t.shot for t in fake._turns] == [False, True]
    assert live[0]["shot"] is False and live[2]["shot"] is True
