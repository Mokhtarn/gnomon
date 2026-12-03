# Milestone 3: vision

Status: **proposed 2026-12-03, not yet approved.** Nothing is built until you approve it.

## Goal

Gnomon points precisely where no adapter can name the target, and works in apps it has never seen.

- **FL Studio:** Windows sees only unnamed panels, so today FL gets a soft glow over a region, never a precise ring. Vision gives the ring on the slot, knob or browser item. FL's hint bar confirms it when your mouse is on it.
- **Unknown apps:** Paint, Settings, anything else. The planner already gets a screenshot. What's missing is pointing at things with no accessible name, and checking steps without facts.
- **Office gaps:** things drawn on a canvas, like chart parts and shapes. Accessibility covers the rest, and stays first.

**Your priority (2026-12-03):** speed *between* steps matters most; the first step in about 3 s is fine. So the design keeps vision off the path between steps wherever it can.

The milestone is done when:

1. **Wrong precise rings under 5%** on a labelled set of about 150 targets: FL, Office canvas items and two unknown apps. When Gnomon isn't sure, it shows the soft region instead, and that counts as "not pointed", not as wrong. It should point precisely at 80% or more.
2. **Between steps stays fast:**
   - Steps that advance on facts stay under 100 ms, as now.
   - For vision targets, the ring is **already there when the step appears** in most steps, because it was found ahead of time or remembered.
   - When it has to be found fresh, the soft region shows at once and the ring follows in about 2 s (median).
3. **FL unscripted:** the reverb request plus about 5 other FL requests, with precise rings on the slots and plugin items.
4. **Two apps Gnomon has never seen:** 3 requests each work end to end.
5. **Office costs nothing extra:** no vision call while accessibility finds the target.

Out of scope: new hand-written recipes (Milestone 4), diagnosis (Milestone 5), voice, scrolling an app for you.

## How vision pointing works

The locator ladder from `PLAN.md`, cheapest first. A rung runs only when the ones above it don't answer:

| Rung | What | Speed | Exists? |
|---|---|---|---|
| 1. Accessibility by name | Exact rectangle; hidden items get their way in (decision 85) | ~5–40 ms | Yes |
| 2. App geometry | Excel cells, Word text, FL panels (soft region only) | ~1–10 ms | Yes |
| 3. Memory | A position confirmed before, in the same window layout, still matching what's on screen | ~5 ms | Built but off; back on with vision's boxes |
| 4. Local text reading | Windows' built-in text recognition on the crop, for targets that are words (menu items, buttons with labels) | ~100–300 ms, to measure | New |
| 5. Cloud vision | The window (or the region's crop) to a Claude model: "where is X?" A box comes back, with a zoomed second look when it's unsure | ~1.5–3 s, to measure | New |

### Keeping vision off the path between steps

This is the core of the design:

1. **The plan comes with positions.** The planner already sees a screenshot. For targets visible in it, it also returns their box. Step 1's ring appears with step 1, at no extra wait.
2. **Look ahead.** While you do step N, Gnomon already locates step N+1's target if it's on screen. That target is usually already visible: the next slot, the next button.
3. **Quick re-check instead of re-finding.** When a step completes, Gnomon compares the pixels under each known box with what they were before. If they're unchanged, the ring stays valid in a few milliseconds. Only what actually moved is located again.
4. **New menus are read locally.** When a menu opens, the difference between screens isolates it, and local text reading finds the item in a fraction of a second.
5. **Remembered after confirming.** A box is remembered once it's confirmed: your mouse is on it and the app names it (accessibility, or FL's hint bar), or clicking there completed the step. The same task the next time needs no vision at all.
6. **Cloud vision is the last resort,** with the soft region shown at once while it runs.

### Confidence: when to show the ring

