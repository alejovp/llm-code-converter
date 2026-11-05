FROM debian:trixie-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends g++ nodejs \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /work
