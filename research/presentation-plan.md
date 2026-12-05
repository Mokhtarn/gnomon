# Presentation plan (12-05)

Drafted with the user at ~04:00 on 12-05, the day of the presentation. It's a plan the user hasn't rehearsed yet; change it as rehearsal shows.

The grading handouts are in `course/` (local only, git-ignored): `grading-slides-2026-11-30.pdf` and `grading-rubric.pdf`, with `.txt` copies.

## What the presentation is graded on

- **There is no separate demo grade.** The 10 individual points are "the presentation and defense for each person": contribution, command of one technical decision, and the ability to defend evidence and limitations. The slides add: say what would change your conclusion.
- **The demo matters most for the 35-point team review:** usefulness, technical depth, decisions, and trust in the evidence. The instructor says "I test a fresh case or challenge an assumption."
- **The slide "Make the first ten minutes count":**
  - **Who needs this?** The user, the current practice, its cost, and the decision your result changes.
  - **What should I try?** One representative case, the baseline, and the expected final state; point to the command or a video timestamp.
  - **Where does it fail?** One difficult case: its trace, the observed outcome, and the recovery.
- **The slide "Application teams demonstrate recovery":** a user finishes a real task under a measured constraint. Show the final state, the tool contracts and the Failure Matrix. The example: a 3 is a timeout tested end to end, with the matrix recording the expected result, the retries and what the user sees.

## Before presenting

1. **Credit.** About $1.60 is left ($7.99 of $9.60). The song session alone cost $0.58, and rehearsals, a warm-up, the live demo and a fresh case could run it out. A top-up is the user's call.
2. **Test the exact demo path once** with decisions 110–112. They haven't been tested live yet. If the path breaks, demo the flow that worked in run `20261205-024531`: "continue with synth". Its numbers:
   - 1.9 s to the first step;
   - vision found "+" and "FLEX";
   - Hear it played;
   - a side question led to Show me, then Done.
3. **Projector:** rings are drawn in screen coordinates, so rehearse at the projector's resolution and scaling.
4. **A backup video** of the exact demo, with timestamps. The rubric asks for "a command or video timestamp".
5. **Staging:**
   - **Apps:** loopMIDI first, then FL with an empty project, the Gnomon script reloaded, and Excel with the Sales workbook.
   - **The screen:** no game running and notifications off.
   - **Gnomon:** start it, then send one warm-up request a few minutes before, so the cache is warm.

## The 10 minutes

| Time | Content | Graded point it covers |
|---|---|---|
| 0:00–1:00 | **The problem.** A beginner in FL Studio, a pro app with no built-in AI. Today they use a paused YouTube tutorial, alt-tabbing and hunting for the button, or screenshots pasted into a chatbot. **The line: "They look at pixels; Gnomon reads the app."** | Who needs it, current practice, its cost |
| 1:00–4:30 | **Live demo in FL.** Press Ctrl+Alt+G and ask for a soft synth for a fading-in intro, then answer its clarifying question. The ring goes to "+", you click, and it moves on by itself. **Say aloud: "I didn't press next; it read the app."** Then FLEX, then the preset explore step with Hear it, then a side question with Show me, then Done. **Three points:** it moves on by itself, it never clicks for you, you can ask it anything mid-task | The representative case; the expected final state is a new FLEX channel with a chosen preset |
| 4:30–6:00 | **Architecture.** Adapters give facts. Opus 5.5 fast plans once. The local engine moves on in about 30 ms with no model call. Sonnet checks a step only where no fact can. Vision points with Haiku, then Sonnet. **Who decides:** the agent chooses the plan, the targets and the options; the rules enforce the schema, the repair round, checks on known facts only and no silent re-plans; the person approves every action, every Reroute and every Done | Agentic decisions |
| 6:00–7:30 | **Evidence.** Time to step 1: 1.85 s offline, 1.9–3.7 s live in the friend's run. Codex's blind evaluation of the models. Vision: a precise ring on 36 of 42 targets, 1 of them wrong (2%), median 1.3 s. The synth task cost about 10 cents in total. 174 tests. **The baseline: a tutorial, with no Gnomon. Not measured** | AgentOps |
| 7:30–9:00 | **Failure: "Smigen Boom"** (run `20261205-024531`, at 426–515 s). Vision returned `found: false` three times because the sample was below the fold (48 s with no ring, 434–482 s). The user asked where it was, the answer pointed at the Browser, and the user scrolled and dragged the right sample at 514 s. **It didn't fake a ring.** Correction from reading the trace on 12-05: the "That's another sound" at 515.1 s was a *false* mistake. FL briefly names a loading sample "Sampler", and 0.1 s later the name became "Smigen Boom SFX" and Gnomon advanced (29 ms after the drop). It's the known, unfixed "Sampler" bug. The deck says so Fix (decision 112): lead the user folder by folder, and look again after a scroll. **Second case:** "Total" against "total" failed the step's check, so text checks now ignore case. **Protected action:** Gnomon can't click or type; its only action is the Hear it preview | Failure, trace, recovery, security |
| 9:00–10:00 | **Limits.** One app at a time; adapters needed; 5–20 cents a task on Opus; Windows only; no user study. **The decision it changes:** a few hundred lines of adapter make a guide instant and certain. Close on the opening line | Limits; the decision |

## Q&A answers to have ready

- **A fresh case:** steer it to Excel (the most tested app) and let the instructor type it.
- **Against Copilot Vision:**
  - It's voice-led, works from screenshots and needs an M365 licence.
  - Nothing published says it detects that you finished a step.
  - Gnomon moves on from facts in about 30 ms.
- **When an app has no API:** accessibility and vision, with screenshot checks. Slower, but it works.
- **The decision to defend: facts over pixels.**
  - A screenshot check costs about 0.4 cents and 2.3–2.9 s per step; a fact check is free and takes about 30 ms.
  - **It would change if** apps exposed no readable state, or if vision became fast and accurate enough (well under a second, close to 100%).
- **The backup decision: model choice.** Codex scored the models blind. **It would change if** a cheaper model matched Opus fast on plan quality.
- **Contribution:**
  - Say plainly that Claude Code wrote much of the code.
  - The user made the product decisions, logged in `docs/DECISIONS.md`: the user does every action, off-script handling and no nagging, explore steps, dropping Blender.
  - The user also designed the blind evaluation and ran the live tests.

## Slides (built 12-05 ~05:30: `presentation/Gnomon.pptx`, from `presentation/build_deck.js`)

The user's edits at ~05:00: no "Not measured yet" on slides, "it would change if" keeps only "no readable state" (vision getting fast is obvious), no "My part" (solo), more engineering, mention side questions.

Main (12): title · who needs this · demo · how it works · **inside a step** (the real FLEX step) · **side questions** · the decision (facts, < 30 ms vs 2.7 s) · evidence · where it fails (Smigen Boom) · **recovery** (Failure Matrix) · limits · close. No backup slides (removed 12-05 ~09:45 at the user's request; their Q&A points are in the close slide's notes). Privacy is a gap on the limits slide. The three bold ones are drafts for the user to keep or cut. The title slide's notes carry the minute-by-minute timing.

Architecture and API documentation for the session: `docs/ARCHITECTURE.md`.

## Gaps to state plainly

- **Baseline timing:** none yet. If the friend has 20 minutes, time one task done with a tutorial against the same task done with Gnomon, and call it n=1.
- **Prompt-injection test:** not run. Say "the design limits the damage" rather than "tested".
