#!/usr/bin/env bash
set -euo pipefail

MODE=${1:-manual}
DRY_RUN=${DRY_RUN:-0}

LEFT_WRIST_CAMERA_DEVICE=${LEFT_WRIST_CAMERA_DEVICE:-/dev/video0}
FRONT_CAMERA_DEVICE=${FRONT_CAMERA_DEVICE:-/dev/video6}
RIGHT_WRIST_CAMERA_DEVICE=${RIGHT_WRIST_CAMERA_DEVICE:-/dev/video8}

LEFT_WRIST_EXPOSURE=${LEFT_WRIST_EXPOSURE:-90}
FRONT_EXPOSURE=${FRONT_EXPOSURE:-400}
RIGHT_WRIST_EXPOSURE=${RIGHT_WRIST_EXPOSURE:-90}

LEFT_WRIST_GAIN=${LEFT_WRIST_GAIN:-20}
FRONT_GAIN=${FRONT_GAIN:-64}
RIGHT_WRIST_GAIN=${RIGHT_WRIST_GAIN:-20}

usage() {
    cat <<EOF
Usage: $(basename "$0") [manual|auto|status]

Modes:
  manual  Disable auto exposure and apply exposure/gain values (default).
  auto    Restore aperture-priority auto exposure.
  status  Show the current exposure controls without changing them.

Environment overrides:
  LEFT_WRIST_CAMERA_DEVICE=/dev/video0
  FRONT_CAMERA_DEVICE=/dev/video6
  RIGHT_WRIST_CAMERA_DEVICE=/dev/video8
  LEFT_WRIST_EXPOSURE=70 FRONT_EXPOSURE=300 RIGHT_WRIST_EXPOSURE=70
  LEFT_WRIST_GAIN=20 FRONT_GAIN=64 RIGHT_WRIST_GAIN=20
  DRY_RUN=0|1  # validate and print commands without changing camera controls

Use the Device paths displayed in the teleop UI. exposure_time_absolute is
normally expressed in 100 us units by UVC cameras; 70 is approximately 7 ms.
EOF
}

if [[ "$MODE" == "-h" || "$MODE" == "--help" ]]; then
    usage
    exit 0
fi

case "$MODE" in
    manual|auto|status) ;;
    *)
        echo "[ERROR] Mode must be manual, auto, or status: $MODE" >&2
        usage >&2
        exit 2
        ;;
esac

if [[ "$DRY_RUN" != "0" && "$DRY_RUN" != "1" ]]; then
    echo "[ERROR] DRY_RUN must be 0 or 1: $DRY_RUN" >&2
    exit 2
fi

if ! command -v v4l2-ctl >/dev/null 2>&1; then
    echo "[ERROR] v4l2-ctl was not found. Install the v4l-utils package." >&2
    exit 1
fi

CAMERA_NAMES=("left wrist" "front" "right wrist")
CAMERA_DEVICES=(
    "$LEFT_WRIST_CAMERA_DEVICE"
    "$FRONT_CAMERA_DEVICE"
    "$RIGHT_WRIST_CAMERA_DEVICE"
)
CAMERA_EXPOSURES=(
    "$LEFT_WRIST_EXPOSURE"
    "$FRONT_EXPOSURE"
    "$RIGHT_WRIST_EXPOSURE"
)
CAMERA_GAINS=(
    "$LEFT_WRIST_GAIN"
    "$FRONT_GAIN"
    "$RIGHT_WRIST_GAIN"
)
CAMERA_CONTROLS=()

validate_unsigned_integer() {
    local name=$1
    local value=$2
    if [[ ! "$value" =~ ^[0-9]+$ ]]; then
        echo "[ERROR] $name must be a non-negative integer: $value" >&2
        exit 2
    fi
}

control_line() {
    local controls=$1
    local control_name=$2
    printf '%s\n' "$controls" | grep -E "^[[:space:]]*${control_name}[[:space:]]" | head -n 1
}

require_control() {
    local camera_name=$1
    local device=$2
    local controls=$3
    local control_name=$4
    if ! control_line "$controls" "$control_name" >/dev/null; then
        echo "[ERROR] $camera_name ($device) does not expose V4L2 control '$control_name'." >&2
        exit 1
    fi
}

