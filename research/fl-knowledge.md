# FL knowledge: the installed-content index, explore steps, and whether a primer helps

Decisions 105, 106 and 107 (`docs/DECISIONS.md`). Date: 2026-12-05.

## Why

In the live FL session of 2026-12-04 (`gnomon/runs/20261204-233046`, about $0.34), the user asked for a warm pad for a chill track. Four things went wrong:

1. **No FL knowledge.** The planner didn't know what this FL has. Its step "pick warm pad" named nothing installed. The next plan drifted to a Rhodes and a "Computer Tape" preset.
2. **Taste was forced into the step model.** A step with no fact was assumed done 0.8 s after the first click. The screenshot check then stepped back 4 times while the user auditioned presets. Each preset change also renamed the channel, which counted as a detour.
3. **A weak goal.** Plan 1 ended "Done" on `grows(channel.names)`, which is only one part of the request.
4. **Vision on non-controls.** The target "PAD" isn't a control, so vision made 8 fruitless calls.

The user proposed a knowledge base, perhaps behind a tool call, and asked how that fits a general engine. The approved answer has three parts:
- an adapter-provided knowledge interface (#105);
- an explore step for choices of taste (#106);
- a hand-written FL primer, kept only if an A/B test shows it helps (#107).

## What was built

### Installed-content index (#105)

`gnomon/src/gnomon/adapters/fl/content.py` reads stock FL's own folders:

| Source | Holds | Count on this machine |
|---|---|---|
| `<FL>/Data/Patches/Packs/FLEX/Packs/*.flexpack` | installed FLEX packs; names come from the pack's plain directory, since the data is encrypted | 6 packs, 618 presets |
| `<FL>/Data/Patches/Plugin presets/<Generators\|Effects>/<plugin>/<category>/*.fst` | plugin presets by category | ~7,600 |
| `<FL>/Data/Patches/Packs/<folder>/...` | samples (Browser > Packs) | ~5,000 |
| `<FL>/Plugins/Fruity/<Generators\|Effects>/` | the plugins | 49 instruments, 88 effects |

There are 496 groups and about 13,000 names. A scan takes 0.2 s; the result is cached in `%LOCALAPPDATA%\Gnomon\fl_content.json` and rebuilt when a source folder changes. A search takes about 4 ms.

**A trap avoided.** `Documents\Image-Line\FLEX\Packs\*.preset` lists 51 packs and 6,308 presets, but that is FLEX's *catalogue*: only 6 of those packs are installed. Its "Chill-Lo-Fi 2" pads, for example, are not on this machine. Only the `.flexpack` files are read.

**How the planner gets it** (general, through `BaseAdapter` in `core/types.py`):
- `content()` gives a ~7 kB summary that goes in the cached fact-list block: the plugins, the FLEX packs, the preset categories per plugin and the sample folders.
- `knowledge(text)` gives up to 10 groups matching the request, each with up to 10 names and where FL shows them. They go in the per-request text, for:
  - the planner (`app.submit`);
  - its continuations (`_on_continue`);
  - the question popup, matched on the question plus the running task's request (`_ask_question`).
- Matching uses words and synonyms (pad → atmosphere, ambient; reverb → reeverb, luxeverb, convolver...). Each concept asked for gets its own best groups in turn, so "reverb on the piano" lists reverbs *and* pianos.
- No tool call, because a round trip would add seconds before step 1.
- The plan checks warn when an explore option isn't in the installed content, on screen or in the facts.

Tests: `gnomon/tests/test_knowledge.py` (11), run on a fake FL folder.

### Explore steps (#106)

A step can be `explore: true`, with `options` (2-6 names to try) and `track` (a fact to show as "Now: ..."). The behaviour is in `engine/engine.py`; the details are in decision 106. In short, only the card's **Use this one** finishes the step. While it's on screen:
- nothing the user tries counts as a detour;
- the step is never assumed done after a pause;
- there is no screenshot check;
- the state can't skip past it.

Tests: `gnomon/tests/test_explore.py` (9).

### Primer (#107)

`gnomon/src/gnomon/adapters/fl/primer.py` is about 2.7 kB covering:
- FL's windows and keys;
- adding instruments and samples;
- FLEX's preset browser, and the channel renaming to the loaded preset;
- auditioning sounds;
- Piano Roll basics;
- routing with Ctrl+L;
- beginner terms;
- choosing by ear.

It is switched by `GNOMON_FL_PRIMER`. It is off by default until this test.

## The A/B test

`python -m gnomon.lab.knowledge_ab --cap 1.0`. Results are in `gnomon/src/gnomon/lab/knowledge_runs/<time>/`: `results.jsonl`, `summary.txt`, `blind.md` and `blind_key.json`.

**Setup:**
- 8 stock-FL requests (5 about taste) on the saved context `lab/contexts/fl_project4`: its screenshot, facts, and the channels "Sampler" and "Grand Piano".
- Arms:
  - **index**: the summary and matches, no primer;
  - **primer**: the same, plus the primer;
  - **none**: no index, no primer (the planner before #105), run last and only while the cap allowed.
- Model: Opus 5.5 at normal speed. That is the app's model without fast mode, at half the price, so the latencies aren't the app's.
- One plan per request and arm, so n is small.

**Mechanical scores** (no model judges them):
- check errors and warnings;
- explore steps used (taste requests should have one);
- the names a plan gives (explore options, quoted names, list and menu targets), and how many of those are not installed (not in the index, on screen or in the facts).

## Results (run `knowledge_runs/20261205-005858`, $0.757, 24 plans)

| | none | index | index + primer |
|---|---|---|---|
| plans / recipe / question | 6 / 1 / 1 | 6 / 1 / 1 | 6 / 1 / 1 |
| check errors | 1 | 0 | 0 |
| explore on taste requests (warm pad, lofi piano, 808, pluck) | 2/4 | 3/4 | **4/4** |
| explore on the other 4 | 0/4 | 0/4 | 0/4 |
| names given (options, quoted, list targets) | 9 | 26 | 31 |
| names not installed | 0 | 0 | 0 |
| explore steps whose options come from one place | 2/2 (but each "option" is a category: "Pads", "Plucks") | 2/3 | 4/4 (warm pad: all FLEX General MIDI; "Atmosphere" also exists in Sytrus) |
| cost | $0.194 | $0.310 | $0.252 |

All three arms answered the same way on two requests:
- "big hall" got the `fl_reverb` recipe;
- "make my drums punchier" got a question, because the context has no drum channel.

**Plans, warm pad:**
- **none:** "Open the ADD menu → Choose FLEX → Try pad presets", with the single option "Pads". No preset is named: the vagueness of the live session.
- **index:** "In Browser, open Plugin presets > Generators → Try warm pads; drag one in". The options come from Harmor, Sytrus, Sawer and PoiZone: four plugins to load to compare them, some possibly in demo mode. Goal: `len(channel.names) > 2`.
- **primer:**
  - "Press F6 → Click + → Choose FLEX → Try pads", with the options Warm Pad, Halo Pad, Sweep Pad and Atmosphere;
  - its why: "Click the preset name at FLEX's top, open General Midi Library, and play a note after each pick. A pad is a soft, sustained background sound."
  - Goal: the channel's name holds a pad (FLEX renames the channel).

**Plans, lofi piano:**
- **none:** reverb on the existing piano.
- **index:** Vintage Chorus on the piano, then explore its presets.
- **primer:** a new Sakura channel, with an explore over its dusty keyboard presets (KBD Foggy Grand Piano FG, KBD Dusty Rhodes MKII FG, KBD Taped EP FG, KBD Live at the EP FG).

**Reading:**
- **The index removes vagueness.** Without it, the planner can only name categories, so it never names a wrong preset but never a right one either. That vagueness is what the live session suffered from.
- **The primer turns names into a usable choice:**
  - one plugin to audition in;
  - FLEX first, which works in every edition;
  - the exact way to audition;
  - terms defined.
- It cost no more.

**Limits:**
- One plan per request and arm: a small sample.
- "Not installed" is lenient: a folder or plugin name counts as installed.
- Claude's reading above is unblinded, and Claude is the same model family as the planner. `blind.md` (key in `blind_key.json`) is the check: the user reads the plans unlabelled.

**Decision 107: the primer is on by default.** `GNOMON_FL_PRIMER=0` turns it off.

Rerun: `python -m gnomon.lab.knowledge_ab --cap 1.0`, or re-score a run with `--rescore <folder>`.
