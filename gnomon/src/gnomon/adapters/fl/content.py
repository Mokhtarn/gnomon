"""What's installed in FL Studio on this machine, for the planner and the question popup
(decision 105): the stock sounds, presets and plugins, read from FL's own folders.

Why: the planner knows FL in general but not what this machine has. Asked for "a warm pad", it
made up preset names (live run 2026-12-04). With this index it names only things that exist.

Two parts, through the adapters' general knowledge interface (core/types.py):
  content()        a short summary (plugins, FLEX packs, preset categories, sample folders).
                   Static, so it goes in the cached fact-list block.
  knowledge(text)  the installed items that match a request or question ("warm pad" ->
                   FLEX's "Warm Pad", Sytrus's Pad presets...), with where FL shows them.
                   Per request, local, a few milliseconds.

Sources (all stock, read-only):
  <FL>/Data/Patches/Packs/FLEX/Packs/*.flexpack   installed FLEX packs: preset names from the
                                                  pack's directory (the presets themselves are
                                                  encrypted). The lists in Documents\\Image-Line\\
                                                  FLEX\\Packs\\*.preset are FLEX's *catalogue*,
                                                  mostly packs that aren't downloaded: not used.
  <FL>/Data/Patches/Plugin presets/<Generators|Effects>/<plugin>/<category>/*.fst
  <FL>/Data/Patches/Packs/<folder>/...            samples (Browser > Packs)
  <FL>/Plugins/Fruity/<Generators|Effects>/*      the plugins themselves

The scan takes about a second; the result is cached in %LOCALAPPDATA%\\Gnomon\\fl_content.json
and rebuilt when a source folder's timestamp changes.
"""
from __future__ import annotations

import glob
import json
import os
import re
import struct
import threading
from pathlib import Path

from gnomon.core.types import AppInfo, BaseAdapter, Capabilities, Health

CACHE = Path(os.environ.get("LOCALAPPDATA", ".")) / "Gnomon" / "fl_content.json"
VERSION = 2
SAMPLE_EXT = {".wav", ".wv", ".mp3", ".ogg", ".flac", ".aif", ".aiff"}
MAX_LINES = 10            # knowledge(): groups listed per request
MAX_NAMES = 10            # names per group

# FLEX's own type tags (FLEX/typetags.txt) and the short prefixes pack authors put in names
TAGS = {"PAD": "pad", "BAS": "bass", "BSS": "bass", "808": "bass", "KEY": "keys", "SYN": "synth",
        "LED": "lead", "PLK": "pluck", "BEL": "bell", "GTR": "guitar", "BRS": "brass", "STR": "strings",
        "ARP": "arp", "SEQ": "arp", "DRM": "drums", "KIT": "drums", "SFX": "fx", "FX": "fx", "ATM": "pad",
        "VOX": "vocal", "ORG": "organ", "WND": "wind", "CHD": "chord", "HIT": "fx"}

# words people use -> the words FL's names and folders use (one concept per entry)
CONCEPTS = {
    "pad": ["pad", "pads", "atmosphere", "atmospheres", "atmospheric", "atm", "ambient", "drone"],
    "piano": ["piano", "pianos", "grand", "keys", "keyboard", "keyboards", "rhodes", "electric piano", "ep"],
    "bass": ["bass", "basses", "bas", "bss", "808", "sub"],
    "drums": ["drum", "drums", "kit", "kits", "drm", "beat"],
    "kick": ["kick", "kicks", "bassdrum", "bass drum", "bd"],
    "snare": ["snare", "snares", "rim", "rims"],
    "hat": ["hat", "hats", "hihat", "hihats", "hi hat", "hi hats", "hi-hat"],
    "clap": ["clap", "claps"],
    "perc": ["percussion", "percussions", "perc", "prc", "shaker", "shakers", "tom", "toms", "conga"],
    "cymbal": ["cymbal", "cymbals", "crash", "ride"],
    "lead": ["lead", "leads", "led"],
    "pluck": ["pluck", "plucks", "plucked", "plk", "synpluck"],
    "keys": ["keys", "key", "keyboard", "keyboards", "clav", "organ", "rhodes", "electric"],
    "synth": ["synth", "synths", "synthesizer", "syn"],
    "strings": ["string", "strings", "str", "orchestral", "violin", "cello", "orchestra"],
    "brass": ["brass", "brs", "horn", "horns", "trumpet", "brasses"],
    "wind": ["wind", "winds", "wnd", "flute", "woodwind", "sax"],
    "bell": ["bell", "bells", "bel", "chime"],
    "guitar": ["guitar", "guitars", "gtr", "strat"],
    "vocal": ["vocal", "vocals", "vox", "voice", "choir", "ahh", "ooh"],
    "fx": ["fx", "sfx", "riser", "risers", "sound fx", "effect", "noise"],
    "arp": ["arp", "arps", "arpeggio", "arpeggios", "sequence", "seq"],
    "loop": ["loop", "loops"],
    "chord": ["chord", "chords", "chd"],
    "lofi": ["lofi", "lo-fi", "lo fi", "chill", "dusty", "tape", "vinyl", "vintage"],
    "reverb": ["reverb", "reeverb", "luxeverb", "verb", "convolver", "hall", "room"],
    "delay": ["delay", "echo"],
    "eq": ["eq", "equalizer", "equo", "parametric"],
    "compress": ["compress", "compressor", "compression", "comp", "limiter", "maximus", "squeeze"],
    "filter": ["filter", "philter", "lowpass", "low pass", "highpass", "high pass", "lp", "hp"],
    "distort": ["distortion", "distort", "distructor", "overdrive", "waveshaper", "dist", "saturation",
                "saturate", "soft clipper", "hardcore"],
    "chorus": ["chorus", "flanger", "phaser", "flangus", "wide", "stereo"],
}
STOP = {"a", "an", "the", "to", "and", "or", "of", "in", "on", "for", "with", "my", "me", "i", "it", "this",
        "that", "add", "make", "put", "some", "sound", "sounds", "like", "want", "use", "new", "track",
        "channel", "how", "do", "can", "what", "is", "a", "please", "get", "song", "beat", "nice", "good"}

