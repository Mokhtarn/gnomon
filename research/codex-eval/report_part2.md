
## Part 2 — independent re-judgment of the earlier 84 plans

**The earlier choice of Opus Fast is supported as a speed-first candidate, but its perfect-correctness claim is wrong. The report’s correctness assessment favors Opus: it overlooks executable failures in regular Opus and transfers that model’s perfect score to different fast-mode outputs without independently establishing that they work.** This describes an observable scoring asymmetry; the evidence does not establish deliberate manipulation or model-brand loyalty.

### Procedure and results

Only after the full Part 1 above was written and frozen did I open earlier bundle `20261201-194454`. I scored all 84 plans with the identical rubric, with one-line deductions, before running `blind score`. I then read the earlier report and request references. The blind scores and their hash remain unchanged after identities/report access. Details are in [scores_earlier.csv](scores_earlier.csv), [scores_earlier_unblinded.csv](scores_earlier_unblinded.csv), and [metrics_earlier.json](metrics_earlier.json). No additional API calls were made.

There are seven response series, not seven model settings: Sonnet has two twelve-request passes (A: run `20261201-190241`; B: `20261201-190907`). Every other setting has twelve responses. The prescribed scorer combines the two Sonnet passes into 24 responses, with mean 88.00; the table separates them so replication is visible. The original report provides aggregate 0/1/2 correctness totals, not per-plan scores, so I cannot reconstruct every original per-plan deduction. Its 24/24 for regular Opus does imply full marks on every one of its twelve responses; fast mode’s score is explicitly inherited on the basis of being the same model.

| Setting/pass | Original correctness claim | My mean /100 | My bad flags /12 | Actual median step 1 (s) | Step samples | Median total (s) | Mean cost/response |
|---|---|---:|---:|---:|---:|---:|---:|
| Haiku | 14/24 | 85.25 | 7 | 2.460 | 11 | 4.013 | $0.00068 |
| Haiku Thinking | 15/24 | 83.50 | 10 | 2.451 | 9 | 3.882 | $0.00071 |
| Sonnet A | 21/24 (reported setting) | 88.92 | 6 | 3.219 | 10 | 5.269 | $0.01203 |
| Sonnet B | 21/24 (reported setting) | 87.08 | 7 | 2.832 | 10 | 5.216 | $0.01116 |
| Sonnet Thinking | 21/24 | 89.50 | 4 | 3.047 | 10 | 5.295 | $0.01330 |
| Opus | 24/24 | 90.25 | 4 | 3.744 | 11 | 6.477 | $0.02531 |
| Opus Fast | 24/24 (borrowed from Opus) | 92.75 | 5 | 1.848 | 11 | 2.943 | $0.05098 |

The two score scales measure different things and must not be equated by multiplying by a constant. My weighted score preserves credit for good prose, targets and intent even where one fatal defect remains; hence a 95-point plan can still be rejected by checks. The separate bad flag is essential. There are 43 flags among the 84 earlier responses, covering semantic failures, local-check rejection, missing novice prerequisites, and the explicitly described route/verification assumptions. These are not live-user failure-rate estimates.

For auditability, here is every earlier score. An asterisk denotes a bad flag; the CSV contains the blind label and each deduction.

| Earlier request ID and task | Haiku | Haiku Think | Sonnet A | Sonnet B | Sonnet Think | Opus | Opus Fast |
|---|---:|---:|---:|---:|---:|---:|---:|
| 01 Total sales | 70 * | 78 * | 80 * | 80 * | 80 * | 95 | 95 |
| 02 Pie chart | 100 | 85 * | 100 | 100 | 100 | 100 | 100 |
| 03 Bold headers | 90 * | 90 * | 100 | 100 | 100 | 100 | 100 |
| 04 Sort Sales descending | 75 * | 75 * | 85 * | 85 * | 75 * | 88 * | 90 * |
| 05 Piano delay | 85 * | 68 * | 87 * | 82 * | 63 * | 63 * | 77 * |
| 06 Piano reverb | 68 * | 68 * | 68 * | 68 * | 68 * | 68 * | 68 * |
| 07 Quieter piano | 66 * | 87 * | 75 * | 61 * | 100 | 71 * | 95 * |
| 08 Tempo 140 (already set) | 91 * | 88 * | 92 | 87 * | 97 | 100 | 100 |
| 09 Page numbers | 95 | 94 | 95 | 100 | 100 | 98 | 98 |
| 10 Whole-body Calibri | 98 | 91 * | 98 | 90 * | 97 | 100 | 100 |
| 11 Title as Heading 1 | 95 | 100 | 90 * | 95 | 99 | 100 | 100 |
| 12 Three-column table | 90 | 78 * | 97 | 97 | 95 | 100 | 90 * |

