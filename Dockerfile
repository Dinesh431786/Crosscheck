# TriadForge factory container.
# Harbor starts task containers through the host Docker daemon, so mount the socket and mount the
# project at the SAME path inside and outside (bind mounts are resolved by the host):
#
#   docker build -t triadforge .
#   docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:$PWD" -w "$PWD" triadforge validate tasks/
#   docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:$PWD" -w "$PWD" --env-file .env \
#       triadforge generate --n 8 --ship 5
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# Docker CLI with buildx + compose plugins (talks to the host daemon via the mounted socket)
COPY --from=docker:29.4.1-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker:29.4.1-cli /usr/local/libexec/docker/cli-plugins/ /usr/local/libexec/docker/cli-plugins/
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv

WORKDIR /opt/triadforge
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev \
 && ln -s /opt/triadforge/.venv/bin/triadforge /usr/local/bin/triadforge \
 && ln -s /opt/triadforge/.venv/bin/harbor /usr/local/bin/harbor \
 && git config --system --add safe.directory '*'

ENTRYPOINT ["triadforge"]
CMD ["--help"]
