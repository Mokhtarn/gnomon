# Evaluation complete

Both parts are complete in [report.md](report.md). Part 1 was fully written and frozen before any earlier evaluation material was opened. The user directly authorized new-run unblinding after automatic approval review initially blocked it. That block was resolved; no approval is pending.

- Primary report: report.md
- Frozen independent Part 1: report_part1_frozen.md
- Frozen rubric: rubric.md
- New blind scores: scores.csv (72 plans, 28 bad flags)
- Earlier blind scores: scores_earlier.csv (84 plans, 43 bad flags)
- Model-joined scores: scores_unblinded.csv and scores_earlier_unblinded.csv
- Model metrics: metrics_new.json and metrics_earlier.json
- Engine witness evidence: engine_witnesses.txt and engine_witnesses_earlier.txt
- Final validation: verification.json; all frozen score/input hashes match and report retains Part 1 verbatim
- New run: gnomon/src/gnomon/lab/compare_runs/20261201-200221/
- New blind bundle: gnomon/src/gnomon/lab/blind/20261201-200923/
- Earlier blind bundle: gnomon/src/gnomon/lab/blind/20261201-194454/

One comparison was launched, exactly --budget 2.7, costing $1.19612 by the harness estimate. No additional API comparison/retry occurred. Credential files were never opened, printed or copied. Application source code was not edited; the only authored file under gnomon/src/gnomon is lab/requests_codex.yaml. Nothing was committed. The harness/scorer produced their requested normal outputs.

Conclusion: Opus Fast is the speed-first candidate (new-set 96.08/100, 1.858s median step 1, $0.04766 mean response cost), but two new-set bad plans prevent calling the existing system reliable without corrections. Earlier ranking is broadly supported, while its perfect Opus correctness claim and inherited fast-mode correctness score are not.
