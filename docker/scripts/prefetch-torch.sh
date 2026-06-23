#!/usr/bin/env bash
set -euo pipefail
BUILD_CONTEXT="${1:-/tmp}"
WHEEL_DIR="${BUILD_CONTEXT}/next-legacy/docker/wheels"
ARCH="$(uname -m)"
case "${ARCH}" in
  x86_64)  TORCH_WHL="torch-2.12.0+cpu-cp312-cp312-manylinux_2_28_x86_64.whl" ;;
  aarch64|arm64) TORCH_WHL="torch-2.12.0+cpu-cp312-cp312-manylinux_2_28_aarch64.whl" ;;
  *) echo "Unsupported architecture: ${ARCH}" >&2; exit 1 ;;
esac
TORCH_WHL_ENC="${TORCH_WHL//+/%2B}"
URL="https://download.pytorch.org/whl/cpu/${TORCH_WHL_ENC}"
mkdir -p "${WHEEL_DIR}"
# 清理旧 cp311 wheel，避免误用
rm -f "${WHEEL_DIR}"/torch-*-cp311-*.whl
DEST="${WHEEL_DIR}/${TORCH_WHL}"
if [[ -f "${DEST}" ]] && [[ $(stat -c%s "${DEST}" 2>/dev/null || stat -f%z "${DEST}") -gt 180000000 ]]; then
  echo "OK: ${DEST} already exists"
  exit 0
fi
echo "Downloading ${URL} -> ${DEST}"
curl -fL --retry 3 --connect-timeout 30 -o "${DEST}.part" "${URL}"
mv "${DEST}.part" "${DEST}"
ls -lh "${DEST}"
