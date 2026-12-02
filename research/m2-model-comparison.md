# Planner model comparison (2026-12-01)

> **Correction (2026-12-02), after an independent blind evaluation by Codex** ([codex-eval/report.md](codex-eval/report.md)).
>
> **The choice stands: Opus 5.5 in fast mode.** It was fastest in both experiments (median step 1: 1.85 s on these requests, 1.86 s on Codex's own) and scored highest, though only narrowly (92.75 vs 90.25 for Opus and 89.50 for Sonnet with thinking, out of 100, on these plans).
>
> **The scoring below is wrong in places, and favoured Opus.**
> - It was not blind.
> - It gave standard Opus 24/24 despite plans whose conditions can never come true:
>   - `contains(mixer.slots, "Delay")`, which was exact list membership at the time
>   - `changed(sheet.last_edit)` from an empty start
> - It gave fast mode the same score without judging its own plans.
> - It was stricter with Haiku and Sonnet for comparable faults.
>
> **The step-1 medians counted missing values as zero.** Fast mode was 1.85 s, not 1.77 s.
>
> **No model's plans were flawless.** The bigger problems were in Gnomon itself, all fixed on 2026-12-02:
> - Excel's edit fact was the misleading `B8#1`. It's now an address, plus an edit counter that starts at 0.
> - `contains()` on lists is exact, as before. The instructions now say so plainly, and a separate `contains_text()` is the explicit loose match for "any delay will do".
> - Plans could complete before the user acted. A new local check rejects them.
> - The planner instructions had no guidance on selections that later steps change.
> - The FL reverb recipe routed the *selected* channel. The project opens with Sampler selected, so it needed a "select the piano" step.
>
> The tables below are kept as originally written.

**Decision: Claude Opus 5.5 in fast mode** is the default planner. It was the only setting that showed the first step in under 2 s, and its plans were the best. Claude Sonnet 5.5 (thinking off) is the fallback if cost matters: about 1 s slower, a few weaker plans, a quarter of the price.

## Setup

- 12 requests: 4 each on Excel (`chart_data.xlsx`), Word (`report.docx`) and FL (`Project_4.flp`), from `gnomon/src/gnomon/lab/requests.yaml`.
- Each request uses the same recorded context: a screenshot of the app window, the current facts, the control names, and the pointing notes.
- Instructions are cached: about 4,950 tokens are read from the cache on every call after the first. Each request adds about 3,000 tokens (text plus image); answers run 500–750 tokens.
- Every plan went through the local checks, and I judged each one by hand against the expected route.
- Tool: `python -m gnomon.lab.compare`. Raw output: `gnomon/src/gnomon/lab/compare_runs/` (kept locally).

## Results

Times are the median over the 12 requests, from sending the request. "Step 1" is when the first complete step has arrived and can be shown. Plans that were a recipe name or a question have no step 1.

| Setting | First text | Step 1 | Full plan | Check errors | Correctness (of 24) | Cost per plan |
|---|---|---|---|---|---|---|
| Haiku 5.5, thinking off | 1.57 s | 2.46 s | 4.0 s | 2 | 14 | $0.0007 |
| Haiku 5.5, thinking on (low) | 1.83 s | 2.45 s | 3.9 s | 2 | 15 | $0.0007 |
| Sonnet 5.5, thinking off | 1.92–2.16 s | 2.76–3.22 s | 5.2 s | 0 | 21 | $0.012 |
| Sonnet 5.5, thinking on (low) | 2.08 s | 3.05 s | 5.3 s | 0 | 21 | $0.013 |
| Opus 5.5 (low effort) | 2.20 s | 3.74 s | 6.5 s | 0 | 24 | $0.025 |
| **Opus 5.5, fast mode** | **1.32 s** | **1.77 s** | **2.9 s** | 1 | 24 (same model) | $0.051 |

The two Sonnet ranges are from two passes.

**Correctness scoring:** 2 per request if the plan is right and its conditions would advance; 1 if it's workable with flaws; 0 if it's wrong or wouldn't run.

## What went wrong, by model

**Haiku:**
- **Wrong task.** It made a column chart for "pie chart" by picking the column-chart recipe (thinking on).
- **Wrong place.** It put the delay on Master, ignoring that the piano plays into Master. It also used the wrong cell for the total (B9 instead of B8).
- **Conditions that never come true.** "Bold" waited for an edit event, but formatting doesn't raise one. "Sort" waited for a menu, but the Sort button opens a dialog.
- **Broken conditions.** Two plans used things the condition language doesn't allow.

**Sonnet:**
- It asked an unnecessary question ("how many rows?"), which the instructions say not to do.
- It merged steps into over-long captions.
- It relied on the font box opening as a "menu", which may not be reported that way.

**Opus:**
- It noticed the tempo was already 140 and said so.
- It routed the piano off Master before adding effects or changing volume.
- It used the simplest route each time: one click in column B, then Sort Largest to Smallest.

## What this means

- **The 2 s target.** Only fast mode meets it. The rest of the wait is the first text, about 1.3–2.2 s, most of which is the model reading about 3,000 new tokens including the image.
- **Cost.** About 5 cents per plan in fast mode. Development and testing so far cost $1.37 in total.
- **Rate limits.** Fast mode has its own rate limit. On a rate-limit error the planner should retry at standard speed (to do).
- **Improvements for any model:**
  - give Excel facts for cell formatting (bold, font), so steps like "Click Bold" can be checked without a screenshot
  - say in the instructions that formatting raises no edit event
  - say that dropdowns in a font box may not count as menus
