# Side questions: first check (2026-12-04)

Decision 97 in `docs/DECISIONS.md`. Code: planner kind `answer` in `gnomon/src/gnomon/brain/prompt.py`; `Outcome.answer` in `brain/session.py`; `Engine.on_answer` / `on_dismiss_answer` in `engine/engine.py`; the answer box on the card in `stage/overlay.qml`; `SessionMemory.answered` in `brain/memory.py`. Tests: `gnomon/tests/test_side_questions.py`. Live check: `gnomon/src/gnomon/lab/side_questions_check.py`. Results: `gnomon/src/gnomon/lab/side_questions_results/*.jsonl`.

## What it does

The user can ask a question instead of a task, such as "what does SUM do?" or "why this step?", in the same bar as any request.

- **How the planner answers:** with kind `answer`, in 1–3 sentences and at most 60 words.
- **Where the answer appears:** in a box on the card, under the question.
  - During a task, it sits on the step card. It goes when the step changes or when the user clicks Got it.
  - When no task is running, it gets a card of its own.
- **A running task keeps running.** The engine never receives a new plan.
- **Follow-up memory:**
  - keeps the question and answer as an episode, so "ok, do that" can refer to it;
  - reopens the task the question was asked during.
- **Questions that are really requests** ("how do I add a chart?") still get a plan.

## Offline tests (no key, no Office, any OS)

`cd gnomon && python -m pytest tests/test_side_questions.py`: 6 tests. Whole suite: 112 pass on Windows and with the Windows libraries blocked.

## Live check (Opus 5.5 fast, saved Excel context, no screenshot, one run each)

| Case | Request | Expected | Got | Pass |
|---|---|---|---|---|
| what_sum | what does SUM do? | answer | answer: "SUM adds up numbers. For example, =SUM(B2:B7)…" | yes |
| why_dollar | why do people write $B$2 instead of B2? | answer | answer: "The dollar signs make the reference absolute…" | yes |
| how_chart | how do I add a column chart of the sales? | plan or recipe | the `excel_chart` recipe | yes |
| why_step | why do I need to select A1 first? (asked at step 2 of a running task) | answer | answer: "Excel's formatting buttons… only change the cells that are selected…" | yes |

**Result: 4 of 4.**
- **Cost:** $0.18 in total. The first call cost $0.11 because it wrote the changed instructions to the cache; the others cost about $0.02 each.
- **Time to a full answer:** 1.0–7.2 s. Answers aren't streamed, so the user waits for the whole answer.
- **Rescore with no key:** `python -m gnomon.lab.side_questions_check --rescore`.

## Limits

- n = 4, one app, no screenshot. This shows the mechanism works; it does not measure quality.
- A 7 s answer is slow. Streaming the answer text onto the card would show the first words in about 1–2 s; that's future work.
- Not yet tried in a live run.

---

# Version 2: the question popup, answered by Sonnet (built 2026-12-04, evening)

Version 1's code was reverted at the user's request (`7c710f8`); version 2 replaces it. Plan and reasons: `docs/ARCHITECTURE.md`; decisions 99–100 (101, the Opus comparison, is still only proposed). What changed for the user: questions have their own popup (Ctrl+Alt+W, or the **?** on the card) instead of the command bar, and the answer streams in. The command bar is for doing things again: a question typed there goes to the planner, which has no answer kind any more.

## What was built

| Piece | Where |
|---|---|
| The call: Sonnet 5.5, thinking off, low effort; cached instructions + the app's fact list; per question the screenshot, live facts, controls, the running plan with the current step, follow-up memory and the popup's last 4 Q&As; plain text streamed; `SHOW:`/`GUIDE:` lines held back while streaming and parsed; ledger tag `[question]`; a cancelled question stops reading the stream | `brain/ask.py` |
| The popup: its own window, frameless, on top, out of captures; drag by the header, resize from the corner, place and size remembered per app (`%LOCALAPPDATA%\Gnomon\popup.json`); focus only when opened or clicked; Enter sends, Esc gives the keyboard back (closes when empty); never closes by itself; Show me / Guide me / Tell me more under each answer | `stage/popup.py`, `stage/popup.qml` |
| The card: a **?** button; **Answers (n)** reopens a closed popup | `stage/overlay.qml` |
| Show me: the named control through the adapters' locate (accessibility, geometry), then vision; a temporary ring with a ping, gone after 4.5 s or the next click | `app.py` `_show_me`, `overlay.qml` |
| Guide me: the suggested request planned as if typed in the bar | `app.py` `_guide` |
| Follow-up memory: a popup question is a note on the task running or last finished in that window (no pause and reopen); with no task, a question-only entry | `brain/memory.py` `note()` |
| Never touches the engine; Stop and closing the popup drop an answer still arriving; typing and clicks in the popup never count as actions in the app | `app.py` |

## Tests (offline)

`tests/test_ask.py` (13): markers hidden even when split across chunks, text streams at once unless the line could still be a marker, plan text, the question's contents, streaming with a fake client (cost, ledger tag, plain text, cache marker), cancelling, memory notes (3 cases), and in the app: an answer never reaches the engine, and a closed popup drops its answer. `tests/test_ui_controls.py`: typing and clicks in the popup aren't the app's. **124 pass.** The popup and card were also rendered offscreen (layout only: the offscreen renderer has no usable fonts).

## Live check (`python -m gnomon.lab.ask_check`)

Conditions: the saved FL and Excel contexts with their screenshots (local only), Sonnet 5.5, 6 cases: 3 FL "why" questions during a hand-written reverb plan, one "Tell me more", 2 Excel. Pass is mechanical: an answer, ≤ 60 words (≤ 200 for more), no markdown, no marker leaked. Quality is for a person to judge: the answers are in the results files.

| Run | Pass | First words shown (median, max) | Cost (total, median per question) | Results |
|---|---|---|---|---|
| 1 | 5/6 (Excel `$B$2`: 70 words) | 0.73 s, 1.47 s | $0.040, $0.0067 | `ask_results/20261204-221406.jsonl` |
| 2 (word limit worded more firmly) | 5/6 (Excel `$B$2`: 62 words) | 1.04 s, 1.26 s | $0.039, $0.0066 | `ask_results/20261204-221436.jsonl` |

- **Against version 1:** first words in about 1 s instead of a full answer after 1–7 s; about 0.7 cents a question instead of about 2 (warm cache) to 11 (cold).
- **Cache:** the first question writes ~1,400 tokens of instructions and fact list; the next ones read them.
- **The context earns its keep:** in run 2, "Tell me more" about the piano's mixer track noticed from the facts that the piano was still routed to Master, and said to check the routing before adding the effect.
- **Show me** named a control in 4 of 6 answers per run (`Slot 1`, `Insert 1`, `Bold`).
- Rescore without a key: `python -m gnomon.lab.ask_check --rescore`.

**Added after the live check (decisions 103-104):** a **Screen** setting in the popup, on by default and sticky, decides whether a screenshot goes with a question; its control is a dim camera by the input that shows its label and an info icon on hover. The live check above sent a screenshot with every question (as Screen on does); questions without one are not measured yet, and neither is the screenshot's effect on the time to the first words.

## Limits

- n = 6 per run, two apps, one saved screenshot each; not yet used in a live run by the user.
- The 60-word limit is soft: one Excel answer ran 62–70 words in both runs. Left as is: the popup scrolls.
- Show me and Guide me are tested offline only; the popup's drag, resize, focus rules and the Show me ring need a live run.
- Decision 101 (asking on Opus with the plan's cache) is not measured.
