# Three Runs as the evidence bar

Every Design is run at least three times on every Scenario in an Epoch, and results are reported as the middle value and the range, never as a single number or an average. A failure counts as an Evidenced failure when it appears in at least two of the three Runs and the Trace shows the same cause each time. A Variation counts as an improvement when the failure it targets is gone in at least two of its three Runs and the quality lines of its Scorecard are not worse than its Parent's range. Close calls get two more Runs on each side before a decision.

Three is a floor chosen for cost and is not statistically strong. We accepted that because the work is looking for failures that are obvious and repeatable, not for small percentage gains.

## Consequences

- A failure seen once is noted but does not justify a Variation on its own.
- If decisions start turning on narrow margins, that is the signal to raise the number of Runs.
