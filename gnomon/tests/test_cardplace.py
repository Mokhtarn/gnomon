"""F (12-05): the card stays where the user put it, per app, and remembers being shrunk."""
from gnomon.stage.cardplace import CardPlace


def test_pins_are_per_app_and_survive_a_restart(tmp_path):
    p = tmp_path / "card.json"
    c = CardPlace(p)
    assert c.pin_for("fl") is None and c.mini is False
    c.set_pin("fl", (1200, 80))
    c.set_pin("excel", (40, 600))
    c.set_mini(True)
    c2 = CardPlace(p)
    assert c2.pin_for("fl") == [1200, 80] and c2.pin_for("excel") == [40, 600] and c2.mini is True
    c2.set_pin("fl", None)                                   # double-click: follow the target again
    assert CardPlace(p).pin_for("fl") is None and CardPlace(p).pin_for("excel") == [40, 600]


def test_no_app_or_a_broken_file_is_harmless(tmp_path):
    p = tmp_path / "card.json"
    p.write_text("{not json", encoding="utf-8")
    c = CardPlace(p)
    assert c.pins == {} and c.mini is False
    c.set_pin(None, (1, 2))
    assert c.pins == {}
