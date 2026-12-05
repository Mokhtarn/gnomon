# Trace summary

Runs: 4. Command: `uv run python -m gnomon.lab.traces`.

- Attempts: 5 (tasks started: 4; done 3, stopped before the end 1; unanswered questions 0; no plan or error 1)
  - excel: 0 done of 1 started
  - fl: 2 done of 2 started
  - word: 1 done of 1 started
- First step on screen: median 2.85 s (n = 3)
- Click to next ring: median 66 ms, 90th percentile 278 ms (n = 17 advances)
- Model cost, all attempts (failed and stopped included): $0.63
- Cost per completed task: $0.210 (all cost / 3 done); mean cost of a done task alone $0.115

| run | app | request | outcome | steps | reached | first_step_s | click_to_ring_ms_median | duration_s | model_calls | repairs | continues | detours | mistakes | assumed_then_checked | vision | side_questions | goal_check | cost_usd | error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| excel-repair-detour-reroute | excel | i wanna add the mode as a function, and make it really look like a hefty cell with borders | stopped | 7 | 7 | 5.44 | 66.5 | 104 | 2 | 0 | 1 | 1 | 2 | 0 | 0/0 | 0 |  | 0.283 |  |
| excel-repair-detour-reroute | word | make this a big fancy title | done | 4 | 3 | None | 337.4 | 42 | 4 | 1 | 0 | 0 | 0 | 0 | 1/3 | 0 |  | 0.0655 |  |
| fl-smigen-boom-failure | fl | i ant to create an intro to an eleveating song. it stars fading in and then bbom (Which pa | done | 3 | 3 | 2.85 | 28.7 | 308 | 8 | 0 | 0 | 0 | 1 | 1 | 1/4 | 1 |  | 0.1865 |  |
| fl-synth-success | fl | continue with synth somhow | done | 4 | 4 | 1.91 | 11.2 | 257 | 5 | 0 | 0 | 0 | 0 | 0 | 2/2 | 1 | ok | 0.0939 |  |
| spend-cap-silent-failure | fl | add a soft synth | no plan | 0 | 0 | None | None | 23 | 0 | 0 | 0 | 0 | 0 | 0 | 0/0 | 0 |  | 0.0 |  |
