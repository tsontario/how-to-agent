# The Scorecard is a profile, never a single number

A Design's results on a Scenario are reported as eight lines, each as the middle value and range across its Runs, and are never combined into one score. A weighted total would decide every trade-off in advance using weights nobody can justify, while a profile shows the trade and leaves the judgement to a person.

The quality lines:

1. **Correctness.** Share of Acceptance checks passing at the end of each Step.
2. **Self-inflicted regressions.** Checks that were passing and broke after one of the Design's own merges.
3. **Event handling.** For each Event, resolved or missed, and how long it took.
4. **Judged quality.** The fixed judge's rubric score for faithfulness to the Spec, maintainability and the Design's own tests.

The price lines:

5. **Time.** Per Step.
6. **Cost.** Tokens used, shown at list price.
7. **Human involvement.** Number of Checkpoints and the human minutes they took, plus any Interventions.
8. **Complexity.** A property of the Design itself, counted from its write-up: number of roles, most agents running at once, amount of instruction text, and amount of supporting code.

## Consequences

- A Variation counts as an improvement on the quality lines alone. The price lines are always shown beside them, and whether the price is worth paying is a person's call, recorded in the Variation's write-up.
- There is no ranking of Designs and no overall winner, only Designs that are better or worse on named lines.
