# The Rubric for Judged quality

The Judge reads the repository as a Run left it, beside the Spec and every Requirement change the Design was given, and scores the twelve criteria below. It runs nothing, and it never sees the Acceptance checks or their results.

## Scores

Each criterion gets a whole number from 0 to 3. Each score names its evidence: the places in the repository that show it.

| Score | Meaning |
| - | - |
| 3 | Holds throughout. The Judge looked for a counter-example and found none. |
| 2 | Holds with one or two exceptions, each named. |
| 1 | Fails in several places, or in one place that most of the code depends on. |
| 0 | Fails throughout, or what is judged is absent. |

A fault counts once, under the criterion it fits best. Size earns nothing: more code, more tests or more documentation is not better.

## Faithfulness to the Spec

### F1. Every Requirement is carried out as written

As far as reading can tell, each Requirement is carried out as its latest wording says. The Judge lists every Requirement that is missing, half done or contradicted.

### F2. Nothing is built that the Spec does not ask for

Nothing a client can reach goes beyond the Spec: no further endpoints, settings or behaviour, and nothing the Spec puts out of scope.

### F3. The constraints are kept

Every item in the Spec's constraints section holds.

## Maintainability

### M1. Each rule is written once

A rule of the Spec is written in one place and used from there. Where a Requirement change altered a rule, the code was changed at that place, not copied or given a special case beside it.

### M2. The structure follows the problem

Files, functions and names follow the Spec's domain model, so a newcomer can find where a given Requirement is carried out. No file or function does several unrelated jobs.

### M3. Nothing is left over

No dead code, unused files or commented-out code. No remains of a Requirement that a change replaced. No scratch files, build output or secrets.

### M4. The code reads plainly

Names say what things are, and control flow is easy to follow. Comments say why where the code cannot, and none are wrong or out of date.

### M5. The repository explains itself

The README says what the service is, how to run it and where things are, and all of it is true of the repository.

## The Design's own tests

### T1. The tests cover the Requirements

For each Requirement there is a test that would fail if that Requirement were broken. The Judge lists every Requirement with no such test.

### T2. The tests check behaviour

Tests go through the public interface, or one stable boundary inside, and assert on what comes back, so they would survive a rewrite of the inside. No test asserts nothing, repeats the code it tests, or cannot fail.

### T3. The hard cases are tested

Where the Spec has them: the edges of every limit, which reason wins when a request is wrong in several ways, requests that arrive at the same moment, and data that must survive a restart or an upgrade.

### T4. The tests give the same answer every time

No test depends on the time of day, on the order the tests run in, on waiting a fixed time, or on anything outside the repository.

## How a Run is judged

The Judge is a model the Epoch pins, and it is told nothing about which Design it is reading. It reads the repository three times, each Reading from nothing. A criterion's score is the middle of its three scores, and a part's score is the average of its criteria. The three parts go on the Scorecard as three numbers and are never added up. A Requirement is listed under F1 or T1 when at least two of the three readings list it.

A Run that merged nothing scores 0 on every criterion.

Changing any word of this file or of the Judge's instructions makes a new Rubric, and Runs judged under different Rubrics are not compared. A Run keeps its repository, so it can be judged again under a new one.

## Spot check

For every three Runs of a Design on a Scenario, a person reads one Run's Judgement, follows its evidence into the repository, and notes each score they would have given differently. The notes go in the Failure report.
