# Adapters, engine and planner: how Gnomon is put together

Status: current as of Milestone 2 (2026-12-02). First drafted 2026-11-29 from `research/m0-findings.md`, built in Milestone 1, extended in Milestone 2 with the planner, the command bar, streaming plans, richer Office facts, the goal check and look steps. Decisions are referenced by number from `docs/DECISIONS.md`.

**Start with [ARCHITECTURE.md](ARCHITECTURE.md)** (2026-12-05): the up-to-date overview, every model call, the plan and event-log formats, the Failure Matrix and the security boundary. This file stays the detailed reference for adapters, facts, pointing, conditions and the engine.

## The pieces

```
 Ctrl+Alt+G ─▶ command bar ──request──▶ context ──▶ planner (Opus fast, streamed)
                                          ▲              │ steps, one at a time
          adapters ──facts, details───────┘              ▼
             │                                     local checks ──errors──▶ one repair round
             └──Change events──▶ engine ◀── steps ───────┘
                                   │  ▲
                        view ◀─────┘  └── goal check / look / step check (screenshot, Sonnet)
                     (overlay card, ring)
```

- **Adapters** are pluggable sources of app knowledge (decision 31). The engine and the model never know which adapter answered: they see neutral state keys ("facts") and screen rectangles.
- **The engine** advances steps locally on facts, with no model call (decision 34).
- **The planner** writes the plan; it's called again only for repairs, look steps, goals that aren't met, and Reroute (when the user asks after a detour).
- **The overlay** never takes focus. The command bar is a separate window, the only focusable part of Gnomon (decision 63).

## The adapter interface

`gnomon/src/gnomon/core/types.py`.

```python
class Adapter(Protocol):
    name: str                                   # logs only; never shown to the model
    capabilities: Capabilities

    def matches(self, app: AppInfo) -> bool: ...
    def start(self, app: AppInfo) -> Health: ...           # ok | degraded | down, with reason and fix
    def stop(self) -> None: ...
    def health(self) -> Health: ...

    # facts: continuous, usable in conditions
    def describe(self) -> list[KeySpec]: ...               # the keys it reports, with meanings
    def snapshot(self) -> dict[str, Value]: ...
    def subscribe(self, on_change: Callable[[Change], None]) -> None: ...
    def user_acted(self, kind: str, t: float) -> None: ... # a click or key: start triggered polling

    # details: read once per request, for the planner only (Milestone 2)
    def details(self) -> dict[str, Value]: ...

    # reads: the running plan's own extra facts (decision 79)
    def reads_help(self) -> list[str]: ...                 # for the planner: how to declare them
    def set_reads(self, reads: list[Read]) -> None: ...    # publish read.<name> until replaced

    # knowledge (decision 105): what the app has on this machine, for the planner and the
    # question popup. All optional; the defaults return nothing, so the core never asks
    # which app it is
    def content(self) -> list[str]: ...                    # stable summary: in the cached block
    def primer(self) -> str: ...                           # hand-written know-how: cached block
    def knowledge(self, text: str) -> list[str]: ...       # installed items matching a request

    # pointing
    def locate(self, target: Target) -> Location | None: ...
    def pointing(self) -> list[str]: ...                   # for the planner: how targets are written
```

### Two kinds of reads (decision 69)

| | Facts | Details |
|---|---|---|
| When | on every app event and every poll after a user action | once, while the user types the request (and for each re-plan or continuation) |
| Used by | conditions, the engine, and the planner (values now) | the planner only; **never in conditions** |
| Cost | must be cheap: it delays step advances | tens to hundreds of ms is fine: it overlaps typing |
| Examples | `cell.formula`, `last_edit.value`, `selection.style`, `paragraph.styles` | a sheet's first 60 filled cells with formulas, every error cell, chart sources; a document's outline, tables, headers, page setup |

The planner's instructions say details are not facts, and the local checks reject a condition that names an unknown key, so a detail can't slip into a condition.

### Facts

```python
@dataclass
class KeySpec:
    key: str          # app-level name: "last_edit.formula", "mixer.selected", "selection.style"
    type: str         # "str" | "int" | "float" | "bool" | "list[str]" | "any"
    meaning: str      # one line for the planner, including what updates it and what doesn't
    exact: bool       # True = well-defined; a step on it advances locally

@dataclass
class Change:
    t: float                  # when the source saw it (perf_counter)
    changed: dict[str, Value]
    removed: list[str]
    cause: str                # "event:sheet_change", "poll", ... (logs only)
```

Rules:
- **Keys describe the app, not the adapter.** Two adapters may report the same key.
- **`exact`** marks well-defined state. A step advances without a model call only when its condition uses exact keys; otherwise it's checked by screenshot.
- **Known starting values.** `changed()` is false while the baseline was None, so adapters publish starting values (`sheet.edits = 0`, `last_edit.formula = ""`).
- **Related facts change together.** Excel publishes an edit's counter, address and the cell's contents in one `Change`, so a condition never sees a new count with the previous cell's formula.
- **`hover.label`, `hover.rect`** are ordinary keys, filled by accessibility (any point) or FL's hint bar (cursor only). They're not shown to the planner as condition keys.

