# Scenarios are scripted, and the Corpus grows

Every Event is scripted, so a fault we want a Design to respond to is seeded by the Scenario, for example a breaking commit that lands from outside. Waiting for natural failures would leave nothing to compare, because a careful Design might never trigger its own response loop. Regressions a Design inflicts on itself are measured as outcomes, not Events.

A Run moves through the Scenario's Steps, the Spec first and then one per Event, and ends with the last one. A Step for the Spec or an Announced Event ends when the Design declares it finished. A Step for a Silent Event ends when the Acceptance checks show the problem resolved. Either kind also ends when its Time allowance runs out, which for a Silent Event means the Design missed it and counts against it. The next Event fires when the previous Step ends, not at a clock time, so a fast Design is not kept waiting and a stuck one cannot stall the script. A Scenario may still place an Event partway through a Step to test an interruption. The Time allowance is the only thing that stops a Design that never finishes.

Because nothing in a Design varies, an earlier Design can be re-run against a later Scenario. The Corpus can therefore start small, and every Design has to stay runnable for as long as its results are being compared.

A Run paused from outside, for example by the account's usage limit, has a contaminated clock. It is thrown away and started again without counting against the Design.
