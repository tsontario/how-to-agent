# Quality is judged only from outside the Design

A Design's score for quality comes from three sources it cannot influence: Acceptance checks that belong to the Scenario and are never shown to the Design, run by the Testbed after every merge and at the end; a fixed rubric scored by an LLM judge on the final repository, identical for every Design and spot-checked by a person; and how the Design copes with the Scenario's later Events. A Design's own tests and reviews never count toward its score. We chose this because agents that write, test and review the same work can share one misreading of the Spec and report it as success, so only a judge outside the Design, and the same judge for every Design, gives results that can be compared.

## Consequences

- A Spec fixes the public interface exactly (endpoints, commands, data shapes), because hidden Acceptance checks have to know where to connect. Specs are strict about the outside of what is built and silent about the inside.
- Every Scenario needs its Acceptance checks written before any Design is run against it, by someone outside every Design.
- A Design's internal review still matters, but only through its effect on the three sources above.
