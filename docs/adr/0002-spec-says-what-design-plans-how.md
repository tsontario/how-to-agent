# The Spec says what, the Design plans how

A Spec states what to build and contains no breakdown of the work. Conceiving and carrying out the Plan is the Design's job, including the Plan's format and whether a person approves it. We rejected handing over an implementation plan because decomposition is where Designs differ most: a human-written plan would settle the division of labour before any agent starts, and would hide from the Baseline the problem it is most likely to fail at.

A Spec is a folder with six sections: purpose, domain model, Requirements, public interface, constraints, and out of scope. Two parts are machine-readable. The public interface is exact, so Acceptance checks know where to connect. Each Requirement has a stable identifier, so checks, the judge and Requirement changes all refer to the same thing and a lost Requirement can be named. The rest is prose. Free prose throughout could not name a lost Requirement, and a full schema is costly to write and is not how real work arrives. Prose also tests whether a Design properly understands a Spec. A Spec is therefore strict about the outside of what is built and silent about the inside.

The first Specs are as complete and unambiguous as we can make them, and a gap exposed by a Run is a defect in the Spec. Deliberately vague Specs are left to later Scenarios.
