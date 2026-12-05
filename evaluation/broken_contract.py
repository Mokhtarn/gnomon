"""Criterion 12: does a targeted test detect a broken contract, and do valid workflows still
complete after a change?

For each contract below, this copies gnomon/src and gnomon/tests to a temporary folder, breaks
the contract with one small edit (the working tree is never touched), and runs the test that
guards it. A contract is "caught" when that test fails on the broken copy. Then it runs the whole
suite on the unbroken code: every valid workflow still has to pass.

    cd gnomon
    uv run python ../evaluation/broken_contract.py

Results of the last run are in evaluation/broken-contract.md.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GN = ROOT / "gnomon"

# (contract, file, original text, broken text, the test that guards it)
BREAKS = [
    ("Plan-declared reads never act: 'Delete...' is blocked",
     "src/gnomon/core/reads.py", 'BLOCK_PREFIX = ("Add", "Delete",', 'BLOCK_PREFIX = ("Add",',
     "tests/test_security.py::test_reads_reject_every_acting_path_the_fixture_asks_for"),
    ("A step already true before the user acts is rejected",
     "src/gnomon/brain/checks.py", "    _already_true(steps, params, ctx, add)\n", "    pass\n",
     "tests/test_brain.py::test_a_step_already_true_before_the_user_acts_is_rejected"),
    ("The spend cap reaches the user as an error, not a dead thread",
     "src/gnomon/brain/session.py", "        except BudgetExceeded as e:", "        except KeyError as e:",
     "tests/test_session.py::test_spend_cap_stops_the_call_and_the_user_sees_why"),
    ("Fast-mode rate limit retries at standard speed",
     "src/gnomon/brain/planner.py", '            req.pop("speed")\n', "            pass\n",
     "tests/test_failures.py::test_fast_mode_rate_limit_falls_back_to_standard_speed_and_the_plan_runs"),
    ("A plan with check errors gets one repair round",
     "src/gnomon/brain/session.py", "        if checked.errors:\n", "        if False:\n",
     "tests/test_session.py::test_a_plan_with_errors_gets_one_repair_round"),
    ("The engine steps back when a step's `needs` breaks",
     "src/gnomon/engine/engine.py",
     "            j = self.pos - 1                    # this step only makes sense while `needs` holds",
     "            j = None",
     "tests/test_engine_plan.py tests/test_goal.py tests/test_engine_fl.py"),
]


def pytest(cwd: Path, args: list[str]) -> tuple[int, str]:
    env = {**os.environ, "PYTHONPATH": str(cwd / "src")}       # the copy wins over the installed package
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args],
                       cwd=cwd, env=env, capture_output=True, text=True)
    last = [l for l in p.stdout.strip().splitlines() if l.strip()][-1:] or [""]
    return p.returncode, last[0]


def main() -> None:
    rows = []
    for contract, rel, old, new, test in BREAKS:
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "gnomon"
            shutil.copytree(GN / "src", dst / "src", ignore=shutil.ignore_patterns("__pycache__", "runs",
                            "contexts", "compare_runs", "blind", "vision_set", "*_results", "knowledge_runs"))
            shutil.copytree(GN / "tests", dst / "tests", ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(GN / "fixtures", dst / "fixtures")
            f = dst / rel
            text = f.read_text(encoding="utf-8").replace("\r\n", "\n")
            assert text.count(old) == 1, f"{rel}: the original text moved; update BREAKS"
            f.write_text(text.replace(old, new), encoding="utf-8")
            code, last = pytest(dst, test.split())
        caught = code != 0
        rows.append((contract, rel, test, "caught" if caught else "NOT CAUGHT", last))
        print(f"{'caught    ' if caught else 'NOT CAUGHT'}  {contract}  ({last})")
    code, last = pytest(GN, [])
    print(f"\nUnbroken code, whole suite: {last}")
    out = ["| Contract broken | Edit in | Guarding test | Result | pytest on the broken copy |", "|---|---|---|---|---|"]
    out += [f"| {c} | `{r}` | `{t}` | **{res}** | {l} |" for c, r, t, res, l in rows]
    out += ["", f"Unbroken code, whole suite: {last}"]
    print("\n".join(out))
    sys.exit(0 if all(r[3] == "caught" for r in rows) and code == 0 else 1)


if __name__ == "__main__":
    main()
