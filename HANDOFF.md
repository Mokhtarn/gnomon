# Gnomon — session handoff (2026-11-03)

## Working rules (from the user, apply every turn)
- End every reply with **"What happened"** (exactly what was done, files touched) and **"Assumptions"** (anything you assumed).
- Explore problems before jumping to solutions when the user asks to "sit with" something.
- The user has strong product taste ("Steve Jobs pilled"): responsive, ambient, premium. Slow or clunky = failure.
- Ask before writing outside `Gnomon\` or installing software.

## What Gnomon is
A Windows desktop assistant that sees the user's application, explains what to do, and points at the exact control. The user performs every action. First target is **FL Studio 2025** (`C:\Program Files\Image-Line\FL Studio 2025`).
- Task 1 (explicit, build first): "Add reverb to this piano."
- Task 2 (later): "The piano sounds robotic" (investigate velocities, timing and so on).
- Priorities: speed, precise pointing, state awareness, short educational explanations.
- Runtime model/stack not finalised. Anthropic API is what we've used so far. The user has a ~$5 API budget (~$0.12 spent).

## What exists on disk
- The community port `Bitshank-2338/clicky-windows` (MIT, Python/PyQt6, commit `6c6216b`) was **uninstalled on 2026-11-03**: the clone, its `%LOCALAPPDATA%\Clicky` data and its speech-recognition model cache are all deleted. Re-clone at that commit if its code needs inspecting.
- The user is now testing the **official HeyClicky for Windows** (closed source).
- Session data from the user's open-source trial is kept in `Gnomon\research\clicky-windows-trial\` (`clicky.log`, `conversations.db`, `journal.db`).
- `Gnomon\` is **not** a git repo yet. The user was asked whether to make it one, but hasn't answered.
- An older, heavier measurement plan (`C:\Users\mokht\.claude\plans\we-re-starting-gnomon-an-happy-shannon.md`) was **not approved**. Don't execute it.

## Verdict on clicky-windows (user tested it in Paint, Settings and on the desktop)
"Still a shitty product." What we found:
1. **Overlay hidden behind every app.** It also mistook the foreground app for `shellexperiencehost.exe` (a notification popup), and didn't know its own overlay was invisible.
2. **Robotic voice.** The free Microsoft voices (edge-tts) are the default; good voice only comes from bringing your own ElevenLabs key.
3. **Slow.**
   - Log: about 1 s for speech-to-text after key release, then about 2 s until Claude's first token, then voice generated over the network. That's 3–5 s of silence.
   - 2 of 6 voice inputs came back empty; one was misheard.
   - The pointer is deliberately slow: 1.6–2.8 s flight plus a 4 s pause (`ui/overlay.py:160`).
4. **Text, voice and drawing not coordinated.** All three read the same reply, each at its own speed.
5. **Tiny steps plus "Say 'next' when ready" on every reply.** This is hardcoded at `companion_manager.py:113`. Memory is stored per app, so the task is lost when you switch apps.
6. **Slow, basic drawing:** preset shapes only, with coordinates generated as text. **Drawing is dropped for now.**

Root causes:
- Each interaction is one full round trip and nothing happens between turns.
- It can't see the user's state or its own overlay.
- It's built for a slow pace on purpose.
- It has lots of features but little polish.

Reuse verdict: start a **new small codebase**. Borrow the screen-capture and display-scaling code, the accessibility-tree and RapidOCR button-finding, and the prompt ideas. Rebuild the overlay, the central coordinator, voice output and step logic. Drop the extra features. Use PySide6 (LGPL), not PyQt6 (GPL).

## Agreed architecture
- **Planner (cloud model, rare calls).** Its input is the user's message, **a screenshot** and the app's state (for FL Studio: channel names, routing, plugins per slot, focused window). The model, not string matching, works out what the user means: a channel called "Strat" is a guitar, and if two match it asks. Output is streamed as beats; beat 1 starts as soon as it's complete. It makes the whole plan once per task. Each step has a target and a **success condition expressed as a state** ("Fruity Reeverb 2 is in a slot on the piano's mixer channel"), not an action.
- **Watcher (local, event-driven, no model calls on the main path).** Sources, best first:
  1. **FL Studio's MIDI-scripting Python API**: exact internal state plus change notifications.
  2. Windows events: front window, menus opening, focus, mouse clicks via a low-level hook.
  3. Targeted checks on part of the screen: region change, template match, OCR on a crop.
  4. Vision model, as a last resort or for background confirmation.

  It checks only the current step's condition and the next couple of steps when an event arrives.
- **Presenter.** The model returns "beats" (one line to say plus one visual action). One timeline plays voice and overlay together.
- **UX targets:**
  - Visible "heard you" cue in under 100 ms.
  - First useful reaction in under 1 s.
  - Near-instant move to the next step.
  - Fast, springy pointer (250–400 ms).
  - Much less talking, with no filler and no "say next".
  - Group quick micro-actions into one step, shown as a numbered path.
  - Task memory spans apps.
  - Natural voice (a local voice like Kokoro, or cloud ElevenLabs Flash/Cartesia; undecided).
- **Overlay:**
  - Always on top, click-through, never takes focus.
  - Re-raised whenever the front window changes.
  - Handles display scaling for each monitor.
  - Hidden from our own screenshots (Windows display-affinity flag).
  - Ignores our own windows and notification popups when working out which app is in front.
- **Other apps:** an adapter per app for exact state where an API exists, with sources 2–4 as the general fallback.

## Watcher off-script behaviour (user decisions)
- **Skip ahead / different route:** jump forward when a later step's condition is met.
- **Predictable mistakes:** recognised locally, short correction, no cloud call.
- **Unexpected deviation:** do **not** re-plan automatically. Show a subtle ambient signal (e.g. overlay border slowly glowing red) plus a nicely styled **"Continue?" button and/or hotkey**. Call the planner only if the user continues; re-plan from the current state (goal, steps done, current FL state). Reason: the user may have walked away on purpose and must not be pushed.
- **Inactivity:** one quiet hint after a pause, then wait. No nagging.
- **Weak-signal move-on:** confirm in the background, gently step back if wrong.
- **Mid-task change of mind / side questions:** deferred, undecided.

Open questions I raised (no answer yet; only needed when building the presenter):
- **What counts as "unexpected"?** Should leaving FL Studio just pause quietly with no glow, and only in-FL changes that fit neither the plan nor a known mistake trigger the glow?
- **Recovering by yourself:** if the user gets back on the path unprompted, clear the glow with no button and no cloud call?
- **Red vs amber** for the signal (I lean amber).
- The Continue button has to be a separate, clickable window that doesn't steal focus. The hotkey must not clash with FL Studio's shortcuts.

## Pointing (decided 2026-11-03)
- **Bar from the user: ≥95% accuracy.** A single wrong pointer badly hurts feel and trust. It's still unconfirmed whether that's per pointer or per task. At 95% per pointer, a 5-pointer task is clean only ~77% of the time, so ~99% per pointer is needed for ~95% per task.
- **Beats carry a target description, not pixels.** Later beats' screens don't exist when the plan is made (menus and plugin windows haven't opened yet). A **locator** component turns the description into a box on a **fresh screenshot** when the beat becomes current. Don't ask the planner for raw coordinates from a full screenshot, which is what failed in clicky-windows.
- **Only point when sure.** A precise box appears only when two independent locating methods agree (e.g. a UI-locating model plus the accessibility tree or Claude). Otherwise highlight the area and name the target. Measure two things separately: accuracy of shown pointers (must be ≥95–99%) and how often we fall back.
- **Rejected:** computing positions from FL Studio's layout (too app-specific and fragile: Mixer layouts, docking, zoom, scrolling) and matching by text as a main method.
- The FL Studio API gives state, not positions. It's for the watcher, not the pointer. After a click, it can confirm whether the pointer was right, which gives a free live accuracy measure.

## Research: open-source locating models (2026-11-03)
The relevant benchmark is ScreenSpot-Pro: find a described control on full high-resolution screenshots of professional apps. Approximate reported scores, from sources that disagree with each other:

| Model | Size | Score |
|---|---|---|
| Holo2 | 8B | ~71% |
| UI-Venus 1.5 | 8B | ~68% |
| POINTS-GUI-G | 8B | ~60% |
| Qwen3-VL | 4B | ~60% |
| Holo2 | 4B | ~57% |
| GUI-Actor | 7B | ~45% |

The top results overall are ~80% (KV-Ground) and ~93% (a closed model), both unverified. **No model alone reaches 95%.** Ways to stack the odds:
- crop to the right window;
- exact descriptions written by the planner;
- fine-tune on a few hundred labelled FL Studio screenshots;
- require two methods to agree.

On the user's laptop GPU (RTX 4060, 8 GB VRAM), an 8B model compressed to 4-bit or a 4B model fits. Guessed speed is ~0.3–1.5 s per lookup, unmeasured.

## Research: official HeyClicky (2026-11-03)
Sources: the heyclicky.com changelog, privacy policy and trust page.
- **User verdict:** "a much, much better product." It pointed at the right place **every time** on the user's FL Studio reverb test. It's decently fast but not instant. The free tier is 25 messages/month (used up). Pro is $20/month, with 50% off the first month for students.
- **Real-time voice at the front.** Since v1.0.21 the conversation runs on a speech-to-speech model (OpenAI `gpt-realtime-2.1` since v1.0.33), not separate speech-to-text, LLM and text-to-speech steps. It has echo cancellation and lets you interrupt.
- **Router.** A fast intent classifier (v1.0.11) sends quick questions to a fast model and complex or screen questions to a deeper model (v1.0.45/47). Models named: Claude Fable 5 for screen understanding (v1.0.31); GPT-6 Luna for agents and GPT-6 Sol for deep answers (v1.0.52). A v1.0.33 fix for "duplicate acknowledgement when handing off to the deeper model" implies **the fast voice acknowledges instantly while the deep model works**. Providers: Anthropic, OpenAI, Deepgram, Cerebras (fast inference). Speech recognition moved to Google's latest model (v1.1.4).
- **Walkthroughs.** They detect a click inside the highlighted target, then take a fresh screenshot and check (v1.0.26; confirmed by the app itself to the user). They wait for slow pages and don't repeat failed steps (v1.0.53). Up to 15 steps, and the goal and completed steps survive pauses (v1.0.48).
- **App knowledge.** "Teaching skills for 89 apps" (v1.0.28). They also query the **accessibility tree** on Mac (v1.0.27 DaVinci Resolve fix).
- **Polish:**
  - fewer greetings and fillers;
  - network warmed up at launch;
  - Bluetooth audio pre-roll;
  - audio off the main thread;
  - captions while it talks;
  - hand-drawn annotation look;
  - highlights fade after 2 s;
  - speech speed control;
  - old screenshots not resent;
  - its own windows hidden from screenshots.
- **Speed (self-reported):** starts answering "a couple of seconds" after the user stops speaking.
- **Adopt:** the real-time voice front with an instant acknowledgement and handoff to the deep model (this fills our planner wait); the intent router; the whole polish list; a skills/knowledge base for FL Studio later. Their click-then-screenshot check is our generic fallback; for FL Studio our state-based watcher should be stronger.

## Reverb task, success conditions and sources

| Step | Condition | Source |
|---|---|---|
| Open Mixer (F9) | Mixer visible/focused | FL API (focused-window notification) |
| Select piano's mixer channel | selected channel == `channels.getTargetFxTrack(piano)` | FL API (mixer-selection notification) |
| Open empty effect slot | plugin menu open | Windows menu events + screen check (weak, guide only, no need to confirm) |
| Choose Fruity Reeverb 2 | a slot on that channel holds "Fruity Reeverb 2" | FL API |
| Adjust Mix / Decay | knob values changed | FL API (may need the idle callback) |

## NEXT STEP: watcher test (proposed, waiting on the user)
Build in `Gnomon\spikes\watcher\`:
1. **FL Studio probe script** (`device_GnomonProbe.py`, ~60 lines):
   - Uses the change-notification and idle callbacks, throttled.
   - Reports state changes: focused window, selected mixer channel, piano's mixer channel, plugin names per slot, Reeverb knob values.
   - Sends JSON lines over UDP to localhost. If sockets are blocked, prints to FL's script console. The fallback after that is a virtual MIDI port.
2. **`listener.py`:** UDP receiver plus Windows event hooks (front window, menus opening, objects shown/created) plus a low-level mouse hook. Writes one timeline in milliseconds to `runs\<name>\timeline.jsonl`.
3. **`report.py`:** a per-step "happened at / detected at" table.

Install: copy the script into `Documents\Image-Line\FL Studio\Settings\Hardware\GnomonProbe\`. FL only runs a script attached to a MIDI input, so it may need **loopMIDI**. The user does the reverb task about 3 times: normal, with a shortcut, and with a deliberate mistake. Report what was detected, how fast, what was missed, and whether the network link out of FL works.

**Pointing check** (same FL Studio session, no MIDI needed):
- List FL Studio's windows with their rectangles.
- Dump what the accessibility tree sees inside FL Studio.
- Run 2–3 candidate locating models (plus Claude) on labelled FL Studio screenshots. Measure accuracy of shown pointers and how often we fall back to the softer hint.

**Waiting on the user for:**
1. Permission to write into the FL Studio user Hardware folder.
2. Whether they have a MIDI controller, or are OK installing loopMIDI.
3. Whether to `git init` `Gnomon\` (with `baseline\` excluded).

## Known facts and risks
- FL Studio 2025 ships Python 3.12 with `_socket` and `_ctypes` in `Shared\Python`. `Shared\Python\Lib\midi.py` defines the change-notification flags (e.g. `HW_Dirty_Mixer_Sel`, `HW_Dirty_FocusedWindow`, `HW_Dirty_ControlValues`).
- The API function names come from memory of FL Studio's docs, not verified on disk:
  - `ui.getFocused`
  - `mixer.trackNumber`
  - `channels.getTargetFxTrack`
  - `plugins.getPluginName`
  - `plugins.getParamValue`
  - `OnRefresh`
  - `OnIdle`
- The FL API reports state, not on-screen positions. Pointing still needs accessibility, OCR or vision.
- FL Studio draws its own UI, so its accessibility coverage is probably poor (untested).
- In the user's trial, clicky's Computer Use pointing call never fired (only one Claude call per question). Not investigated.
