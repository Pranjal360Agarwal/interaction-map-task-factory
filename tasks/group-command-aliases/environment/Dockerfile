FROM python:3.14-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Check out exactly the recorded base commit, then drop the remote so the
# environment cannot pull newer upstream history.
RUN git init -q . \
 && git remote add origin https://github.com/pallets/click.git \
 && git fetch -q --depth 1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
 && git checkout -q --detach FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1" \
 && git remote remove origin \
 && git config --global user.email "task@localhost" \
 && git config --global user.name "task"

RUN pip install --no-cache-dir -e . pytest==9.2.0
