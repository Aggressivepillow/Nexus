# The owner's own Linux runner: GitHub's runner program, the libraries the "linux" job in tests.yml needs, and gh and jq for "publish" in windows.yml.
FROM ubuntu:24.04
ARG RUNNER_VERSION=2.339.1
ARG RUNNER_SHA256=54f810059f43463d2caf9d57fec2fc04fab8f57fd207c6d77be57ff7f07ba11f
RUN apt-get update -qq \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends ca-certificates curl gh git jq python3 libicu74 \
    libegl1 libgl1 libglib2.0-0t64 libxkbcommon0 libfontconfig1 fonts-dejavu-core libdbus-1-3 libva2 libva-drm2 libva-x11-2 libvdpau1 libpulse0 libxrandr2 libxrender1 libx11-xcb1 \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home runner
WORKDIR /home/runner/actions
RUN curl -fsSL -o /tmp/runner.tar.gz "https://github.com/actions/runner/releases/download/v${RUNNER_VERSION}/actions-runner-linux-x64-${RUNNER_VERSION}.tar.gz" \
 && echo "${RUNNER_SHA256}  /tmp/runner.tar.gz" | sha256sum --check --strict \
 && tar xzf /tmp/runner.tar.gz && rm /tmp/runner.tar.gz && chown -R runner:runner /home/runner
COPY start.sh /usr/local/bin/start-runner
USER runner
ENTRYPOINT ["bash", "/usr/local/bin/start-runner"]