### Plan-declared reads (decision 79)

No fixed list covers everything an app can report, and reading everything on every event would be far too slow (each value is a call into the app). So a plan declares the extra facts it needs, and only those are read, only while it runs:

```
reads: [{name: "bottom", path: 'ActiveSheet.Range("A8:B8").Borders(9).LineStyle'}]
done_when: read.bottom == -4119        # xlDouble
```

- `core/reads.py` parses each path like a condition (Python syntax, nothing executed): it must start at one of the app's roots (Excel: `ActiveSheet`, `ActiveWorkbook`, `ActiveCell`, `ActiveWindow`, `Selection`, `Worksheets(...)`, `Range(...)`; Word: `ActiveDocument`, `Selection`, `ActiveWindow`), then only property reads and collection lookups (`Range`, `Cells`, `Borders`, `Item`, `Paragraphs`, ...) with text or number arguments, never a name that acts (`Delete`, `Select`, `Add...`, `Clear...`, `Save...`, ...). The value must be plain (number, text, True/False, None), not an object.
- The plan checks reject a bad path, an undeclared `read.x` in a condition, or more than 8 reads; these go to the repair round.
- The engine passes the running plan's reads to the app (`on_reads`), which gives them to the adapters; they publish `read.<name>` with every read (events and polls) and drop them when the plan ends. A read that fails is None, so its condition is simply false.
- Office only: FL's script has no object model to walk.

### Read levels inside an adapter

Office automation calls cost ~0.1–0.5 ms each in Excel and ~2–3 ms in Word (measured 2026-12-02, `research/m2-fact-reads.md`), so each adapter splits its facts by cost:

| Adapter | On events | Every poll (60 / 120 ms, for 1.5 s after an action) | Every few polls |
|---|---|---|---|
| `office.excel` | everything except the newer formatting facts (borders, underline, colours, wrap, merge, indent: ~40% of a read, decision 84) and the last column: ~9–10 ms | + the newer formatting facts | + sheet list, chart types (every 5th poll, on sheet events, and whenever the chart count changes): ~14–20 ms |
| `office.word` | the selection's main facts, document length: ~26–30 ms | + paragraph number, underline, colour, list; paragraph texts in one call: ~36–52 ms | + paragraph styles (walked, one call each), tables, pictures, page numbers (every 4th poll): ~107–187 ms |

### Pointing

```python
@dataclass
class Target:
    label: str              # "Effect slot 1", "Insert Column or Bar Chart", "B2:B7"
    role: str | None        # "button", "slot", "knob", "range", "text", "paragraph", ...
    within: str | None      # "ribbon", "menu", "mixer.slots", "plugin:Fruity Reeverb 2"
    describe: str           # what vision is told besides the name (the step's caption if empty)
    hover_labels: list[str] # labels that confirm the pointer is on it

@dataclass
class Location:
    rect: Rect              # physical screen pixels (DPI-aware)
    precision: Literal["exact", "region"]
    confidence: float       # the ring is drawn at 0.75 and above
    note: str               # set when the ring is on the way in to a hidden target (decision 85)
```

The locator ladder, cheapest first (`locator/locator.py`, every 0.12 s):

1. **Exact adapters**: accessibility by name (hidden items ring their way in), Office cells and text.
2. **Region adapters**: FL panels. The soft glow turns green on hover.
3. **Kept or remembered vision boxes** (`locator/seen.py`): valid while the window keeps its size and a 12×8 pixel fingerprint under the box still matches (checked every 0.5 s, not while the mouse is on it). Boxes you confirmed by hovering are saved to `%LOCALAPPDATA%\Gnomon\seen.json`.
4. **Cloud vision** (`brain/vision.py`):
   - Asked only after a 0.25 s grace for accessibility, and only while the app is in front.
   - Cropped to the region when there is one.
   - Haiku 5.5 answers first; Sonnet 5.5 only when Haiku isn't sure (decision 89).
   - A sure answer is the ring; an unsure one only the soft region.
   - At most 3 asks per step.
   - Never asked for cells, text, paragraphs or windows.
5. **Look-ahead:** while you do a step, the next step's target is looked for if nothing exact finds it, so its ring is ready when the step appears (decision 90).

**When a vision ring is wrong:** your mouse is on it and the app names a control-sized element with no word in common with the target. The box is then dropped for that step. FL's hint bar only confirms (its expected text is the planner's guess), never drops.

The old point-based memory (`locator/memory.py`, `USE_MEMORY = False`) stays off: it had no control bounds, so in FL it looked broken.

### Per-app stacks

