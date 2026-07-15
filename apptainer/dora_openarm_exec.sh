#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
IMAGE="${DORA_OPENARM_IMAGE:-${SCRIPT_DIR}/dora_openarm_data_collection.sif}"
VENV="${DORA_OPENARM_VENV_HOST:-${REPO_ROOT}/.venv}"
LEROBOT_DIR="${DORA_OPENARM_LEROBOT_DIR:-${REPO_ROOT}/../lerobot}"

if ! command -v apptainer >/dev/null 2>&1; then
    echo "apptainer is not installed or not on PATH" >&2
    exit 127
fi

if [ ! -f "${IMAGE}" ]; then
    cat >&2 <<EOF
Missing image: ${IMAGE}

Build it from the dora-openarm-data-collection repository root:
  apptainer build --fakeroot --force ${IMAGE} ${SCRIPT_DIR}/dora_openarm_data_collection.def

If --fakeroot is unavailable:
  sudo apptainer build --force ${IMAGE} ${SCRIPT_DIR}/dora_openarm_data_collection.def
EOF
    exit 1
fi

APPTAINER_ARGS=(
    --bind "${REPO_ROOT}:/workspace/dora-openarm-data-collection"
    --pwd /workspace/dora-openarm-data-collection
    --env "DORA_OPENARM_DATA_COLLECTION_DIR=/workspace/dora-openarm-data-collection"
    --env "DORA_OPENARM_VENV=/workspace/dora-openarm-data-collection/.venv"
    --env "PYTHONDONTWRITEBYTECODE=1"
    --env "UV_LINK_MODE=copy"
    --env "UV_PROJECT_ENVIRONMENT=/workspace/dora-openarm-data-collection/.venv"
)

if [ -n "${OUTPUT_BASE_DIR:-}" ]; then
    if [[ "${OUTPUT_BASE_DIR}" != /* || ! -d "${OUTPUT_BASE_DIR}" ]]; then
        echo "OUTPUT_BASE_DIR must be an existing absolute directory: ${OUTPUT_BASE_DIR}" >&2
        exit 1
    fi
    APPTAINER_ARGS+=(--env "OUTPUT_BASE_DIR=${OUTPUT_BASE_DIR}")
    if [ -n "${DIRECTORY:-}" ]; then
        APPTAINER_ARGS+=(--env "DIRECTORY=${DIRECTORY}")
    fi
    case "${OUTPUT_BASE_DIR}" in
        "${REPO_ROOT}" | "${REPO_ROOT}"/*) ;;
        *) APPTAINER_ARGS+=(--bind "${OUTPUT_BASE_DIR}:${OUTPUT_BASE_DIR}") ;;
    esac
fi

if [ -d "${LEROBOT_DIR}" ]; then
    APPTAINER_ARGS+=(--bind "${LEROBOT_DIR}:/workspace/lerobot")
fi

if [ "${DORA_OPENARM_NV:-0}" != "0" ]; then
    APPTAINER_ARGS+=(--nv)
fi

if [ "${DORA_OPENARM_BIND_DEV:-0}" = "1" ]; then
    # Do not bind /dev over /dev: it can shadow Apptainer's device setup and
    # make basic devices such as /dev/null unusable. Bind only the hardware
    # paths used by KER USB/serial devices and optional cameras.
    DEV_PATHS=(
        /dev/bus/usb
        /dev/serial
        /dev/v4l
        /dev/ttyACM*
        /dev/ttyUSB*
        /dev/video*
        /dev/camera_*
    )
    for dev_path in "${DEV_PATHS[@]}"; do
        if [ -e "${dev_path}" ]; then
            APPTAINER_ARGS+=(--bind "${dev_path}:${dev_path}")
        fi
    done
fi

if [ -n "${DISPLAY:-}" ] && [ -d /tmp/.X11-unix ]; then
    APPTAINER_ARGS+=(--env "DISPLAY=${DISPLAY}" --bind /tmp/.X11-unix:/tmp/.X11-unix)
fi

mkdir -p "${VENV}"

if [ "$#" -eq 0 ]; then
    set -- /bin/bash
fi

exec apptainer exec "${APPTAINER_ARGS[@]}" "${IMAGE}" \
    /usr/local/bin/dora-openarm-entrypoint "$@"
