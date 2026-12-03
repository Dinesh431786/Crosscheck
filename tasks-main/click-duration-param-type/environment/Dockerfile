FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV DEBIAN_FRONTEND=noninteractive PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 COLUMNS=80 TERM=dumb PYTHONHASHSEED=0

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates less \
 && rm -rf /var/lib/apt/lists/* \
 && git config --system --add safe.directory '*' \
 && git config --system user.name crosscheck \
 && git config --system user.email crosscheck@localhost

WORKDIR /app

# https://github.com/pallets/click at 8.5.1: HEAD is the real upstream commit cf19179e8e2fd54c601378cec9e0d21bb12b6fb1, fetched shallow (depth 1), so the
# agent sees no earlier or later history and no remote.
RUN git init -q . \
 && git fetch -q --depth 1 https://github.com/pallets/click cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
 && git checkout -q -b main FETCH_HEAD \
 && git tag base \
 && test "$(git rev-parse HEAD)" = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"

RUN pip install -e .

# The agent works as an unprivileged user that owns the repository.
RUN useradd -m -u 1000 agent && chown -R agent:agent /app

WORKDIR /app
