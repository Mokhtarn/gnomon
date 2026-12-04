# Side questions, version 2: a popup of their own

**Status:** agreed with the user on 2026-12-04, evening; **built the same evening, steps 1–5** (version 1 reverted first, at the user's request, so the bar no longer answers questions: "The bar stays as it is" below no longer holds). What was built and measured: `research/side-questions.md`, "Version 2".

- Decisions: 99–101 in `docs/DECISIONS.md`.
- Version 1 (decision 97, built, commit `7f466ac`) is described in `research/side-questions.md`. Its live check scored 4 of 4 and cost $0.18.

## Why (the user's case)

> "The whole user story is: I'm doing something in FL Studio, and I want to ask 'why not do X instead?', for example as I've been taught. Instead of having to recount the story to chat, I pop up the side-questions bar and just ask 'why couldn't I do that?', and it knows what I'm talking about."

- **What sets it apart from screenshot-and-chat is that the context costs nothing.** With a chatbot you re-explain the app, the state and what you just did. Gnomon already has them all: the screenshot, live facts, the active plan and what you did. This is the line for the report and the demo.
  - Claude had worried the popup would drift toward the chatbot baseline. The user disagreed, and was right.
- **A separate entry point is an explicit "this is a question."** It needs no classification by the planner, so:
  1. a cheaper model (Sonnet) can answer;
  2. the answer is plain text, not the plan's JSON, so streaming it is simple;
  3. the plan's prompt doesn't grow with each new kind of reply.

## What changes from version 1

| | Version 1 (built) | Version 2 (this plan) |
|---|---|---|
| Where you ask | The command bar (Ctrl+Alt+G); the planner decides plan or answer | **A popup of its own** with its own input field, opened by a hotkey or a "?" on the card. The bar still works (see below) |
| Where the answer shows | A box on the step card; it goes when the step changes | **The popup:** a thread of the session's questions and answers. It doesn't vanish on its own |
| Model | Opus 5.5 fast, inside the plan call | **Sonnet 5.5**, its own call, thinking off, low effort |
| Format | The `answer` field of the plan JSON, not streamed (1–7 s) | **Plain text, streamed**; first words in ~1 s |
| Context | The plan's context | Fresh app screenshot, live facts, **the active plan** (steps, current step, why lines), the follow-up memory block, and the popup's earlier questions |

**The bar stays as it is** (decision 97). A question typed into Ctrl+Alt+G is still answered by the planner, but that answer is shown in the popup's thread (opening it if it's closed) rather than on the card. That way there's one place for answers.

## The popup (user experience)

- **A window of its own**, like the command bar, not part of the click-through overlay:
  - frameless, styled to match the card;
  - always on top, and kept out of screen captures (`WDA_EXCLUDEFROMCAPTURE`) so vision never sees it.
