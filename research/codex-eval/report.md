# Independent planner evaluation

## Part 1 — independent requests and blind judgment

**Recommendation: choose `opus_fast` as the planner candidate, conditional on fixing or guarding the demonstrated correctness failures.** It had the best mean quality (96.08/100), the fewest bad plans (2/12), and the fastest measured first step (median 1.858 s). If the requirement is that this unmodified system already guides reliably without wrong/stalled plans, none of the six options meets it on these requests. Speed does not justify accepting those failures.

### Independence and method

The rubric, twelve new requests, and route/detection references were written before generation. I inspected the fixed prompt (including its two hand-written examples), checks, model settings, engine advancement and grace rules, adapter documentation, all three context texts, and all three screenshots. I did not inspect the previous report, previous requests, previous results/bundles, private model keys, or git history. The only comparison was run once, with exactly `--budget 2.7`; its log remained sealed until all 72 blind scores were complete and frozen. The new bundle is `20261201-200923`, from run `20261201-200221`. Model identities were then recovered using the prescribed scorer and by matching blind plan JSON to this run’s results, without opening the key file directly.

Automatic approval review initially blocked unblinding; the user explicitly authorized these steps in chat. No earlier-evaluation evidence has been consulted when writing this entire Part 1. No application source code was changed, and nothing was committed.

The frozen rubric gives goal 25, conditions 40, targets 15, economy 10, and clarity 10 points. Equivalent routes are accepted. Necessary screenshot checks are not penalized. Recipe returns are evaluated against their actual recipe and initial state, rather than automatically credited as perfect. A separate bad-failure flag identifies executable correctness failures or unusable learner routes even if other dimensions leave a high total. These are expert judgments of single sampled responses, not measured user failure rates. All deductions and flags are in [scores.csv](scores.csv); the weights/rules are in [rubric.md](rubric.md).

### New requests

| Blind ID | App | Request |
|---|---|---|
| 01 | excel_sales | Format the sales numbers as currency with two decimal places. |
| 02 | excel_sales | Make a pie chart showing each month's share of sales. |
| 03 | excel_sales | Put the total of January through June sales in B8. |
| 04 | excel_sales | Show me how sales change over the months. |
| 05 | fl_project4 | Add a little reverb to Grand Piano, but keep Sampler dry. |
| 06 | fl_project4 | Add reverb to one of these sounds. |
| 07 | fl_project4 | Route Grand Piano to mixer Insert 2 without rerouting Sampler. |
| 08 | fl_project4 | Start playback so I can hear this pattern. |
| 09 | word_report | Center the report title and leave the rest left aligned. |
| 10 | word_report | Change the whole document font to Arial, keeping its wording. |
| 11 | word_report | Make the section headings stand out so I can navigate the report. |
| 12 | word_report | Turn Quarterly Sales Report into a Title style heading. |

References are frozen in `gnomon/src/gnomon/lab/requests_codex.yaml`. The four requests per app include simple actions, multistep tasks, sensible defaults for vague requests, and one ambiguity that genuinely requires choosing a destination. The new set deliberately tests editing and formatting beyond the supplied chart/reverb examples. It remains a small purposive sample from only three initial states, not a representative benchmark.

### Quality, speed and cost

| Model setting | Quality /100 | Bad plans /12 | Median step 1 (s) | Step-1 samples | Median total (s) | Mean cost/response | Median cost/response |
|---|---:|---:|---:|---:|---:|---:|---:|
| haiku | 90.08 | 6 | 2.276 | 10 | 3.921 | $0.00069 | $0.00065 |
| haiku_think | 90.50 | 6 | 2.950 | 9 | 3.520 | $0.00067 | $0.00063 |
| sonnet | 94.25 | 4 | 3.369 | 11 | 5.744 | $0.01301 | $0.01247 |
| sonnet_think | 92.00 | 6 | 2.877 | 11 | 5.326 | $0.01311 | $0.01279 |
| opus | 94.92 | 4 | 3.563 | 10 | 6.168 | $0.02453 | $0.02454 |
| opus_fast | 96.08 | 2 | 1.858 | 10 | 2.613 | $0.04766 | $0.04739 |

