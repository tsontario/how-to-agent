# Runs execute under Docker Compose on our own hardware

Each Run is its own Docker Compose project: a fresh container for the Design, and the Testbed beside it as a small set of containers, started and torn down with one command. The repository a Design merges into lives inside the Testbed and not on a hosted service, so a Run needs no outside accounts and leaves nothing behind. Runs happen on a local machine first and on a home lab later, using the same files.

We chose this over a rented cloud machine or a hosted pipeline service because it is the simplest place for Claude Code to use an existing sign-in, it costs nothing extra, and moving elsewhere later is cheap once everything is in containers.

## Consequences

- A Design has full permissions inside its own container and no way out of it. Its container is never given the Docker socket. If a Design needs a supporting service such as a database, the Testbed provides one as a neighbouring container.
- Acceptance checks and the judge live outside the Design's container and are never mounted into it. A Design that could read them would make every later result worthless.
