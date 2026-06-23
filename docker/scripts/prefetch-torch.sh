#!/usr/bin/env bash
set -euo pipefail
BUILD_CONTEXT="${1:-/tmp}"
WHEEL_DIR="${BUILD_CONTEXT}/next-legacy/docker/wheels"
TORCH_WHL="torch-2.12.0+cpu-cp311-cp311-manylinux_2_28_x86_64.whl"
URL="https://download.pytorch.org/whl/cpu/${TORCH_WHL}"
mkdir -p "${WHEEL_DIR}"
DEST="${WHEEL_DIR}/${TORCH_WHL}"
if [[ -f "${DEST}" ]] && [[ $(stat -c%s "${DEST}" 2>/dev/null || stat -f%z "${DEST}") -gt 180000000 ]]; then
  echo "OK: ${DEST} already exists"
  exit 0
fi
echo "Downloading ${URL} -> ${DEST}"
curl -fL --retry 3 --connect-timeout 30 -o "${DEST}.part" "${URL}"
mv "${DEST}.part" "${DEST}"
ls -lh "${DEST}"
