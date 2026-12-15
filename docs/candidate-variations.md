# Candidate Variations

Changes to a Design that are waiting for evidence. Nothing here is built in advance. An entry becomes a Variation only when a Failure report shows the Evidenced failure it is aimed at and a person picks it ([ADR 0001](adr/0001-one-change-per-design.md)). The list feeds a Failure report's proposals and does not limit them.

Each entry is one change. Every one adds to Complexity and usually to Cost, so only its other likely prices are listed. Line numbers are Scorecard lines ([ADR 0006](adr/0006-results-are-a-profile-across-three-runs.md)). *Several agents* marks an entry that needs a Parent in which more than one agent writes to the repository.

Source: [Principles of Loop Engineering](https://jonathannen.com/principles-of-loop-engineering/), with the principle each entry comes from in brackets. Ideas from other sources are added the same way.

## Faster feedback

**Checks after every edit** (slow feedback makes a loop unstable)

- Change: after each file write, the harness runs the project's linter and tests and hands any failure straight back to the agent.
- Pick when: merges fail to build or break passing checks (lines 1 and 2), and the Trace shows the fault sat unnoticed while more work was built on it.
- May cost: Time, if the project's tests are slow.

**Cold read before merge** (slow feedback makes a loop unstable)

- Change: before a merge, a fresh agent that sees only the diff describes what it does. A judge grades that description against what the change was meant to do, and a low grade blocks the merge.
- Pick when: merges do more or less than they were meant to, and the Trace shows the author did not notice.
- May cost: Time for each merge.

## Narrower agents

**Separate reviewer** (the loop cannot rewrite its own instructions)

- Change: every change is reviewed before it merges, against a written rubric, by an agent that did not write it. The source also puts the reviewer on a different model, which would be a further Variation.
- Pick when: a Step is declared finished while Requirements fail (line 1), and the Trace shows the author's own checking passed the fault.
- May cost: Time for each merge.

**One duty per agent** (give loops a purpose)

- Change: one duty, such as documentation or the project's own tests, moves from the building agent to an agent with that single measurable goal. It reads the repository and never sees the task behind a change.
- Pick when: the same duty is neglected in Run after Run (line 4, or one kind of Requirement in line 1), and more so further up the Ladder.
- May cost: that duty's work arriving later than the change it belongs to.

**One owner per output** (avoid cycles) *Several agents*

- Change: each part of the repository has exactly one agent allowed to change it, and work passes between agents in one direction only.
- Pick when: the Trace shows agents colliding with or undoing each other's work, as merge conflicts, reverted changes or regressions (line 2) caused by a second agent.
- May cost: Time, when one change needs two owners in turn.

**An agent that only removes** (a loop has to be able to subtract)

- Change: one agent's only job is to remove duplicated code, dead code and stale notes without changing what the software does.
- Pick when: up the Ladder, Judged quality (line 4) falls or Time (line 5) grows faster than the number of Requirements, and the repository shows duplication or dead code.
- May cost: Self-inflicted regressions (line 2).

## After the merge

**Watch after merge** (close the loop)

- Change: one agent's only job is to watch the pipeline and the running software after each merge, and to raise what it finds.
- Pick when: Silent Events are missed (line 3), or broken merges go unnoticed until the Step ends (line 2).
- Waits on: the Testbed presenting Silent Events.

## Flow control

**Limit on open work** (backpressure; stop triggers) *Several agents*

- Change: an agent starts no new change while more than a set number of its changes wait unmerged, or while merge conflicts are above a set level.
- Pick when: unmerged changes pile up, and the Trace shows Time lost to reworking stale ones.
- May cost: idle agents.

**Risky changes to a Checkpoint** (stop triggers)

- Change: changes of one named kind, first candidate the interface, wait at a Checkpoint for a person.
- Pick when: builds depart from the Spec's interface in the same way across Runs, and nothing inside the Design catches it.
- May cost: Human involvement (line 7).

## Already the case

- *The loop cannot rewrite its own instructions.* Nothing in a Design varies between Runs, and any change makes a new Design, which a person picks.
- *The codebase is the harness.* Designs are kept in this repository and improve through Variations.
- *A kill switch.* The Time allowance stops a Design that never finishes, and a Run stopped from outside is thrown away ([ADR 0003](adr/0003-scripted-events-in-a-growing-corpus.md)).
