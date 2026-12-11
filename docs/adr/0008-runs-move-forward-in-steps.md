# A Run moves forward in Steps with time allowances

A Scenario is a sequence of Steps, the Spec first and then one per Event, and each Step has a Time allowance that is the same for every Design. A Step for the Spec or for an Announced Event ends when the Design declares it has finished or when the allowance runs out. A Step for a Silent Event ends when the Acceptance checks show the problem is resolved or when the allowance runs out, which means the Design missed it. The next Event fires when the previous Step ends, and the Run ends when the last Step ends. A Scenario may also place an Event partway through a Step to test an interruption during work.

We tied Events to the end of the previous Step instead of to the clock so that a fast Design is not kept waiting and a stuck Design cannot stall the script. The Time allowance is also the only thing that stops a Design that never finishes. We chose not to cap Runs on cost, to avoid the extra machinery.

## Consequences

- Time is recorded per Step.
- A Run that is paused from outside, for example because the account's usage limit was reached, has a contaminated clock. It is thrown away and started again, and does not count against the Design.
