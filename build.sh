#!/usr/bin/env bash
set -euo pipefail

VERSION="${VERSION:-1.0.0}"
IMAGE="${IMAGE:-taskapi}"
SHA="$(git rev-parse --short HEAD)"

# Refuse to tag a build made from uncommitted code
if [ -n "$(git status --porcelain)" ]; then
  echo "ERROR: working tree is dirty — commit before building a tagged image." >&2
  exit 1
fi

TAG="${VERSION}-${SHA}"

docker build \
  --label "org.opencontainers.image.revision=$(git rev-parse HEAD)" \
  --label "org.opencontainers.image.version=${VERSION}" \
  --label "org.opencontainers.image.created=$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  -t "${IMAGE}:${TAG}" \
  -t "${IMAGE}:${VERSION}" \
  .

echo "Built ${IMAGE}:${TAG}"
docker images "${IMAGE}" | head -5