- **Ring:** the model's box is tight, and it agrees with a second signal (local text reading, the zoomed look, or the memory).
- **Soft region:** otherwise. It's never a ring on a guess.
- **Hover check:** when your mouse is on the ring, the app confirms it.
  - Office and most apps: the accessibility name under the mouse.
  - FL: the hint bar.
  - A mismatch drops the ring back to the region and forgets the memory.

### Steps without facts (unknown apps)

This uses what Milestone 2 already built: screenshot-checked steps. The next step shows at once after your action, and a background check (Sonnet) confirms it or steps back gently. New here:
- whatever accessibility does report for unknown apps (focused control, window title, toggles, selected items) becomes facts where it's reliable, so some steps still advance locally;
- the background check also returns the next target's box, so checking and locating cost one call.

## Choosing the model (measured, not guessed)

A **labelled set** of about 150 targets, each a screenshot plus the true box of a named control:

- **Office and the unknown apps: labelled automatically** from accessibility rectangles, which are free and exact. This tests vision on controls whose answer we know.
- **FL: labelled from your hovers.** You hover over controls, FL's hint bar names each, and Gnomon records where. About 40 targets, about 15 minutes of your time.
- **Canvas items in Office** (chart parts): labelled from Office's own object positions.

The comparison:
- **Models:** Haiku 5.5, Sonnet 5.5 and Opus 5.5.
- **Prompt formats:**
  - "return the box as JSON";
  - Claude's computer-use pointing format, which these models are trained on.
- **Image sizes:** the whole window at about 1080p, or the region crop plus a zoomed second look.
- **Measured:** whether the point lands inside the true box, the time, and the cost.

The grading is geometric (inside the box or not), so no one grades the models by judgement. Your rule about blind checks is still met.

## Order of work

| Step | What | Days |
|---|---|---|
| 1 | Labelled set and its scoring script. Office and unknown apps automatic; FL from one hover session with you | 1 |
| 2 | Model comparison on the set: pick model, format and image size. Written up in `research/` | 0.5–1 |
| 3 | Cloud vision rung: crop, call, zoomed look, confidence, ring or region | 1 |
| 4 | Keeping it fast: positions in the plan, look-ahead, the pixel re-check, memory back on with hover confirmation | 1–1.5 |
| 5 | Local text reading rung, plus menu isolation by screen difference | 0.5–1 |
| 6 | Unknown apps: generic facts from accessibility; the background check also locates the next target | 1 |
| 7 | Live sessions: FL, then two unknown apps | about 30 min of your time |

About 5–7 working days.

## Risks

| Risk | If it happens |
|---|---|
| Cloud vision is slower than 2 s per fresh target | Look-ahead and memory hide most of it; a smaller crop and a faster model; the soft region is there meanwhile |
| Models point at the wrong one of two similar controls (FL's many identical slots) | The crop narrows to the right panel first; FL's hint bar check catches it while you hover; ring only with a second signal |
| Text reading isn't installed or is too slow | It's one rung; skip it and use the cloud |
| Costs add up on unknown apps (a check every step) | The check and the next locate share one call; memory makes repeats free; measured per request |
| Screenshots go to Anthropic | As in Milestone 2: only the app window, only when needed. Nothing leaves while a game is in front |

## Needed from you

1. **Approve this plan, or change it.**
2. **Budget.** About $1.20 is left of the $5 credit. Step 2's comparison is about 150 targets × 3 models × 2–3 setups; I estimate **$3–6** at about 0.5–1 cent per Haiku or Sonnet call, more on Opus. Development and the live sessions add about $2–3. A top-up of about **$10** would cover the milestone.
3. **Which two unknown apps.** I'd suggest **Paint** and **Windows Settings**: both are installed with Windows, one is a canvas app and one is form-like. Any app you actually use is better if you have one in mind.
4. **Local text reading.** Windows has it built in. Using it from Python needs a small package from PyPI (`winrt-Windows.Media.Ocr` and its few siblings) added to Gnomon's environment. Is that OK?
5. **One FL hover session** (about 15 minutes) for the labelled set, plus the live sessions at the end.
