import pytest

from gnomon.engine.conditions import Condition, ConditionError, Context


def ev(src, state, baseline=None, params=None):
    return Condition(src)(Context(state, baseline, params))


def test_keys_params_and_comparisons():
    s = {"mixer.selected": 1, "view.visible": ["mixer", "playlist"]}
    assert ev("mixer.selected == $t", s, params={"t": 1})
    assert not ev("mixer.selected == $t", s, params={"t": 3})
    assert ev('"mixer" in view.visible', s)
    assert ev('"Mixer" in view.visible', s)                 # list membership ignores case
    assert ev('"piano_roll" not in view.visible', s)
    assert not ev('"x" not in nothing.here', s)              # missing key: never true
    assert ev("mixer.selected >= 1 and mixer.selected < 2", s)


def test_missing_keys_are_false_not_errors():
    assert not ev("a.b == 1", {})
    assert not ev("a.b > 1", {})
    assert ev("a.b != 1", {})
    assert not ev("contains(a.b, 'x')", {})


def test_key_functions_use_the_baseline():
    c = "grows(sheet.charts)"
    assert ev(c, {"sheet.charts": 1}, {"sheet.charts": 0})
    assert not ev(c, {"sheet.charts": 1}, {"sheet.charts": 1})
    assert ev(c, {"sheet.charts": 1}, {})
    wet = 'changed(k("plugin.param.Wet level"))'
    assert ev(wet, {"plugin.param.Wet level": 0.3}, {"plugin.param.Wet level": 0.4})
    assert not ev(wet, {"plugin.param.Wet level": 0.4}, {"plugin.param.Wet level": 0.4})
    assert not ev(wet, {"plugin.param.Wet level": 0.4}, {})      # appearing is not changing
    assert Condition(wet).keys == {"plugin.param.Wet level"}
    assert ev("grows(mixer.slots_used)", {"mixer.slots_used": ["a"]}, {"mixer.slots_used": []})


def test_value_functions():
    s = {"mixer.slots": ["Fruity Reeverb 2", None], "hover.label": "Effect slot 1"}
    assert ev('contains(mixer.slots, "fruity reeverb 2")', s)
    assert ev('matches(hover.label, "^effect slot")', s)
    assert ev("between(x, 0.1, 0.5)", {"x": 0.3})
    assert ev("mixer.slots[0] == 'Fruity Reeverb 2'", s)


def test_keys_are_collected():
    c = Condition('contains(mixer.slots, "R") and mixer.selected == $t')
    assert c.keys == {"mixer.slots", "mixer.selected"} and c.params == {"t"}


@pytest.mark.parametrize("bad", ["__import__('os')", "a.b.__class__()", "open('x')", "a if b else c",
                                 "lambda: 1", "x ==", "changed('literal')"])
def test_rejects_anything_else(bad):
    with pytest.raises(ConditionError):
        Condition(bad)
