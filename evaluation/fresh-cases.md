# Fresh cases (held out)

Written on 2026-12-05 at ~22:20, before any of them was run, and committed before the drill (the commit time and the SHA-256 in `fresh-cases.sha256` prove the cases weren't edited after the results came in). None of these requests, or a near copy, appears in the development logs (`evaluation/trace-summary-all-runs.md`) or the planner evaluation sets (`gnomon/src/gnomon/lab/requests*.yaml`). **No code or prompt is changed between the first and the last case.**

Type each request into Gnomon's bar (Ctrl+Alt+G) exactly as written, follow the ring, and don't help it beyond what a first-time user would do.

| # | App, start state | Request (type exactly) | Acceptance test: final state | Checked by |
|---|---|---|---|---|
| F1 | Excel, `evaluation/baseline/workbooks/F1_gnomon.xlsx` | let me filter the orders by any column | Filter buttons on the header row (AutoFilter on A1:I151) | `check.py F1` (saved file) |
| F2 | Excel, `F2_gnomon.xlsx` | keep the headers visible when I scroll down | Panes frozen at A2 | `check.py F2` (saved file) |
| F3 | Excel, `F3_gnomon.xlsx` | show the average unit price under the table | A cell below the table holds `=AVERAGE(G2:G151)` | `check.py F3` (saved file) |
| F4 | Word, a copy of `gnomon/fixtures/report.docx` | make the page margins narrow | Layout > Margins > Narrow (0.5") | By eye: a screenshot of the ruler or Margins menu |
| F5 | Word, same copy | put a table of contents at the start | A table of contents field at the top | By eye: a screenshot |
| F6 | FL Studio, `Project_4.flp` | rename mixer insert 1 to Lead | Insert 1's name reads "Lead" | By eye: a screenshot of the Mixer |
| F7 | FL Studio, same project | mute the second channel | Channel 2's mute light is off | By eye: a screenshot of the Channel Rack |

**Threshold for "the user can accept the result"** (criterion 2): Gnomon reports the task done (`task_done`), **and** the final-state check passes. Gnomon's own "done" is trusted without review only when every step was confirmed by a fact. If any step was *assumed* and then checked by screenshot (`assumed_then_checked > 0` in the trace summary), the result needs the user's review, because a screenshot check is a model's judgment, not a fact.

**After the drill:** save each Excel workbook, then run
```
cd gnomon
uv run python ../evaluation/baseline/check.py
uv run python -m gnomon.lab.traces runs/<today's run folder> --md ../evaluation/fresh-cases-results.md
```
