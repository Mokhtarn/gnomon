"""B (12-05): FL's main panels are regions a plan can point inside. Windows as read from FL 2025
on 2026-12-05 (class names), faked here so the test runs anywhere."""
import pytest

from gnomon.adapters.fl import panels
from gnomon.adapters.fl.panels import FlPanelsAdapter
from gnomon.brain.checks import FL_WITHIN
from gnomon.core.types import AppInfo, Target
from gnomon.platform.win import Win

WINDOWS = [
    Win(1, "TFruityLoopsMainForm", "FL Studio 2025", (46, 31, 1545, 816), 0, True),
    Win(2, "TSampleListForm", "Browser", (51, 118, 251, 810), 0, True),
    Win(3, "TStepSeqForm", "Channel rack", (452, 227, 847, 472), 0, True),
    Win(4, "TEventEditForm", "Piano roll - Warm Pad", (300, 150, 1400, 780), 0, True),
    Win(5, "TEventEditForm", "Playlist - Arrangement \ue5a0 Pattern 1", (259, 118, 1539, 810), 0, True),
]


@pytest.fixture
def adapter(monkeypatch):
    monkeypatch.setattr(panels.win, "all_windows", lambda pid, visible_only=True: WINDOWS)
    monkeypatch.setattr(panels.win, "on_screen", lambda r: True)
    a = FlPanelsAdapter()
    a.app = AppInfo(exe="FL64.exe", pid=1, hwnd=1)
    return a


@pytest.mark.parametrize("within,rect", [("channel_rack", (452, 227, 847, 472)), ("browser", (51, 118, 251, 810)),
                                         ("piano_roll", (300, 150, 1400, 780)), ("playlist", (259, 118, 1539, 810))])
def test_each_main_panel_is_a_region(adapter, within, rect):
    loc = adapter.locate(Target(label="+", within=within))
    assert loc is not None and loc.rect == rect and loc.precision == "region"
    assert FL_WITHIN.match(within)


def test_a_closed_panel_has_no_region(adapter, monkeypatch):
    monkeypatch.setattr(panels.win, "all_windows", lambda pid, visible_only=True: WINDOWS[:3])
    assert adapter.locate(Target(label="Draw", within="piano_roll")) is None


def test_the_planner_is_told_about_the_new_panels(adapter):
    text = "\n".join(adapter.pointing())
    assert all(f'within "{p}"' in text for p in ("channel_rack", "piano_roll", "playlist", "browser"))
