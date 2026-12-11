# Specs are structured prose with two machine-readable parts

A Spec is a small folder with the same six sections every time: purpose, domain model, Requirements, public interface, constraints, and what is out of scope. Two parts are machine-readable. The public interface is exact, so Acceptance checks know where to connect. Each Requirement has a stable identifier, so that checks, the judge and later Requirement changes can all point at the same thing, and a failure can be reported as a named Requirement that was lost. Everything else is prose.

We considered free prose, which gives no way to say which Requirement a Run lost, and a fully machine-readable schema, which is costly to write and is not how real work arrives. Structured prose also tests something we care about: whether a Design properly understands a Spec.

## Consequences

- The first Specs are written to be as complete and unambiguous as we can make them. A gap exposed by a Run is a defect in the Spec and is fixed there.
- Deliberately vague Specs, where a Design has to ask or guess, are left to later Scenarios.
