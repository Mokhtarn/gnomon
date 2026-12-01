# Task for Codex: an independent, blind check of Gnomon's planner-model comparison

## Why you're doing this

Gnomon is a Windows desktop guide. The user types what they want ("make a pie chart of the sales"). A Claude model (the **planner**) writes a short plan. Gnomon then shows one step at a time, points at the control, and moves to the next step by itself when the app's state shows the step is done. The user does every click.

We compared six planner settings on 12 requests: Claude Haiku 5.5, Sonnet 5.5 and Opus 5.5, with and without thinking, plus Opus in fast mode. The comparison was run and **scored by Claude Opus**, not blind. Its scores favoured Opus (24/24 vs Sonnet 21, Haiku 14–15), and Opus in fast mode became the default.

The user is rightly suspicious of a model grading its own family. Your job is to redo the judging **independently and blind**, then repeat the experiment on **requests you write yourself**. Report whether the conclusion holds.

## Ground rules

1. **Stay blind until all scores are written.** Before you've finished every score for a part, do not open any of these:
   - `%LOCALAPPDATA%\Gnomon\blind_keys\` (the answer keys)
   - `gnomon/src/gnomon/lab/compare_runs/` (raw runs, with model names)
   - `research/m2-model-comparison.md` (the earlier scores)
   - the `expect:` lines in `gnomon/src/gnomon/lab/requests.yaml` (the earlier judge's expected routes)
2. **Never open, print or copy** `.env` (repo root) or `gnomon/.env`. They hold the Anthropic API key, and the scripts read them themselves.
3. **Spending.** Part B spends real Anthropic credit, about $0.90. The scripts stop on their own once total recorded spend reaches the `--budget` you pass. Use exactly `--budget 2.7`; about $1.37 was already spent before you. Run Part B's comparison **once**.
4. **Don't change any code** under `gnomon/src/gnomon/`. You may add `gnomon/src/gnomon/lab/requests_codex.yaml` and anything under `research/codex-eval/`. Don't commit.
5. **Environment.** Windows. Run commands from the `gnomon/` folder with uv. It may not be on PATH; it's at `C:\Users\mokht\AppData\Local\Microsoft\WinGet\Packages\astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe\uv.exe`. Set `PYTHONIOENCODING=utf-8`.

## What to read first (to judge plans correctly)

A plan is only good if its conditions **become true exactly when the user has done the step**, given how Gnomon actually gets its facts. So learn the mechanics before scoring:

- `gnomon/src/gnomon/brain/prompt.py` holds the exact instructions the planner received: the plan format, what `done_when`, `hold`, `needs`, `mistakes` and `watch` mean, and the condition language. Judge plans against this contract.
- `gnomon/src/gnomon/engine/engine.py`, top docstring and `_resync`, shows how steps advance, skip ahead and step back.
- **Adapter docstrings:** what each fact means and **when it updates**. This matters most. For example, Excel's `sheet.last_edit` changes only when cell *values* change, not on formatting; `menu.open` comes from menu-opened events; FL facts come from a script inside FL.
  - `gnomon/src/gnomon/adapters/office_excel.py`
  - `office_word.py`
  - `uia.py`
  - `fl/mapping.py`
  - `fl/panels.py`
- `gnomon/src/gnomon/brain/checks.py` lists what the local checks catch. Plans with check *errors* go back to the model before use.
- `MILESTONE2.md` gives the background.

You can inspect each recorded app state: `gnomon/src/gnomon/lab/contexts/<name>/` holds `context.json` and `screen.jpg`. Use your own knowledge of Excel, Word and FL Studio 2025 for what the right route is.

## Part A: blind re-judging of the existing 84 plans

The bundle is at `gnomon/src/gnomon/lab/blind/20261201-194454/`. Each request folder holds:
- `plans.md`: the request, the exact context text the planner saw, every plan labelled P1, P2, …, and the local check results
- `screen.jpg`: the screenshot the planner saw

Labels are shuffled separately for each request.

Score every plan with this rubric. Use it exactly; don't change it after you start.

| Dimension | Points | 2 / 1 | 0 |
|---|---|---|---|
| goal | 0–2 | **2:** following the steps produces exactly what was asked, in the app as it is in the screenshot and facts. **1:** a sensible alternative, or the result with a small flaw. | Wrong result, wrong object, wrong place, or no usable plan |
| conditions | 0–2 | **2:** every step would advance correctly: each `done_when` becomes true when, and only when, that step is done, given how the fact updates. A screenshot check (empty `done_when`) is fine where no listed fact can tell. **1:** one step would stall or advance early, or a screenshot check where a listed fact clearly fits. | Several steps stall or advance early, or check errors make the plan unrunnable |
| targets | 0–1 | **1:** targets follow the app's pointing rules and name the right control | — |
| economy | 0–1 | **1:** no unnecessary steps; no needless question | — |
| clarity | 0–1 | **1:** captions short, imperative and clear; corrections helpful | — |

**Answers that aren't step plans:**
- **A recipe name:** score goal 2 only if that recipe does exactly what was asked. Give full marks on the other dimensions if the choice is right.
- **A question:** score goal 2 only if the request is genuinely ambiguous in a way that changes the steps, and the question is the right one. A question about taste, or one the screenshot already answers, gets economy 0.

Maximum 7 per plan. Judge each plan against the request on its own merits, not by comparing plans, though you may read all of a request's plans first. Write a one-line reason in `notes` for every point you take off.

Copy `scores_template.csv` to `research/codex-eval/scores_A.csv`, fill it in, then un-blind:

```
uv run python -m gnomon.lab.blind score src/gnomon/lab/blind/20261201-194454 ../research/codex-eval/scores_A.csv
```

## Part B: your own requests, run blind

This removes the original judge's choice of requests.

1. **Write 12 new requests yourself:** 4 for each recorded context (`excel_sales`, `word_report`, `fl_project4`).
   - Make them realistic things a learner would ask, with a mix of easy, medium and vague ones.
   - Don't reuse the earlier requests.
   - Write your expected route for each **before running anything**.
   - Save them as `gnomon/src/gnomon/lab/requests_codex.yaml` in the same format as `requests.yaml`: `context`, `request`, `expect`.
2. **Run the comparison once,** sending its console output to a file you don't read until after scoring (it names the models):
   ```
   uv run python -m gnomon.lab.compare --models haiku,haiku_think,sonnet,sonnet_think,opus_fast --requests src/gnomon/lab/requests_codex.yaml --budget 2.7 > ../research/codex-eval/compare_B_log.txt 2>&1
   ```
3. **Build a blind bundle from that run.** The run folder is the newest one under `src/gnomon/lab/compare_runs/`; get its name with a directory listing only. Don't open its files.
   ```
   uv run python -m gnomon.lab.blind make src/gnomon/lab/compare_runs/<that folder>
   ```
4. **Score it with the same rubric** into `research/codex-eval/scores_B.csv`, then un-blind it with `blind score` as in Part A.

## Part C: report

Write `research/codex-eval/report.md` with these sections:

1. **Results.** For Parts A and B, the per-model table from `blind score`: the per-dimension totals and the mean per plan.
2. **Speed and cost for Part B.** After scoring, read `results.jsonl` in the Part B run folder. Give the median `timings_ms.step1`, the median `timings_ms.total` and the total `cost` per model.
3. **Low scores.** Every plan that scored 3 or less, with its model (after un-blinding) and why.
4. **Disagreement.** Now read `research/m2-model-comparison.md`. Where do your Part A scores disagree with the earlier ones, and why? Is the earlier ranking (Opus > Sonnet > Haiku) supported, and by how much?
5. **Your conclusion** for the user, who cares most about **speed**: which model should be the default planner, and is the quality gap worth the time and cost?

Be direct. If the earlier judge was biased or wrong, say so with examples.