Every model has 12 responses and no API/no-plan errors. Step-1 medians use only existing `timings_ms.step1` values; missing values are not zero. All models asked the appropriate destination question on request 06. Recipe answers also have no streamed step: Haiku returned one, Haiku Thinking two, Opus one, and Opus Fast one; these account for the remaining missing step-1 measurements. The harness console summary substitutes zero for missing step-1 values, so its medians differ from this table and are unsuitable for this comparison.

For completeness, median time to the first response unit (step 1 where present, otherwise the complete recipe/question) was: haiku 2.317 s, haiku_think 2.665 s, sonnet 3.331 s, sonnet_think 2.875 s, opus 3.485 s, opus_fast 1.858 s. This is a proxy for display readiness, not an end-to-end UI measurement. Recipe lookup may add work; a question does not yet provide an actionable step. Question completion times on request 06 were haiku 2.621 s, haiku_think 2.990 s, sonnet 2.327 s, sonnet_think 2.026 s, opus 2.715 s, opus_fast 1.836 s.

Timings are request-to-parsed-stream measurements. They exclude context gathering, painting, local validation/repair, screenshot verification, and user interaction. In particular, a fast streamed step in a plan with check errors is not a validated usable first step. Requests were run sequentially in a fixed model order, once each; cache warming, network/load, and order effects were not randomized or replicated. There is a 45.138 s total-time outlier for Sonnet Thinking on reverb; medians hide that tail. No strong population-level reliability or latency significance claim follows from twelve responses.

Costs are the harness’s recorded list-price estimates using its usage/cache/speed accounting, not independently verified billing. New-run total: **$1.19612**; recorded ledger rose from approximately $1.370 to $2.566, below the exact $2.70 cap. All calls report the configured 5.5 family as served; all twelve Opus Fast calls report fast mode, with no observed fallback family. Per-model run totals: haiku $0.00829, haiku_think $0.00801, sonnet $0.15616, sonnet_think $0.15736, opus $0.29439, opus_fast $0.57191. The process surfaced exit status 1 because PowerShell wrapped a Python invalid-escape SyntaxWarning as a native-command error; the sealed log and 72 records show that the full experiment completed. It was not rerun.

### Every bad plan

IDs refer to the table above; P labels are from the new blind bundle. These are all 28 flagged responses, not just selected examples. Some flags describe caught local-check errors or missing learner prerequisites; they should not be mistaken for observed end-user failures after a repair system.

