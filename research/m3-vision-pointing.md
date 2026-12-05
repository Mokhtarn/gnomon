# Milestone 3: which model points best (2026-12-03)

**Question:** given a screenshot of an app and a control's name, which Claude setup returns its box quickly, cheaply, and without putting a ring on the wrong thing?

**Answer:** Haiku 5.5 first, then Sonnet 5.5 only when Haiku isn't sure. This setup:
- pointed at 36 of 42 targets, 35 of them correctly (the other 6 get the soft region);
- put **1 ring on the wrong control** (2%);
- took a median 1.3 s;
- cost about 0.09 cents a target.

The zoomed second look didn't help, so it's off.

## The set

- **42 targets:** 30 in Excel (`chart_data.xlsx`, ribbon on Home, many icon-only buttons) and 12 in Word (`Document1`, ribbon collapsed, so mostly tabs and the title bar).
- **Labels:** every target is a control with a unique name. Its true box comes from Windows accessibility, which is exact and costs nothing.
- **Capture:** each window drew itself (PrintWindow), so nothing had to come to the front.
- **Excluded:** the invisible "System" menu, and the account button, whose name contains the user's name.
- **Code:**
  - `gnomon/src/gnomon/lab/vision_set.py` builds the set;
  - `gnomon/src/gnomon/lab/vision_eval.py` scores it;
  - the screenshots and the raw results stay local in `lab/vision_set/`, which is git-ignored.

**Scoring:**
- **Right** means the centre of the model's box falls inside the true box.
- **Pointed** means the model said it was sure. Only a sure answer becomes Gnomon's precise ring; the rest get the soft region.
- **Wrong ring** means sure and not right. The goal is under 5%.

The grading is geometric, so no model judged another.

## Results

| Model | Setup | Right (any) | Pointed (sure) | **Wrong rings** | Median time | Cost per target |
|---|---|---|---|---|---|---|
| Haiku 5.5 | first look | 32/42 | 28/42 | **0/42 (0%)** | 1.2 s | 0.01 cents |
| Haiku 5.5 | + zoomed look | 31/42 | 28/42 | **2/42 (5%)** | 2.1 s | 0.02 cents |
| Sonnet 5.5 | first look | 37/42 | 35/42 | **1/42 (2%)** | 1.8 s | 0.26 cents |
| Sonnet 5.5 | + zoomed look | 37/42 | 35/42 | **1/42 (2%)** | 3.3 s | 0.52 cents |
| **Haiku, then Sonnet if unsure** | first looks | 37/42 | **36/42** | **1/42 (2%)** | **1.3 s** | **0.09 cents** |

The cascade row was computed from the same calls as the rows above, not run separately: Haiku was sure on 28 (all right); of its 14 unsure, Sonnet was sure on 8 (7 right, 1 wrong) and unsure on 6. Recounted on 2026-12-05 from the raw results; it was first reported here as 32/42, a miscount.

**Settings:**
- the screenshot was downscaled to 1280 px on the long side, as for the planner;
- low effort, with structured output (`found`, the box, `sure`);
- Haiku ran with thinking off; Sonnet ran with `between_tools`;
- the run cost $0.23.

## What the misses were

- **Haiku's 14 unsure answers:**
  - icon buttons whose name isn't printed on them: Center, Fill, Clear, Borders, Save, Orientation, Zoom Out;
  - names that fit several things: More Options, Sales (a sheet tab and a header);
  - things that are hard to see: "Page down" on the scrollbar, "Format Cell Font" (the tiny dialog launcher), Coauthoring Mode.
- **Sonnet's one wrong ring:** "Zoom Out" on Word's status bar. It boxed the slider's minus area next to it.
- **The zoomed look:** it made Haiku *sure* of two wrong boxes, and it didn't change Sonnet. Off.

## What this means for Gnomon

- **Speed between steps:** a fresh look costs about 1.3 s, so the locator keeps it off the path:
  - it looks one step ahead;
  - it keeps each box while the pixels under it are unchanged, checked with a 12×8 fingerprint;
  - it remembers boxes you confirmed by hovering.
- **Cost:** about 0.1 cents a target, so a six-step FL task costs well under a cent in vision, even with no memory.
- **Not tested here:** FL. Its controls are drawn, not named, which is the main reason for this milestone. FL targets come from a hover session with the user, and these numbers may not carry over. Re-score FL once labelled.
- **Small set:** 42 targets, so ±1 target is ±2.4 points.
