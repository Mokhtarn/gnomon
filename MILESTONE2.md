# Milestone 2: the model writes the plan

Status: approved 2026-12-01. **Built except the live session** (2026-12-02); see "Progress".

## Progress (2026-12-02)

| Step | State |
|---|---|
| 1. Context gathering | Done: app-area screenshot (with menus and dialogs) taken at hotkey time, facts, control names |
| 2. Planner | Done: streamed, step 1 handed to the engine as soon as it's complete; local checks per step; one repair round |
| Model choice | **Opus 5.5 fast mode** (median 1.85 s to step 1). Blind-checked by Codex: `research/codex-eval/report.md`, which also found Gnomon bugs, now fixed |
| 3. Command bar and chips | Done: Ctrl+Alt+G, its own focusable window; question chips; Done button |
| 4. Screenshot-checked steps, quiet re-plan | Done: such steps move on after a 0.8 s pause or Done, checked in the background (Sonnet), stepped back with a hint if not done. Detours start a re-plan; Resume uses it |
| 5. Word adapter | Done; first live use in the session |
| 6. Test set, model choice | Done (12 + 12 requests) |
| 7. Live session with you | **Started** (live run 1 below) |
| 8. Fixes from live run 1 (decisions 69–76) | **Built, not yet tried live:** richer Excel facts (cell and last-edited cell contents, errors as text, more formatting, `excel.busy`); per-request sheet contents (cells with formulas, error cells, charts, tables, names); the same split for Word; the fact list as a second cached block; goal check ("Checking...", continue quietly when not met); look steps. Reads measured on hidden Office instances: `research/m2-fact-reads.md`. 67 tests |

| 9. Fixes from live run 2 (decisions 77–84) | **Built, not yet tried live:** plan-declared reads (any Office property a plan needs, read only while it runs); wider Excel formatting facts (borders and more); menu steps split, and no screenshot check while a menu is open; Reroute instead of quiet re-plans; other sheets' contents per request; the crash logger fixed; `excel.busy` removed. 76 tests |

Not yet: the Channel Rack highlight in FL (needs FL open once to read its window type).

### Live run 4 (2026-12-03 afternoon, Excel then Word, with Milestone 3's vision on; run `gnomon/runs/20261203-132358`)

