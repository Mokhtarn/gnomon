"""Guided measurement session for Excel or Word, paced by beeps.

  python session.py excel|word [free_seconds]

Before starting: the app is maximised on the main screen, a BLANK workbook or
document is in front (Ctrl+N), and the Home tab is showing.

  countdown beeps   switch to the app; rest the mouse on the sheet/page; don't move it
  2 high beeps      click the Insert tab, then let go of the mouse again
  3 beeps           free phase: click around ribbon tabs and buttons, open a dialog
                    (Excel: Ctrl+1; Word: Insert > Table) and close it, click cells or
                    text, type a word, switch sheets in Excel
  1 long low beep   finished

All output: runs/session_<app>_<time>.log plus the usual per-script files.
"""
import os
import subprocess
import sys
import time
import winsound
from pathlib import Path

HERE = Path(__file__).parent
PY = sys.executable
ENV = {**os.environ, "GNOMON_DELAY": "0", "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}


def beep(n=1, freq=880, ms=150):
    for _ in range(n):
        winsound.Beep(freq, ms)
        time.sleep(0.08)


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("excel", "word"):
        sys.exit(__doc__)
    app = sys.argv[1]
    free = sys.argv[2] if len(sys.argv) > 2 else "45"
    log_path = HERE / "runs" / f"session_{app}_{int(time.time())}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log = open(log_path, "w", encoding="utf-8")

    def note(msg):
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()

    def run(*args):
        note("run " + " ".join(args))
        subprocess.run([PY, *args], cwd=HERE, env=ENV, stdout=log, stderr=subprocess.STDOUT)

    note(f"session {app}: switch to {app} now")
    for i in range(10, 0, -1):
        if i <= 3:
            beep(1, 660)
        else:
            time.sleep(0.23)
        time.sleep(0.77)

    run("uia_survey.py", "tree", app, "home")
    run("uia_survey.py", "hover", app, "home")

    note("click the Insert tab")
    beep(2, 1200)
    time.sleep(6)
    run("uia_survey.py", "tree", app, "insert")

    note(f"free phase, {free} s")
    beep(3, 1000)
    procs = [subprocess.Popen([PY, *a], cwd=HERE, env=ENV, stdout=log, stderr=subprocess.STDOUT)
             for a in (("uia_survey.py", "events", app, free), ("office_survey.py", app, free))]
    for p in procs:
        p.wait()

    note("done")
    beep(1, 440, 700)
    log.close()
    print(f"log: {log_path}")


if __name__ == "__main__":
    main()
