# The Baseline is deliberately plain

The Baseline is one headless Claude Code session with one context, on the strongest model of the Epoch, with default settings and its built-in helper agents switched off. It is given one short instruction: here is the Spec, build it in this repository, merge your work, say when you are finished. It gets no advice on how to work. For an Announced Event a fresh session is started in the same repository and handed the Event, knowing only what the earlier session left behind there. Nothing watches for Silent Events, so the Baseline misses all of them.

We considered starting from a more capable single agent with a tuned instruction and helper agents left on. We rejected it because every choice built into the Baseline is a choice that was never tested on its own, and it would later be impossible to tell whether a Variation was unnecessary or had simply been smuggled in already. Plain parts can also be composed deliberately over time.

## Consequences

- Early Variations may look trivial, on the level of telling the agent to run its tests. That is accepted: they are cheap, they come with evidence, and they show which pieces of common advice matter.
- The Baseline missing every Silent Event is intended. It is the evidence for the first Design with a feedback loop.
