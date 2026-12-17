# Exploring stops by a rule fixed in advance

Trying Variations has no natural end, and the case for stopping is easiest to make when a favourite Design happens to be ahead. So the Stopping rule is set before any result exists. It is judged on the Large Scenario, the rung of the Ladder that separates Designs best.

The Incumbent is the Design to beat: the Baseline at first, then each Design accepted as an improvement under [ADR 0006](0006-results-are-a-profile-across-three-runs.md). That is not a ranking. It is what those decisions, taken one at a time, have left standing.

Exploring stops when either of these holds for the Incumbent:

- **Good enough.** In three of three Runs it passes every Acceptance check at the end of every Step, with no Intervention and no Step ended by its Time allowance. Large can then no longer tell Designs apart. If that Incumbent is still the Baseline, the Ladder needs a higher rung instead.
- **Plateau.** Two Designs in a row fail to beat it on any quality line by more than the range between its own Runs, and the latest Failure report holds no Evidenced failure of a kind not seen before.

Three Runs can make noise look like a lead, so Confirmation comes next. The Incumbent and the Baseline each get five to ten Runs on Large, and one Run each on a Scenario from a second domain. The lead holds when, on Large, the Incumbent's middle value for correctness at the end of the last Step is above the Baseline's highest and none of its quality lines is below the Baseline's range, and when on the second domain none of its quality lines is worse than the Baseline's. If the lead holds, the Incumbent is built out in more detail. If it does not, the lead was noise and exploring resumes.

As a backstop, exploring also stops after eight Designs beyond the Baseline when neither condition has been met. Gains that small are more than this setup can measure, and what to do then is a person's call.
