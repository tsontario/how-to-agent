# The judge's container: Claude Code at the version the Epoch pins, and nothing else.
FROM node:22-bookworm-slim
ARG CLAUDE_CODE_VERSION
RUN npm install --global "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}"
ENV DISABLE_AUTOUPDATER=1
USER node
WORKDIR /home/node
