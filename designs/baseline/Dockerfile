# The Baseline's container: Python 3.12 and git for the work, and Claude Code at the version the Epoch pins.
FROM node:22-bookworm-slim AS node

FROM python:3.12-bookworm
ARG CLAUDE_CODE_VERSION
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && npm install --global "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}"
ENV DISABLE_AUTOUPDATER=1

# Claude Code refuses to skip permission prompts as root, so the agent is a user that can become root.
RUN apt-get update && apt-get install -y --no-install-recommends sudo && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --shell /bin/bash agent \
 && echo "agent ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/agent
COPY handle instruction-spec.md instruction-requirement-change.md /design/
USER agent
RUN git config --global user.name "Baseline" && git config --global user.email "baseline@design.invalid" \
 && git config --global init.defaultBranch main
CMD ["sleep", "infinity"]