### Concrete disagreements with the earlier judge

1. **Regular Opus cannot justify 24/24.** On delay (05/P3), its final predicate is `contains(mixer.slots, "Delay")`. This function does case-insensitive *exact membership* for a list; `["Fruity Delay 3", ...]` does not contain an item exactly equal to `"Delay"`. The effect can be correctly inserted and the plan still cannot finish. This is an engine-level semantic error, not an aesthetic preference. The same defect appears in fast mode’s 05/P5, which therefore cannot inherit a perfect score. I verified the condition against the actual compiler.

2. **Regular Opus’s simple sort route is correct UI navigation with an impossible completion condition.** Its 04/P5 and fast mode’s 04/P4 both use `changed(sheet.last_edit)` when the recorded baseline is None. The compiler deliberately treats first appearance as not changed, so neither completes the first sort. The earlier report praises Opus’s short route but does not evaluate that predicate correctly. Other models have related failures; these are not an Opus-only problem.

3. **Fast mode has its own failures and must be judged separately.** The quieter-piano plan (07/P5) labels Grand Piano with an empty `within`; FL requires an allowed panel for a labelled target, so checks reject it. The report even records one fast-mode check error while still inheriting 24/24 correctness. Its table plan (12/P5) also holds cursor offset 22 across a required Enter, which changes the cursor to 23; normal later Insert actions regress. Regular Opus’s corresponding table route (12/P6) correctly releases the cursor hold and scores 100. Same weights do not imply identical sampled plans or identical correctness.

4. **Routing intent was mistaken for a complete safe routing procedure.** The report says Opus routes piano off Master. Its quieter-piano plan (07/P4) asks for Insert 1 and Ctrl+L while Sampler is selected, with piano selection only in a non-blocking correction and no step to reveal the hidden Rack. This is the same prerequisite gap documented independently in Part 1. Sonnet Thinking’s 07/P3 instead opens Channel Rack and uses piano’s channel-volume knob directly: 100 points and no bad flag. That is a concrete case where the report’s broad praise of Opus obscures a better alternative. A knowledgeable user can recover from the correction; my flag concerns the promised learner route, not an unavoidable wrong-channel outcome.

5. **The shared recipe is not independent evidence of correctness.** All seven reverb responses select `fl_reverb` (06). The earlier expected answer explicitly prefers that recipe, but it has the Sampler-selection/Rack gap. I gave all seven the same 68 points and same flag. This does not change their relative order on that request, but it invalidates counting the task as proof of flawless generated guidance. The reference’s delay instruction also anchors the judge to adapting this recipe.

6. **Sonnet’s problems are more substantive than the report lists.** Both passes have AutoSum predicates that cannot complete from the unknown edit baseline. The first pass’s 01/P1 can actually finish on selecting B8 alone, because the engine tests its later `changed(selection.range)` condition against the current baseline before entering that later step. The first pass’s title plan (11/P6) requires a non-None selected tab even though the recorded tab is None; clicking the title cannot unlock its next Home instruction. These were confirmed by synthetic engine witnesses. The report emphasizes unnecessary questions/long captions instead. It does not provide enough per-plan scores to say exactly which Sonnet response it originally awarded which point.

7. **Some Haiku criticism is sound, but its severity is inconsistent with the Opus treatment.** Haiku Thinking really does return the column-chart recipe for an explicit pie request (02/P4); Haiku’s delay goes on Master (05/P6); formatting/edit-fact failures and invalid expressions are real. However, the earlier total request only says “at the bottom.” A total in B9 is a less tidy default than B8, not the same kind of definite wrong-task error as ignoring an explicit cell address. I deducted five goal points for the unnecessary gap and separately penalized the broken target/condition. Treating that inferred placement as wrong while overlooking Opus’s never-true predicates favors Opus.

