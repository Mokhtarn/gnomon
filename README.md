# Gnomon

**A guide that sits on top of a Windows app, points at the next control, and moves on the moment you've done it.** You type what you want ("add a soft synth", "make the total row stand out"). Gnomon plans the steps once, rings the control for each step, and watches the app's own state to know when you've done it. **You do every click; Gnomon never acts in your app.**

EECE 503P/798S, Fall 2026, **application path**. One-person team: Mokhtar Nasser.

## Start here

| If you want… | Read |
|---|---|
| **To try it yourself in ~20 minutes** (setup, demo files, a few chosen tasks in Excel, Word and FL, then explore) | [DEMO.md](DEMO.md) |
| **A two-hour review route** (rerun, try your own request, the depth story, assumptions to challenge) | [REVIEWER_GUIDE.md](REVIEWER_GUIDE.md) |
| The evidence for each of the 13 rubric criteria, with rerun commands | [EVALUATION.md](EVALUATION.md) |
| The report (problem, design, results, limits) | [REPORT.md](REPORT.md) |
| Architecture and API documentation | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), then [docs/adapter-interface.md](docs/adapter-interface.md) |
| Every design decision, with its reason (112 of them) | [docs/DECISIONS.md](docs/DECISIONS.md) |
| The Failure Matrix and the security analysis | [evaluation/failure-matrix.md](evaluation/failure-matrix.md), [evaluation/security/README.md](evaluation/security/README.md) |
| Traces (scrubbed run logs) and their summary | [evaluation/traces/](evaluation/traces/), [evaluation/trace-summary-all-runs.md](evaluation/trace-summary-all-runs.md) |
| The slides | [presentation/Gnomon.pptx](presentation/Gnomon.pptx) |
| Engineering practices and their impact | [evaluation/engineering-practices.md](evaluation/engineering-practices.md) |

## Check it in 2 minutes (any OS, no API key, no apps)

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```
cd gnomon
uv sync
uv run python ../evaluation/reproduce.py        # everything below in one go, compared with the report: 6/6 match
uv run pytest                                   # Windows: 207 passed. Linux/macOS: 189 passed, 12 skipped (need Win32)
uv run python ../evaluation/broken_contract.py  # 6 contracts broken one at a time; each is caught by its test
uv run python -m gnomon.lab.traces ../evaluation/traces/*   # the trace summary on the committed traces
```

**Try your own request without the apps** (needs an Anthropic key in `gnomon/.env`; ~$0.05): `uv run python -m gnomon.lab.try_request "make the June sales stand out"`. It plans the request against a saved Excel context and prints each step, the condition that ends it, and the local checks' verdict. `--context word_report` and `--context fl_project4` do the same for Word and FL.

## Run the app (Windows 10/11)

**Want a guided try with demo files and chosen tasks? See [DEMO.md](DEMO.md).** In Excel and Word, pin the ribbon first (Ctrl+F1) so Gnomon can point at its buttons.

1. **Key:** put `ANTHROPIC_API_KEY=sk-ant-...` in `gnomon/.env` (git-ignored).
2. **Spend cap:** Gnomon stops calling the API when its recorded spend reaches `GNOMON_BUDGET` dollars. The ledger is `%LOCALAPPDATA%\Gnomon\spend.jsonl`. Set the cap before starting, e.g. `$env:GNOMON_BUDGET="5"` in PowerShell.
3. `cd gnomon`, then `uv run python -m gnomon`.
4. Click into the app you want help with, press **Ctrl+Alt+G**, type what you want, and press Enter. **Ctrl+Alt+W** asks a question about what's on screen; **Ctrl+Alt+X** stops a task. All keys are in [gnomon/README.md](gnomon/README.md).

**FL Studio** also needs [loopMIDI](https://www.tobias-erichsen.de/software/loopmidi.html) with two ports, `loopMIDI Port` and `Gnomon out`, and the Gnomon script installed as an FL controller. Start loopMIDI first, then FL, then Gnomon. Setup: [research/m0-fl-notes.md](research/m0-fl-notes.md); the script is `spikes/watcher/fl_script/device_GnomonProbe.py`.

### A representative case to try

| | |
|---|---|
| **Start state** | `gnomon/fixtures/chart_data.xlsx` open in Excel (Sales, A1:B7) |
| **Request** | `make a column chart of this data` |
| **What you'll see** | Step 1 ringed in about 2–3 s: select A1:B7, then Insert, the column-chart button, and a chart type. Each next ring appears ~50 ms after you do the step |
| **Expected final state** | One column chart of A1:B7 on the sheet. Gnomon says done when Excel itself reports a chart (`sheet.charts` 0 → 1), not from a screenshot. Logged: 5 of 5 completions in the Milestone 1 runs ([evaluation/trace-summary-all-runs.md](evaluation/trace-summary-all-runs.md), runs `20261130-*`) |
| **Baseline** | The same task by screenshot-and-chat in claude.ai (protocol and results: [EVALUATION.md](EVALUATION.md), criterion 4) |

### A difficult case: where it fails

**"Smigen Boom", FL Studio** (run `20261205-024531`, scrubbed trace [evaluation/traces/fl-smigen-boom-failure](evaluation/traces/fl-smigen-boom-failure/events.jsonl)):
- **What happened:** the sample the plan needed was below the fold of FL's Browser. Vision said "not found" three times, and there was no ring for 48 s. The user asked a side question, which pointed at the Browser, and found the sample themselves. One false "That's another sound" correction also fired, because FL briefly names a loading sample "Sampler".
- **Recovery and fix (#112):** folder-by-folder steps, and a re-look after each scroll.
- **Every failure we know, and what the user sees:** [evaluation/failure-matrix.md](evaluation/failure-matrix.md).

## Repository map

| Path | What |
|---|---|
| `gnomon/src/gnomon/` | The app: `adapters/` (Excel, Word, FL, UI Automation, windows), `brain/` (context, planner, checks, vision, questions), `engine/` (the step engine, conditions), `locator/` (pointing), `stage/` (overlay, bar, popup), `lab/` (evaluation tools) |
| `gnomon/tests/` | 207 tests; replay data in `tests/data/` |
| `evaluation/` | Submission evidence: traces, Failure Matrix, security, error analysis, broken-contract check, baseline |
| `research/` | Experiments and measurements, including the independent (Codex, blind) planner evaluation in `research/codex-eval/` |
| `docs/` | Architecture, adapter interface, decisions |
| `MILESTONE0–3.md`, `PLAN.md` | The plan and each milestone's progress and live runs |
| `spikes/` | Milestone 0 measurement code |

## How it was built

By the author with Claude Code (Claude Opus 5.5) as a pair programmer, over ~5 weeks. The working record is the decision log, the milestone files and the commit history. The planner's model was chosen by an independent blind evaluation run by OpenAI's Codex, not by Claude grading its own family.
