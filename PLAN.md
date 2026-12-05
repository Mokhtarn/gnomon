# Gnomon plan

Status: proposed 2026-11-16 (second version, general purpose), not yet approved. Once approved, this replaces the "Agreed architecture" and "NEXT STEP" sections of the working notes. The goals, the clicky-windows verdict and the HeyClicky research in `HANDOFF.md` still stand.

## Changes from the user, 2026-11-28 (these override the sections below)

- **Adapters.** Each source of app knowledge (accessibility, Office automation, the FL script over a virtual MIDI port, vision) is a separate adapter behind one interface. The core and the model never see which adapter answered. An adapter is matched to an app by its process and can stack with others. Vision is the fallback that is always present.
- **Vision steps check in the background.** The next step is shown at once. If the background check fails, Gnomon steps back gently.
- **The text beside each step** (caption, "why") is not decided yet. The current design is a placeholder.
- **Voice is off.** Text only; voice comes later.
- **The first planner call always includes a screenshot**, plus whatever state the adapters report.
- **Advancing steps without a model call** happens only where an adapter gives well-defined state. That state is watched continuously against what the plan expects. If anything goes off plan, a fresh screenshot and the current state go to the model. Where state is not well defined, steps go through the model.
- **Apps for now: Excel, Word, FL Studio.** Blender is not installed and is dropped for now.
- **loopMIDI:** the user has given permission to install it.
- **Re-planning after an unexpected detour** (agreed 2026-11-29): when Gnomon detects the detour, it starts the re-plan quietly at once, with a fresh screenshot and state, and shows the result only when the user resumes. Resuming is instant and the user is never pushed.
- **Milestone 0 plan:** `MILESTONE0.md`. Done 2026-11-29: findings in `research/m0-findings.md` (FL pointing needs vision; see "What this changes for Milestone 1"), adapter draft in `docs/adapter-interface.md`.

## What Gnomon has to be

A guide that sits on top of any Windows application. You say what you want; a pointer shows exactly where to click, one step at a time; you do every action yourself and come away understanding what you did.

- It works on any app. On a random app it may be a little slower.
- It is smooth and polished on a short list of important apps: Excel, Word, FL Studio, Blender, and more over time.
- It must feel instant, point at the right control, know what you just did, and say very little.

FL Studio was the first test app, not the product.

## The position: one core, three ways of knowing an app

The core (overlay, step engine, planner) never contains app-specific code. What differs between apps is how much Gnomon can know about them. There are three sources, and an app can offer any mix:

