"""The user's UI requests of 2026-12-04: the command bar could only be left by typing something,
and a task couldn't be stopped midway. Now Ctrl+Alt+G toggles the bar, Esc is a hotkey while the
bar is open (so it works without focus), a click outside closes it, and Ctrl+Alt+X stops a task."""
from types import SimpleNamespace

import pytest


def test_hotkey_specs_include_esc_and_the_stop_key():
    ri = pytest.importorskip("gnomon.input.rawinput")
    assert ri.parse_hotkey("esc") == (ri.MOD_NOREPEAT, 0x1B)
    assert ri.parse_hotkey("ctrl+alt+x") == (ri.MOD_NOREPEAT | ri.MOD_CONTROL | ri.MOD_ALT, ord("X"))


class FakeBar:
    def __init__(self, open_=False, rect=(100, 100, 800, 184)):
        self.is_open, self.rect, self.dismissed = open_, rect, []

    def dismiss(self, refocus=True):
        self.dismissed.append(refocus)

    def contains(self, x, y):
        l, t, r, b = self.rect
        return self.is_open and l <= x < r and t <= y < b


def harness(bar):
    calls = []
    fake = SimpleNamespace(
        bar=bar, adapters=[], popup=SimpleNamespace(is_open=False, is_active=False), _peek_on=lambda: False,
        ask=lambda: calls.append("ask"),
        stage=SimpleNamespace(call=lambda fn: fn(), owns_cursor=lambda: False),
        _stage_action=lambda action, args: calls.append(action),
        engine=SimpleNamespace(post=lambda *a: calls.append(a)))
    return fake, calls


def test_ctrl_alt_g_opens_the_bar_and_closes_it_when_open():
    app = pytest.importorskip("gnomon.app")
    fake, calls = harness(FakeBar(open_=False))
    app.Gnomon._hotkey(fake, "ask")
    assert calls == ["ask"]
    fake, calls = harness(FakeBar(open_=True))
    app.Gnomon._hotkey(fake, "ask")
    assert calls == [] and fake.bar.dismissed == [True]


def test_esc_closes_the_bar_and_stop_stops_the_task_and_closes_the_bar():
    app = pytest.importorskip("gnomon.app")
    fake, calls = harness(FakeBar(open_=True))
    app.Gnomon._hotkey(fake, "bar_esc")
    assert fake.bar.dismissed == [True]
    fake, calls = harness(FakeBar(open_=True))
    app.Gnomon._hotkey(fake, "stop")
    assert fake.bar.dismissed == [True] and calls == ["stop"]
    fake, calls = harness(FakeBar(open_=False))
    app.Gnomon._hotkey(fake, "stop")
    assert fake.bar.dismissed == [] and calls == ["stop"]


def test_a_click_outside_the_open_bar_closes_it_and_reaches_the_app(monkeypatch):
    app = pytest.importorskip("gnomon.app")
    fake, calls = harness(FakeBar(open_=True))
    monkeypatch.setattr(app.win, "cursor", lambda: (50, 50))
    app.Gnomon._input_action(fake, "mouse:left_down", 1.0)
    assert fake.bar.dismissed == [False]              # no refocus: the click put focus where it wanted
    assert ("input", "mouse:left_down", 1.0) in calls


def test_typing_and_clicks_inside_the_open_bar_are_not_the_apps(monkeypatch):
    app = pytest.importorskip("gnomon.app")
    fake, calls = harness(FakeBar(open_=True))
    monkeypatch.setattr(app.win, "cursor", lambda: (300, 150))
    app.Gnomon._input_action(fake, "mouse:left_down", 1.0)
    app.Gnomon._input_action(fake, "key:0x41", 1.1)
    app.Gnomon._input_action(fake, "mouse:left_up", 1.2)
    assert fake.bar.dismissed == [] and calls == []


def test_typing_and_clicks_in_the_question_popup_are_not_the_apps(monkeypatch):
    app = pytest.importorskip("gnomon.app")
    fake, calls = harness(FakeBar(open_=False))
    fake.popup = SimpleNamespace(is_open=True, is_active=True, contains=lambda x, y: 0 <= x < 100 and 0 <= y < 100)
    monkeypatch.setattr(app.win, "cursor", lambda: (50, 50))
    app.Gnomon._input_action(fake, "key:0x41", 1.0)
    app.Gnomon._input_action(fake, "mouse:left_down", 1.1)
    assert calls == []
    monkeypatch.setattr(app.win, "cursor", lambda: (500, 500))
    fake.popup.is_active = False                     # the user clicked back into the app
    app.Gnomon._input_action(fake, "mouse:left_down", 1.2)
    app.Gnomon._input_action(fake, "key:0x41", 1.3)
    assert calls == [("input", "mouse:left_down", 1.2), ("input", "key:0x41", 1.3)]
