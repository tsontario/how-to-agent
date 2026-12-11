# Scored from outside, diagnosed from inside

The Testbed treats every Design as a black box behind one fixed boundary. Going in: the Spec, any Announced Events, and access to the Testbed's observable surfaces. Coming out: merges to the repository, and a declaration that a Step is finished. A Design's score uses only what the Testbed measures at that boundary, and cost and time are metered by the Testbed, never reported by the Design. Cost is recorded for comparison only: no Run is capped or stopped on cost. This keeps scores comparable across any harness or provider, and means a new Design never requires a change to the Testbed.

A score cannot say why a Run failed, so diagnosis is allowed to look inside. The Trace holds whatever the Design's harness exposes, and it never feeds the score.

For now every Design is built on Claude Code. We accepted a single provider because it gives a much richer Trace and removes the provider as a second variable while the baseline's failures are still being learned.

## Consequences

- Findings are stated as true for the pinned model and harness only. The method carries over to other providers unchanged, and the kinds of failure probably do, but where a Design breaks and which Design wins are not assumed to carry over.
- Carry-over is tested, not assumed: when a wider claim is wanted, selected Designs are re-run with only the provider swapped, as a Variation.