| Request | What happened | Verdict |
|---|---|---|
| "add the mode as a function, and make it really look like a hefty cell with borders" | 7 steps.
- **The mode formula worked:** a typo got "Function name misspelled. Retype =MODE(B2:B7)".
- **The menu split worked:** opening Borders was its own step, and the next step was the pick (decision 78).
- **Then it looped:** "Thick Box Border" draws a **medium** line (Excel's weight −4138). The plan waited for `"thick"`, and its goal read weight 4. Every time the menu closed with the step undone, the step's `needs: menu.open` sent the user back to "open Borders", 4 times. | **Loop: fixed** (decision 93) |
| The user switched to Sheet1 mid-plan and pressed **Reroute** | A new plan from where they were: back to Sales, then the remaining steps, first step after 3.8 s. Then the same border loop | **Reroute works** |
| Word: "make this a big fancy title" | The repair round fixed an already-true first step.
- **The Title step's way in worked:** the ring was on Styles, with "Title is hidden: open Styles here first" (decision 85). Then the ring was on Title in the open gallery, and the step finished from `selection.style`.
- **But the ring flickered** between Styles and nothing about every 0.3 s. One miss asked vision for Title for nothing (Haiku unsure, then Sonnet: 3 s, 0.4 cents). | **Right; flicker fixed** (decision 94) |

- **Vision:** only that Title call and one look-ahead (Haiku, correctly "not found" while the Home tab was closed). No vision on Excel steps: accessibility found everything.
- **Cost:** $0.19 for the first Excel plan (step 1 after 5.4 s; a large plan with 4 reads), $0.09 for the reroute, $0.06 plus the repair for Word.

### Live run 3 (2026-12-03 night, Word then Excel; run `gnomon/runs/20261203-012430`)

| Request | What happened | Verdict |
|---|---|---|
| Word, first live use: "make this a title, very large, ornamental, like an ancient tome book cover title" | 6 steps: select the line, Home, Title style, font Old English Text MT, size 72, Center. All checked from facts (`selection.style/font/size/align`), and the goal held locally: no screenshot check. **The Title step had no ring:** Title sat in the Styles gallery's hidden second row, and the locator skips hidden elements. The user opened the gallery from their own knowledge; the ring then found Title at once. The font step's ring covered the whole Font group, not the font box (an empty role took the first match) | **Right; two pointing gaps** |
| "get the mean of these numbers as a function, in a nice looking cell" | 7 steps (label, `=AVERAGE(B2:B7)` content-checked, bold, Comma Style). The plan declared three reads (B9's formula, bold, number format) and its goal used them: **plan-declared reads worked live** (decision 79) | **Right** |
| "make the total underlined" | Selecting the total; the user switched to Sheet1 on purpose: the detour showed, the user pressed Resume while still on Sheet1, and the plan finished there (A8:B8 of the wrong sheet). The user: "not a big issue" | **Right** (Resume trusts the user, as designed) |

- **Speed:** step 1 after 4.9 s (Word's first request, cache write), 5.5 s, 1.8 s.
- **Cost:** $0.31 (three plans, no screenshot checks); about $3.80 spent in all.
- **No crash:** the crash log has only handled "busy" entries (decision 81 holds).

### Live run 2 (2026-12-02 evening, Excel; runs `gnomon/runs/20261202-220453`, `-220929`, `-221359`)

| Request | What happened | Verdict |
|---|---|---|
| "i wanna sum these up as a function" | Click B8, type `=SUM(B2:B7)`, Enter. The step waited for B8 to hold a SUM worth 8350 (`last_edit.*`); clicking out didn't count. The fact goal held at once: Done, no screenshot check. Step 1 after 4.9 s (the first request wrote the new cache: 13 cents) | **Right** |
| "...in a new sheet, ...look like a sum, design wise" | 7 steps: new sheet, label, formula (content-checked), select, bold, borders. A typed `=SUM(Sales)` showing `#NAME?` correctly didn't advance. Step 1 after 3.2 s. Gnomon then crashed (see below) | **Right** until the crash |
| "sum the numbers in sales up as the total on here, ... look like a total" | A look step first, only to open Sales and see its numbers (the per-request read had covered only the active sheet). Then 7 steps; the `=SUM` typo got the local correction. Two quiet re-plans (15 cents) when the user flicked to Sheet1 and back. The last step, "Click Bottom Border's arrow, pick Top and Double Bottom Border", was checked by screenshot 0.8 s after the dropdown opened, while the user was still looking for the item: "Not quite", a continuation, then Done. The ring stayed on the arrow, never on the item | **Worked, with three fixes needed** |

- **The user:** "wow, amazing stuff this run was". One complaint: the border step was checked before they could pick.
- **Crashes:** twice, about a minute into a run. Not Excel and not the accessibility worker: the crash logger dumped every thread's stack for each of 1,000+ "Excel busy, retry" exceptions that COM handles itself, and walking running threads is unsafe. It now writes only the crashing thread (decision 81). The run before this build crashed the same way.
- **`excel.busy` never changed:** Excel delays calls while a cell is edited instead of refusing them. Removed (decision 82).
- **Fixes:** decisions 77–84: Reroute replaces quiet re-plans; one action per step with menus split, plus no screenshot checks while a menu is open; plans declare the extra facts they need (`reads`); other sheets' contents per request; poll-only formatting facts.
- **Speed:** step 1 after 4.9 s (cache write), 3.2 s and 3.7 s; continuations 1.3–2.5 s to their first step.
- **Cost:** about $0.60 for the three runs; $3.49 spent in all.

### Live run 1 (2026-12-02, Excel, run `gnomon/runs/20261202-173605`)

| Request | What happened | Verdict |
|---|---|---|
| "sum of this data as a function in a new sheet" | Plan: add a sheet, then type `=SUM(Sales!B2:B7)` and press Enter. Step 1 appeared after 2.9 s. It said done at the first cell commit | **Wrong:** done without knowing the cell's contents |
| "… in sheet one" | Sheet1 tab, click A1, type the formula. Done when a cell was committed, even by clicking out without typing | **Wrong,** for the same reason |
| "there's an error" (the cell showed `#NAME?`) | The model guessed "fix the function name": it could see `#NAME?` but not the formula. A step was already true, the repair round fixed the plan, and the shorter repaired plan then "completed" instantly | **Bug** (fixed in `add8ce7`), plus missing facts |
| "still a problem" | Click A1, fix the misspelled name. Same weak completion check | Unclear |

- **Speed:** first step 2.9–4.9 s after Enter. That's slower than in the comparison (1.85 s), because the first requests also carried more context. To look at.
- **Cost:** about $0.28 for the four requests.
- **Root cause:** Excel facts reported *that* a cell was edited, not *what* is in it, so the model used "an edit happened" as its proof of done. Fix approved: richer Excel facts (decision 31 in `docs/DECISIONS.md`), with the goal check and look steps proposed (decision 30).
- **Not yet tried live:** Word, FL, question chips, screenshot-checked steps, the re-plan.

## Goal

You type what you want. The model writes a recipe, and the Milestone 1 engine runs it exactly as it runs the hand-written ones. Steps still advance locally, with no model call, wherever an adapter reports well-defined state.

The milestone is done when:

1. **Unscripted requests work** in Excel, Word and FL: about 10 test requests per app, none of them hand-written as recipes. "Work" means the plan is right, the targets are found, and the steps advance on their own.
2. **The first step appears in under 2 s** (median) after you press Enter. This is measured on every request.
3. **Detours re-plan quietly.** The new plan is ready by the time you press Resume.
4. **Nothing the model writes can run as code.** Plans are data, checked locally before use (as in Milestone 1).

Out of scope: vision pointing and the vision fallback for unknown apps (Milestone 3), new hand-written recipes (Milestone 4), diagnosis tasks like "sounds robotic" (Milestone 5), voice.

## How a request flows

```
 Ctrl+Alt+G ──► command bar opens ──► (while you type) Gnomon gathers context
                                                      │
 Enter ──► planner call (streaming) ──► step 1 arrives ──► checked ──► engine shows it
                          │                                       (later steps stream in behind it)
                          └─► ambiguous? ──► chips on the card ──► you pick ──► plan continues
```

### 1. The command bar
- **Ctrl+Alt+G** opens a small text field on the overlay. It replaces the Milestone 1 task picker; the two recipes stay reachable by typing their names.
- It's the only part of Gnomon that takes keyboard focus. Focus goes back to your app the moment you press Enter or Esc.
- **Acknowledgement in the same frame:** the card shows your request and a working state the instant you press Enter.

### 2. What the model sees (the context)
Gathering starts the moment the bar opens, while you type, so it's ready when you press Enter:

| Part | What it is | Why |
|---|---|---|
| Your request | The text you typed | |
| Screenshot | The app's window only, not the whole desktop, downscaled. The overlay is already excluded from captures | Your rule: the first planner call always includes a screenshot |
| Current facts | Every state key from the adapters, with its value | So the plan starts from where you actually are |
| Fact catalogue | For each key: name, type, one-line meaning, and whether it's well-defined | So conditions only use keys that exist |
| Control names | Excel and Word: a compact list of the visible named controls from the accessibility tree (name and kind) | So targets use the exact names Excel uses, in your language and version. This is the fuzzy-name problem from your earlier question, solved once at plan time |
| Pointing areas | FL: the panel regions Gnomon can highlight (mixer slots, plugin windows, …) | So FL targets name an area Gnomon can actually show |
| Recipes | The names and parameters of hand-written recipes | If one fits, the model just names it (fastest path) |

The fixed part (instructions, the condition language, the recipe format) sits at the start of every call and is cached by the API, so it's paid for and processed once.

### 3. The planner call
- **Output is a recipe in the Milestone 1 format.** The steps have captions, "why" lines, targets, done-when conditions, `hold`/`needs`, mistakes and watched keys. The API is asked for this exact structure (structured output), so the reply is always valid JSON in the right shape.
- **Streaming:** the reply arrives token by token. As soon as step 1 is complete and passes the checks, the engine shows it, while the later steps are still arriving. This is the main lever for the 2 s target. Without it, you'd wait for the whole plan.
- **Ambiguity:** if two things fit (e.g. two columns of numbers), the model returns a short question with choices instead of guessing. The choices appear as **chips** on the card; you click one.

### 4. Local checks on every plan (before anything is shown)
- Every condition must compile in the condition language.
- Every key a condition uses must exist in the fact catalogue.
- Every target must resolve: an accessibility name present in the control list, a cell range, or a known FL area.
- **Well-defined state only, now enforced.** A step advances locally only if its done-when uses well-defined keys. Other steps become **model-checked steps**:
  - The card shows them with a small "Done" control.
  - After you act, a quick background check (screenshot plus facts, "is this step done?") confirms it.
  - The next step shows at once; if the check says no, Gnomon steps back gently. That's your rule from 2026-11-28.

A plan that fails a check gets one automatic repair round: the errors go back to the model. If it still fails, the step is shown with its caption only and no pointer, rather than pointing at the wrong thing.

### 5. Detours re-plan quietly
When the amber state appears, Gnomon starts a re-plan in the background with a fresh screenshot, the current facts, your request and the steps already done. Resume swaps the new plan in. The engine's re-sync places you on the right step, so steps you've already completed aren't repeated.

### 6. Word joins
A Word adapter on the same pattern as Excel:
- **Facts:** selection text and position, style, paragraph formatting, document structure.
- **Pointing:** exact rectangles for text ranges.
- **Events:** selection events (about 28 ms in Milestone 0), plus a 50 ms read after each action for edits.
- **Ribbon and dialogs:** the existing accessibility adapter.

## Model and speed

- **Model:** `claude-opus-5-5` at low effort, as PLAN.md says.
- **Speed levers, to be measured before choosing:**
  - `claude-haiku-5-5` for planning and for the step checks. It's about 40 times cheaper and may respond sooner. I'd switch only where the test set shows the same plan quality, and only with your OK.
  - **Fast mode** on Opus 5.5: about 2.5 times faster output at twice the price.
  - Recipes: when a recipe fits, the model only names it, so the reply is a few tokens.
- **What I expect:** about 1–1.5 s before the first token arrives, then step 1 within about 1 s more. That's borderline for 2 s, which is why gathering context while you type and streaming step 1 matter.
- **Cost estimate** (Opus 5.5, $4 / $20 per million tokens in/out): about 3–6 cents per plan; a step check about 1 cent. Development and evaluation should stay under about $10. I'll check with you before any run expected to cost more than that.

## Evaluation

- **About 30 requests:** 10 each for Excel, Word and FL, with a starting file for each. A mix of clear ("make a pie chart of this"), vague ("make this table look better") and ambiguous ("sum this").
- **Recorded once:** for each request, Gnomon captures the context (screenshot, facts, control names). Planner runs then replay those recordings, so tuning prompts or models doesn't need you or the apps open.
- **Scored per request:**
  - the plan passes the checks
  - its targets resolve
  - its steps are right (I judge these by hand at first)
  - time to the first step
  - cost
- **One live session with you at the end:** about 20 minutes, a handful of requests across the three apps.

## Order of work

| Step | What | Days |
|---|---|---|
| 1 | API connection, context gathering (screenshot, facts, control names), context recordings | 1 |
| 2 | Planner: instructions, recipe structure, streaming with step 1 shown early, local checks, repair round | 1.5 |
| 3 | Command bar and chips on the overlay | 0.5–1 |
| 4 | Model-checked steps, quiet re-plan on detours | 1 |
| 5 | Word adapter | 0.5–1 |
| 6 | Test set, replay runs, model and speed choices | 1 |
| 7 | Live session with you | about 20 min |

About 5–6 working days. You're needed for the API key at the start, for decisions on the model and spend along the way, and for the final session.

## Risks

| Risk | If it happens |
|---|---|
| First step slower than 2 s | Measure where the time goes (gathering, first token, step 1 generation). Then try Haiku, fast mode, or more recipes. Report honestly if it stays above 2 s |
| Plans point at controls that aren't visible yet (in a closed menu or another tab) | The control list covers what's on screen; the plan opens the menu or tab first. The local check catches names that don't exist |
| The model writes conditions on facts that don't change the way it expects | The test set shows it; the instructions get examples. Model-checked steps are the safety net |
| Screenshots of your apps go to Anthropic's API | Only the app window, only when you submit or a detour re-plans. Kept in local recordings for replay; never uploaded anywhere else |

## Needed from you

1. **Approve this plan, or change it.**
2. **An Anthropic API key** (console.anthropic.com > API keys), set as the user environment variable `ANTHROPIC_API_KEY`. I can't create one for you. Nothing is set on this machine yet.
3. **A spend limit you're comfortable with** for development and evaluation. My estimate is under $10.
