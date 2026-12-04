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
