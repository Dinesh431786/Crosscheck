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

# Verifier-only test dependencies (pinned; never present in the agent image).
RUN pip install pytest==9.0.2 pluggy==1.7.0 iniconfig==2.3.1 packaging==26.4 Pygments==2.21.0
RUN python -c "import pathlib, site; d = pathlib.Path(site.getsitepackages()[0]); [(d / n).write_text('') for n in ('sitecustomize.py', 'usercustomize.py')]"

# Pristine copy of the repository's own regression tests (restored before every run, so an agent
# cannot delete, skip or weaken them) and of its test-runner config (the only config the run reads).
RUN mkdir -p /opt/pristine \
 && cp -a /app/tests /opt/pristine/tests \
 && cp /app/pyproject.toml /opt/pristine/pyproject.toml \
 && chmod -R a-w /opt/pristine

COPY . /tests/
