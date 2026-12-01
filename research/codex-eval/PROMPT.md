# Task for Codex: an independent experiment to choose Gnomon's planner model

## Background

Gnomon is a Windows desktop guide. The user types what they want ("make a pie chart of the sales"). A Claude model (the **planner**) writes a short plan. Gnomon then shows one step at a time, points at the control, and moves to the next step by itself when the app's state shows the step is done. The user does every click.

We need to choose the planner model. The user cares most about **speed** (time until the first step is on screen), but not at the cost of plans that are wrong. A Claude model already ran one comparison. The user wants an **independent** one, designed and judged by you, without seeing anything from the earlier one until your own results are written down.

## Ground rules

1. **Stay independent until Part 1 is finished,** meaning your report section for Part 1 is written. Until then, don't open any of these:
   - `research/m2-model-comparison.md`
   - anything else under `research/` except this file and your own output in `research/codex-eval/`
   - `gnomon/src/gnomon/lab/requests.yaml`
   - `gnomon/src/gnomon/lab/compare_runs/`, except the run folder you create, and inside it only `results.jsonl` after scoring (see step 7)
   - `gnomon/src/gnomon/lab/blind/`, except the bundle you create
   - `%LOCALAPPDATA%\Gnomon\blind_keys\`
   - the git history and commit messages
2. **Never open, print or copy** `.env` (repo root) or `gnomon/.env`. They hold the Anthropic API key; the scripts read them themselves.
3. **Spending.** Part 1 spends real Anthropic credit, about $0.90 at list prices. The compare script stops by itself once total recorded spend reaches its `--budget`. Use exactly `--budget 2.7`; earlier work already spent about $1.37, and the user allowed about $1.30 more. Run the comparison **once**.
4. **Don't change any code** under `gnomon/src/gnomon/`. You may add `gnomon/src/gnomon/lab/requests_codex.yaml` and files under `research/codex-eval/`. Don't commit.
5. **Environment.** Windows. Run commands from the `gnomon/` folder with uv. It may not be on PATH; it's at `C:\Users\mokht\AppData\Local\Microsoft\WinGet\Packages\astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe\uv.exe`. Set `PYTHONIOENCODING=utf-8`.

## What to read first

A plan is only good if its conditions **become true exactly when the user has done the step**, given how Gnomon gets its facts. Learn these before writing your rubric:

- `gnomon/src/gnomon/brain/prompt.py` holds the exact instructions every planner model receives: the plan format, what `done_when`, `hold`, `needs`, `mistakes` and `watch` mean, and the condition language. (It contains two hand-written example plans. They are part of the instructions, not results.)
- `gnomon/src/gnomon/engine/engine.py`, top docstring and `_resync`, shows how steps advance, skip ahead and step back.
- **Adapter docstrings:** what each fact means and **when it updates**.
  - `gnomon/src/gnomon/adapters/office_excel.py`
  - `office_word.py`
  - `uia.py`
  - `fl/mapping.py`
  - `fl/panels.py`
- `gnomon/src/gnomon/brain/checks.py` shows what the local checks catch before a plan is used.
- `gnomon/src/gnomon/brain/planner.py` has the model settings you'll compare: `haiku`, `haiku_think`, `sonnet`, `sonnet_think`, `opus`, `opus_fast`.
- **The recorded app states the planner sees:** `gnomon/src/gnomon/lab/contexts/<excel_sales | word_report | fl_project4>/`, each with `context.json` and `screen.jpg`. To print exactly what the model reads:
  ```
  uv run python -c "from pathlib import Path; from gnomon.brain.context import Context; print(Context.load(Path('src/gnomon/lab/contexts/excel_sales')).to_text())"
  ```

Use your own knowledge of Excel, Word and FL Studio 2025 for what the right routes are.

## Part 1: your own experiment

1. **Write your rubric** to `research/codex-eval/rubric.md` before anything else. Use whatever dimensions and points you think best capture "this plan will guide the user correctly". Fix it now; don't change it after you've seen plans.
2. **Write 12 requests:** 4 for each context (`excel_sales`, `word_report`, `fl_project4`). Make them realistic things a learner would ask, with a mix of easy, medium and vague ones.
3. **Write your reference solution for each request** before running anything: the route you'd expect and how a good plan would detect each step. Save the requests as `gnomon/src/gnomon/lab/requests_codex.yaml`, a YAML list of `{context, request, expect}` with your reference in `expect`.
4. **Run the comparison once.** Send its console output to a file you don't read until step 7, because it names the models:
   ```
   uv run python -m gnomon.lab.compare --models haiku,haiku_think,sonnet,sonnet_think,opus,opus_fast --requests src/gnomon/lab/requests_codex.yaml --budget 2.7 > ../research/codex-eval/compare_log.txt 2>&1
   ```
   It may stop early when the budget is reached; that's expected.
5. **Blind the plans.** Get the new run folder's name from a directory listing of `src/gnomon/lab/compare_runs/` (the newest one), without opening its files. Then:
   ```
   uv run python -m gnomon.lab.blind make src/gnomon/lab/compare_runs/<that folder>
   ```
   This makes a bundle under `src/gnomon/lab/blind/<new name>/`. In it, each request's plans are labelled P1, P2, … in a random order, and the key is stored outside the repo.
6. **Score every plan blind** with your rubric. Copy the bundle's `scores_template.csv` to `research/codex-eval/scores.csv`; you may rename or add score columns. Give a one-line reason for every deduction. Then un-blind:
   ```
   uv run python -m gnomon.lab.blind score src/gnomon/lab/blind/<new name> ../research/codex-eval/scores.csv
   ```
   The scorer sums these numeric columns: `goal`, `conditions`, `targets`, `economy`, `clarity`. If your rubric uses other dimensions, map them onto those columns, or compute your own totals with a short script that joins your scores with the key file it names.
7. **Speed and cost.** Only now read `results.jsonl` in your run folder, and `compare_log.txt`. For each model give the median `timings_ms.step1` (first step ready to show), the median `timings_ms.total`, and the cost per plan.
8. **Write Part 1 of `research/codex-eval/report.md`:**
   - quality per model
   - speed and cost per model
   - every plan that failed badly, with its model and why
   - your recommendation, given that the user cares most about speed

## Part 2: re-judge the earlier plans (only after Part 1 is written)

This checks whether the earlier judge's scoring was biased, using the same plans it scored.

1. Score the earlier bundle, `gnomon/src/gnomon/lab/blind/20261201-194454/` (84 plans, 12 requests, labels shuffled per request), **with your rubric**. Then un-blind it with `blind score` into `research/codex-eval/scores_earlier.csv`.
2. Now read `research/m2-model-comparison.md`, the earlier judge's results. In Part 2 of your report, say:
   - where your scores disagree with it, and why
   - whether its ranking is supported, and by how much
   - whether its choice of requests, or the way it scored, favoured any model

Be direct. If the earlier judge was biased or wrong, say so with examples.
