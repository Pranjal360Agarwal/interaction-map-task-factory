# Runs the factory itself (not a task environment). Local-mode validation
# needs no Docker-in-Docker; mount /var/run/docker.sock and pass --harbor
# to use real Harbor runs instead.
FROM python:3.14-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /factory
COPY . .
RUN pip install --no-cache-dir -e ".[llm,dev]"
ENTRYPOINT ["taskfactory"]
CMD ["run", "--source", "seed", "--specs", "specs/click", "--count", "5", "--out", "tasks", "--evidence", "evidence"]
