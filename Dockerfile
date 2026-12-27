FROM docker.io/library/node:22-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl git jq poppler-utils python3 python3-google-auth python3-requests python3-venv ripgrep \
 && rm -rf /var/lib/apt/lists/*

ARG CODEX_VERSION=0.180.0
ARG CLAUDE_VERSION=2.1.358
RUN npm install -g @openai/codex@${CODEX_VERSION} @anthropic-ai/claude-code@${CLAUDE_VERSION} && npm cache clean --force

# /auth holds the sign-ins (named volume); /workspace is the only host folder.
RUN mkdir -p /auth /workspace && chown node:node /auth /workspace && chmod 700 /auth
COPY agent/ /app/agent/
COPY tools/ /app/tools/
COPY tests/ /app/tests/
COPY skills/ /app/skills/
COPY evals/ /app/evals/
COPY extension/engine/ /app/extension/engine/
RUN chmod 755 /app/tools/sheet.py && ln -s /app/tools/sheet.py /usr/local/bin/sheet && ln -s /usr/bin/python3 /usr/local/bin/python

ENV CODEX_HOME=/auth PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER node
WORKDIR /workspace
ENTRYPOINT ["python3", "/app/agent/agent.py"]
