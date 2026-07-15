#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DORA_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
LEROBOT_ROOT="${LEROBOT_REPO:-/home/nakamura/gitrepo/lerobot}"
IMAGE="${LEROBOT_OPENARM_IMAGE:-${LEROBOT_ROOT}/apptainer/lerobot_openarm.sif}"

if ! command -v apptainer >/dev/null 2>&1; then
    echo "apptainer is not installed or not on PATH" >&2
    exit 127
fi

if [ ! -d "${LEROBOT_ROOT}/src/lerobot" ]; then
    echo "Missing LeRobot repository: ${LEROBOT_ROOT}" >&2
    echo "Set LEROBOT_REPO=/path/to/lerobot if it is elsewhere." >&2
    exit 1
fi

if [ ! -f "${IMAGE}" ]; then
    echo "Missing LeRobot Apptainer image: ${IMAGE}" >&2
    exit 1
fi

APPTAINER_ARGS=(
    --bind "${DORA_ROOT}:/workspace/dora-openarm-data-collection"
    --bind "${LEROBOT_ROOT}:/workspace/lerobot"
    --pwd /workspace/dora-openarm-data-collection
    --env "PYTHONPATH=/workspace/lerobot/src"
    --env "PYTHONDONTWRITEBYTECODE=1"
    --env "UV_LINK_MODE=copy"
    --env "UV_PROJECT_ENVIRONMENT=/workspace/lerobot/.venv"
)

if [ "${LEROBOT_OPENARM_NV:-1}" != "0" ]; then
    APPTAINER_ARGS+=(--nv)
fi

if [ -n "${DISPLAY:-}" ] && [ -d /tmp/.X11-unix ]; then
    APPTAINER_ARGS+=(--env "DISPLAY=${DISPLAY}" --bind /tmp/.X11-unix:/tmp/.X11-unix)
fi

exec apptainer exec "${APPTAINER_ARGS[@]}" "${IMAGE}" python tools/convert_openarm_to_lerobot.py "$@"
