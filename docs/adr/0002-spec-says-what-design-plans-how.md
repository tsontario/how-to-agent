# The Spec says what, the Design plans how

The input to every Run is a Spec that states what to build and contains no breakdown of the work. Conceiving the Plan (the tasks, their order, what happens in parallel) and carrying it out is the job of the Design under test. We considered handing over a highly structured implementation plan as part of the input, and rejected it because decomposition is where Designs differ most: a plan written by a human would decide the division of labour before any agent starts, and would hide from the single-agent baseline the very problem it may fail at.

## Consequences

The format of a Plan belongs to each Design and is not standardised across Designs. Whether a human approves a Plan before it is carried out is a matter for the individual Design.
