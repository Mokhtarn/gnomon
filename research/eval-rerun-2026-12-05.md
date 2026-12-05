# Planner rerun on today's code (2026-12-05, ~13:31–13:37)

**What:** Codex's 12 requests from the independent evaluation of 2026-12-01 (`gnomon/src/gnomon/lab/requests_codex.yaml`), run through the planner as the code stood at commit `0b28f71` (no code changed for this run). All 6 planner settings, one plan per request: 72 plans, **$1.43** (ledger estimate), no API errors.

**Commands:**
```
uv run python -m gnomon.lab.compare --models opus_fast --requests src/gnomon/lab/requests_codex.yaml --budget 13.9
uv run python -m gnomon.lab.compare --models haiku,haiku_think,sonnet,sonnet_think,opus --requests src/gnomon/lab/requests_codex.yaml --budget 15.6
```
Results (git-ignored, local): `gnomon/src/gnomon/lab/compare_runs/20261205-133111/` (Opus fast) and `20261205-133216/` (the other five): `results.jsonl` and `plans.md`.

## Results

| Model | Passed checks first try /12 | Step 1 median | Total median | Mean cost / plan | Screenshot-checked steps |
|---|---:|---:|---:|---:|---:|
| Haiku 5.5 | 9 | 2.08 s | 3.60 s | $0.0008 | 3 |
| Haiku + thinking | 9 | 3.60 s | 4.60 s | $0.0011 | 2 |
| Sonnet 5.5 | 8 | 2.69 s | 5.31 s | $0.015 | 3 |
| Sonnet + thinking | 8 | 2.51 s | 4.96 s | $0.015 | 2 |
| Opus 5.5 | 10 | 3.23 s | 6.37 s | $0.029 | 0 |
| **Opus 5.5 fast** | **10** | **1.32 s** | **2.48 s** | $0.059 | 1 |

- **Passed checks first try:** the plan had no error from Gnomon's local checks (`brain/checks.py`) before any repair round. In the app, a plan with errors gets one repair round. This run doesn't do the repair, so these are first-try numbers.
- **Step 1:** n = 11 per setting. The ambiguous "Add reverb to one of these sounds" is answered with a question, which has no step 1.
- **Opus fast's 2 failed plans** ("Center the report title…", "Make the section headings stand out…"): both have a step whose condition is already true before the user acts. That's the check added after Codex's evaluation (`22107c2`), so it's caught before the user sees the plan.
- **The B8 case from Codex's evaluation:** today's Opus fast plan uses the same condition, `sheet.last_edit == "B8"`. It now works because the Excel adapter reports the plain address (`22107c2`); on 12-01 it reported `B8#1`.

**Against 12-01** (same requests, then-current code): Opus fast's median step 1 went from 1.86 s to 1.32 s, and it is still the fastest setting.

## Limits

- **Not rescored.** Quality /100 and bad plans /12 on the deck are Codex's blind scores of the 12-01 plans. Today's plans are measured by the checks, timing and cost only. Claude doesn't score its own family unblinded (HANDOFF §1).
- **These requests are no longer unseen.** Their bugs were fixed after 12-01, so they're a regression set now, not fresh cases.
- **One sample per request and setting.**
