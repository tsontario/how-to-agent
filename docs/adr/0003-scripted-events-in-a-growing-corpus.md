# Scenarios script their Events, and the Corpus grows

A Run executes a Design against a Scenario: a Spec followed by an ordered script of Events. Every Event is scripted and identical for every Design, so a fault we want a Design to respond to is seeded by the Scenario (for example a breaking commit that lands from outside) instead of waiting for a Design to cause one. We chose seeding over observing natural failures because a careful Design might never trigger its own response loop, which would leave nothing to compare. Regressions a Design inflicts on itself are outcomes we measure, not Events.

Scenarios live in a Corpus that grows over time. Because a Design is fully pinned, an earlier Design can be re-run against a later Scenario, so the Corpus can start small and nothing has to be complete on day one.

## Consequences

- Every Design has to stay runnable for as long as its results are being compared.
- A Design is told only about Announced Events. A Silent Event is seen only by a Design that has built a way to watch for it, and missing one counts against the Design.
