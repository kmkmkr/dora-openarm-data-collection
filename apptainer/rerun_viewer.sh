#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DORA_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
LEROBOT_ROOT="${LEROBOT_REPO:-${HOME}/gitrepo/openarm-bilateral-teleop-lerobot-deploy/lerobot}"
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

print_rebuild_instructions() {
    cat >&2 <<EOF

Rebuild the image from the current definition:
  cd ${LEROBOT_ROOT}
  apptainer build --fakeroot --force \\
    apptainer/lerobot_openarm.sif apptainer/lerobot_openarm.def
EOF
}

if ! apptainer exec "${IMAGE}" sh -lc \
    'ldconfig -p 2>/dev/null | grep -Fq "libxkbcommon-x11.so.0"'; then
    echo "Missing libxkbcommon-x11.so.0 in LeRobot Apptainer image: ${IMAGE}" >&2
    print_rebuild_instructions
    exit 1
fi

APPTAINER_ARGS=(
    --bind "${DORA_ROOT}:/workspace/dora-openarm-data-collection"
    --bind "${LEROBOT_ROOT}:/workspace/lerobot"
    --pwd /workspace/dora-openarm-data-collection
    --env "PYTHONDONTWRITEBYTECODE=1"
    --env "UV_LINK_MODE=copy"
    --env "UV_PROJECT_ENVIRONMENT=/workspace/lerobot/.venv"
)

if [ -n "${OUTPUT_BASE_DIR:-}" ]; then
    if [[ "${OUTPUT_BASE_DIR}" != /* || ! -d "${OUTPUT_BASE_DIR}" ]]; then
        echo "OUTPUT_BASE_DIR must be an existing absolute directory: ${OUTPUT_BASE_DIR}" >&2
        exit 1
    fi
    APPTAINER_ARGS+=(--env "OUTPUT_BASE_DIR=${OUTPUT_BASE_DIR}")
    case "${OUTPUT_BASE_DIR}" in
        "${DORA_ROOT}" | "${DORA_ROOT}"/*) ;;
        *) APPTAINER_ARGS+=(--bind "${OUTPUT_BASE_DIR}:${OUTPUT_BASE_DIR}") ;;
    esac
fi

NV_MODE="${LEROBOT_OPENARM_NV:-auto}"
USE_SOFTWARE_VULKAN=0
case "${NV_MODE}" in
    auto)
        if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; then
            APPTAINER_ARGS+=(--nv)
        else
            USE_SOFTWARE_VULKAN=1
            APPTAINER_ARGS+=(
                --env "VK_DRIVER_FILES=/usr/share/vulkan/icd.d/lvp_icd.json"
                --env "WGPU_BACKEND=vulkan"
            )
        fi
        ;;
    1)
        APPTAINER_ARGS+=(--nv)
        ;;
    0)
        USE_SOFTWARE_VULKAN=1
        APPTAINER_ARGS+=(
            --env "VK_DRIVER_FILES=/usr/share/vulkan/icd.d/lvp_icd.json"
            --env "WGPU_BACKEND=vulkan"
        )
        ;;
    *)
        echo "LEROBOT_OPENARM_NV must be auto, 0, or 1 (got: ${NV_MODE})" >&2
        exit 2
        ;;
esac

if [ "${USE_SOFTWARE_VULKAN}" = "1" ] && \
    ! apptainer exec "${IMAGE}" test -f /usr/share/vulkan/icd.d/lvp_icd.json; then
    echo "Missing Mesa Vulkan driver in LeRobot Apptainer image: ${IMAGE}" >&2
    print_rebuild_instructions
    exit 1
fi

if [ -n "${XDG_RUNTIME_DIR:-}" ] && [ -d "${XDG_RUNTIME_DIR}" ] && \
    [ -S "${XDG_RUNTIME_DIR}/bus" ]; then
    APPTAINER_ARGS+=(
        --bind "${XDG_RUNTIME_DIR}:${XDG_RUNTIME_DIR}"
        --env "XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR}"
        --env "DBUS_SESSION_BUS_ADDRESS=${DBUS_SESSION_BUS_ADDRESS:-unix:path=${XDG_RUNTIME_DIR}/bus}"
    )
fi

if [ -n "${DISPLAY:-}" ] && [ -d /tmp/.X11-unix ]; then
    APPTAINER_ARGS+=(--env "DISPLAY=${DISPLAY}" --bind /tmp/.X11-unix:/tmp/.X11-unix)
fi

# With no Rerun arguments this opens an empty viewer and starts its gRPC server.
# Any arguments are forwarded unchanged (for example: --new or --web-viewer).
exec apptainer exec "${APPTAINER_ARGS[@]}" "${IMAGE}" rerun "$@"
