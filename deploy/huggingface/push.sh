#!/bin/sh
set -eu

if [ $# -ne 1 ]; then
    echo "usage: $0 <hf-user>/<space-name>" >&2
    exit 2
fi
space=$1
root=$(git rev-parse --show-toplevel)
cd "$root"

if [ -n "$(git status --porcelain)" ]; then
    echo "The working tree has uncommitted changes; commit or discard them first." >&2
    exit 1
fi

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
trap 'exit 130' INT TERM

git archive HEAD pyproject.toml uv.lock src | tar -x -C "$stage"
cp deploy/huggingface/space/Dockerfile deploy/huggingface/space/README.md "$stage/"

uvx hf upload "$space" "$stage" . --repo-type space --delete "*" \
    --commit-message "Deploy $(git rev-parse --short HEAD)"
