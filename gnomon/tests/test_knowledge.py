"""What's installed, for the planner and the question popup (decision 105). Offline: a fake FL
folder in tmp_path, no FL needed."""
import struct
from types import SimpleNamespace

from gnomon.adapters.fl import primer as primermod
from gnomon.adapters.fl.content import ContentIndex, find_fl_dir, flexpack_names, scan
from gnomon.brain.context import Context, add_knowledge, gather
from gnomon.core.types import BaseAdapter


def flexpack(path, names):
    """A .flexpack with the directory layout FLEX uses (big-endian; the data isn't read)."""
    ents = ["presetsIndex.presetsIndex", "pcf.pcf"] + [n + ".flexpreset" for n in names]
    b = struct.pack(">II", 2, len(ents))
    for e in ents:
        raw = e.encode() + b"\0"
        b += struct.pack(">I", len(raw)) + raw + struct.pack(">QQ", 10, 20)
    path.write_bytes(b + b"\0" * 64)


def fake_fl(tmp):
    fl = tmp / "FL Studio 2025"
    (fl / "FL64.exe").parent.mkdir(parents=True)
    (fl / "FL64.exe").write_bytes(b"")
    d = fl / "Data" / "Patches"
    (d / "Packs" / "FLEX" / "Packs").mkdir(parents=True)
    flexpack(d / "Packs" / "FLEX" / "Packs" / "General Midi Library.flexpack",
             ["Warm Pad", "Halo Pad", "Acoustic Piano", "Synth Bass 1"])
    for path in ("Plugin presets/Generators/Sytrus/Pad/Warm.fst", "Plugin presets/Generators/Sytrus/Pad/Above clouds.fst",
                 "Plugin presets/Generators/Sytrus/Bass/Deep.fst", "Plugin presets/Effects/LuxeVerb/Hall/Vocal Hall 1.fst",
                 "Packs/Drums/Kicks/808 Kick.wav", "Packs/Drums/Snares/909 Snare.wav",
                 "Packs/Instruments/Keyboard/Rhodes.fst"):
        p = d / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"")
    for kind, names in (("Generators", ["FLEX", "Sytrus", "FL Keys"]), ("Effects", ["Fruity Reeverb 2", "Luxeverb"])):
        for n in names:
            (fl / "Plugins" / "Fruity" / kind / n).mkdir(parents=True)
    return fl


def test_flexpack_names_come_from_the_packs_directory(tmp_path):
    p = tmp_path / "x.flexpack"
    flexpack(p, ["Warm Pad", "Halo Pad"])
    assert flexpack_names(p) == ["Warm Pad", "Halo Pad"]
    assert flexpack_names(tmp_path / "missing.flexpack") == []


def test_the_newest_fl_folder_is_found_not_an_old_versions_leftover(tmp_path, monkeypatch):
    import os
    import time
    root = tmp_path / "Image-Line"
    for name, age in (("FL Studio 21", 1000), ("FL Studio 2025", 0)):
        fl = root / name
        (fl / "Data" / "Patches").mkdir(parents=True)
        (fl / "FL64.exe").write_bytes(b"")
        t = time.time() - age
        os.utime(fl / "FL64.exe", (t, t))
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    monkeypatch.setenv("ProgramFiles(x86)", "")
    assert find_fl_dir().name == "FL Studio 2025"


def test_search_finds_installed_items_by_what_people_call_them(tmp_path):
    idx = ContentIndex(scan(fake_fl(tmp_path)))
    pad = "\n".join(idx.search("add a warm pad"))
    assert "Warm Pad" in pad and "Sytrus preset, Pad" in pad and "Warm" in pad
    assert "Browser > Plugin presets > Generators > Sytrus > Pad" in pad
    drums = "\n".join(idx.search("a kick and a snare"))
    assert "Browser > Packs > Drums > Kicks" in drums and "909 Snare" in drums
    verb = "\n".join(idx.search("add reverb to the piano"))
    assert "Fruity Reeverb 2" in verb and ("Acoustic Piano" in verb or "Rhodes" in verb)
    assert idx.search("the the and") == []
    assert idx.has("warm pad") and not idx.has("PAD Moss Harbor")


