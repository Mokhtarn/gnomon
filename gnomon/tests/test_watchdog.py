"""A stuck adapter is replaced (decision 96). Live, 2026-12-04: Excel's facts froze for 14
minutes while Excel answered a fresh connection at once; the step could never advance."""
import threading
from types import SimpleNamespace

import pytest

from gnomon.core.types import STALL_S, BaseAdapter, Health, now


class Fake(BaseAdapter):
    name = "office.excel"
    up = True

    def __init__(self):
        super().__init__()
        self.stopped = False
        self.reads = None

    def start(self, app):
        self._tick = now()
        self._state = {"sheet.name": "Sales"}
        return Health() if Fake.up else Health("down", "no Excel")

    def stop(self):
        self.stopped = True

    def snapshot(self):
        return dict(self._state)

    def set_reads(self, reads):
        self.reads = reads


def test_an_adapter_is_stalled_only_when_its_loop_stops_turning():
    a = Fake()
    assert not a.stalled()                            # never started a loop
    a._tick = now()
    assert not a.stalled()
    a._tick = now() - STALL_S - 0.1
    assert a.stalled()


def harness(old):
    posted, records = [], []
    fake = SimpleNamespace(
        _connecting=threading.Lock(), app=SimpleNamespace(key="excel"), adapters=[old, "uia"],
        _reads_parsed=["read.b8"], _record=lambda kind, **d: records.append((kind, d)),
        engine=SimpleNamespace(post=lambda *a: posted.append(a)),
        locator=SimpleNamespace(set_app=lambda app, adapters: posted.append(("set_app", list(adapters)))))
    return fake, posted, records


def test_a_stalled_adapter_is_swapped_for_a_fresh_one_with_the_plans_reads_and_a_snapshot():
    app = pytest.importorskip("gnomon.app")
    old = Fake()
    old._tick = now() - 10
    fake, posted, records = harness(old)
    Fake.up = True
    app.Gnomon._replace(fake, old)
    new = fake.adapters[0]
    assert new is not old and isinstance(new, Fake) and fake.adapters[1] == "uia"
    assert new.reads == ["read.b8"]
    assert any(p[0] == "change" and p[1].changed == {"sheet.name": "Sales"} for p in posted)
    assert records[0][0] == "adapter_stalled"
    for _ in range(100):                              # stopped in the background (its join can wait)
        if old.stopped:
            break
        threading.Event().wait(0.01)
    assert old.stopped


def test_if_the_fresh_one_cant_start_the_old_one_stays_for_the_next_try():
    app = pytest.importorskip("gnomon.app")
    old = Fake()
    old._tick = now() - 10
    fake, posted, records = harness(old)
    Fake.up = False
    try:
        app.Gnomon._replace(fake, old)
    finally:
        Fake.up = True
    assert fake.adapters[0] is old and not posted