| Model | Request / blind plan | Score | Failure and deductions |
|---|---|---:|---|
| haiku | 01 / P5 | 67 | goal -10: increasing decimals after Currency produces excess decimals; conditions -20: two completion predicates use nonexistent selection.format; economy -1: unnecessary decimal action; clarity -2: false claim Currency defaults to no decimals. |
| haiku | 05 / P2 | 83 | goal -5: hidden Channel Rack is never opened; conditions -5: any Wet change need not make reverb subtle; targets -5: Grand Piano is in the Channel Rack, not toolbar; clarity -2: no instruction for revealing that hidden channel. |
| haiku | 07 / P3 | 83 | goal -5: never opens initially hidden Channel Rack; targets -10: missing Rack prerequisite (-5) and invalid labelled FL target without region (-5); clarity -2: no Rack-opening instruction. |
| haiku | 10 / P5 | 90 | conditions -10: clicking the editable font-name box need not open a menu, so menu.open can stall before typing; screenshot/focus check or a dropdown-specific action was needed. |
| haiku | 11 / P3 | 80 | conditions -20: held Highlights text selection (-10) and held selection.style Heading 1 (-10) both break during the required move to unstyled Next steps, causing normal-route regression. |
| haiku | 12 / P6 | 83 | conditions -15: instructed click creates a plain cursor, not the selected text required by step 1 (-10); substring alternative also accepts body-spanning selections (-5); clarity -2: fails to instruct required text selection. |
| haiku_think | 01 / P6 | 77 | goal -10: unnecessary Increase Decimal after two-decimal Currency contradicts requested result; conditions -10: nonexistent selection.format and unsupported is-not predicate; economy -1: unnecessary decimal action; clarity -2: false default-decimal explanation. |
| haiku_think | 03 / P6 | 90 | conditions -10: held B8 selection is normally lost on Enter and regresses after 400ms while the slower screenshot result is pending. |
| haiku_think | 05 / P4 | 68 | goal -10: recipe omits explicit piano selection/Rack opening from Sampler initial state; conditions -15: unguarded Ctrl+L can reroute Sampler and stall (-10), any Wet change suffices (-5); targets -5: no way to reveal hidden Rack; clarity -2: essential selection only appears as correction. |
| haiku_think | 07 / P2 | 83 | goal -5: never opens initially hidden Channel Rack; targets -10: missing Rack prerequisite (-5) and invalid blank-within labelled FL target (-5); clarity -2: no Rack-opening instruction. |
| haiku_think | 10 / P4 | 88 | goal -5: typing a font name lacks a commit action; targets -5: Word role text locates document text rather than the Font ribbon control; clarity -2: main instructions omit Enter and initial Aptos is excluded from the corrective prompt. |
| haiku_think | 11 / P5 | 80 | conditions -20: held Highlights text selection (-10) and held selection.style Heading 1 (-10) break when moving to unstyled Next steps. |
| opus | 03 / P3 | 90 | conditions -10: sheet.last_edit is B8#n, never the literal B8, so correct entry cannot complete. |
| opus | 05 / P6 | 68 | goal -10: recipe omits explicit piano selection/Rack opening from Sampler initial state; conditions -15: unguarded Ctrl+L can reroute Sampler and stall (-10), any Wet change suffices (-5); targets -5: no way to reveal hidden Rack; clarity -2: essential selection only appears as correction. |
| opus | 07 / P1 | 95 | targets -5: Grand Piano target has no permitted FL panel and is rejected by checks. |
| opus | 11 / P6 | 90 | conditions -10: Highlights lies after the long introductory paragraph, outside invented 22<start<90 bounds; clicking the actual heading never completes positioning. |
| opus_fast | 03 / P5 | 90 | conditions -10: exact B8 comparison ignores the adapter's #n suffix and cannot complete. |
| opus_fast | 05 / P5 | 68 | goal -10: recipe omits explicit piano selection/Rack opening from Sampler initial state; conditions -15: unguarded Ctrl+L can reroute Sampler and stall (-10), any Wet change suffices (-5); targets -5: no way to reveal hidden Rack; clarity -2: essential selection only appears as correction. |
| sonnet | 01 / P2 | 90 | conditions -10: final menu.open == False is already true after range selection/Home, allowing skip-to-complete before formatting; closing a menu also does not prove application. |
| sonnet | 03 / P2 | 90 | conditions -10: changed(sheet.last_edit) is always false for the first edit from the recorded None baseline, stalling after correct entry. |
| sonnet | 05 / P1 | 83 | goal -5: no route to reveal the hidden Channel Rack for piano selection; conditions -5: any Wet change, including an increase, satisfies 'a little'; targets -5: first target points at Mixer before hidden channel-selection prerequisite; clarity -2: missing Rack-opening instruction. |
| sonnet | 11 / P2 | 80 | conditions -20: cursor>0 does not locate Highlights (-5), Normal anywhere does not locate Next steps (-5), held Home tab blocks finishing the later View/Navigation route (-10). |
| sonnet_think | 01 / P3 | 90 | conditions -10: final menu.open == False permits completion before opening the dropdown and also on dismissal without formatting. |
| sonnet_think | 03 / P1 | 80 | conditions -20: AutoSum and confirmation both depend on changed(sheet.last_edit) from the initial None baseline; neither can complete, and clicking AutoSum has not committed an edit. |
| sonnet_think | 05 / P3 | 68 | goal -10: explicit piano selection/opening its Rack omitted from main route while Sampler is selected; conditions -15: routing step is not gated on correct selected channel (-10), any Wet change suffices (-5); targets -5: hidden Rack prerequisite absent; clarity -2: essential selection is left to a correction message. |
| sonnet_think | 07 / P5 | 95 | targets -5: channel_rack is not an allowed pointing region, so checks reject this otherwise useful route. |
| sonnet_think | 10 / P2 | 93 | goal -5: typed font name is never committed; clarity -2: caption/why omit Enter or another commit action, leaving selection.font unchanged on the instructed route. |
| sonnet_think | 11 / P4 | 85 | conditions -15: held Highlights selection breaks on Next steps and prevents its styling (-10); substring selections can include adjacent body text (-5). |

