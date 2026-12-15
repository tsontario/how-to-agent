# Epochs pin model versions

A Design names its models by role, such as the strongest model for planning, and an Epoch fixes which actual model and harness versions those roles mean. The Epoch is the only thing outside a Design that varies between its Runs, and results are compared only within one Epoch. Designs are re-run against Scenarios added long after they were written, and by then the versions they first ran on will have been superseded or switched off. Making the version part of the Design would leave old Designs unrunnable, and quietly re-pinning them would make results incomparable with nothing to show it.

Moving to a new Epoch means re-running the Baseline and every Design still of interest across the Corpus, so that set has to stay small. The rest are retired with their results intact. Each new Epoch also shows which failures a better model erased on its own, and so which Designs were only compensating for a weaker one.
