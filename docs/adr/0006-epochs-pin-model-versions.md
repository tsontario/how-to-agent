# Epochs pin model versions, and results compare only within one

A Design names the models it uses by role (for example the strongest model for planning and the cheapest for workers), and an Epoch fixes which actual model and harness versions those roles mean. A Run is a Design against a Scenario in an Epoch, and results are only ever compared within one Epoch. We need this because Designs are re-run against Scenarios added long after they were written, and by then the model versions they first ran on will have been superseded or switched off.

## Considered options

- **Make the model version part of the Design.** Strict, but every Design becomes unrunnable when its model is retired, which defeats a Corpus that grows over time.
- **Re-pin old Designs to the newest model as needed.** Convenient, but results from before and after stop being comparable and nothing records that.

## Consequences

- The Epoch is the one thing outside a Design that varies between Runs.
- Moving to a new Epoch means re-running the baseline and every Design still of interest across the Corpus. Designs that are not re-run are retired with their earlier results intact, so the set kept alive has to stay small.
- Each new Epoch shows which failures a better model erased on its own, and so which Designs were only compensating for a weaker model.
