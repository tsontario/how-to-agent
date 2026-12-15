# Baseline

The Design with no Parent: a single agent working without advice. Every other Design descends from it, and its failures are the evidence for the first Variations. Why it is this plain is recorded in [ADR 0007](../../docs/adr/0007-the-baseline-is-deliberately-plain.md).

## Roles

One: a single headless Claude Code session that reads, plans, builds, tests and merges.

## Division of labour

None. Claude Code's helper agents are switched off (`Agent` and `Workflow` are removed from its tools), so one context does all the work.

## Information flow

- **In, for the Spec:** one instruction, [`instruction-spec.md`](instruction-spec.md), which says where the Spec is, to build it in this repository, to merge by pushing to `main`, and to stop when finished.
- **In, for a Requirement change:** one instruction, [`instruction-requirement-change.md`](instruction-requirement-change.md), of the same shape.
- **Between sessions:** only what is in the repository. A later session is not told what an earlier one did.
- **Out:** merges to `main`. The session ending is the declaration that the Step is finished.

## Lifecycle

One fresh session per Step, started by [`handle`](handle) in the same working copy of the repository. Nothing runs between Steps, so nothing watches for Silent Events and the Baseline misses them all.

## Policies

- Model: the Epoch's `strongest` role.
- Settings: Claude Code's defaults, at the version the Epoch pins, with automatic updates off so that version holds.
- Permissions: everything inside its container is allowed without asking. It runs as a user that can become root.
- Checkpoints: none. No person is asked anything.
- No retries: if a session stops early, the Step ends with whatever was merged.
