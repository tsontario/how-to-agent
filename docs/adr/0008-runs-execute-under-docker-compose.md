# Runs execute under Docker Compose on our own hardware

Each Run is its own Docker Compose project, started and torn down with one command: a fresh container for the Design and the Testbed beside it. The repository a Design merges into lives inside the Testbed, so a Run needs no outside accounts and leaves nothing behind. Runs happen on a local machine first and a home lab later, from the same files. This is the simplest place for Claude Code to use an existing sign-in, and moving to rented hardware later is cheap once everything is in containers.

A Design has full permissions inside its container and no way out: it never gets the Docker socket, and a supporting service such as a database is provided as a neighbouring container. Acceptance checks and the judge are never mounted into it, because a Design that could read them would make every later result worthless.
