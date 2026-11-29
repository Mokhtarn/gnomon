# Adapter interface (draft)

Status: draft written 2026-11-29 from `research/m0-findings.md`. To be confirmed when Milestone 1 builds it.

## Purpose

An **adapter** is one source of knowledge about an app: Windows accessibility, Office automation, the FL script, window rectangles, or vision. The engine combines whichever adapters match the app in front of the user. **Neither the core nor the model knows which adapter answered.** They only see neutral state keys and screen rectangles.

Each step involves four questions. Every adapter answers some of them:

| Question | Interface |
|---|---|
| What is the state? (for the planner) | `describe()` + `snapshot()` |
| Is the step done, or have we gone off plan? | `subscribe()` (state changes) |
| What is under the mouse? | the `hover.*` state keys |
| Where is the target? | `locate()` |

## The interface

```python
class Adapter(Protocol):
    name: str                                   # for logs only; never shown to the model

    # identity
    def matches(self, app: AppInfo) -> bool: ...          # by process name, window class, ...
    capabilities: Capabilities

    # lifecycle
    def start(self, app: AppInfo) -> Health: ...
    def stop(self) -> None: ...
    def health(self) -> Health: ...                       # ok | degraded(reason, fix) | down(reason, fix)

    # state
    def describe(self) -> list[KeySpec]: ...              # the keys this adapter can report
    def snapshot(self) -> dict[str, Value]: ...           # current value of every key it reports
    def subscribe(self, on_change: Callable[[Change], None]) -> None: ...

    # pointing
    def locate(self, target: Target) -> Location | None: ...
    def highlight(self, target: Target) -> bool: ...      # optional; app-drawn highlight (FL mixer)
```

### Capabilities

```python
@dataclass
class Capabilities:
    state: bool
    hover: Literal["any_point", "cursor_only", "none"]   # UIA: any_point; FL hint bar: cursor_only
    locate: Literal["exact", "region", "none"]           # UIA: exact; FL windows: region; vision: exact (slow)
    locate_ms: float                                     # typical cost, for ordering adapters
    event_ms: float                                      # typical delay from user action to Change
```

Values measured in Milestone 0:

| Adapter | state | hover | locate | event_ms |
|---|---|---|---|---|
| `uia` (accessibility) | ui.* keys | any_point, 1.3–2 ms | exact, by name | 35–72 (menu/invoke) |
| `office.excel` | sheet.*, selection.*, cell.* | none | exact for cells and ranges | 6–7 |
| `office.word` | document.*, selection.*, style | none | exact for text ranges | 28 (selection); edits by 50 ms poll |
| `fl.script` | fl.* keys | cursor_only, ~57 ms | none | 0–200 |
| `win.windows` | window.* keys | none | region (panel rectangles) | ~1 (window events) |
| `vision` | none (on demand) | none | exact, 1–3 s (expected) | n/a |

### State keys

```python
@dataclass
class KeySpec:
    key: str              # neutral, app-level name: "mixer.selected", "selection.range", "ribbon.tab"
    type: str             # "str" | "int" | "float" | "bool" | "list[str]" | ...
    meaning: str          # one line for the planner prompt
    exact: bool           # True = well-defined; steps may advance locally on it

@dataclass
class Change:
    t: float              # time the source saw it (perf_counter)
    changed: dict[str, Value]
    removed: list[str]
    cause: str            # "click", "key", "idle", "event:SheetSelectionChange", ... (logs only)
```

Rules:
- **Keys describe the app, not the adapter.** For example: `mixer.selected`, `mixer.slots`, `plugin.focused`, `plugin.param.Wet level`, `selection.range`, `ribbon.tab`, `dialog.open`, `window.focused`. Two adapters may report the same key; the engine keeps the value from the one with the lower `event_ms`.
- **`exact`** marks state that is well defined (your rule from 2026-11-28). A step advances without a model call only when its condition uses exact keys. Anything else goes to the model with a fresh screenshot.
- **`hover.label`, `hover.role` and `hover.rect`** are ordinary keys. The accessibility adapter fills them by looking up the element at the cursor on mouse move (≈2 ms). The FL script fills `hover.label` from the hint bar. The engine's hover check is the same in both cases: `hover.label` matches the target's label.

### Pointing

