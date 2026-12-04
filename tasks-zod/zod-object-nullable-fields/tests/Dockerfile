FROM node:24-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f

ENV DEBIAN_FRONTEND=noninteractive PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 CI=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates python3 rsync \
 && rm -rf /var/lib/apt/lists/* \
 && git config --system --add safe.directory '*' \
 && git config --system user.name crosscheck \
 && git config --system user.email crosscheck@localhost

WORKDIR /app

# https://github.com/colinhacks/zod at v4.5.4: HEAD is the real upstream commit e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653, fetched shallow (depth 1), so the
# agent sees no earlier or later history and no remote.
RUN git init -q . \
 && git fetch -q --depth 1 https://github.com/colinhacks/zod e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653 \
 && git checkout -q -b main FETCH_HEAD \
 && git tag base \
 && test "$(git rev-parse HEAD)" = "e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653"

# The install runs as the unprivileged user the agent works as, so the installed files (node_modules,
# caches) belong to that user without a recursive chown afterwards (which would copy them into a new layer).
RUN if getent passwd 1000 > /dev/null; then userdel -r "$(getent passwd 1000 | cut -d: -f1)"; fi \
 && useradd -m -u 1000 agent && chown -R agent:agent /app
RUN npm install -g pnpm@10.12.1
USER agent
RUN pnpm install --frozen-lockfile && pnpm build
USER root

RUN mkdir -p /opt/pristine && cp -a /app /opt/pristine/app

# Pristine copy of the repository's own regression tests (restored before every run, so an agent
# cannot delete, skip or weaken them) and of its test-runner config (the only config the run reads).
RUN mkdir -p /opt/pristine \
 && cp -a /app/packages/zod/src/v4/classic/tests /opt/pristine/tests \
 && chmod -R a-w /opt/pristine/tests

COPY . /tests/
