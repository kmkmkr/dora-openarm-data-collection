#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DORA_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
LEROBOT_ROOT="${LEROBOT_REPO:-${DORA_ROOT}/../lerobot}"
IMAGE="${LEROBOT_OPENARM_IMAGE:-${LEROBOT_ROOT}/apptainer/lerobot_openarm.sif}"

if ! command -v apptainer >/dev/null 2>&1; then
    echo "apptainer is not installed or not on PATH" >&2
    exit 127
fi

if [[ ! -d "${LEROBOT_ROOT}/src/lerobot" ]]; then
    echo "Missing LeRobot repository: ${LEROBOT_ROOT}" >&2
    echo "Set LEROBOT_REPO=/path/to/lerobot if it is elsewhere." >&2
    exit 1
fi

if [[ ! -f "${IMAGE}" ]]; then
    echo "Missing LeRobot OpenArm image: ${IMAGE}" >&2
    echo "Set LEROBOT_OPENARM_IMAGE=/path/to/lerobot_openarm.sif if it is elsewhere." >&2
    exit 1
fi

CONTROLLER_PATTERN='[b]ilateral_control|[u]nilateral_control|[g]ravity_comp|[c]omm_test'
CONTROLLER_PATTERN+='|[d]ora run|[l]erobot-(rollout|record|teleoperate)'
if pgrep -f "${CONTROLLER_PATTERN}" >/dev/null; then
    echo "Refusing to move an arm while an OpenArm/Dora/LeRobot controller is running." >&2
    echo "Stop the controller in its owning terminal, then retry." >&2
    exit 1
fi

exec apptainer exec \
    --bind "${DORA_ROOT}:/workspace/dora-openarm-data-collection" \
    --bind "${LEROBOT_ROOT}:/workspace/lerobot" \
    --pwd /workspace/dora-openarm-data-collection \
    --env "PYTHONPATH=/workspace/lerobot/src" \
    "${IMAGE}" \
    /workspace/lerobot/.venv/bin/python tools/move_openarm_to_zero.py "$@"