_WORD = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)*")


def find_fl_dir(exe: str = "") -> Path | None:
    """FL's install folder: from the running FL64.exe when known, else the usual places."""
    if exe:
        p = Path(exe).parent
        if (p / "Data" / "Patches").is_dir():
            return p
    found = []
    for root in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")):
        if not root:
            continue
        for d in glob.glob(os.path.join(root, "Image-Line", "FL Studio*")):
            exe_path = Path(d) / "FL64.exe"
            if exe_path.is_file() and (Path(d) / "Data" / "Patches").is_dir():
                found.append((exe_path.stat().st_mtime, Path(d)))
    # the newest FL (an older version's leftover folder may still be there: "FL Studio 21")
    return max(found)[1] if found else None


def flexpack_names(path: Path) -> list[str]:
    """The preset names in an installed .flexpack: its directory is plain (big-endian
    version, count, then per entry: name length, name, size, offset); the data is encrypted."""
    try:
        with open(path, "rb") as f:
            head = f.read(1 << 20)
        _ver, n = struct.unpack(">II", head[:8])
        i, out = 8, []
        for _ in range(min(n, 20000)):
            (ln,) = struct.unpack(">I", head[i:i + 4])
            name = head[i + 4:i + 4 + ln].rstrip(b"\0").decode("utf-8", "replace")
            i += 4 + ln + 16
            if name.endswith(".flexpreset"):
                out.append(name[:-len(".flexpreset")])
        return out
    except (OSError, struct.error):
        return []


def _stem(name: str) -> str:
    return os.path.splitext(name)[0]


def _sources(fl: Path) -> list[Path]:
    d = fl / "Data" / "Patches"
    return [d / "Packs", d / "Packs" / "FLEX" / "Packs", d / "Plugin presets" / "Generators",
            d / "Plugin presets" / "Effects", fl / "Plugins" / "Fruity" / "Generators",
            fl / "Plugins" / "Fruity" / "Effects"]


def _signature(fl: Path) -> str:
    parts = []
    for s in _sources(fl):
        try:
            parts.append(f"{s.name}:{int(s.stat().st_mtime)}")
        except OSError:
            parts.append(f"{s.name}:-")
    return f"v{VERSION}|{fl}|" + "|".join(parts)


