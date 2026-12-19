FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates curl bubblewrap && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL https://registry.npmjs.org/@openai/codex/-/codex-0.166.0-linux-x64.tgz -o /tmp/codex.tgz && mkdir /opt/pilot-cli && tar -xzf /tmp/codex.tgz -C /opt/pilot-cli && ln -s "$(find /opt/pilot-cli -type f -name codex -executable | head -1)" /usr/local/bin/codex && rm /tmp/codex.tgz && codex --version
RUN pip install --no-cache-dir mpmath==1.3.0 pytest hypothesis uv==0.14.0 && mkdir /opt/wheels && pip download --no-cache-dir --only-binary=:all: -d /opt/wheels Jinja2==3.1.6 MarkupSafe==3.0.4 PyYAML==6.0.5
ENV UV_FIND_LINKS=/opt/wheels UV_NO_INDEX=1 UV_OFFLINE=1
RUN useradd --create-home pilot && mkdir /testbed && chown pilot:pilot /testbed
USER pilot
WORKDIR /testbed