| Source | What it gives | Speed | Which apps |
|---|---|---|---|
| **Accessibility tree** (Windows UI Automation) | Every control's name and exact rectangle, the control under the mouse, events when things open, change or get clicked | Instant, free, nothing to install | Excel, Word, Settings, Explorer, browsers, most business software |
| **App pack** (the app's own scripting interface) | The document's real state and change events | Instant, free, one-time setup per app | FL Studio (controller script), Blender (add-on), Office (its automation interface: cells, selection, styles) |
| **Vision** (screenshot to a cloud model) | Anything visible | 1–3 s per step, costs a little | Everything else, and the custom-drawn parts of FL and Blender |

"Polished" means an app has at least one of the first two. "Works, a bit slower" means vision only. That matches the split you described.

The engine asks four questions on every step and takes the best available answer:

| Question | Best | Then | Last resort |
|---|---|---|---|
| Where is the target? | Accessibility rectangle | Pack geometry, memory, text reading | Cloud vision |
| What is under the mouse? | Accessibility element at the cursor | Pack hover info (FL's hint bar) | Not available |
| Is the step done? | Pack state change | Accessibility event | Click landed in target, then a cloud check on a fresh capture |
| What can this app do? | Pack recipes | The model's own knowledge of the app | Same, plus a screenshot |

## Five design decisions

### 1. Closed-loop pointing, on every app that allows it

Each pointer is checked up to three times: located before you move, confirmed while you hover, verified after you click. On accessibility apps all three are exact and free, because Windows reports which control is under the cursor. On FL the hover check comes from its hint bar. On vision-only apps there is no hover check, so the click-then-check does the work. That is the method HeyClicky uses, and it pointed correctly every time in your test.

### 2. Visual first, quiet by default

The overlay carries the guidance: a ring on the target, a caption of eight words or fewer, step dots, and a one-line "why" under the caption. The task ends with a two-line recap.

- Input: a hotkey opens a small command bar. Type, or hold the key to speak.
- Voice output is optional and short. In audio apps it stays silent while the app is playing.

This keeps speech recognition and synthesis off the critical path, which were most of the 3–5 s of dead air in the clicky-windows trial.

### 3. Locator ladder, cheapest first, with memory

1. Accessibility rectangle.
2. Pack geometry: FL's own highlight calls, Blender's editor areas, Excel cell positions.
3. Remembered position from an earlier confirmed hover or click in the same window layout.
4. Text reading on a crop, for menus and labels. Diff the screen before and after the click to isolate a new menu.
5. Cloud vision on the window crop, with a zoomed second pass. A confirmed result is remembered, so a target costs a cloud call once.

Two display rules: the region lights up softly at once and the precise ring tightens in when the locator answers; the precise ring appears only when Gnomon is sure.

No local vision model in the first version. Revisit only if the measured fallback rate or cloud delay is too high.

### 4. Plan once where possible, check each step where necessary

- The planner receives the request, the app's name, and the best description available: pack state as text, or a digest of the accessibility tree, or a screenshot when both are thin.
- Excel, Word, Blender and FL are apps the model already knows well, so plans come from its own knowledge. **Recipes** (hand-verified step lists per polished app) are a speed and reliability layer on top: the model returns only a recipe name and arguments, and the steps expand locally.
- On polished apps the plan is made once and steps advance locally with no model call.
- On vision-only apps each step ends with one combined cloud call: "did that work, and where is the next target?" That is the slower path you accepted.
- The model resolves names and, when two things fit, Gnomon shows them as chips and you pick.

Model: start with `claude-opus-5-5` at low effort for planning. Test `claude-haiku-5-5` for the per-step vision calls and for planning, since it costs about 40 times less and may respond sooner; switch only where it holds quality. Rough cost on Opus 5.5: 1–3 cents per plan and about 1 cent per vision step. Estimates, to be measured.

### 5. Measure from the first day, replay everything

Every event timeline and cloud response is recorded and replayable, so development reruns cost nothing. A labelled set of targets across the four apps measures pointing. Each step logs its timings.

## Speed targets

| Moment | Polished apps | Any app |
|---|---|---|
| Hotkey to command bar | under 50 ms | same |
| Submit to visible acknowledgement | same frame | same |
| Submit to first step | under 1 s with a recipe, under 2 s without | under 3 s |
| Your action to next step | under 100 ms | under 3 s, with the soft highlight shown at once |
| Pointer flight | 250–350 ms | same |
| Precise pointers that are wrong | under 2% | under 5% |

## What each polished app gets

| App | Pointing | Step detection | Setup |
|---|---|---|---|
| Excel, Word | Accessibility (ribbon, dialogs) plus cell and range positions from Office's automation interface | Office change events and accessibility events | None |
| FL Studio | FL's highlight calls, hint-bar hover check, memory, vision for the rest | Controller script (the existing probe) | Script copied once, needs a MIDI input |
| Blender | Editor areas from the add-on narrow the crop; vision inside it | Add-on reports mode, selection, modifiers, active tool | Add-on installed once |

Diagnosis tasks ("the piano sounds robotic", "why is this total wrong") use the same flow on every app: gather evidence from pack state or a capture, point at the evidence, offer fixes as chips, guide the chosen fix, check the result.

## Stack

- Python 3.12, one small new codebase, managed with `uv`.
- PySide6 with Qt Quick for the overlay and command bar: GPU-drawn, spring animations, click-through, never takes focus, excluded from our own captures.
- Accessibility through Windows UI Automation, in its own process with a cache, because tree queries can be slow.
- Mouse and keys through Raw Input, not a low-level hook, which stalls the system mouse whenever Python is busy.
- Text reading, speech and other heavy work in separate processes.
- `anthropic` SDK, streaming.

Modules: `sources` (accessibility, vision, and one folder per app pack), `engine` (steps, conditions, skip-ahead, mistakes, pause), `locator`, `brain` (planner, recipes, diagnosis), `stage` (overlay, command bar, voice), `lab` (record, replay, eval).

## Milestones

Days are working days for one person with Claude Code. Each milestone ends in something you can run.

| # | Milestone | Days | Done when |
|---|---|---|---|
| 0 | **Truth run.** Accessibility survey of Excel, Word, FL and Blender: which controls have names and rectangles, and how fast the "under the mouse" query is. FL probe with hint text and highlight calls. | 1–1.5 | We know which source covers which part of each app. |
| 1 | **Feel slice on two apps.** Overlay, engine and source interface, with two hand-written recipes: an Excel chart through accessibility and FL reverb through the script. No model. | 3–4 | Both tasks run end to end; next step under 100 ms; overlay stays on top and never takes focus. The same engine drives both. |
| 2 | **Brain on accessibility apps.** Command bar, planner, tree digest, name resolution, chips. | 3 | Unscripted requests work in Excel, Word and Settings; median first step under 2 s. |
| 3 | **Vision tier.** Cloud locate, click-then-check, memory, labelled set, model comparison. | 3–4 | A request works in an app Gnomon has never seen; wrong precise pointers under 5%. |
| 4 | **Packs.** Office state and events; FL pack finished; Blender add-on; five to ten recipes per app. | 4–6 | The speed targets for polished apps hold on all four. |
| 5 | **Diagnosis.** "Sounds robotic" in FL and one Excel case. | 2–3 | The cause is found on three test files per app and the fix is guided. |
| 6 | **Polish.** Off-script states, hold-to-speak, optional voice, recap card, one-click pack setup. | 3–4 | A new user completes tasks in two apps without help. |
| 7 | **Evaluation and demo.** | 2 | Report tables filled; demo rehearsed. |

Total: about 21–28 days.

Why two apps in the first slice: an interface designed around FL alone would come out FL-shaped. Excel through accessibility needs no install and covers the largest group of apps, so it is the backbone; FL proves the pack path.

If time runs short, cut in this order: Blender pack, voice, the second diagnosis case, recipes beyond three per app.

Off-script behaviour keeps the rules you already set: skip ahead when a later condition is met, short local correction for known mistakes, a quiet amber signal with a Resume control for anything unexpected, and no nagging.

## Risks, and what Milestone 0 settles

| Risk | If it fails |
|---|---|
| Accessibility queries are slow or patchy in parts of Office | Cache the tree, subscribe to events instead of polling, vision for the gaps |
| FL blocks UDP from scripts, or its hint text is vague | File fallback already in the probe; hover check only where the hint is specific |
| Blender exposes areas but not individual buttons | Expected; vision inside the area crop, remembered after the first hit |
| Vision steps feel too slow on unknown apps | Soft highlight at once, faster model for the step check, memory so repeats are instant |
| The scope is too wide for the time | The cut order above; the core plus two polished apps is still a complete product |

Checked on this machine on 2026-11-16: Excel and Word are installed. Blender was not found in the usual folders. FL's bundled controller scripts use `ui.getHintMsg`, `ui.getFocusedFormCaption`, `ui.crDisplayRect`, `ui.scrollWindow` and `channels.getTargetFxTrack`. None of the sources has been run from our own code yet.

## Needed from you

1. The deadline and what the course grades (live demo, video, report).
2. For FL: a MIDI input to attach the script to (an existing controller, or permission to install loopMIDI), and permission to copy the script into `Documents\Image-Line\FL Studio\Settings\Hardware\`.
3. For Blender: whether it is installed somewhere unusual, or should be installed when its milestone comes.
4. Whether to `git init` this folder.
5. Whether Gnomon may scroll an app's view to bring a target into sight. It changes the view, never the document. Default: no.
