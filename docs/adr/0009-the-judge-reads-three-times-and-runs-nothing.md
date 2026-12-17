# The Judge reads three times and runs nothing

Judged quality comes from one model, pinned by the Epoch. In a single request with no tools it is given the material the Design was given, the Rubric and every file of the repository the Run left. For each criterion it answers with a reason, the places in the repository that show it, and a score from 0 to 3. A Judge that explores with tools opens different files each time, and one that runs the Design's tests needs the permissions of a Design. A single request sees everything, and the same thing, every time. The price is that the Judge can say what the Design's tests would decide but not whether they pass.

A Judge disagrees with itself from one Reading to the next, and one Reading cannot show by how much. So every repository gets three Readings. The middle score of each criterion is kept, and all three stay on record, which keeps the Judge's own spread apart from the differences between Runs.

The Judge is a different model from the one the Baseline builds with. Scoring happens outside the Design because agents that share a misreading report it as success ([ADR 0004](0004-scored-from-outside-diagnosed-from-inside.md)), and a Judge on the builder's model can share its blind spots in the same way. A Design may use any model, so this lowers that risk without removing it, and a person still spot-checks.

The Judge is reached through headless Claude Code at the Epoch's version, the one route to a model that every Run already has a credential for.

Every Judgement records which Rubric produced it, and Runs judged under different Rubrics are not put together. A Run keeps its repository, so it can be judged again when the Rubric changes.
