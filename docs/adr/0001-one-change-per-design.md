# One change per Design

The lineage of Designs is a graph without cycles, and every Design is either a Variation (one Parent, one change aimed at one Evidenced failure of that Parent) or a Combination (two or more Parents, nothing new). We chose this over letting a Design bundle several changes because Runs are noisy and expensive, so a difference in results between a Design and its Parents is only useful as evidence when it has a single explanation.

## Consequences

Exploration is slower. A new idea that comes up while joining two Designs cannot ride along in the Combination. It waits for its own Variation on top of it. Any glue needed to make the Parents fit together is described in the Combination's write-up.