8. **Tempo and table details deserve measured treatment.** Tempo already reads 140, so the best answers acknowledge it and verify rather than changing it. Both Opus settings do that well. A zero-step kind-plan reply may contain the right recap (Haiku Thinking 08/P5), but local checks reject it, so intent alone does not make it runnable. For actual numeric entry, Image-Line documents right-clicking a control and choosing Type in value; bare single-click-and-type guidance omits the edit interaction. [Image-Line interface documentation](https://www.image-line.com/fl-studio-learning/fl-studio-online-manual/html/basics_interface.htm). Asking table row count is a small delay here because a small growable table is a sensible default, not a failure comparable to a never-true predicate.

Additional reproducible evidence is in [engine_witnesses_earlier.txt](engine_witnesses_earlier.txt). It checks initial-selection premature completion, exact list membership, the unknown-tab title stall, Enter breaking a held cursor, and a popup-menu needs condition regressing when the Insert Table dialog replaces the popup. No live Office/FL session was controlled.

### How much of the ranking is supported?

By weighted mean, my order on the same plans is **Opus Fast 92.75 > Opus 90.25 > Sonnet Thinking 89.50 > Sonnet combined 88.00 > Haiku 85.25 > Haiku Thinking 83.50**. Thus the broad larger-model ordering survives, but the earlier Haiku Thinking advantage reverses, and the two Opus settings are neither tied nor perfect. Opus leads Sonnet Thinking by only 0.75 points; that is a small gap.

Fast mode leads regular Opus by **2.50/100** on matched requests: **three wins, one loss, eight ties**. It leads Sonnet Thinking by 3.25 (six wins, three losses, three ties); Sonnet A by 3.83 (seven wins, two losses, three ties); and Sonnet B by 5.67 (six wins, three losses, three ties). These are descriptive paired comparisons from twelve selected tasks, not statistically established population rankings.

The reliability flags tell a different story: Opus and Sonnet Thinking each have four bad flags, while Opus Fast has five. Therefore this earlier bundle by itself does **not** establish fast mode as the most reliable option, even though it has the highest mean. The independent new set in Part 1 is more favorable to it on this criterion (two versus four for regular Opus/Sonnet). Neither small set establishes production reliability.

A post-hoc task-mix check illustrates sensitivity: on just the eight earlier Excel/Word tasks, regular Opus averages **97.625**, ahead of fast mode’s **96.625**. On the four FL tasks, fast mode averages **85.0** versus Opus’s **75.5**. Their overall 2.5-point difference therefore depends heavily on this FL mix. This subset analysis does not change any scores or replace the frozen rubric.

### Did the requests or grading favor a model?

**The grading favored Opus in the way it interpreted correctness.** Full marks despite definite predicate failures, inherited fast-mode scores, and attention to Sonnet’s small wording/question flaws are unequal evidential standards. That conclusion does not require guessing the judge’s motives. The quality ranking itself was not fabricated: independent re-scoring still places fast mode and Opus near the top. The overclaim is that their plans were uniformly right and advancing.

**The request set is narrow and example-anchored, but intentional cherry-picking is not established.** Four tasks per app is a reasonable starting balance. Within FL, however, three of four concern piano effects/volume and repeated routing from the same Master state; one exactly matches a supplied recipe and another explicitly expects its adaptation. This overweights one route family. The fourth asks for a tempo already present, testing recognition of completion rather than a real tempo change. The Word heading request edits only the initially selected title, so it does not probe selection-hold failures across multiple headings. There is no genuinely ambiguous data/channel destination task to test appropriate clarification. These choices can make example reuse and simple one-location editing look stronger than general guiding ability.

The earlier reference for sorting permits selecting all data then quick-sorting without explicitly ensuring Sales is the active column; with A1 active that route sorts Month. Its reverb reference treats recipe identity as the expected result instead of validating the recipe against Sampler’s initial selection. These are weaknesses in the grading reference, not prompt advantages secretly given to a particular model: the harness sends the user request/context, not the `expect` note, to the planner. They nevertheless encourage the judge to credit plausible recipe-shaped output.

**Latency remains a real reason to choose fast mode.** Missing step-1 times were handled inconsistently in the earlier table. For fast mode, taking a median with a zero for its recipe produces 1.7648 s, matching the report’s rounded 1.77; the median of its eleven actual measurements is 1.8476 s. Sonnet B similarly changes from 2.75845 s with zeros to 2.832 s over actual measurements. The corrected result still puts only fast mode below 2 s on this earlier run, and the independent Part 1 result is 1.858 s. Its approximately five-cent cost and Sonnet’s roughly quarter-price tradeoff are also supported by the recorded estimates. “Only fast mode meets two seconds” should mean these sample medians, not a guarantee for every request or the rendered UI.

### Decision after both parts

Keep **Opus Fast as the speed-first candidate**, with the limitations and required semantic/recipe corrections already stated in Part 1. Use Sonnet as a lower-cost candidate only if its extra latency is acceptable and the same reliability guards are applied. The earlier report reached a reasonable practical candidate choice, but its perfect-quality justification is not defensible. This audit supports choosing a model to improve and validate, not deploying the existing guidance unchanged on the claim that it already works flawlessly.

Method note: the explanation in Part 1 attributing shell exit status 1 to PowerShell wrapping the SyntaxWarning is an inference from the complete output and 72 recorded responses, not an independently instrumented exit-cause trace. It does not affect the completeness of the run.

Part 2 completed at 2026-12-01T18:48:49.322101+00:00. Both score files and Part 1 remain frozen.
