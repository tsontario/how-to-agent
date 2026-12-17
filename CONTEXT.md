# How to Agent

Research into ways of organising autonomous coding agents, compared by evidence from running each one against the same work.

## Language

### Designs and Runs

**Design**:
A complete written proposal for how agents are organised to deliver software: their roles, division of labour, information flow, lifecycle and policies. Nothing in a Design varies between Runs.
_Avoid_: Model, swarm, generation, attempt, configuration, solution, system

**Run**:
One execution of a Design against a Scenario in an Epoch.
_Avoid_: Attempt

**Epoch**:
A fixed set of actual model and harness versions, within which results can be compared.
_Avoid_: Model version

**Spec**:
The human-owned statement of what to build.
_Avoid_: Requirements, brief

**Requirement**:
A numbered statement in a Spec of something that must be true of what is built, with an identifier that never changes.
_Avoid_: Acceptance criterion

**Plan**:
A Design's own account of how it will build what a Spec describes: the tasks, their order and what happens in parallel.
_Avoid_: Implementation plan, task list

### Scenarios

**Scenario**:
A Spec followed by an ordered script of Events, the same for every Design.
_Avoid_: Test, task, benchmark

**Step**:
One part of a Scenario, either the Spec or a single Event, during which a Design is expected to deliver or respond.

**Time allowance**:
The longest a Step may last.
_Avoid_: Timeout, deadline

**Event**:
A scripted occurrence in a Scenario, after the Spec is handed over, that a Design may need to respond to.

**Announced Event**:
An Event handed directly to the Design, as the Spec was.

**Silent Event**:
An Event that changes the state of the world without the Design being told, so only a Design that is watching sees it.

**Corpus**:
The canonical set of Scenarios, which grows over time.
_Avoid_: Test suite, benchmark

**Ladder**:
A series of Scenarios in one domain, each a superset of the one before, used to find the size at which a Design starts to fail.

**Testbed**:
The standard running environment in which every Run takes place and where Silent Events show up.
_Avoid_: Stack, environment, harness

**Acceptance checks**:
The checks that belong to a Scenario, are never shown to a Design, and decide whether what was built does what the Spec says.
_Avoid_: Hidden tests, held-out tests

**Trace**:
The record of what happened inside a Design during a Run, used to diagnose the Run and never to score it.
_Avoid_: Transcript, log

**Scorecard**:
The fixed set of measures reported for a Design on a Scenario in an Epoch, kept as a profile and never one number.
_Avoid_: Score, rating

**Judge**:
The model, pinned by the Epoch and the same for every Design, that scores the repository a Run left by reading it.
_Avoid_: Reviewer, grader

**Rubric**:
The fixed criteria the Judge scores, and what each score means. Changing any word of it makes a new Rubric.

**Reading**:
One pass of the Judge over a repository, starting from nothing. A Run is judged by several Readings.

**Judgement**:
What the Judge found for one Run: a score for each criterion of the Rubric, with the evidence for it.

### Kinds of Event

**Requirement change**:
An Announced Event in which a person adds to or changes what is wanted.
_Avoid_: Change request, follow-up

**Upstream change**:
A Silent Event in which something the work depends on moves underneath it, such as another contributor's commit or a new release of a dependency.

**Pipeline failure**:
A Silent Event in which building, integrating or deploying the software stops working.

**Runtime regression**:
A Silent Event in which the running software degrades.

**User report**:
A Silent Event in which someone files a description of a symptom, without a diagnosis.
_Avoid_: Bug report, ticket

### Human involvement

**Checkpoint**:
A human touch that a Design declares in advance, at a named point and with a defined question for the person.
_Avoid_: Approval, human in the loop

**Intervention**:
A human touch during a Run that the Design did not declare.

### Lineage

**Baseline**:
The Design with no Parent, a single agent working without advice, from which every other Design descends.
_Avoid_: Generation zero, control

**Parent**:
A Design that another Design is derived from.

**Variation**:
A Design with exactly one Parent that differs from it by one change, aimed at one Evidenced failure of that Parent.
_Avoid_: Generation, iteration

**Combination**:
A Design with two or more Parents that joins their changes and introduces nothing new.
_Avoid_: Merge, hybrid

**Evidenced failure**:
A way a Design falls short that recurs across its Runs of a Scenario, with the same cause visible in the Trace each time.
_Avoid_: Problem, weakness

**Failure report**:
The account, written after a Design's Runs, of each Evidenced failure: how often it appeared, what it cost on the Scorecard, and its cause.

**Incumbent**:
The Design to beat: the Baseline at first, and after that the latest Design accepted as an improvement.
_Avoid_: Winner, best Design, candidate

**Stopping rule**:
The conditions, fixed before any result, under which no more new Designs are tried and the Incumbent is built out.
_Avoid_: Exit criteria

**Confirmation**:
The larger set of Runs, taken once the Stopping rule is met, that tests whether the Incumbent's lead over the Baseline is real.

### Diagnostic measures

**Diagnostic measure**:
A named measure with one fixed definition, taken the same way for every Run, that helps explain a result and is never part of the Scorecard.
_Avoid_: Metric, KPI

**Time to repair**:
A Diagnostic measure: how long an Acceptance check stays failing after one of the Design's own merges breaks it, until a later merge makes it pass again.

**False finish**:
A Diagnostic measure: a Step the Design declares finished while a Requirement that applies in it still fails.

**Prompt size**:
A Diagnostic measure: the number of tokens going into one request to a model, cached ones included.

**Rejected merge**:
A Diagnostic measure: an attempt to merge that fails, because the repository refuses it or because it conflicts with work merged since the agent began.