- **Movable** by its header, and **resizable** from a corner grip.
  - **Size and position are remembered per app**, in a small JSON file in `%LOCALAPPDATA%\Gnomon\`.
  - The first time, it opens at about 360×240 (× DPI scale), next to the card and away from the ring.
- **Opening:**
  - a hotkey of its own. It can't be Ctrl+Alt+X, which is now Stop (decision 98), or Q (Quit). **Proposed: Ctrl+Alt+W ("why"); check it's free in Excel, Word and FL first;**
  - a small **?** button on the step card;
  - automatically, when a question typed in the command bar is answered.
- **Focus rules (important; focus has caused trouble before):**
  - It takes keyboard focus **only** when opened by its hotkey or "?", or when you click its input.
  - Enter sends. **Esc hands focus back to the app**, the same pattern as the bar.
  - **It never takes focus when an answer arrives**, so typing in Excel never lands in the popup.
- **Content:**
  - your question in small dim text, then the answer, streaming in;
  - under each answer, the links **Show me** and **Guide me** (see "Show me and Guide me" below) and **Tell me more**;
  - the input field at the bottom; new entries scroll into view; the text can be selected and copied.
- **Closing:**
  - ✕ in the header, or Esc when the input is empty;
  - it never closes by itself;
  - while it's closed and the thread has answers, a small "answers (n)" chip on the card reopens it.
- **The ring stays visible:** the overlay stays above the popup, and the popup opens away from the ring.
- **Length:** 1–3 sentences (≤ 60 words) by default. **Tell me more** asks again for a longer answer (≤ 200 words).
- **During a task**, the step card stays the main surface and the task keeps running. The popup is secondary: smaller, dimmer.

## The call (architecture)

- **A new `brain/ask.py`** (or similar): one function that takes the question and a context and streams text back.
- **Model:** Sonnet 5.5, with thinking off and low effort. Reuse the settings the screenshot checks already use in `brain/verify.py`.
  - Log every call in the spend ledger with its own tag (e.g. `"question"`), so cost per question can be reported.
- **Instructions:** a short system block of its own: who Gnomon is, how to answer (short, about this app and this step, plain words), the fact meanings, and the output format.
  - **Mark it as cached:** Sonnet's cache is separate from Opus's, so it's written on the first question and read for 5 minutes after.
- **Per question, sent fresh:**
  - a screenshot of the app area, taken when the popup opens (the same capture as the bar);
  - the live facts;
  - **the active plan:** title, steps with captions and why lines, and which step you're on;
  - the follow-up memory block;
  - the popup's last few questions and answers;
  - the question.
- **Output:** plain text, streamed into the popup.
  - **Optional last lines,** which aren't shown while streaming: `SHOW: <control name>` and `GUIDE: <a request Gnomon could guide>`.
  - Buffer the last line before showing it, so the markers never flash on screen.
- **Stale answers:** a sequence number per question. Stopping or closing the popup drops anything still arriving.
- **Follow-up memory, kept simple:** a question asked in the popup **doesn't open an episode** (no pause and reopen). Its question and answer are attached as a note to the current or last episode, and rendered in the "Earlier in this session" block, so the next plan knows what was asked.
  - The bar's path keeps version 1's pause and reopen logic.
- **A side question never touches the engine,** so it can't break a running task.

## Show me and Guide me

- **Show me** (`SHOW:`): sends the control name down the normal pointing ladder (accessibility, then app geometry, then vision) and shows a **temporary ring that isn't tied to a step**. It disappears after a few seconds, or when you click there.
  - If the control isn't on screen, the popup says so.
  - No new pointing code is needed.
- **Guide me** (`GUIDE:`): submits the suggested request through the normal planning path, as if typed in the bar.
  - It's also the safety net when a question really asked for steps.

## Caching: should questions continue on Opus instead? (decision 101)

The user asked whether the screenshot, already cached for the Opus plan call, makes a follow-up question on Opus cheaper than Sonnet plus a fresh screenshot. The answer is from the Claude API pricing docs, 2026-12. Token counts are estimates, so check them in the run logs' `plan_done` usage.

- **Caches are tied to one model:** Sonnet can't read Opus's cache.
- **Today only the instructions and the fact list are cached** in plan calls. The screenshot and per-request context come after the last cache marker.
- **A cache entry lives 5 minutes,** and each read refreshes it.
- **Prices (per million tokens):**
  - Opus 5.5: $4 in, $20 out (×2 in fast mode); cache reads $0.20; 5-minute cache writes $5.
  - Sonnet 5.5: $2 in, $10 out; cache reads $0.10; writes $2.50.

| Option | Cost per question (estimate) |
|---|---|
| A. Opus fast, continuing the plan's conversation (cached prefix + its own plan + the question), **cache still warm** | ~1.5–2 cents |
| A, **cache expired** (over 5 min since the last Opus call) | **~16+ cents** (rewrites the whole prefix at the fast-mode write price) |
| B. Sonnet, its own instructions, fresh screenshot (first question) | ~2 cents |
| B, later questions within 5 min | ~1–1.5 cents |

- **So option A isn't cheaper than B, only about equal while warm, and 10× more when cold.** Its possible edge is quality: a continued Opus call sees its own plan and reasoning, which is what "why not X?" is about.
- **Decision:**
  1. **Build B.**
  2. **Add a cache marker after the screenshot and context in plan calls**, about +$0.002 per plan, to keep A possible.
  3. **Measure before adopting A:** about 6 questions (including FL "why not X" cases), both ways, about $0.20. Compare the API's own usage numbers for cost, and the answers' quality **blind**: the user, or an outside grader, never Claude grading Claude unblinded.
  4. Use A only while the cache is warm, and only if it's clearly better.
- Fast-mode cache-read and cache-write prices are assumed to double like the other rates; this is unverified, so check it in the usage data.

## Build order, and what "done" means

1. **The ask call:** `ask.py`, streaming, the cached instructions, the context with the active plan, the ledger tag, the `SHOW:`/`GUIDE:` parsing.
   - **Offline tests** with a fake streaming client:
     - the text arrives in chunks;
     - the markers are hidden and parsed;
     - a stale answer is dropped;
     - nothing reaches the engine;
     - the memory note is rendered.
2. **The popup window:** QML plus a `QObject` like `Bar`: drag, resize, remembered geometry, focus rules, the thread, the chip on the card, the hotkey, the "?" button.
   - **Test offscreen** (`QT_QPA_PLATFORM=offscreen GNOMON_CAPTURE=1`), then live with the user, **only when no game is in front.**
3. **Bar questions → the popup:** version 1's answers go into the popup's thread.
4. **Show me and Guide me.**
5. **The live check:** extend `lab/side_questions_check.py` with FL "why not X" cases and run it on Sonnet. If time allows, the A/B measurement (decision 101).
6. **Record:** the build and its measurements in `research/side-questions.md`, the statuses of decisions 99–101, and the handoff.

**Done when:**
- a question in the popup starts streaming within ~1.5 s;
- a running task keeps advancing meanwhile;
- the popup never takes focus by itself;
- Show me rings an on-screen control;
- cost per question is logged;
- the tests pass on Windows and without Windows.

**Time:** about 3–4 hours. The user's plan this evening is FL tests, then polish, then testers, then presentation prep, and the written submission is due 2026-12-05 at midnight. **If time is short, build steps 1–2 only** (popup plus Sonnet, streaming) and skip Show me and Guide me. Version 1 keeps working throughout.