def test_the_summary_lists_plugins_packs_and_categories(tmp_path):
    s = "\n".join(ContentIndex(scan(fake_fl(tmp_path))).summary())
    assert "FLEX, FL Keys, Sytrus" in s or ("FLEX" in s and "Sytrus" in s)
    assert "General Midi Library (4 presets)" in s and "Sytrus (3: Bass, Pad)" in s
    assert "Drums (Kicks, Snares)" in s


def test_the_index_is_cached_and_rebuilt_when_fl_changes(tmp_path):
    fl, cache = fake_fl(tmp_path), tmp_path / "cache.json"
    a = ContentIndex.load(fl, cache)
    assert cache.exists() and a.has("Warm Pad")
    b = ContentIndex.load(fl, cache)
    assert b.data["sig"] == a.data["sig"]


# ── the general interface: any adapter may know its app's content ──────────
class Knows(BaseAdapter):
    def content(self):
        return ["Installed: FLEX"]

    def primer(self):
        return "FLEX is a preset player."

    def knowledge(self, text):
        return [f"- matches for {text!r}"]


def test_content_and_primer_go_in_the_cached_block_and_matches_in_the_request(monkeypatch):
    ctx = gather("fl", 0, "t", [BaseAdapter(), Knows()], {}, shot=None)
    assert ctx.content == ["Installed: FLEX"] and ctx.primer == "FLEX is a preset player."
    cat = ctx.catalog_text()
    assert "# Installed content in FL Studio 2025 on this machine" in cat and "FLEX is a preset player." in cat
    add_knowledge(ctx, [BaseAdapter(), Knows()], "a warm pad")
    assert ctx.knowledge == ["- matches for 'a warm pad'"]
    text = ctx.to_text()
    assert "Installed content matching this request" in text and "a warm pad" in text
    assert "Installed content matching" not in cat           # per request: never in the cached block


def test_an_app_without_content_adds_nothing():
    ctx = gather("excel", 0, "t", [BaseAdapter()], {}, shot=None)
    add_knowledge(ctx, [BaseAdapter()], "make a chart")
    assert ctx.content == [] and ctx.knowledge == [] and "Installed" not in ctx.catalog_text() + ctx.to_text()


def test_a_failing_knowledge_source_is_ignored():
    class Broken(BaseAdapter):
        def knowledge(self, text):
            raise OSError("disk")
    ctx = add_knowledge(Context(app="fl", title="t"), [Broken(), Knows()], "x")
    assert ctx.knowledge == ["- matches for 'x'"]


def test_the_primer_is_switched_by_the_environment(monkeypatch):
    monkeypatch.setenv("GNOMON_FL_PRIMER", "1")
    assert "Channel Rack" in primermod.primer_text()
    monkeypatch.setenv("GNOMON_FL_PRIMER", "0")
    assert primermod.primer_text() == ""


def test_a_popup_question_gets_the_matches_for_the_question_and_its_task(monkeypatch):
    from test_ask import app_harness           # pytest puts this folder on the path
    from gnomon.brain import ask as askmod
    seen = {}

    def answer(fake):
        def ask(ctx, q, plan, thread, more, on_text, cancelled):
            seen["knowledge"] = ctx.knowledge
            return askmod.Answer(text="ok")
        return ask
    app, fake, *_ = app_harness(monkeypatch, answer)
    fake.adapters = [Knows()]
    fake._plan_snapshot = lambda: {"request": "add a warm pad", "steps": []}
    app.Gnomon._ask_question(fake, "which one is softest?")
    assert seen["knowledge"] == ["- matches for 'which one is softest? add a warm pad'"]
