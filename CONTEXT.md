# How to Agent

Research into ways of organising autonomous coding agents, comparing them by evidence gathered from running each one against the same work.

## Language

### Designs and Runs

**Design**:
A complete written proposal for how agents are organised to deliver software: their roles, division of labour, information flow, lifecycle and policies. Nothing about a Design varies from one Run to the next.
_Avoid_: Model, agent model, swarm, generation, attempt, configuration, solution, system

**Run**:
One execution of a Design against a Spec.
_Avoid_: Attempt, trial, experiment

**Spec**:
The human-owned statement of what to build, identical for every Design that is run against it.
_Avoid_: Requirements, PRD, brief, ticket

**Plan**:
A Design's own account of how it will build what a Spec describes: the tasks, their order and what happens in parallel.
_Avoid_: Implementation plan, task list, roadmap

### Lineage

**Parent**:
A Design that another Design is derived from.
_Avoid_: Predecessor, base, ancestor

**Variation**:
A Design with exactly one Parent that differs from it by one change, aimed at one observed failure of that Parent.
_Avoid_: Generation, iteration, mutation

**Combination**:
A Design with two or more Parents that joins their changes and introduces nothing new.
_Avoid_: Merge, hybrid