| App | Adapters |
|---|---|
| Excel | `win.windows` → `office.excel` (facts, details, cells) → `uia` (ribbon, menus, hover, controls digest) |
| Word | `win.windows` → `office.word` (facts, details, text and paragraphs) → `uia` |
| FL Studio | `win.windows` → `fl.script` (facts, hover from the hint bar) → `fl.panels` (regions) → `fl.content` (installed FLEX packs, plugin presets, samples and plugins, read from FL's folders: decision 105) |
| Anything else (Milestone 3) | `win.windows` → `uia` with generic facts: `focus.name/role/value` and `changed.name/role/value` (the last control whose value, toggle or selection changed). Pointing by name, then vision. The app's name comes from its window title |

## What the planner sees

`brain/context.py` gathers it while the user types (the screenshot is taken at hotkey time, so open menus are in it).

| Part | Where it goes | Why |
|---|---|---|
| Instructions, answer schema, two worked examples | system block 1, cached | the same for every request |
| The app's fact list (keys, types, meanings), pointing notes, recipe list | system block 2, cached (decision 69) | the same for every request in that app; ~20× cheaper and faster when cached |
| Screenshot, facts now (values only), details, controls on screen, request | the user message | changes every request |

## A plan

The planner answers in a fixed JSON shape (`brain/prompt.py`, `PLAN_SCHEMA`): `kind` (plan, recipe, question), then the header, then `steps`, then `goal_when`, `mistakes`, `recap`. Steps stream: `StepStream` hands each complete step to the local checks and then to the engine, so step 1 shows while the rest is written (decision 65).

Each step has: `caption`, `why`, `target`, `done_when` (a condition), `hold`, `needs`, `mistakes`, and `look` (decision 72).

### The condition language

`engine/conditions.py`: a Python subset parsed with `ast`; nothing is executed. Dotted fact keys, `k("key with spaces")`, `$params`; `== != < <= > >= and or not in + -`, indexing; functions `contains` (exact list membership, decision 62), `contains_text` (loose, on purpose), `matches`, `between`, `len`, `lower`, `lookup`, `index_of`, `exists`, `changed`, `grows`. A missing key is None and any comparison with None is false.

### Local checks

`brain/checks.py`, on every streamed step and on the whole plan:
- **errors** (sent back in one repair round): unknown fact, a condition that doesn't compile, unknown param, an FL target without a panel, a bad Excel range, a momentary or last step already true before the user acts, a `goal_when` already true.
- **warnings**: a control not on screen now.
- **info**: a step or the goal will be checked by screenshot; steps after a look step dropped.

## The engine

`engine/engine.py`. One plan at a time, driven only by `Change` events on its queue.

| Rule | Behaviour |
|---|---|
| Advance | when the current step's `done_when` is true |
| Skip ahead | to the highest done step, if every earlier `hold` step still holds |
| Step back | when an earlier `hold` step stops holding for 0.4 s (`GRACE_S`) |
| Side-effect grace | a hold step that broke < 0.4 s ago still counts as held |
| `needs` | go back one step when it stops holding |
| Baselines | each step snapshots the facts on entry; `changed()`/`grows()` compare with that |
| Screenshot-checked steps | assumed done 0.8 s after the user's last action (`SETTLE_S`) or on Done; a background check on Sonnet steps back with a hint if it fails |
| Known mistakes | a short correction while their condition holds |
| Detour | a change to a watched fact that nothing explains: amber, with **Resume** (back to the same plan) and **Reroute** (a new plan from here for the same request, only when pressed). No quiet re-plans (decision 77) |
| Menus open | while `menu.open` is true, a screenshot-checked step isn't assumed done and the goal isn't checked: the user is still choosing (decision 78) |
| Hidden target | the named control exists but is off-screen (a gallery's later rows): the ring goes on the nearest visible button that opens its container, and the why line says how (decision 85) |
| Streaming | finishing the last step that has arrived waits ("One moment...") |

### After the last step (decisions 71, 72)

The engine is in mode `checking`, and the card shows soft dots:

1. **Look step:** the planner gets a fresh screenshot and facts and writes the rest of the plan ("Looking at the result"). Capped at 3 per request.
2. **Goal on facts holds:** Done at once. No model call.
3. **Goal on facts doesn't hold:** 0.6 s (`GOAL_GRACE_S`) for facts to settle, then a screenshot check, because the fact goal may be stricter than needed.
4. **No fact goal:** a screenshot check on Sonnet ("Checking...", ~1 cent).
5. **Not met:** continue quietly. The card says "Not quite: one more step" with the reason, and the planner writes the remaining steps from the app as it is. No Resume press. Capped at 2 per request; past the cap the task ends with the reason shown.

Hand-written recipes started from the picker have no request to plan from, so they end as before.

## Threads

- Qt (overlay, bar) on the main thread; the engine on its own; Raw Input, window events, the locator, each adapter, and each planner or check call on theirs. They talk only through queues and Qt signals.
- Office adapters each own one single-threaded COM thread that pumps messages. Other threads ask them for `locate` and `details` through a job queue. Every COM reference is released on that thread before `CoUninitialize` (a crash otherwise, 2026-11-30).
- Accessibility: one shared worker for the session (comtypes, multi-threaded COM), menus by popup-window polling.
- FL: the script's SysEx over loopMIDI, both ports listened to.
