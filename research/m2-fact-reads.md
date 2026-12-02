# Measured: the richer Office fact reads (2026-12-02)

Decision 69 asked to measure the new reads. Script: `gnomon/src/gnomon/lab/measure_office.py` (`uv run python -m gnomon.lab.measure_office`).

## Method

- Hidden Excel and Word instances of the script's own (`DispatchEx`, `Visible = False`), so nothing appears on screen. The script refuses an instance that already has files open, so it can't touch the user's.
- Test files opened read-only: `fixtures/chart_data.xlsx` (Sales A1:B7) with `=SUMM(B2:B7)` typed in B8 (the live run's `#NAME?` case) and `=SUM(B2:B7)` in B9; `fixtures/report.docx` (6 paragraphs).
- Larger files built in memory and never saved: a 5000 × 12 sheet (values, a `=SUM` column, 3 `#DIV/0!` cells, 2 charts); an 800-paragraph document (4 headings, a table), cursor near the end.
- Medians over 30–50 reads (3–5 for per-request reads).

**Caveat:** hidden instances. A visible Excel or Word, with screen updating on, may be slower. Re-measure live from the adapters' `read_ms` lists.

## Results

Each Office call costs ~0.1–0.5 ms in Excel and ~2–3 ms in Word. The only expensive Excel calls fetch collection objects: `Worksheets` ~2.8 ms, each sheet's name ~3.5 ms. Word's `Paragraphs(i)` is O(i): 60 paragraphs took 594 ms by index and 289 ms walked with `First`/`Next`.

| Read | Test file | Larger file |
|---|---|---|
| Excel continuous, on events and polls | 9.9 ms (max 36) | 8.5 ms (max 14) |
| Excel continuous, full (sheet list, chart types) | 13.7 ms | 20.2 ms |
| Excel per request | 22 ms | 51 ms (errors 20, charts 17) |
| Word, selection event | 26 ms | 30 ms |
| Word, poll | 36 ms | 52 ms |
| Word, full poll (every 4th) | 107 ms | 187 ms |
| Word per request | 78 ms | 472 ms (paragraph styles 322) |

For comparison, before this change Word did a full read on **every** poll: 135 ms on the test file and 278 ms on the larger one, against a 120 ms poll interval. That's now one poll in four.

## What the reads return (test file)

- Excel, B8 after typing `=SUMM(B2:B7)`: `last_edit.formula = "=SUMM(B2:B7)"`, `last_edit.value = "#NAME?"`, `last_edit.text = "#NAME?"`. Per-request `errors`: `["Sales!B8 #NAME? (=SUMM(B2:B7))"]`. Cells: `{"A1": "Month", "B1": "Sales", "A2": "Jan", "B2": "1200", ..., "B9": "8350   [=SUM(B2:B7)]"}`.
- Word: `selection.paragraph = 3`, `selection.color = "auto"`, `selection.list = ""`, paragraph texts read in one call; per request, the outline as `"3 [Normal] Highlights"` lines, page setup in cm, 1 page.

## Findings that changed the code

1. **Formula vs Formula2.** Setting a formula through the old `Formula` property adds an `@` to unknown functions (`=@SUMM(...)`). The adapters read `Formula2`, which is reachable through pywin32's generated wrapper on this Excel, so a formula typed in the cell reads back as typed.
2. **`Range.Resize` is mapped differently by pywin32's early binding** and returned a block of the wrong size. The per-request read now builds the block from its corner cells.
3. **Read levels** (decision 74). Excel reads the sheet list and chart types on every 5th poll, on sheet events, and when the chart count changes. Word reads selection facts on events, adds texts on every poll, and adds styles and document-wide facts on every 4th poll. Word walks paragraphs instead of indexing them.