def scan(fl: Path) -> dict:
    """Walk FL's folders once. Groups: {kind, label, where, names, tags}."""
    d = fl / "Data" / "Patches"
    groups: list[dict] = []
    plugins = {}
    for kind in ("Generators", "Effects"):
        folder = fl / "Plugins" / "Fruity" / kind
        names = sorted(p.name for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []
        plugins[kind.lower()] = [n for n in names if n not in ("Fruity Wrapper", "Control Surface")]
    groups.append({"kind": "plugin", "label": "instrument plugin (Channel Rack: + / Add)", "where": "",
                   "names": plugins["generators"], "tags": ["instrument", "synth", "plugin"]})
    groups.append({"kind": "plugin", "label": "effect plugin (a Mixer insert slot's menu)", "where": "",
                   "names": plugins["effects"], "tags": ["effect", "plugin"]})
    # FLEX: the installed packs only
    flex = {}
    for p in sorted((d / "Packs" / "FLEX" / "Packs").glob("*.flexpack")):
        names = flexpack_names(p)
        if names:
            flex[p.stem] = len(names)
            groups.append({"kind": "flex", "label": f'FLEX preset, pack "{p.stem}"',
                           "where": "in FLEX's preset browser", "names": names, "tags": ["flex", "preset"]})
    # plugin presets, by plugin and category folder
    presets = {}
    for kind in ("Generators", "Effects"):
        root = d / "Plugin presets" / kind
        if not root.is_dir():
            continue
        for plug in sorted(p for p in root.iterdir() if p.is_dir()):
            cats = {}
            for dirpath, _dirs, files in os.walk(plug):
                fst = sorted(_stem(f) for f in files if f.lower().endswith(".fst"))
                if not fst:
                    continue
                rel = Path(dirpath).relative_to(plug)
                cat = " > ".join(rel.parts) if rel.parts else ""
                cats[cat] = len(fst)
                where = f"Browser > Plugin presets > {kind} > {plug.name}" + (f" > {cat}" if cat else "")
                groups.append({"kind": "preset", "where": where,
                               "label": f"{plug.name} preset" + (f", {cat}" if cat else ""),
                               "names": fst, "tags": [plug.name.lower(), *[c.lower() for c in rel.parts],
                                                      "preset", kind.lower()[:-1]]})
            if cats:
                presets.setdefault(kind.lower(), {})[plug.name] = cats
    # samples: Browser > Packs
    samples = {}
    packs = d / "Packs"
    if packs.is_dir():
        for top in sorted(p for p in packs.iterdir() if p.is_dir() and p.name != "FLEX"):
            for dirpath, dirs, files in os.walk(top):
                dirs.sort()                       # same order on every OS (Linux lists folders unsorted)
                snd = sorted(_stem(f) for f in files if os.path.splitext(f)[1].lower() in SAMPLE_EXT)
                fst = sorted(_stem(f) for f in files if f.lower().endswith(".fst"))
                rel = Path(dirpath).relative_to(packs)
                where = "Browser > Packs > " + " > ".join(rel.parts)
                if snd:
                    samples[" > ".join(rel.parts)] = len(snd)
                    groups.append({"kind": "sample", "where": where, "label": "sample",
                                   "names": snd, "tags": [p.lower() for p in rel.parts] + ["sample"]})
                if fst:
                    groups.append({"kind": "instrument", "where": where,
                                   "label": "instrument preset (drag it onto the Channel Rack)",
                                   "names": fst, "tags": [p.lower() for p in rel.parts] + ["instrument"]})
    return {"version": VERSION, "fl": str(fl), "plugins": plugins, "flex": flex, "presets": presets,
            "samples": samples, "groups": groups}


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower().replace("_", " "))


def _concepts(text: str) -> set[str]:
    """The concepts a text mentions ("warm pads" -> {pad}; plus FLEX tags like "PAD Moss")."""
    low = " " + " ".join(_words(text)) + " "
    found = {c for c, ws in CONCEPTS.items() if any(f" {w} " in low for w in ws)}
    first = text.split(" ", 1)[0]
    if first in TAGS:
        found.add(TAGS[first])
    return found


