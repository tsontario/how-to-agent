# The Testbed

Runs one Design against one Scenario in one Epoch under Docker Compose, and writes the Run's Scorecard. It needs Docker with Compose, and Python 3.11 or later. Nothing else is installed on the machine. A finished Run removes every container, volume and image it made, except the small image the checks run in, which is kept for the next Run.

## Commands

Run these from the top of the repository.

| To | Run |
| - | - |
| Prove a Scenario's Acceptance checks | `python testbed/prove_checks.py corpus/booking-small` |
| Test the Testbed itself, with no model and no sign-in | `python testbed/selftest/selftest.py` |
| Run a Design | `python testbed/run.py designs/baseline corpus/booking-small --epoch epochs/2026-12.toml` |
| Judge finished Runs, which fills in line 4 of their Scorecards | `python testbed/judge/judge.py runs/<run id> ...` |
| Show one Run's Scorecard, or the profile across several | `python testbed/scorecard.py runs/<run id> ...` |
| Show one Run's Diagnostic measures, or their spread across several | `python testbed/diagnostics.py runs/<run id> ...` |

A Design's model requests, and the Judge's, use the credential in the environment of the shell that starts them. Set one of:

- `CLAUDE_CODE_OAUTH_TOKEN`, to use a Claude subscription. `claude setup-token` makes one.
- `ANTHROPIC_API_KEY`, to pay by use. If both are set, Claude Code uses the key.

## What happens in a Run

1. A Compose project starts with three containers: `design` (built from the Design's directory), `repo` (the repository the Design merges into) and `meter` (a pass-through to the model provider that records the token usage of every request).
2. For each Step of the Scenario, the Step's material is put in the Design's inbox and `/design/handle` is called. The Step ends when that returns, or when the Time allowance runs out, at which point it is stopped.
3. When a Step ends, the pipeline takes every merge made during it, builds it with `docker build .` and runs the Acceptance checks against it, on a network with no way out. If nothing was merged during the Step, what `main` already held is checked against what is now wanted.
4. After the last Step the Trace, the meter's record and the repository are collected into `runs/<run id>/`, everything is torn down, and the Scorecard is written.

## How a Run is judged

`judge.py` gives the Judge the material in the Run's `inbox/`, the Rubric ([`judge/rubric.md`](judge/rubric.md)) and every file on `main` as the Run left it. It does so three times, each a fresh Claude Code session at the Epoch's version, in a container of its own and with no tools. The result is `judgement.json`, and line 4 of the Scorecard is filled in from it. Until then that line says "not judged yet". The reasons are in [ADR 0009](../docs/adr/0009-the-judge-reads-three-times-and-runs-nothing.md).

## What a Design must provide

A Design is a directory holding:

- `DESIGN.md`, its write-up.
- `design.toml`: `name`, `parents`, `summary`, `roles`, `most_agents_at_once`, `instructions` (the files that are instruction text) and `checkpoints`.
- A `Dockerfile` for its container. It receives the build argument `CLAUDE_CODE_VERSION` from the Epoch. The image needs `git` and `timeout`, and its main process must keep running for the whole Run.
- In that image, an executable `/design/handle <material directory> <kind>`. It is called once for the Spec (kind `spec`) and once for each Announced Event (kind `requirement-change`). Returning is the declaration that the Step is finished.

Inside its container a Design finds:

| | |
| - | - |
| `TESTBED_REPO` | The address of the repository. A merge is a push to its `main` branch. |
| `/testbed/inbox/<n>-<step>/` | The material of each Step handed over so far. Read-only. |
| `/testbed/trace/` | Where to write the Trace. |
| `ANTHROPIC_BASE_URL` | The meter. Every model request must go through it, or its cost is not counted. |
| `EPOCH_MODEL_<ROLE>` | The actual model for each role the Epoch defines, such as `EPOCH_MODEL_STRONGEST`. |
| `CLAUDE_CODE_OAUTH_TOKEN`, `ANTHROPIC_API_KEY` | Whichever was set when the Run was started. |

A Design never sees the Acceptance checks, and has no access to Docker.

## What a Scenario holds

A Scenario is a directory under `corpus/` holding:

- `scenario.toml`: its Steps in order, each with its kind, its material and its Time allowance.
- The material of each Step: a folder for the Spec and one for each Event.
- `checks/`: its Acceptance checks. Each names the Requirements it decides, the Step that brought it in and the phase it runs in.
- `reference/`: a reference build and deliberately wrong variants of it, which `prove_checks.py` uses to prove the checks.
- `interface.tagged.yaml`, where the interface changes from Step to Step: one source for all of them. `python corpus/interface.py corpus/<scenario>` writes each Step's `openapi.yaml` from it.

A rung of a Ladder can name the rung below it under `checks_from`. That rung's checks then apply to it unchanged and run together with its own.

## What a Run leaves in `runs/<run id>/`

| | |
| - | - |
| `scorecard.json` | The Scorecard. |
| `judgement.json` | Once judged: each criterion's score, and every Reading with its reasons and evidence. |
| `inbox/` | The material of each Step, as the Design was given it. |
| `run.json` | The Design, Scenario and Epoch as they were, and when and how each Step ended. |
| `pipeline/NNN.json` | For each merge: whether it built, and every check with its Requirements and outcome. Logs are in `pipeline/NNN/`. |
| `meter.jsonl` | One line per model request, with the usage the provider reported. |
| `trace/`, `handle-*.log` | The Trace: what the Design wrote, and what its handler printed. |
| `repo.bundle` | The repository as the Run left it. `git clone repo.bundle` opens it. |
| `diagnostics.json` | The Diagnostic measures. |

Two rules for whoever starts Runs. A Run that was paused or interrupted is thrown away ([ADR 0003](../docs/adr/0003-scripted-events-in-a-growing-corpus.md)). The Testbed sees one kind of pause itself: when the meter recorded a model request that the provider refused or failed (a usage limit, a bad sign-in, or a failure of its own), the Run ends by saying so, gets no Scorecard, and the other commands refuse it. If a person steps in during a Run, set `"rescued": true` in its `run.json`, because that Run is not a clean result ([ADR 0006](../docs/adr/0006-results-are-a-profile-across-three-runs.md)).

## Diagnostic measures

Every Run also writes its Diagnostic measures, which help explain a result and are never part of the Scorecard. [`CONTEXT.md`](../CONTEXT.md) defines them. This is how each is taken:

- **Time to repair**: a merge breaks a check that passed for the merge before it and fails for this one, which is how line 2 of the Scorecard counts. The time runs until the next merge for which the check passes. Only time inside Steps is counted, because a Design is not at work between them.
- **False finish**: a Step that `/design/handle` returned from while a Requirement still failed at its end.
- **Prompt size**: for each request the meter recorded, the input tokens the provider reported, with those read from its cache and written to it.

## Not built yet

- Silent Events and the surfaces a Design would watch them on. The pipeline runs between Steps for now and has to run during them before a Silent Event can end a Step.
- Answering a Design's Checkpoints from a script.
- Anything that forces model requests through the meter. A Design's container has open network access, so this rests on the Design following the contract.
- Rejected merges, the fourth Diagnostic measure. The repository keeps no record of a merge it refuses.
