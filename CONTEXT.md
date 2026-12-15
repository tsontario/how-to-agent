# How to Agent

Research into ways of organising autonomous coding agents, comparing them by evidence gathered from running each one against the same work.

## Language

### Designs and Runs

**Design**:
A complete written proposal for how agents are organised to deliver software: their roles, division of labour, information flow, lifecycle and policies. Apart from the Epoch, nothing about a Design varies from one Run to the next.
_Avoid_: Model, agent model, swarm, generation, attempt, configuration, solution, system

**Run**:
One execution of a Design against a Scenario in an Epoch.
_Avoid_: Attempt, trial, experiment

**Epoch**:
A fixed set of actual model and harness versions that Designs are run on, within which results can be compared.
_Avoid_: Model version, generation, era

**Spec**:
The human-owned statement of what to build, identical for every Design that is run against it.
_Avoid_: Requirements, PRD, brief, ticket

**Requirement**:
A single numbered statement in a Spec of something that must be true of what is built, with an identifier that never changes.
_Avoid_: Feature, user story, acceptance criterion

**Plan**:
A Design's own account of how it will build what a Spec describes: the tasks, their order and what happens in parallel.
_Avoid_: Implementation plan, task list, roadmap

### Scenarios

**Scenario**:
A Spec together with an ordered script of Events that follow it, the same for every Design.
_Avoid_: Test, test case, task, benchmark

**Step**:
One part of a Scenario, either the Spec or a single Event, during which a Design is expected to deliver or respond.
_Avoid_: Phase, stage, round

**Time allowance**:
The longest a Step may last, the same for every Design.
_Avoid_: Timeout, deadline, budget

**Event**:
A scripted occurrence within a Scenario, after the Spec is handed over, that is identical for every Design and that a Design may need to respond to.
_Avoid_: Trigger, incident, stimulus

**Announced Event**:
An Event that is handed directly to the Design, as the Spec was.
_Avoid_: Pushed event, notification

**Silent Event**:
An Event that changes the state of the world without the Design being told, so only a Design that is watching will see it.
_Avoid_: Hidden event, background event

**Corpus**:
The canonical set of Scenarios, which grows over time.
_Avoid_: Test suite, benchmark, dataset

**Testbed**:
The standard running environment in which every Run takes place and where Silent Events show up.
_Avoid_: Stack, environment, sandbox, harness

**Ladder**:
A series of Scenarios in one domain, each a superset of the one before, used to find the size at which a Design starts to fail.
_Avoid_: Tiers, levels, difficulty scale

**Acceptance checks**:
The checks that belong to a Scenario, are never shown to a Design, and decide whether what was built does what the Spec says.
_Avoid_: Hidden tests, held-out tests, test suite

**Trace**:
The record of what happened inside a Design during a Run, used to work out why the Run went as it did and never to score it.
_Avoid_: Log, transcript, telemetry

**Scorecard**:
The fixed set of measures reported for a Design on a Scenario in an Epoch, kept as a profile and never collapsed into one number.
_Avoid_: Score, rating, benchmark result

### Kinds of Event

**Requirement change**:
An Announced Event in which a person adds to or changes what is wanted.
_Avoid_: Change request, feature request, follow-up

**Upstream change**:
A Silent Event in which something the work depends on moves underneath it, such as another contributor's commit or a new release of a dependency.
_Avoid_: External change, drift

**Pipeline failure**:
A Silent Event in which building, integrating or deploying the software stops working.
_Avoid_: CI failure, broken build

**Runtime regression**:
A Silent Event in which the running software degrades.
_Avoid_: Incident, outage, production issue

**User report**:
A Silent Event in which someone files a description of a symptom, without a diagnosis.
_Avoid_: Bug report, ticket, issue

### Human involvement

**Checkpoint**:
A human touch that a Design declares in advance, at a named point and with a defined question for the person.
_Avoid_: Approval gate, human in the loop, sign-off

**Intervention**:
A human touch during a Run that the Design did not declare.
_Avoid_: Rescue, manual fix, nudge

### Lineage

**Baseline**:
The Design with no Parent, a single agent working without advice, from which every other Design descends.
_Avoid_: Control, generation zero, single-agent model

**Parent**:
A Design that another Design is derived from.
_Avoid_: Predecessor, base, ancestor

**Evidenced failure**:
A way a Design falls short that recurs across its Runs of a Scenario with the same cause visible in the Trace each time.
_Avoid_: Bug, weakness, problem, issue

**Failure report**:
The account, written after a Design's Runs, of each Evidenced failure, how often it appeared, what it cost on the Scorecard and its cause.
_Avoid_: Post-mortem, retrospective, findings

**Variation**:
A Design with exactly one Parent that differs from it by one change, aimed at one Evidenced failure of that Parent.
_Avoid_: Generation, iteration, mutation

**Combination**:
A Design with two or more Parents that joins their changes and introduces nothing new.
_Avoid_: Merge, hybrid
