# Results are a profile across three Runs

Every Design gets at least three Runs on each Scenario in an Epoch, and each line of its Scorecard is reported as the middle value and range. The lines are never combined into one number, because a weighted total would settle every trade-off in advance with weights nobody can justify. There is no ranking of Designs and no overall winner.

Quality lines:

1. **Correctness.** Share of Acceptance checks passing, run after every merge and at the end of each Step.
2. **Self-inflicted regressions.** Checks that were passing and broke after one of the Design's own merges.
3. **Event handling.** For each Event, resolved or missed, and how long it took.
4. **Judged quality.** A fixed rubric scored by an LLM judge on the final repository, identical for every Design and spot-checked by a person: faithfulness to the Spec, maintainability, and the Design's own tests.

Price lines:

5. **Time.** Per Step.
6. **Cost.** Tokens used, shown at list price. Recorded only: no Run is capped or stopped on cost.
7. **Human involvement.** Checkpoints and the human minutes they took, answered from a fixed script per Scenario. A Run with an Intervention is recorded as rescued and is not a clean result.
8. **Complexity.** Counted from the Design's write-up: roles, most agents running at once, amount of instruction text, amount of supporting code.

A failure is an Evidenced failure when it appears in at least two of three Runs with the same cause in the Trace. A Variation is an improvement when the failure it targets is gone in at least two of its three Runs and its quality lines are no worse than its Parent's range. The price lines are always shown, and whether the price is worth paying is a person's call, recorded in the Variation's write-up. Close calls get two more Runs on each side.

Three is a floor chosen for cost, not statistical strength. That is acceptable while we are looking for obvious, repeatable failures. Decisions that turn on narrow margins are the signal to raise it.