validate_control_range() {
    local camera_name=$1
    local device=$2
    local controls=$3
    local control_name=$4
    local value=$5
    local line
    line=$(control_line "$controls" "$control_name")
    if [[ "$line" =~ min=(-?[0-9]+)[[:space:]]+max=(-?[0-9]+) ]]; then
        local minimum=${BASH_REMATCH[1]}
        local maximum=${BASH_REMATCH[2]}
        local numeric_value=$((10#$value))
        if ((numeric_value < minimum || numeric_value > maximum)); then
            echo "[ERROR] $camera_name ($device) $control_name=$value is outside $minimum..$maximum." >&2
            exit 1
        fi
    fi
}

status_controls() {
    local device=$1
    local controls=$2
    local names=(auto_exposure exposure_time_absolute gain)
    if control_line "$controls" exposure_dynamic_framerate >/dev/null; then
        names+=(exposure_dynamic_framerate)
    fi
    local csv
    csv=$(IFS=,; printf '%s' "${names[*]}")
    v4l2-ctl -d "$device" --get-ctrl="$csv"
}

set_control() {
    local device=$1
    local assignment=$2
    if [[ "$DRY_RUN" == "1" ]]; then
        printf '[DRY-RUN] v4l2-ctl -d %q --set-ctrl=%q\n' "$device" "$assignment"
    else
        v4l2-ctl -d "$device" --set-ctrl="$assignment"
    fi
}

# Validate every device before changing any control so a bad mapping cannot
# leave only part of the camera set in manual mode.
declare -A SEEN_DEVICES=()
for idx in "${!CAMERA_NAMES[@]}"; do
    name=${CAMERA_NAMES[$idx]}
    device=${CAMERA_DEVICES[$idx]}
    exposure=${CAMERA_EXPOSURES[$idx]}
    gain=${CAMERA_GAINS[$idx]}

    if [[ ! -e "$device" ]]; then
        echo "[ERROR] $name camera device does not exist: $device" >&2
        exit 1
    fi
    if [[ -n "${SEEN_DEVICES[$device]:-}" ]]; then
        echo "[ERROR] Camera device is assigned more than once: $device" >&2
        exit 1
    fi
    SEEN_DEVICES[$device]=1

    controls=$(v4l2-ctl -d "$device" --list-ctrls-menus)
    CAMERA_CONTROLS[$idx]=$controls
    require_control "$name" "$device" "$controls" auto_exposure

    if [[ "$MODE" == "manual" ]]; then
        validate_unsigned_integer "${name} exposure" "$exposure"
        validate_unsigned_integer "${name} gain" "$gain"
        require_control "$name" "$device" "$controls" exposure_time_absolute
        require_control "$name" "$device" "$controls" gain
        validate_control_range "$name" "$device" "$controls" exposure_time_absolute "$exposure"
        validate_control_range "$name" "$device" "$controls" gain "$gain"
    fi
done

for idx in "${!CAMERA_NAMES[@]}"; do
    name=${CAMERA_NAMES[$idx]}
    device=${CAMERA_DEVICES[$idx]}
    exposure=${CAMERA_EXPOSURES[$idx]}
    gain=${CAMERA_GAINS[$idx]}
    controls=${CAMERA_CONTROLS[$idx]}

    echo "[INFO] $name camera: $device"
    case "$MODE" in
        manual)
            set_control "$device" auto_exposure=1
            if control_line "$controls" exposure_dynamic_framerate >/dev/null; then
                set_control "$device" exposure_dynamic_framerate=0
            fi
            set_control "$device" "exposure_time_absolute=$exposure"
            set_control "$device" "gain=$gain"
            ;;
        auto)
            set_control "$device" auto_exposure=3
            ;;
        status) ;;
    esac

    if [[ "$DRY_RUN" == "0" ]]; then
        status_controls "$device" "$controls" | sed 's/^/       /'
    fi
done

if [[ "$DRY_RUN" == "1" ]]; then
    echo "[INFO] Dry run completed; no camera controls were changed."
elif [[ "$MODE" == "manual" ]]; then
    echo "[INFO] Manual exposure settings applied to all cameras."
elif [[ "$MODE" == "auto" ]]; then
    echo "[INFO] Auto exposure restored on all cameras."
fi
