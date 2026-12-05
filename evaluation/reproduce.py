"""One command for an independent reviewer (criterion 13): reruns the main test, the failure
cases and the trace numbers, and compares them with what EVALUATION.md and REPORT.md report.

    cd gnomon
    uv sync
    uv run python ../evaluation/reproduce.py

Any OS, no API key, no apps, no network. Tolerance: the test counts and trace numbers are exact
(they come from committed inputs); the timings inside the traces are recorded values, so they
match exactly too. Live latencies are not rerun here (they need Windows, the apps and a key).
Exits 0 only if every check matches.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GN = ROOT / "gnomon"
sys.path.insert(0, str(GN / "src"))

from gnomon.lab.traces import attempts, summary  # noqa: E402

results = []


def check(name: str, ok: bool, got) -> None:
    results.append(ok)
    print(f"{'MATCH' if ok else 'DIFF '}  {name}: {got}")


def pytest(*args: str) -> str:
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args], cwd=GN,
                       capture_output=True, text=True, env={**os.environ})
    return ([l for l in p.stdout.splitlines() if l.strip()] or [""])[-1]


# 1. the main test: the whole suite
last = pytest()
expected = "204 passed" if sys.platform == "win32" else "186 passed, 12 skipped"
check("whole suite", last.startswith(expected), last)

# 2. the failure cases (Failure Matrix rows 1-8) and the security controls
last = pytest("tests/test_failures.py", "tests/test_session.py", "tests/test_security.py")
check("failure and security tests", "passed" in last and "failed" not in last, last)

# 3. the trace numbers reported for the committed traces (evaluation/traces/summary.md)
rows = [a for d in sorted((ROOT / "evaluation" / "traces").iterdir()) if d.is_dir() for a in attempts(d)]
done = sum(a.outcome == "done" for a in rows)
check("trace attempts / done", (len(rows), done) == (5, 3), f"{len(rows)} attempts, {done} done")
success = next(a for a in rows if a.request.startswith("continue with synth"))
check("success trace: first step 1.91 s, goal ok, $0.094",
      (round(success.first_step_s, 2), success.goal_ok, round(success.cost, 3)) == (1.91, True, 0.094),
      (round(success.first_step_s, 2), success.goal_ok, round(success.cost, 3)))
fault = next(a for a in rows if a.request == "add a soft synth")
check("spend-cap fault trace: no plan, nothing spent", (fault.outcome, fault.cost) == ("no plan", 0.0),
      (fault.outcome, fault.cost))
print("   " + "\n   ".join(summary(rows)))

# 4. the broken-contract check (criterion 12)
p = subprocess.run([sys.executable, str(ROOT / "evaluation" / "broken_contract.py")], cwd=GN,
                   capture_output=True, text=True)
caught = p.stdout.count("caught    ")
check("broken contracts caught", p.returncode == 0 and caught == 6, f"{caught}/6 caught")

print(f"\n{sum(results)}/{len(results)} match")
sys.exit(0 if all(results) else 1)