```python
@dataclass
class Target:
    label: str                    # "Effect slot 1", "Insert Column or Bar Chart"
    role: str | None              # "button", "slot", "knob", "cell", ...
    within: str | None            # container hint: "mixer.slots", "ribbon:Insert", "dialog:Format Cells"
    describe: str                 # free text for vision: "first empty effect slot, right column of the mixer"
    hover_labels: list[str]       # labels that confirm the pointer is on it ("Effect slot 1", "FX slot 1 options")

@dataclass
class Location:
    rect: Rect                    # screen pixels, per-monitor DPI aware
    precision: Literal["exact", "region"]
    confidence: float             # 0..1
```

The engine's **locator ladder**, cheapest first:
1. Adapters with `locate == "exact"` and a cached answer (accessibility by name, Office cell rectangles).
2. A remembered position: an earlier hover or click confirmed in the same window layout, stored relative to the window or panel.
3. Adapters with `locate == "region"`. Show the soft region highlight at once (for example FL's slot column).
4. Vision, on the region's crop if there is one, otherwise on the window. Runs in the background; its answer is confirmed by `hover.label` when the user gets there.

A `region` answer never draws the precise ring. Only `exact` with high confidence does (PLAN.md's display rule).

### Detecting a detour

The engine, not the adapters, decides when the user has gone off plan. Each plan step declares:
- `done_when`: a condition on keys, for example `mixer.slots[0] == "Fruity Reeverb 2"`.
- `watch`: the keys that should stay put or move only in the expected way (for example `mixer.selected` stays 1).

A change to a watched key that the step does not expect counts as a **detour**. Following the agreed rule, the engine then starts a re-plan quietly in the background, with a screenshot and the snapshot, and shows it only when the user resumes. Known mistakes (a recipe can list them, for example "wrong insert track") get a short local correction instead.

Milestone 0 showed that FL's hint bar also produces useful non-state signals ("Dragging X", "Undone: …"). These arrive as the `hover.label` key; the engine may log them, but the conditions use real state.

## Threading and processes

- Each adapter runs in its own thread, or process, and pushes `Change` objects into a single engine queue. The engine never blocks on an adapter.
- **Accessibility:** uses comtypes in the multi-threaded COM mode. It caches the tree per window (a full walk takes 0.3–0.9 s) and refreshes on structure events. Hover lookups use cached point queries.
- **Office:** pywin32 in its own single-threaded COM thread, pumping messages. Word's 50 ms poll lives here, and it reads the style only within 1 s of a click.
- **FL:** reads the bridge's lines from the loopMIDI port directly (the bridge folds into the adapter) and sends commands over loopMIDI. `health()` pings the script. If that fails, it runs the loopback test and returns a fix: the Windows MIDI Service restart, or the port-number clash.
- **Vision:** runs async, is cancelled when the step changes, and is never on the critical path.

## Per-app stacks (from the findings)

| App | Adapters, in the engine's preference order |
|---|---|
| Excel | office.excel (state, cells) → uia (ribbon, dialogs, hover) → vision |
| Word | office.word (state, text ranges) → uia (ribbon, hover) → vision |
| FL Studio | fl.script (state, hover) → win.windows (regions) → vision (pointing) |
| Anything else | uia → vision |

## Open questions, as answered in Milestone 1 (`gnomon/`)

1. **Key naming across apps:** one shared `selection.*` family with app-specific sub-keys. Excel reports `selection.range`; Word will report `selection.text` in Milestone 2.
2. **Remembered positions:** these are generic, not FL-specific (`locator/memory.py`). A position is stored relative to the deepest real window under the point, with that window's class chain and size. It's used only while a window with the same chain has the same size, and it's dropped when the hover check names something else on it.
3. **Expensive reads:** the Raw Input thread broadcasts "user acted" to every adapter (`user_acted`). Excel uses it for 1.5 s of polling, because charts raise no event.
4. **Condition language:** a Python-subset expression language (`engine/conditions.py`): `==`, `in`, `contains`, `matches`, `between`, `changed`, `grows`, `exists`, `lookup`, `index_of`, `+`/`-`, and `$params`. It's parsed with `ast`, and nothing else is allowed. Steps also have `hold` and `needs`; the semantics are in `engine/engine.py`.
