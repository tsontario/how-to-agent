# How to Agent

Research into ways of organising autonomous coding agents, comparing them by evidence gathered from running each one against the same work.

## Language

### Designs and Runs

**Design**:
A written proposal for how agents are organised to deliver software: their roles, division of labour, information flow and lifecycle.
_Avoid_: Model, agent model, swarm, generation, attempt

**Run**:
One execution of a Design against a specification.
_Avoid_: Attempt, trial, experiment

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