class ContentIndex:
    def __init__(self, data: dict):
        self.data = data
        self.groups = data.get("groups", [])
        # per group: its own concepts (folder, category, plugin), and each name's concepts and words
        self._g = []
        for g in self.groups:
            gc = _concepts(" ".join(g["tags"]) + " " + g["label"]) if g["kind"] != "plugin" else set()
            items = [(n, _concepts(n), set(_words(n))) for n in g["names"]]
            self._g.append((gc, items))

    # ── building ──────────────────────────────────────────────────────────
    @classmethod
    def load(cls, fl: Path | None = None, cache: Path = CACHE, exe: str = "") -> "ContentIndex | None":
        fl = fl or find_fl_dir(exe)
        if fl is None:
            return None
        sig = _signature(fl)
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("sig") == sig:
                return cls(data)
        except (OSError, ValueError):
            pass
        data = scan(fl)
        data["sig"] = sig
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
        return cls(data)

    # ── the static summary (cached block) ─────────────────────────────────
    def summary(self) -> list[str]:
        d = self.data
        out = ["Instrument plugins (Channel Rack, + / Add): " + ", ".join(d["plugins"].get("generators", [])),
               "Effect plugins (a Mixer insert slot's menu): " + ", ".join(d["plugins"].get("effects", []))]
        if d.get("flex"):
            out.append("FLEX packs installed (FLEX is free in every edition; its preset browser lists them): "
                       + ", ".join(f"{k} ({v} presets)" for k, v in d["flex"].items())
                       + ". Other packs FLEX shows must be downloaded first.")
        for kind, plugs in d.get("presets", {}).items():
            parts = []
            for plug, cats in plugs.items():
                named = [c for c in cats if c and not c.startswith("X ")]
                total = sum(cats.values())
                parts.append(f"{plug} ({total}" + (": " + ", ".join(named[:16]) if named else "") + ")")
            out.append(f"{kind.capitalize()[:-1]} presets (Browser > Plugin presets > {kind.capitalize()}, or the "
                       f"plugin's own preset arrows), by category: " + "; ".join(parts))
        if d.get("samples"):
            tops: dict[str, list[str]] = {}
            for path, n in d["samples"].items():
                parts = path.split(" > ")
                tops.setdefault(parts[0], [])
                if len(parts) > 1 and parts[1] not in tops[parts[0]]:
                    tops[parts[0]].append(parts[1])
            out.append("Samples (Browser > Packs; drag one onto the Channel Rack or Playlist): "
                       + "; ".join(f"{t}" + (f" ({', '.join(s[:12])})" if s else "") for t, s in tops.items()))
        out.append("Some plugins may open in demo mode, depending on the FL edition. Name presets, samples and "
                   "plugins only from these lists, the matches sent with a request, or the screen.")
        return out

    # ── per request ───────────────────────────────────────────────────────
    def search(self, text: str, max_lines: int = MAX_LINES, max_names: int = MAX_NAMES) -> list[str]:
        """The installed items matching what the text asks for. Each thing asked for (a concept
        like "pad" or "reverb", or a plain word like "warm") gets its best groups in turn, so
        "reverb on the piano" lists reverbs as well as pianos."""
        want = _concepts(text)
        covered = {w for c in want for w in CONCEPTS[c]}
        words = {w for w in _words(text) if w not in STOP and len(w) > 2 and w not in covered}
        if not want and not words:
            return []
        terms = sorted(want) + sorted(words)
        by_term: dict[str, list] = {t: [] for t in terms}
        found = {}
        for gi, (g, (gc, items)) in enumerate(zip(self.groups, self._g)):
            g_hit = want & gc
            hits = []
            for n, nc, nw in items:
                c = want & (nc | gc)
                w = words & nw
                own = (want & nc) | w                   # what the name itself says, not only its folder
                if c or w:
                    hits.append((len(c) + len(w) + 0.5 * len(own), n, c | w))
            if not hits:
                continue
            hits.sort(key=lambda h: (-h[0], h[1]))
            # a matching folder (category) counts; whole plugin lists only match by name
            score = hits[0][0] + 0.3 * len(g_hit) + {"plugin": 0.6, "flex": 0.3, "instrument": 0.25, "sample": 0.15,
                                                       "preset": 0.1}.get(g["kind"], 0)
            found[gi] = (score, g, hits)
            for t in set().union(*(h[2] for h in hits)):
                by_term[t].append((score, gi))
        for t in terms:
            by_term[t].sort(key=lambda s: -s[0])
        picked, i = [], 0
        while len(picked) < max_lines and any(i < len(v) for v in by_term.values()):
            for t in terms:
                if i < len(by_term[t]) and by_term[t][i][1] not in picked and len(picked) < max_lines:
                    picked.append(by_term[t][i][1])
            i += 1
        lines = []
        for gi in picked:
            score, g, hits = found[gi]
            names = [n for _s, n, _c in hits][:max_names]
            more = len(hits) - len(names)
            where = f" ({g['where']})" if g["where"] else ""
            tail = f" (+{more} more)" if more > 0 else ""
            lines.append(f"- {g['label']}{where}: " + ", ".join(names) + tail)
        return lines

    def has(self, name: str) -> bool:
        """An exact installed item (preset, sample, plugin), ignoring case."""
        if not hasattr(self, "_all"):
            self._all = {n.lower() for g in self.groups for n in g["names"]}
        return name.strip().lower() in self._all


class FlContentAdapter(BaseAdapter):
    """No facts of its own: offers FL's installed content to the planner (see the module doc).
    The index loads in the background, so connecting to FL is never slower."""
    name = "fl.content"
    capabilities = Capabilities(state=False)

    def __init__(self) -> None:
        super().__init__()
        self.index: ContentIndex | None = None
        self._ready = threading.Event()

    def matches(self, app: AppInfo) -> bool:
        return app.key == "fl"

    def start(self, app: AppInfo) -> Health:
        def load():
            try:
                self.index = ContentIndex.load(exe=app.exe)
            except Exception:                       # never block FL guidance on the index
                self.index = None
            self._ready.set()
        threading.Thread(target=load, name="fl-content", daemon=True).start()
        return Health()

    def _idx(self) -> ContentIndex | None:
        self._ready.wait(5.0)
        return self.index

    def content(self) -> list[str]:
        i = self._idx()
        return i.summary() if i else []

    def knowledge(self, text: str) -> list[str]:
        i = self._idx()
        return i.search(text) if i else []

    def primer(self) -> str:
        from gnomon.adapters.fl.primer import primer_text
        return primer_text()