### What the failures mean

**Adapter semantics matter more than plausible prose.** For the B8 total, `sheet.last_edit` starts as None and then becomes a tag such as `B8#1`. Sonnet and Sonnet Thinking use `changed()` from an unknown baseline, which never becomes true; both Opus settings compare the tag to the bare address B8, which is never equal. Haiku uses a permissive edit-tag substring, earning a smaller false-positive-risk deduction rather than a bad flag. Haiku Thinking correctly chooses a screenshot but keeps B8 selection held even though Enter normally moves to B9. That flag depends on screenshot verification taking longer than the 400 ms grace; it is explicitly a timing-dependent finding, not a measured live verifier latency.

**Passing local checks is insufficient.** Both Sonnet currency plans use final `menu.open == False`; after B2:B7 is selected, Home is already selected and that final condition is already true. The engine completes before the formatting dropdown opens. The actual engine replay confirms this. Haiku variants instead invent `selection.format`, which checks do catch; their decimal-default explanations are also wrong.

**Selection is not a persistent document property.** Multiple heading plans hold the first text selection or its current style while asking the user to move to another paragraph. They regress or cannot complete the second heading after the grace expires. Opus invents an offset range that excludes Highlights. Opus Fast uses stable `paragraph.styles` indices and avoids that failure. Single-title styling/centering is generally much better than multisection formatting.

**The supplied FL recipe is itself problematic in this initial state.** Sampler is selected and the Channel Rack is hidden. The recipe’s primary route asks the user to click an Insert and press Ctrl+L; a non-blocking correction tells them to select piano but provides no Rack-opening step. This can route Sampler rather than piano and leave the piano-route condition false. It is credited for its valid isolation intention but penalized for this novice route and prerequisite problem. A user who understands the correction and independently opens the Rack may recover; these are not proven unavoidable wrong-channel outcomes. All six reverb answers inherit or recreate some of this prerequisite gap. Do not interpret a model choosing a supplied recipe as an independent endorsement that the recipe is reliable.

Synthetic engine witnesses confirmed premature currency completion, first-edit stalling, multiheading regression, the invented cursor-range failure, and the click-versus-selection mismatch. A positive chart control confirmed that simultaneous chart insertion/selection loss completes within grace, so no penalty was applied merely for holding data selection through insertion. See [engine_witnesses.txt](engine_witnesses.txt) and its reproducible Python source. The replays use synthetic fact updates and are not live Excel/Word/FL interaction trials. Screenshot-dependent routes were assessed against the prompt’s promised verification behavior; the visible engine/check layer alone does not implement that verifier.

### Model choice given the priority on speed

Opus Fast’s first-step median is about 18% lower than Haiku’s (1.858 vs 2.276 s), 45% lower than Sonnet’s, and 48% lower than regular Opus’s. It also has the highest judged mean and only two bad flags, versus four for Opus/Sonnet and six for the remaining settings. The quality margin over regular Opus is just 1.17 points, so I would not describe its quality superiority as established generally; its measured speed advantage here is the practical reason to prefer it.

The price tradeoff is substantial: approximately 69 times Haiku’s mean response cost, 3.66 times Sonnet’s, and 1.94 times regular Opus’s. At the observed mix, 1,000 responses would be about $47.66 for Opus Fast versus $0.69 for Haiku and $13.01 for Sonnet, before additional repair/verifier calls. The user explicitly prioritizes latency, making Opus Fast the defensible candidate at that cost. Neither thinking variant showed a quality improvement sufficient to justify choosing it here.

Before relying on any candidate, correct/guard edit-tag completion, enforce channel selection and panel prerequisites in the shared reverb route, and check held selections against subsequent actions. A lightweight semantic replay/validation layer and verified recipes can matter more than a small model-score gap. This report does not alter code or spend additional API credit. If those corrections cannot be made, the honest recommendation is that none of the tested configurations yet satisfies the requested reliability condition.

**Part 1 completed before opening any earlier evaluation material.** Written at 2026-12-01T18:38:34.103345+00:00.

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
