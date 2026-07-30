#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
DORA_REPO=$(cd -- "$SCRIPT_DIR/.." && pwd)
OUTPUT_BASE_DIR=${OUTPUT_BASE_DIR:-$DORA_REPO}

OPENARM_TELEOP_REPO=${OPENARM_TELEOP_REPO:-${HOME}/gitrepo/openarm-bilateral-teleop-lerobot-deploy/openarm_teleop}
OPENARM_TELEOP_SIF=${OPENARM_TELEOP_SIF:-$OPENARM_TELEOP_REPO/openarm_teleop.sif}
TELEOP_MODE=${TELEOP_MODE:-bilateral}
ENABLE_CAMERA=${ENABLE_CAMERA:-0}
CAMERA_MAP=${CAMERA_MAP:-}
CAMERA_NAME=${CAMERA_NAME:-d435}
CAMERA_PATH_EXPLICIT=0
if [[ -n "${CAMERA_PATH:-}" ]]; then
    CAMERA_PATH_EXPLICIT=1
else
    CAMERA_PATH=auto
fi
CAMERA_AUTO_DETECT=${CAMERA_AUTO_DETECT:-$([[ "$CAMERA_PATH_EXPLICIT" == "0" && -z "$CAMERA_MAP" ]] && echo 1 || echo 0)}
CAMERA_WIDTH=${CAMERA_WIDTH:-640}
CAMERA_HEIGHT=${CAMERA_HEIGHT:-480}
CAMERA_FPS=${CAMERA_FPS:-30}
CAMERA_FOURCC=${CAMERA_FOURCC:-YUYV}
CAMERA_JPEG_QUALITY=${CAMERA_JPEG_QUALITY:-90}
ENABLE_CAMERA_PREVIEW=${ENABLE_CAMERA_PREVIEW:-1}
CAMERA_PREVIEW_FPS=${CAMERA_PREVIEW_FPS:-10}
ENABLE_RERUN_PREVIEW=${ENABLE_RERUN_PREVIEW:-0}
DORA_RERUN_VERSION=${DORA_RERUN_VERSION:-0.5.0}
RERUN_SDK_VERSION=${RERUN_SDK_VERSION:-0.33.1}
RERUN_SERVER_ADDR=${RERUN_SERVER_ADDR:-rerun+http://127.0.0.1:9876/proxy}
DORA_DATAFLOW=${DORA_DATAFLOW:-}
DORA_DATAFLOW_EXPLICIT=0
if [[ -n "$DORA_DATAFLOW" ]]; then
    DORA_DATAFLOW_EXPLICIT=1
fi
NAME=${NAME:-openarm_teleop_udp_nocam_$(date +%Y%m%d_%H%M%S)}
if [[ "$ENABLE_CAMERA" == "1" && "$NAME" == openarm_teleop_udp_nocam_* ]]; then
    NAME=${NAME/openarm_teleop_udp_nocam_/openarm_teleop_udp_d435_}
fi
if [[ -z "$DORA_DATAFLOW" ]]; then
    if [[ "$ENABLE_CAMERA" == "1" ]]; then
        DORA_DATAFLOW="dataflow-openarm-teleop-udp-cameras-${NAME}.generated.yaml"
    else
        DORA_DATAFLOW=dataflow-openarm-teleop-udp-no-camera.yaml
    fi
fi
CAMERA_NAMES=()
CAMERA_PATHS=()
CAMERA_NAMES_CSV=""
CAMERA_DEVICE_MAP_CSV=""
LEROBOT_CAMERA_NAMES=${LEROBOT_CAMERA_NAMES:-}
CONFIGURE_CAN=${CONFIGURE_CAN:-1}
USE_SUDO=${USE_SUDO:-1}
START_DELAY_SEC=${START_DELAY_SEC:-2}
STARTUP_TRAJECTORY_PROFILE=${STARTUP_TRAJECTORY_PROFILE:-task_ready_20260718_180030}
STARTUP_TRAJECTORY_SPEED=${STARTUP_TRAJECTORY_SPEED:-1.0}
STARTUP_TRAJECTORY_BLEND_SEC=${STARTUP_TRAJECTORY_BLEND_SEC:-1.0}
RETURN_TO_ZERO_ON_SHUTDOWN=${RETURN_TO_ZERO_ON_SHUTDOWN:-1}
SHUTDOWN_REPLAY_SPEED=${SHUTDOWN_REPLAY_SPEED:-0.75}
SHUTDOWN_TASK_POSE_BLEND_SEC=${SHUTDOWN_TASK_POSE_BLEND_SEC:-10.0}
SHUTDOWN_TASK_POSE_WARN_RAD=${SHUTDOWN_TASK_POSE_WARN_RAD:-0.5}
STARTUP_SYNC_HOST_DIR=""
SHUTDOWN_CONFIRMATION_HANDLED=0
PORT=${PORT:-8000}
AUTO_PORT=${AUTO_PORT:-1}
CLEANUP_STALE_DORA=${CLEANUP_STALE_DORA:-1}
DORA_RECORDER_WITH_SUDO=${DORA_RECORDER_WITH_SUDO:-0}
DORA_RECORDER_BIND_DEV=${DORA_RECORDER_BIND_DEV:-0}
GRANT_CAMERA_ACL=${GRANT_CAMERA_ACL:-1}
AUTO_CONVERT_LEROBOT=${AUTO_CONVERT_LEROBOT:-1}
AUTO_GENERATE_LEROBOT_VIZ=${AUTO_GENERATE_LEROBOT_VIZ:-1}
LEROBOT_SPLIT_OUTCOMES=${LEROBOT_SPLIT_OUTCOMES:-1}
LEROBOT_EPISODE_OUTCOME=${LEROBOT_EPISODE_OUTCOME:-success}
LEROBOT_REPO_ID=${LEROBOT_REPO_ID:-local/$NAME}
LEROBOT_ROBOT_TYPE=${LEROBOT_ROBOT_TYPE:-bi_openarm_follower}
LEROBOT_OUTPUT_ROOT=${LEROBOT_OUTPUT_ROOT:-${NAME}_lerobot}
LEROBOT_VIZ_OUTPUT_DIR=${LEROBOT_VIZ_OUTPUT_DIR:-${NAME}_lerobot_viz}
LEROBOT_SUCCESS_REPO_ID=${LEROBOT_SUCCESS_REPO_ID:-${LEROBOT_REPO_ID}_success}
LEROBOT_FAIL_REPO_ID=${LEROBOT_FAIL_REPO_ID:-${LEROBOT_REPO_ID}_fail}
LEROBOT_SUCCESS_OUTPUT_ROOT=${LEROBOT_SUCCESS_OUTPUT_ROOT:-${NAME}_success_lerobot}
LEROBOT_FAIL_OUTPUT_ROOT=${LEROBOT_FAIL_OUTPUT_ROOT:-${NAME}_fail_lerobot}
LEROBOT_SUCCESS_VIZ_OUTPUT_DIR=${LEROBOT_SUCCESS_VIZ_OUTPUT_DIR:-${NAME}_success_lerobot_viz}
LEROBOT_FAIL_VIZ_OUTPUT_DIR=${LEROBOT_FAIL_VIZ_OUTPUT_DIR:-${NAME}_fail_lerobot_viz}
LEROBOT_FPS=${LEROBOT_FPS:-30}
LEROBOT_VIZ_BATCH_SIZE=${LEROBOT_VIZ_BATCH_SIZE:-64}
LEROBOT_VIZ_NUM_WORKERS=${LEROBOT_VIZ_NUM_WORKERS:-0}
LEROBOT_OVERWRITE=${LEROBOT_OVERWRITE:-1}
LEROBOT_SOURCE_CONTRACT_POLICY=${LEROBOT_SOURCE_CONTRACT_POLICY:-error}
LEROBOT_LIMIT_POLICY=${LEROBOT_LIMIT_POLICY:-warn}
LEROBOT_LIMIT_TOLERANCE_DEG=${LEROBOT_LIMIT_TOLERANCE_DEG:-0.5}

RIGHT_LEADER_CAN=${RIGHT_LEADER_CAN:-can0}
LEFT_LEADER_CAN=${LEFT_LEADER_CAN:-can1}
RIGHT_FOLLOWER_CAN=${RIGHT_FOLLOWER_CAN:-can2}
LEFT_FOLLOWER_CAN=${LEFT_FOLLOWER_CAN:-can3}
HOME_J1_BACK_DEG=${HOME_J1_BACK_DEG:-0}
HOME_J2_OUT_DEG=${HOME_J2_OUT_DEG:-0}
HOME_J4_RAD=${HOME_J4_RAD:-0}
if [[ -n "${J7_TUNING_PROFILE+x}" && -n "${LEFT_J7_TUNING_PROFILE+x}" &&
      "$J7_TUNING_PROFILE" != "$LEFT_J7_TUNING_PROFILE" ]]; then
    echo "[ERROR] J7_TUNING_PROFILE and legacy LEFT_J7_TUNING_PROFILE disagree" >&2
    exit 1
fi
J7_TUNING_PROFILE=${J7_TUNING_PROFILE:-${LEFT_J7_TUNING_PROFILE:-validated}}
case "$J7_TUNING_PROFILE" in
    validated)
        DEFAULT_LEFT_LEADER_J7_KP=20.0
        DEFAULT_LEFT_FOLLOWER_J7_KP=
        DEFAULT_LEFT_LEADER_J7_GRAVITY_SCALE=0.95
        DEFAULT_LEFT_FOLLOWER_J7_GRAVITY_SCALE=0.95
        DEFAULT_LEFT_LEADER_J7_FC_SCALE=0.25
        DEFAULT_LEFT_FOLLOWER_J7_FC_SCALE=0.25
        DEFAULT_LEFT_LEADER_J7_FV_SCALE=0.25
        DEFAULT_LEFT_FOLLOWER_J7_FV_SCALE=0.25
        DEFAULT_LEFT_LEADER_J7_FO_SCALE=0.15
        DEFAULT_LEFT_FOLLOWER_J7_FO_SCALE=0.15
        ;;
    official)
        DEFAULT_LEFT_LEADER_J7_KP=
        DEFAULT_LEFT_FOLLOWER_J7_KP=
        DEFAULT_LEFT_LEADER_J7_GRAVITY_SCALE=
        DEFAULT_LEFT_FOLLOWER_J7_GRAVITY_SCALE=
        DEFAULT_LEFT_LEADER_J7_FC_SCALE=
        DEFAULT_LEFT_FOLLOWER_J7_FC_SCALE=
        DEFAULT_LEFT_LEADER_J7_FV_SCALE=
        DEFAULT_LEFT_FOLLOWER_J7_FV_SCALE=
        DEFAULT_LEFT_LEADER_J7_FO_SCALE=
        DEFAULT_LEFT_FOLLOWER_J7_FO_SCALE=
        ;;
    *)
        echo "[ERROR] J7_TUNING_PROFILE must be validated or official: $J7_TUNING_PROFILE" >&2
        exit 1
        ;;
esac

LEFT_LEADER_J7_FO_SCALE_WAS_SET=${LEFT_LEADER_J7_FO_SCALE+x}
LEFT_FOLLOWER_J7_FO_SCALE_WAS_SET=${LEFT_FOLLOWER_J7_FO_SCALE+x}
RIGHT_LEADER_J7_FO_SCALE_WAS_SET=${RIGHT_LEADER_J7_FO_SCALE+x}
RIGHT_FOLLOWER_J7_FO_SCALE_WAS_SET=${RIGHT_FOLLOWER_J7_FO_SCALE+x}
LEFT_LEADER_J7_KP=${LEFT_LEADER_J7_KP-$DEFAULT_LEFT_LEADER_J7_KP}
LEFT_FOLLOWER_J7_KP=${LEFT_FOLLOWER_J7_KP-$DEFAULT_LEFT_FOLLOWER_J7_KP}
LEFT_LEADER_J7_GRAVITY_SCALE=${LEFT_LEADER_J7_GRAVITY_SCALE-$DEFAULT_LEFT_LEADER_J7_GRAVITY_SCALE}
LEFT_FOLLOWER_J7_GRAVITY_SCALE=${LEFT_FOLLOWER_J7_GRAVITY_SCALE-$DEFAULT_LEFT_FOLLOWER_J7_GRAVITY_SCALE}
LEFT_LEADER_J7_FC_SCALE=${LEFT_LEADER_J7_FC_SCALE-$DEFAULT_LEFT_LEADER_J7_FC_SCALE}
LEFT_FOLLOWER_J7_FC_SCALE=${LEFT_FOLLOWER_J7_FC_SCALE-$DEFAULT_LEFT_FOLLOWER_J7_FC_SCALE}
LEFT_LEADER_J7_FV_SCALE=${LEFT_LEADER_J7_FV_SCALE-$DEFAULT_LEFT_LEADER_J7_FV_SCALE}
LEFT_FOLLOWER_J7_FV_SCALE=${LEFT_FOLLOWER_J7_FV_SCALE-$DEFAULT_LEFT_FOLLOWER_J7_FV_SCALE}
LEFT_LEADER_J7_FO_SCALE=${LEFT_LEADER_J7_FO_SCALE-$DEFAULT_LEFT_LEADER_J7_FO_SCALE}
LEFT_FOLLOWER_J7_FO_SCALE=${LEFT_FOLLOWER_J7_FO_SCALE-$DEFAULT_LEFT_FOLLOWER_J7_FO_SCALE}
LEFT_LEADER_J7_FO=${LEFT_LEADER_J7_FO-}
LEFT_FOLLOWER_J7_FO=${LEFT_FOLLOWER_J7_FO-}
if [[ -n "$LEFT_LEADER_J7_FO" && -z "$LEFT_LEADER_J7_FO_SCALE_WAS_SET" ]]; then
    LEFT_LEADER_J7_FO_SCALE=
fi
if [[ -n "$LEFT_FOLLOWER_J7_FO" && -z "$LEFT_FOLLOWER_J7_FO_SCALE_WAS_SET" ]]; then
    LEFT_FOLLOWER_J7_FO_SCALE=
fi

# The right J7 mirrors the fully resolved left settings by default. An explicitly
# set RIGHT_* variable can still isolate one side for follow-up tuning.
RIGHT_LEADER_J7_KP=${RIGHT_LEADER_J7_KP-$LEFT_LEADER_J7_KP}
RIGHT_FOLLOWER_J7_KP=${RIGHT_FOLLOWER_J7_KP-$LEFT_FOLLOWER_J7_KP}
RIGHT_LEADER_J7_GRAVITY_SCALE=${RIGHT_LEADER_J7_GRAVITY_SCALE-$LEFT_LEADER_J7_GRAVITY_SCALE}
RIGHT_FOLLOWER_J7_GRAVITY_SCALE=${RIGHT_FOLLOWER_J7_GRAVITY_SCALE-$LEFT_FOLLOWER_J7_GRAVITY_SCALE}
RIGHT_LEADER_J7_FC_SCALE=${RIGHT_LEADER_J7_FC_SCALE-$LEFT_LEADER_J7_FC_SCALE}
RIGHT_FOLLOWER_J7_FC_SCALE=${RIGHT_FOLLOWER_J7_FC_SCALE-$LEFT_FOLLOWER_J7_FC_SCALE}
RIGHT_LEADER_J7_FV_SCALE=${RIGHT_LEADER_J7_FV_SCALE-$LEFT_LEADER_J7_FV_SCALE}
RIGHT_FOLLOWER_J7_FV_SCALE=${RIGHT_FOLLOWER_J7_FV_SCALE-$LEFT_FOLLOWER_J7_FV_SCALE}
RIGHT_LEADER_J7_FO_SCALE=${RIGHT_LEADER_J7_FO_SCALE-$LEFT_LEADER_J7_FO_SCALE}
RIGHT_FOLLOWER_J7_FO_SCALE=${RIGHT_FOLLOWER_J7_FO_SCALE-$LEFT_FOLLOWER_J7_FO_SCALE}
RIGHT_LEADER_J7_FO=${RIGHT_LEADER_J7_FO-$LEFT_LEADER_J7_FO}
RIGHT_FOLLOWER_J7_FO=${RIGHT_FOLLOWER_J7_FO-$LEFT_FOLLOWER_J7_FO}
if [[ -n "$RIGHT_LEADER_J7_FO" && -z "$RIGHT_LEADER_J7_FO_SCALE_WAS_SET" ]]; then
    RIGHT_LEADER_J7_FO_SCALE=
fi
if [[ -n "$RIGHT_FOLLOWER_J7_FO" && -z "$RIGHT_FOLLOWER_J7_FO_SCALE_WAS_SET" ]]; then
    RIGHT_FOLLOWER_J7_FO_SCALE=
fi
J7_TRACE_SAMPLES=${J7_TRACE_SAMPLES:-0}
J7_TRACE_DIR=${J7_TRACE_DIR:-$OUTPUT_BASE_DIR/${NAME}_j7_trace}
CAN_IFACES=${CAN_IFACES:-"$RIGHT_LEADER_CAN $LEFT_LEADER_CAN $RIGHT_FOLLOWER_CAN $LEFT_FOLLOWER_CAN"}

usage() {
    cat <<EOF
Usage: $(basename "$0")

Environment overrides:
  NAME=<dataset_name>
  OUTPUT_BASE_DIR=/absolute/output/path  # OpenArm, LeRobot, and Rerun data; default: repository root
  CONFIGURE_CAN=0|1
  USE_SUDO=0|1  # set 0 only when CAN is already configured and rootless SocketCAN access works
  PORT=8000 AUTO_PORT=0|1
  ENABLE_CAMERA=0|1 CAMERA_PATH=/dev/video4 CAMERA_NAME=d435 CAMERA_MAP=front=/dev/video4,wrist=/dev/video8
  CAMERA_AUTO_DETECT=0|1 CAMERA_WIDTH=640 CAMERA_HEIGHT=480 CAMERA_FPS=30 CAMERA_FOURCC=YUYV
  ENABLE_CAMERA_PREVIEW=0|1 CAMERA_PREVIEW_FPS=10  # browser preview only; recording stays at CAMERA_FPS
  ENABLE_RERUN_PREVIEW=0|1 RERUN_SERVER_ADDR=rerun+http://127.0.0.1:9876/proxy
  DORA_RERUN_VERSION=0.5.0 RERUN_SDK_VERSION=0.33.1
    If CAMERA_MAP is set, each entry maps <camera_name>=<device_path>. If CAMERA_PATH is omitted,
    a single readable /dev/video* device is probed and /dev/video4 is preferred for the D435 color stream.
    Rerun preview is opt-in and requires a viewer listening at RERUN_SERVER_ADDR before this script starts.
  CLEANUP_STALE_DORA=0|1
  DORA_RECORDER_WITH_SUDO=0|1
  DORA_RECORDER_BIND_DEV=0|1
  GRANT_CAMERA_ACL=0|1
  AUTO_CONVERT_LEROBOT=0|1 AUTO_GENERATE_LEROBOT_VIZ=0|1
  LEROBOT_SPLIT_OUTCOMES=0|1 LEROBOT_EPISODE_OUTCOME=success|fail|all
  LEROBOT_ROBOT_TYPE=bi_openarm_follower
  LEROBOT_SUCCESS_OUTPUT_ROOT=<dataset_name>_success_lerobot
  LEROBOT_FAIL_OUTPUT_ROOT=<dataset_name>_fail_lerobot
  LEROBOT_SUCCESS_VIZ_OUTPUT_DIR=<dataset_name>_success_lerobot_viz
  LEROBOT_FAIL_VIZ_OUTPUT_DIR=<dataset_name>_fail_lerobot_viz
  LEROBOT_OUTPUT_ROOT=<dataset_name>_lerobot LEROBOT_VIZ_OUTPUT_DIR=<dataset_name>_lerobot_viz
  LEROBOT_FPS=30 LEROBOT_OVERWRITE=0|1
  LEROBOT_SOURCE_CONTRACT_POLICY=error|warn|ignore
  LEROBOT_LIMIT_POLICY=error|warn|ignore LEROBOT_LIMIT_TOLERANCE_DEG=0.5
  OPENARM_TELEOP_REPO=/path/to/openarm_teleop
  OPENARM_TELEOP_SIF=/path/to/openarm_teleop.sif
  TELEOP_MODE=bilateral|unilateral  # default: bilateral; unilateral is leader-to-follower only
  RIGHT_LEADER_CAN=can0 LEFT_LEADER_CAN=can1 RIGHT_FOLLOWER_CAN=can2 LEFT_FOLLOWER_CAN=can3
  HOME_J1_BACK_DEG=0  # 0..30; default keeps left/right J1 at motor zero
  HOME_J2_OUT_DEG=0   # 0..30; default keeps left/right J2 at motor zero
  HOME_J4_RAD=0       # 0..2.443461; default keeps the elbow straight
  STARTUP_TRAJECTORY_PROFILE=task_ready_20260718_180030|none
  STARTUP_TRAJECTORY_SPEED=1.0      # 0.1..2.0; bilateral mode only
  STARTUP_TRAJECTORY_BLEND_SEC=1.0  # 0..10; blend from measured zero pose
  RETURN_TO_ZERO_ON_SHUTDOWN=0|1   # reverse the startup path when teleoperation stops
  SHUTDOWN_REPLAY_SPEED=0.25       # 0.1..1.0; recorded-path speed scale
  SHUTDOWN_TASK_POSE_BLEND_SEC=10  # 1..60; current pose to task-ready pose
  SHUTDOWN_TASK_POSE_WARN_RAD=0.5  # 0.1..pi; warn above this per-joint error
  J7_TUNING_PROFILE=validated|official  # default: validated; applies to both sides
    validated: leader Kp=20, follower Kp=25 (official); gravity/Fc/Fv/Fo scales
               are 0.95/0.25/0.25/0.15 for both left and right J7.
    official: do not apply J7 overrides. LEFT_J7_TUNING_PROFILE is a compatibility alias.
  LEFT_LEADER_J7_KP=<gain>  # optional; left leader J7 only, allowed range: 1.0..25.0
  LEFT_FOLLOWER_J7_KP=<gain>  # optional; left follower J7 only, allowed range: 1.0..25.0
  LEFT_LEADER_J7_GRAVITY_SCALE=0..1 LEFT_FOLLOWER_J7_GRAVITY_SCALE=0..1
  LEFT_LEADER_J7_FC_SCALE=0..1 LEFT_FOLLOWER_J7_FC_SCALE=0..1
  LEFT_LEADER_J7_FV_SCALE=0..1 LEFT_FOLLOWER_J7_FV_SCALE=0..1
  LEFT_LEADER_J7_FO_SCALE=0..1 LEFT_FOLLOWER_J7_FO_SCALE=0..1
    Component scales apply only to the named J7: 0 disables, 1 keeps the official value.
    Do not combine a J7_FO_SCALE variable with the corresponding absolute J7_FO variable.
    For official-value isolation, set J7_TUNING_PROFILE=official.
    After isolation, J7_KP and component scales can be combined for independent impedance tuning.
    Gravity/Fc/Fv/Fo scales do not change J1-J6 or the gripper.
  LEFT_LEADER_J7_FO=<Nm>  # optional; left leader J7 only, allowed range: -0.2..0.2
  LEFT_FOLLOWER_J7_FO=<Nm>  # optional; left follower J7 only, allowed range: -0.2..0.2
  RIGHT_LEADER_J7_KP=<gain> RIGHT_FOLLOWER_J7_KP=<gain>
  RIGHT_LEADER_J7_GRAVITY_SCALE=0..1 RIGHT_FOLLOWER_J7_GRAVITY_SCALE=0..1
  RIGHT_LEADER_J7_FC_SCALE=0..1 RIGHT_FOLLOWER_J7_FC_SCALE=0..1
  RIGHT_LEADER_J7_FV_SCALE=0..1 RIGHT_FOLLOWER_J7_FV_SCALE=0..1
  RIGHT_LEADER_J7_FO_SCALE=0..1 RIGHT_FOLLOWER_J7_FO_SCALE=0..1
  RIGHT_LEADER_J7_FO=<Nm> RIGHT_FOLLOWER_J7_FO=<Nm>
    RIGHT_* defaults to the corresponding resolved LEFT_* value.
  J7_TRACE_SAMPLES=0..10000  # optional; bilateral mode only
  J7_TRACE_DIR=/absolute/path  # default: <OUTPUT_BASE_DIR>/<NAME>_j7_trace

After this script starts, operate episodes manually from the printed UI URL
or with curl: /start, /success or /fail, /quit. Do not use /arm/start or /arm/stop.
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
    usage
    exit 0
fi

case "$TELEOP_MODE" in
    bilateral|unilateral) ;;
    *)
        echo "[ERROR] TELEOP_MODE must be bilateral or unilateral: $TELEOP_MODE" >&2
        exit 1
        ;;
esac

NUMBER_RE='^[+-]?([0-9]+([.][0-9]*)?|[.][0-9]+)([eE][+-]?[0-9]+)?$'
validate_j7_kp_override() {
    local name=$1
    local value=$2
    if [[ -n "$value" && ! "$value" =~ $NUMBER_RE ]]; then
        echo "[ERROR] $name must be a numeric gain: $value" >&2
        exit 1
    fi
    if [[ -n "$value" ]] &&
        ! awk -v value="$value" 'BEGIN { exit !(value >= 1.0 && value <= 25.0) }'; then
        echo "[ERROR] $name must be between 1.0 and 25.0: $value" >&2
        exit 1
    fi
}
validate_j7_component_scale() {
    local name=$1
    local value=$2
    if [[ -n "$value" && ! "$value" =~ $NUMBER_RE ]]; then
        echo "[ERROR] $name must be a numeric scale: $value" >&2
        exit 1
    fi
    if [[ -n "$value" ]] &&
        ! awk -v value="$value" 'BEGIN { exit !(value >= 0.0 && value <= 1.0) }'; then
        echo "[ERROR] $name must be between 0.0 and 1.0: $value" >&2
        exit 1
    fi
}
validate_j7_fo_override() {
    local name=$1
    local value=$2
    if [[ -n "$value" && ! "$value" =~ $NUMBER_RE ]]; then
        echo "[ERROR] $name must be a numeric torque value in Nm: $value" >&2
        exit 1
    fi
    if [[ -n "$value" ]] &&
        ! awk -v value="$value" 'BEGIN { exit !(value >= -0.2 && value <= 0.2) }'; then
        echo "[ERROR] $name must be between -0.2 and 0.2 Nm: $value" >&2
        exit 1
    fi
}
validate_home_setting() {
    local name=$1
    local value=$2
    local min=$3
    local max=$4
    local unit=$5
    if [[ ! "$value" =~ $NUMBER_RE ]]; then
        echo "[ERROR] $name must be numeric: $value" >&2
        exit 1
    fi
    if ! awk -v value="$value" -v min="$min" -v max="$max" \
        'BEGIN { exit !(value >= min && value <= max) }'; then
        echo "[ERROR] $name must be between $min and $max $unit: $value" >&2
        exit 1
    fi
}
validate_bool_setting() {
    local name=$1
    local value=$2
    if [[ "$value" != "0" && "$value" != "1" ]]; then
        echo "[ERROR] $name must be 0 or 1: $value" >&2
        exit 1
    fi
}

validate_policy_setting() {
    local name=$1
    local value=$2
    case "$value" in
        error | warn | ignore) ;;
        *)
            echo "[ERROR] $name must be error, warn, or ignore: $value" >&2
            exit 1
            ;;
    esac
}

resolve_output_path() {
    local path=$1
    if [[ "$path" == /* ]]; then
        printf '%s\n' "$path"
    else
        printf '%s/%s\n' "$OUTPUT_BASE_DIR" "$path"
    fi
}

container_path_arg() {
    local path=$1
    if [[ "$path" == "$DORA_REPO" ]]; then
        printf '.\n'
    elif [[ "$path" == "$DORA_REPO"/* ]]; then
        printf '%s\n' "${path#$DORA_REPO/}"
    else
        printf '%s\n' "$path"
    fi
}

validate_home_setting HOME_J1_BACK_DEG "$HOME_J1_BACK_DEG" 0 30 degrees
validate_home_setting HOME_J2_OUT_DEG "$HOME_J2_OUT_DEG" 0 30 degrees
validate_home_setting HOME_J4_RAD "$HOME_J4_RAD" 0 2.443461 radians
validate_home_setting STARTUP_TRAJECTORY_SPEED "$STARTUP_TRAJECTORY_SPEED" 0.1 2.0 scale
validate_home_setting STARTUP_TRAJECTORY_BLEND_SEC "$STARTUP_TRAJECTORY_BLEND_SEC" 0 10 seconds
validate_bool_setting RETURN_TO_ZERO_ON_SHUTDOWN "$RETURN_TO_ZERO_ON_SHUTDOWN"
validate_home_setting SHUTDOWN_REPLAY_SPEED "$SHUTDOWN_REPLAY_SPEED" 0.1 1.0 scale
validate_home_setting SHUTDOWN_TASK_POSE_BLEND_SEC "$SHUTDOWN_TASK_POSE_BLEND_SEC" 1 60 seconds
validate_home_setting SHUTDOWN_TASK_POSE_WARN_RAD "$SHUTDOWN_TASK_POSE_WARN_RAD" 0.1 3.141592653589793 radians
if [[ "$STARTUP_TRAJECTORY_PROFILE" != "none" &&
      ! "$STARTUP_TRAJECTORY_PROFILE" =~ ^[A-Za-z0-9_.-]+$ ]]; then
    echo "[ERROR] STARTUP_TRAJECTORY_PROFILE must be a simple profile name or none: $STARTUP_TRAJECTORY_PROFILE" >&2
    exit 1
fi
if [[ "$TELEOP_MODE" == "bilateral" && "$STARTUP_TRAJECTORY_PROFILE" != "none" ]] &&
    ! awk -v j1="$HOME_J1_BACK_DEG" -v j2="$HOME_J2_OUT_DEG" -v j4="$HOME_J4_RAD" \
        'BEGIN { exit !(j1 == 0 && j2 == 0 && j4 == 0) }'; then
    echo "[ERROR] The built-in startup trajectory was recorded from the zero home pose." >&2
    echo "        Set HOME_J1_BACK_DEG=0 HOME_J2_OUT_DEG=0 HOME_J4_RAD=0, or disable it with STARTUP_TRAJECTORY_PROFILE=none." >&2
    exit 1
fi
validate_j7_kp_override LEFT_LEADER_J7_KP "$LEFT_LEADER_J7_KP"
validate_j7_kp_override LEFT_FOLLOWER_J7_KP "$LEFT_FOLLOWER_J7_KP"
validate_j7_kp_override RIGHT_LEADER_J7_KP "$RIGHT_LEADER_J7_KP"
validate_j7_kp_override RIGHT_FOLLOWER_J7_KP "$RIGHT_FOLLOWER_J7_KP"
validate_j7_component_scale LEFT_LEADER_J7_GRAVITY_SCALE "$LEFT_LEADER_J7_GRAVITY_SCALE"
validate_j7_component_scale LEFT_FOLLOWER_J7_GRAVITY_SCALE "$LEFT_FOLLOWER_J7_GRAVITY_SCALE"
validate_j7_component_scale RIGHT_LEADER_J7_GRAVITY_SCALE "$RIGHT_LEADER_J7_GRAVITY_SCALE"
validate_j7_component_scale RIGHT_FOLLOWER_J7_GRAVITY_SCALE "$RIGHT_FOLLOWER_J7_GRAVITY_SCALE"
validate_j7_component_scale LEFT_LEADER_J7_FC_SCALE "$LEFT_LEADER_J7_FC_SCALE"
validate_j7_component_scale LEFT_FOLLOWER_J7_FC_SCALE "$LEFT_FOLLOWER_J7_FC_SCALE"
validate_j7_component_scale RIGHT_LEADER_J7_FC_SCALE "$RIGHT_LEADER_J7_FC_SCALE"
validate_j7_component_scale RIGHT_FOLLOWER_J7_FC_SCALE "$RIGHT_FOLLOWER_J7_FC_SCALE"
validate_j7_component_scale LEFT_LEADER_J7_FV_SCALE "$LEFT_LEADER_J7_FV_SCALE"
validate_j7_component_scale LEFT_FOLLOWER_J7_FV_SCALE "$LEFT_FOLLOWER_J7_FV_SCALE"
validate_j7_component_scale RIGHT_LEADER_J7_FV_SCALE "$RIGHT_LEADER_J7_FV_SCALE"
validate_j7_component_scale RIGHT_FOLLOWER_J7_FV_SCALE "$RIGHT_FOLLOWER_J7_FV_SCALE"
validate_j7_component_scale LEFT_LEADER_J7_FO_SCALE "$LEFT_LEADER_J7_FO_SCALE"
validate_j7_component_scale LEFT_FOLLOWER_J7_FO_SCALE "$LEFT_FOLLOWER_J7_FO_SCALE"
validate_j7_component_scale RIGHT_LEADER_J7_FO_SCALE "$RIGHT_LEADER_J7_FO_SCALE"
validate_j7_component_scale RIGHT_FOLLOWER_J7_FO_SCALE "$RIGHT_FOLLOWER_J7_FO_SCALE"
if [[ -n "$LEFT_LEADER_J7_FO_SCALE" && -n "$LEFT_LEADER_J7_FO" ]]; then
    echo "[ERROR] Do not set both LEFT_LEADER_J7_FO_SCALE and LEFT_LEADER_J7_FO" >&2
    exit 1
fi
if [[ -n "$LEFT_FOLLOWER_J7_FO_SCALE" && -n "$LEFT_FOLLOWER_J7_FO" ]]; then
    echo "[ERROR] Do not set both LEFT_FOLLOWER_J7_FO_SCALE and LEFT_FOLLOWER_J7_FO" >&2
    exit 1
fi
if [[ -n "$RIGHT_LEADER_J7_FO_SCALE" && -n "$RIGHT_LEADER_J7_FO" ]]; then
    echo "[ERROR] Do not set both RIGHT_LEADER_J7_FO_SCALE and RIGHT_LEADER_J7_FO" >&2
    exit 1
fi
if [[ -n "$RIGHT_FOLLOWER_J7_FO_SCALE" && -n "$RIGHT_FOLLOWER_J7_FO" ]]; then
    echo "[ERROR] Do not set both RIGHT_FOLLOWER_J7_FO_SCALE and RIGHT_FOLLOWER_J7_FO" >&2
    exit 1
fi
validate_j7_fo_override LEFT_LEADER_J7_FO "$LEFT_LEADER_J7_FO"
validate_j7_fo_override LEFT_FOLLOWER_J7_FO "$LEFT_FOLLOWER_J7_FO"
validate_j7_fo_override RIGHT_LEADER_J7_FO "$RIGHT_LEADER_J7_FO"
validate_j7_fo_override RIGHT_FOLLOWER_J7_FO "$RIGHT_FOLLOWER_J7_FO"
validate_bool_setting USE_SUDO "$USE_SUDO"
validate_bool_setting ENABLE_CAMERA_PREVIEW "$ENABLE_CAMERA_PREVIEW"
validate_bool_setting ENABLE_RERUN_PREVIEW "$ENABLE_RERUN_PREVIEW"
validate_policy_setting LEROBOT_SOURCE_CONTRACT_POLICY "$LEROBOT_SOURCE_CONTRACT_POLICY"
validate_policy_setting LEROBOT_LIMIT_POLICY "$LEROBOT_LIMIT_POLICY"
if [[ ! "$LEROBOT_LIMIT_TOLERANCE_DEG" =~ $NUMBER_RE ]] ||
    ! awk -v value="$LEROBOT_LIMIT_TOLERANCE_DEG" 'BEGIN { exit !(value >= 0) }'; then
    echo "[ERROR] LEROBOT_LIMIT_TOLERANCE_DEG must be non-negative: $LEROBOT_LIMIT_TOLERANCE_DEG" >&2
    exit 1
fi
if [[ ! "$CAMERA_PREVIEW_FPS" =~ $NUMBER_RE ]] ||
    ! awk -v value="$CAMERA_PREVIEW_FPS" 'BEGIN { exit !(value >= 1 && value <= 30) }'; then
    echo "[ERROR] CAMERA_PREVIEW_FPS must be between 1 and 30: $CAMERA_PREVIEW_FPS" >&2
    exit 1
fi
if [[ ! "$DORA_RERUN_VERSION" =~ ^[0-9]+([.][0-9]+){1,2}$ ]]; then
    echo "[ERROR] DORA_RERUN_VERSION must be a numeric release such as 0.5.0: $DORA_RERUN_VERSION" >&2
    exit 1
fi
if [[ ! "$RERUN_SDK_VERSION" =~ ^[0-9]+([.][0-9]+){1,2}$ ]]; then
    echo "[ERROR] RERUN_SDK_VERSION must be a numeric release such as 0.33.1: $RERUN_SDK_VERSION" >&2
    exit 1
fi
if [[ ! "$RERUN_SERVER_ADDR" =~ ^rerun\+http://[A-Za-z0-9._-]+:[0-9]+/proxy$ ]]; then
    echo "[ERROR] RERUN_SERVER_ADDR must be a local Rerun proxy URL:" >&2
    echo "        rerun+http://127.0.0.1:9876/proxy" >&2
    exit 1
fi
if [[ ! "$J7_TRACE_SAMPLES" =~ ^[0-9]+$ ]] ||
    ! awk -v value="$J7_TRACE_SAMPLES" 'BEGIN { exit !(value >= 0 && value <= 10000) }'; then
    echo "[ERROR] J7_TRACE_SAMPLES must be an integer between 0 and 10000: $J7_TRACE_SAMPLES" >&2
    exit 1
fi
J7_TRACE_SAMPLES=$((10#$J7_TRACE_SAMPLES))
if [[ "$TELEOP_MODE" == "unilateral" && "$J7_TRACE_SAMPLES" != "0" ]]; then
    echo "[ERROR] J7_TRACE_SAMPLES is supported only when TELEOP_MODE=bilateral" >&2
    exit 1
fi
if [[ "$J7_TRACE_SAMPLES" != "0" && "$J7_TRACE_DIR" != /* ]]; then
    echo "[ERROR] J7_TRACE_DIR must be an absolute path: $J7_TRACE_DIR" >&2
    exit 1
fi
if [[ "$OUTPUT_BASE_DIR" != /* ]]; then
    echo "[ERROR] OUTPUT_BASE_DIR must be an absolute path: $OUTPUT_BASE_DIR" >&2
    exit 1
fi
if [[ "$OUTPUT_BASE_DIR" == *:* || "$OUTPUT_BASE_DIR" == *","* ||
    "$OUTPUT_BASE_DIR" == *"'"* || "$OUTPUT_BASE_DIR" == *$'\n'* ]]; then
    echo "[ERROR] OUTPUT_BASE_DIR contains a character that cannot be used in an Apptainer bind: $OUTPUT_BASE_DIR" >&2
    exit 1
fi
if ! mkdir -p -- "$OUTPUT_BASE_DIR"; then
    echo "[ERROR] Failed to create OUTPUT_BASE_DIR: $OUTPUT_BASE_DIR" >&2
    exit 1
fi
OUTPUT_BASE_DIR=$(cd -- "$OUTPUT_BASE_DIR" && pwd -P)
if [[ ! -w "$OUTPUT_BASE_DIR" ]]; then
    echo "[ERROR] OUTPUT_BASE_DIR is not writable: $OUTPUT_BASE_DIR" >&2
    exit 1
fi
DIRECTORY=$(container_path_arg "$OUTPUT_BASE_DIR")
export OUTPUT_BASE_DIR DIRECTORY

require_file() {
    local path=$1
    if [[ ! -e "$path" ]]; then
        echo "[ERROR] Required path does not exist: $path" >&2
        exit 1
    fi
}

require_file "$DORA_REPO/apptainer/dora_openarm_exec.sh"
OPENARM_TELEOP_LAUNCHER="$OPENARM_TELEOP_REPO/apptainer/run_${TELEOP_MODE}.sh"
OPENARM_TELEOP_CONTAINER_LAUNCHER="/workspace/openarm_teleop/apptainer/run_${TELEOP_MODE}.sh"
require_file "$OPENARM_TELEOP_LAUNCHER"
require_file "$OPENARM_TELEOP_SIF"
if [[ "$TELEOP_MODE" == "bilateral" && "$STARTUP_TRAJECTORY_PROFILE" != "none" ]]; then
    require_file "$OPENARM_TELEOP_REPO/config/startup_trajectories/$STARTUP_TRAJECTORY_PROFILE/right_arm.csv"
    require_file "$OPENARM_TELEOP_REPO/config/startup_trajectories/$STARTUP_TRAJECTORY_PROFILE/left_arm.csv"
fi

if [[ "$ENABLE_CAMERA" == "1" && "${OPENARM_SG_VIDEO_REEXEC:-0}" != "1" && "$(id -gn)" != "video" ]]; then
    if id -nG | tr ' ' '\n' | grep -qx video && command -v sg >/dev/null 2>&1; then
        echo "[INFO] Re-executing under primary group video for camera access."
        export OPENARM_SG_VIDEO_REEXEC=1
        exec sg video -c "$(printf '%q ' "$0" "$@")"
    fi
fi

if [[ ${EUID:-$(id -u)} -eq 0 || "$USE_SUDO" == "0" ]]; then
    SUDO=()
    SUDO_E=()
    if [[ ${EUID:-$(id -u)} -ne 0 ]]; then
        echo "[WARN] Running without sudo; CAN/device permissions must already be configured."
    fi
else
    SUDO=(sudo)
    SUDO_E=(sudo -E)
    echo "[INFO] Requesting sudo credentials once..."
    sudo -v
fi

KEEPALIVE_PID=""
if ((${#SUDO[@]})); then
    while true; do
        sudo -n true || exit
        sleep 60
    done 2>/dev/null &
    KEEPALIVE_PID=$!
fi

is_tcp_port_free() {
    local port=$1
    python3 - "$port" <<'PYTCP'
import socket
import sys

port = int(sys.argv[1])
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("127.0.0.1", port))
    except OSError:
        raise SystemExit(1)
PYTCP
}

is_udp_port_free() {
    local port=$1
    python3 - "$port" <<'PYUDP'
import socket
import sys

port = int(sys.argv[1])
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
    try:
        sock.bind(("127.0.0.1", port))
    except OSError:
        raise SystemExit(1)
PYUDP
}

choose_ui_port() {
    local port=$1
    if [[ "$AUTO_PORT" == "1" ]]; then
        while ! is_tcp_port_free "$port"; do
            echo "[WARN] UI port $port is already in use; trying $((port + 1))" >&2
            port=$((port + 1))
        done
        echo "$port"
        return
    fi

    if ! is_tcp_port_free "$port"; then
        echo "[ERROR] UI port $port is already in use." >&2
        echo "        Stop the existing process or rerun with PORT=<free_port>." >&2
        exit 1
    fi
    echo "$port"
}

validate_camera_name() {
    local name=$1
    if [[ ! "$name" =~ ^[A-Za-z][A-Za-z0-9_]*$ ]]; then
        echo "[ERROR] Invalid camera name: $name" >&2
        echo "        Use letters, numbers, and underscores. The first character must be a letter." >&2
        exit 1
    fi
}

join_camera_names_csv() {
    local joined=""
    local name
    for name in "${CAMERA_NAMES[@]}"; do
        if [[ -n "$joined" ]]; then
            joined+=","
        fi
        joined+="$name"
    done
    printf '%s\n' "$joined"
}

join_camera_device_map_csv() {
    local joined=""
    local idx
    for idx in "${!CAMERA_NAMES[@]}"; do
        if [[ -n "$joined" ]]; then
            joined+=","
        fi
        joined+="${CAMERA_NAMES[$idx]}=${CAMERA_PATHS[$idx]}"
    done
    printf '%s\n' "$joined"
}

parse_camera_config() {
    CAMERA_NAMES=()
    CAMERA_PATHS=()
    CAMERA_NAMES_CSV=""
    CAMERA_DEVICE_MAP_CSV=""

    if [[ "$ENABLE_CAMERA" != "1" ]]; then
        return
    fi

    if [[ -n "$CAMERA_MAP" ]]; then
        local entries=()
        local entry
        IFS=',' read -r -a entries <<< "$CAMERA_MAP"
        for entry in "${entries[@]}"; do
            if [[ -z "$entry" ]]; then
                continue
            fi
            if [[ "$entry" != *=* ]]; then
                echo "[ERROR] Invalid CAMERA_MAP entry: $entry" >&2
                echo "        Expected CAMERA_MAP=name=/dev/videoX,name2=/dev/videoY" >&2
                exit 1
            fi
            local name=${entry%%=*}
            local path=${entry#*=}
            validate_camera_name "$name"
            if [[ -z "$path" ]]; then
                echo "[ERROR] Empty device path for camera: $name" >&2
                exit 1
            fi
            CAMERA_NAMES+=("$name")
            CAMERA_PATHS+=("$path")
        done
    else
        validate_camera_name "$CAMERA_NAME"
        CAMERA_NAMES+=("$CAMERA_NAME")
        CAMERA_PATHS+=("$CAMERA_PATH")
    fi

    if ((${#CAMERA_NAMES[@]} == 0)); then
        echo "[ERROR] ENABLE_CAMERA=1 but no cameras were configured." >&2
        exit 1
    fi

    local seen_names=" "
    local name
    for name in "${CAMERA_NAMES[@]}"; do
        if [[ "$seen_names" == *" $name "* ]]; then
            echo "[ERROR] Duplicate camera name: $name" >&2
            exit 1
        fi
        seen_names+="$name "
    done

    CAMERA_NAMES_CSV=$(join_camera_names_csv)
    if [[ -z "$LEROBOT_CAMERA_NAMES" ]]; then
        LEROBOT_CAMERA_NAMES="$CAMERA_NAMES_CSV"
    fi
}

write_camera_dataflow() {
    if [[ "$ENABLE_CAMERA" != "1" || "$DORA_DATAFLOW_EXPLICIT" == "1" ]]; then
        return
    fi

    local output_path="$DORA_REPO/$DORA_DATAFLOW"
    mkdir -p "$(dirname "$output_path")"

    cat > "$output_path" <<YAML_HEAD
# Generated by apptainer/run_openarm_teleop_udp_record.sh.
# Record OpenArm telemetry emitted by openarm_teleop and configured V4L2 camera streams.
# This dataflow does not open CAN interfaces and does not send arm commands.

nodes:
  - id: ui
    build: pip install -e nodes/dora-openarm-data-collection-ui
    path: dora-openarm-data-collection-ui
    env:
      METADATA_FILE: "metadata_d435.yaml"
      AUTO_ARM_START: "no"
      CAMERA_NAMES: "${CAMERA_NAMES_CSV}"
      CAMERA_DEVICE_MAP: "${CAMERA_DEVICE_MAP_CSV}"
      ENABLE_CAMERA_PREVIEW: "${ENABLE_CAMERA_PREVIEW}"
      CAMERA_PREVIEW_FPS: "${CAMERA_PREVIEW_FPS}"
    inputs:
      tick: dora/timer/secs/1
YAML_HEAD

    local idx
    for idx in "${!CAMERA_NAMES[@]}"; do
        local name=${CAMERA_NAMES[$idx]}
        local node_id="camera-${name//_/-}"
        cat >> "$output_path" <<YAML
      camera_${name}:
        source: ${node_id}/image
        queue_size: 1
        queue_policy: drop_oldest
YAML
    done

    cat >> "$output_path" <<'YAML_MID'
    outputs:
      - command
      - arm_command

  - id: quittable-tick-telemetry
    build: pip install -e nodes/dora-openarm-quitter
    path: dora-openarm-quitter
    inputs:
      command: ui/command
      tick: dora/timer/millis/10
    outputs:
      - tick

  - id: quittable-tick-camera
    build: pip install -e nodes/dora-openarm-quitter
    path: dora-openarm-quitter
    inputs:
      command: ui/command
      tick: dora/timer/millis/33
    outputs:
      - tick

  - id: teleop-right
    build: pip install -e nodes/dora-openarm-teleop-udp
    path: dora-openarm-teleop-udp
    args: "--side right_arm --port 50100"
    inputs:
      command: ui/command
      tick: quittable-tick-telemetry/tick
    outputs:
      - telemetry

  - id: teleop-left
    build: pip install -e nodes/dora-openarm-teleop-udp
    path: dora-openarm-teleop-udp
    args: "--side left_arm --port 50101"
    inputs:
      command: ui/command
      tick: quittable-tick-telemetry/tick
    outputs:
      - telemetry

YAML_MID

    for idx in "${!CAMERA_NAMES[@]}"; do
        local name=${CAMERA_NAMES[$idx]}
        local path=${CAMERA_PATHS[$idx]}
        local node_id="camera-${name//_/-}"
        cat >> "$output_path" <<YAML
  - id: ${node_id}
    build: pip install -e nodes/dora-v4l2-camera
    path: dora-v4l2-camera
    args: "--path ${path} --image-width ${CAMERA_WIDTH} --image-height ${CAMERA_HEIGHT} --fps ${CAMERA_FPS} --fourcc ${CAMERA_FOURCC} --jpeg-quality ${CAMERA_JPEG_QUALITY}"
    env:
      ENCODING: "jpeg"
    inputs:
      tick: quittable-tick-camera/tick
    outputs:
      - image

YAML
    done

    if [[ "$ENABLE_RERUN_PREVIEW" == "1" ]]; then
        cat >> "$output_path" <<YAML
  - id: rerun-preview
    build: pip install "dora-rerun==${DORA_RERUN_VERSION}" "rerun-sdk==${RERUN_SDK_VERSION}"
    path: dora-rerun
    env:
      OPERATING_MODE: CONNECT
      RERUN_SERVER_ADDR: "${RERUN_SERVER_ADDR}"
    inputs:
YAML
        for idx in "${!CAMERA_NAMES[@]}"; do
            local name=${CAMERA_NAMES[$idx]}
            local node_id="camera-${name//_/-}"
            cat >> "$output_path" <<YAML
      image_${name}:
        source: ${node_id}/image
        queue_size: 1
        queue_policy: drop_oldest
YAML
        done
        printf '\n' >> "$output_path"
    fi

    cat >> "$output_path" <<'YAML_RECORDER'
  - id: recorder
    build: pip install -e nodes/dora-openarm-dataset-recorder
    path: dora-openarm-dataset-recorder
    env:
      METADATA_FILE: "metadata_d435.yaml"
    inputs:
      command: ui/command
      arm_right_telemetry: teleop-right/telemetry
      arm_left_telemetry: teleop-left/telemetry
YAML_RECORDER

    for idx in "${!CAMERA_NAMES[@]}"; do
        local name=${CAMERA_NAMES[$idx]}
        local node_id="camera-${name//_/-}"
        cat >> "$output_path" <<YAML
      camera_${name}: ${node_id}/image
YAML
    done

    echo "[INFO] Generated camera dataflow: $DORA_DATAFLOW"
}

preflight_rerun_preview() {
    if [[ "$ENABLE_RERUN_PREVIEW" != "1" ]]; then
        return
    fi
    if [[ "$ENABLE_CAMERA" != "1" ]]; then
        echo "[ERROR] ENABLE_RERUN_PREVIEW=1 requires ENABLE_CAMERA=1." >&2
        exit 1
    fi
    if [[ "$DORA_DATAFLOW_EXPLICIT" == "1" ]]; then
        echo "[ERROR] ENABLE_RERUN_PREVIEW is only applied to generated camera dataflows." >&2
        echo "        Add dora-rerun to the explicit dataflow or omit DORA_DATAFLOW." >&2
        exit 1
    fi

    if ! python3 - "$RERUN_SERVER_ADDR" <<'PYRERUN'
import socket
import sys
from urllib.parse import urlparse

endpoint = sys.argv[1].replace("rerun+http://", "http://", 1)
parsed = urlparse(endpoint)
try:
    with socket.create_connection((parsed.hostname, parsed.port), timeout=1.0):
        pass
except (OSError, TypeError, ValueError) as error:
    print(error, file=sys.stderr)
    raise SystemExit(1)
PYRERUN
    then
        local endpoint=${RERUN_SERVER_ADDR#*://}
        local host_port=${endpoint%%/*}
        local rerun_port=${host_port##*:}
        echo "[ERROR] Rerun viewer is not listening at $RERUN_SERVER_ADDR." >&2
        echo "        Start it first, for example:" >&2
        echo "          ./apptainer/rerun_viewer.sh --port $rerun_port --memory-limit 512MB --server-memory-limit 256MB" >&2
        exit 1
    fi
    echo "[INFO] Rerun viewer reachable at $RERUN_SERVER_ADDR"
}

build_rerun_preview_node() {
    if [[ "$ENABLE_RERUN_PREVIEW" != "1" ]]; then
        return
    fi
    echo "[INFO] Building optional Rerun preview node before starting the arms..."
    echo "       The first build downloads the pinned Rerun SDK and can take several minutes."
    (
        cd "$DORA_REPO"
        ./apptainer/dora_openarm_exec.sh dora build "$DORA_DATAFLOW"
    )
}

grant_camera_acl() {
    if [[ "$ENABLE_CAMERA" != "1" || "$GRANT_CAMERA_ACL" != "1" ]]; then
        return
    fi

    if ! command -v setfacl >/dev/null 2>&1; then
        echo "[WARN] setfacl is not available; camera access may fail inside Apptainer." >&2
        return
    fi

    local camera_user
    camera_user=${SUDO_USER:-$(id -un)}

    local camera_devices=()
    local dev_path
    for dev_path in /dev/video* /dev/media*; do
        if [[ -e "$dev_path" ]]; then
            camera_devices+=("$dev_path")
        fi
    done

    if ((${#camera_devices[@]} == 0)); then
        echo "[WARN] No /dev/video* or /dev/media* devices found for camera ACL setup." >&2
        return
    fi

    echo "[INFO] Granting $camera_user rw access to camera devices for Apptainer."
    "${SUDO[@]}" setfacl -m "u:${camera_user}:rw" "${camera_devices[@]}"
}

preflight_camera() {
    if [[ "$ENABLE_CAMERA" != "1" ]]; then
        return
    fi

    require_file "$DORA_REPO/tools/probe_v4l2_camera.py"

    local dora_dev_env=()
    if [[ "$DORA_RECORDER_BIND_DEV" == "1" ]]; then
        dora_dev_env=(env DORA_OPENARM_BIND_DEV=1)
    else
        dora_dev_env=(env -u DORA_OPENARM_BIND_DEV)
    fi

    local idx
    for idx in "${!CAMERA_NAMES[@]}"; do
        local name=${CAMERA_NAMES[$idx]}
        local path=${CAMERA_PATHS[$idx]}

        if [[ "$path" == "auto" ]]; then
            if ((${#CAMERA_NAMES[@]} > 1)); then
                echo "[ERROR] CAMERA_MAP with multiple cameras cannot use auto path: $name=auto" >&2
                exit 1
            fi
            echo "[INFO] Auto-detecting readable V4L2 camera for '$name' before starting arms..."
            local selected_path
            if ! selected_path=$(
                cd "$DORA_REPO" && "${dora_dev_env[@]}" ./apptainer/dora_openarm_exec.sh \
                    python tools/probe_v4l2_camera.py \
                        --auto \
                        --print-path \
                        --width "$CAMERA_WIDTH" \
                        --height "$CAMERA_HEIGHT" \
                        --fps "$CAMERA_FPS" \
                        --fourcc "$CAMERA_FOURCC" \
                        --attempts 10
            ); then
                echo "[ERROR] No readable camera was found for '$name'. Aborting before CAN/arm startup." >&2
                exit 1
            fi
            path=$(printf '%s\n' "$selected_path" | tail -n 1)
            CAMERA_PATHS[$idx]="$path"
            CAMERA_PATH="$path"
            echo "[INFO] Auto-selected camera '$name' path=$path"
            continue
        fi

        if [[ ! -e "$path" ]]; then
            echo "[ERROR] Camera '$name' path does not exist: $path" >&2
            echo "        Check /dev/video* or /dev/v4l/by-id/." >&2
            exit 1
        fi

        echo "[INFO] Checking camera '$name' capture before starting arms: $path"
        if ! (
            cd "$DORA_REPO" && "${dora_dev_env[@]}" ./apptainer/dora_openarm_exec.sh \
                python tools/probe_v4l2_camera.py \
                    --path "$path" \
                    --width "$CAMERA_WIDTH" \
                    --height "$CAMERA_HEIGHT" \
                    --fps "$CAMERA_FPS" \
                    --fourcc "$CAMERA_FOURCC" \
                    --attempts 10
        ); then
            echo "[ERROR] Camera preflight failed for '$name'. Aborting before CAN/arm startup." >&2
            echo "        Use CAMERA_MAP=${name}=/dev/video4 or omit CAMERA_PATH for single-camera auto-detect." >&2
            exit 1
        fi
    done

    if ((${#CAMERA_PATHS[@]} > 0)); then
        CAMERA_PATH=${CAMERA_PATHS[0]}
    fi
}
cleanup_stale_udp_receivers() {
    if [[ "$CLEANUP_STALE_DORA" != "1" ]]; then
        return
    fi

    mapfile -t stale_pids < <(
        ps -eo pid=,ppid=,cmd= | awk '
            $2 == 1 && /dora-openarm-teleop-udp/ && /--port 5010[01]/ { print $1 }
        '
    )

    if ((${#stale_pids[@]} == 0)); then
        return
    fi

    echo "[WARN] Stopping stale orphan dora-openarm-teleop-udp process(es): ${stale_pids[*]}"
    "${SUDO[@]}" kill -TERM "${stale_pids[@]}" 2>/dev/null || true
    sleep 1

    local still_running=()
    for pid in "${stale_pids[@]}"; do
        if "${SUDO[@]}" kill -0 "$pid" 2>/dev/null; then
            still_running+=("$pid")
        fi
    done

    if ((${#still_running[@]})); then
        "${SUDO[@]}" kill -KILL "${still_running[@]}" 2>/dev/null || true
        sleep 1
    fi
}

parse_camera_config
grant_camera_acl
preflight_camera
CAMERA_DEVICE_MAP_CSV=$(join_camera_device_map_csv)
preflight_rerun_preview
write_camera_dataflow
build_rerun_preview_node
require_file "$DORA_REPO/$DORA_DATAFLOW"
cleanup_stale_udp_receivers

PORT=$(choose_ui_port "$PORT")

for telemetry_port in 50100 50101; do
    if ! is_udp_port_free "$telemetry_port"; then
        echo "[ERROR] UDP telemetry port $telemetry_port is already in use." >&2
        echo "        A previous dora recorder may still be running. Stop it before retrying." >&2
        exit 1
    fi
done

PIDS=()
NAMES=()
CLEANING_UP=0

read_lerobot_total_episodes() {
    local output_root=$1
    python3 - "$output_root/meta/info.json" <<'PYINFO'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
with path.open(encoding="utf-8") as f:
    info = json.load(f)
print(int(info["total_episodes"]))
PYINFO
}

generate_lerobot_viz() {
    local repo_id=$1
    local output_root=$2
    local viz_output_dir=$3
    local label=$4

    if [[ "$AUTO_GENERATE_LEROBOT_VIZ" != "1" ]]; then
        echo "[INFO] Skipping $label LeRobot .rrd generation because AUTO_GENERATE_LEROBOT_VIZ=$AUTO_GENERATE_LEROBOT_VIZ"
        return 0
    fi

    if [[ ! -f "$output_root/meta/info.json" ]]; then
        echo "[INFO] No $label LeRobotDataset was created; skipping .rrd generation."
        return 0
    fi

    local total_episodes
    if ! total_episodes=$(read_lerobot_total_episodes "$output_root"); then
        echo "[ERROR] Failed to read LeRobot episode count: $output_root" >&2
        return 1
    fi
    if [[ "$total_episodes" -le 0 ]]; then
        echo "[INFO] $label LeRobotDataset has no episodes; skipping .rrd generation."
        return 0
    fi

    echo "[INFO] Generating $label LeRobot/Rerun .rrd files..."
    echo "       output=$viz_output_dir"
    for ((episode_index = 0; episode_index < total_episodes; episode_index++)); do
        echo "[INFO] Generating $label .rrd for episode $episode_index/$((total_episodes - 1))"
        if ! (
            cd "$DORA_REPO" && ./apptainer/lerobot_dataset_viz.sh \
                --repo-id "$repo_id" \
                --root "$(container_path_arg "$output_root")" \
                --episode-index "$episode_index" \
                --save 1 \
                --output-dir "$(container_path_arg "$viz_output_dir")" \
                --batch-size "$LEROBOT_VIZ_BATCH_SIZE" \
                --num-workers "$LEROBOT_VIZ_NUM_WORKERS"
        ); then
            return 1
        fi
    done
}

convert_lerobot_outcome() {
    local outcome=$1
    local repo_id=$2
    local output_root=$3
    local viz_output_dir=$4
    local label=$5

    local convert_args=(
        "$(container_path_arg "$source_root")"
        --output-root "$(container_path_arg "$output_root")"
        --repo-id "$repo_id"
        --robot-type "$LEROBOT_ROBOT_TYPE"
        --fps "$LEROBOT_FPS"
        --episode-outcome "$outcome"
        --source-contract-policy "$LEROBOT_SOURCE_CONTRACT_POLICY"
        --limit-policy "$LEROBOT_LIMIT_POLICY"
        --limit-tolerance-deg "$LEROBOT_LIMIT_TOLERANCE_DEG"
        --allow-empty
    )
    if [[ "$ENABLE_CAMERA" == "1" && -n "$LEROBOT_CAMERA_NAMES" ]]; then
        convert_args+=(--camera-names "$LEROBOT_CAMERA_NAMES")
    fi
    if [[ "$LEROBOT_OVERWRITE" == "1" ]]; then
        convert_args+=(--overwrite)
    fi

    echo "[INFO] Converting $label OpenArmDataset episodes to LeRobotDataset..."
    echo "       outcome=$outcome"
    echo "       source=$source_root"
    echo "       output=$output_root"
    echo "       repo_id=$repo_id"
    echo "       robot_type=$LEROBOT_ROBOT_TYPE"
    if ! (cd "$DORA_REPO" && ./apptainer/convert_openarm_to_lerobot.sh "${convert_args[@]}"); then
        return 1
    fi

    generate_lerobot_viz "$repo_id" "$output_root" "$viz_output_dir" "$label"
}

run_lerobot_postprocess() {
    if [[ "$AUTO_CONVERT_LEROBOT" != "1" ]]; then
        echo "[INFO] Skipping LeRobot conversion because AUTO_CONVERT_LEROBOT=$AUTO_CONVERT_LEROBOT"
        return 0
    fi

    require_file "$DORA_REPO/apptainer/convert_openarm_to_lerobot.sh"
    require_file "$DORA_REPO/apptainer/lerobot_dataset_viz.sh"

    local source_root
    source_root=$(resolve_output_path "$NAME")

    if [[ ! -d "$source_root" ]]; then
        echo "[ERROR] OpenArm dataset was not found: $source_root" >&2
        return 1
    fi

    if [[ "$LEROBOT_SPLIT_OUTCOMES" == "1" ]]; then
        convert_lerobot_outcome \
            success \
            "$LEROBOT_SUCCESS_REPO_ID" \
            "$(resolve_output_path "$LEROBOT_SUCCESS_OUTPUT_ROOT")" \
            "$(resolve_output_path "$LEROBOT_SUCCESS_VIZ_OUTPUT_DIR")" \
            success || return 1
        convert_lerobot_outcome \
            fail \
            "$LEROBOT_FAIL_REPO_ID" \
            "$(resolve_output_path "$LEROBOT_FAIL_OUTPUT_ROOT")" \
            "$(resolve_output_path "$LEROBOT_FAIL_VIZ_OUTPUT_DIR")" \
            fail || return 1
    else
        convert_lerobot_outcome \
            "$LEROBOT_EPISODE_OUTCOME" \
            "$LEROBOT_REPO_ID" \
            "$(resolve_output_path "$LEROBOT_OUTPUT_ROOT")" \
            "$(resolve_output_path "$LEROBOT_VIZ_OUTPUT_DIR")" \
            "$LEROBOT_EPISODE_OUTCOME" || return 1
    fi

    echo "[INFO] LeRobot postprocess complete."
}

start_bg() {
    local label=$1
    shift
    echo "[INFO] Starting $label..."
    "$@" &
    local pid=$!
    PIDS+=("$pid")
    NAMES+=("$label")
    echo "[INFO] $label pid=$pid"
}

process_exists() {
    "${SUDO[@]}" kill -0 "$1" 2>/dev/null
}

signal_process_tree() {
    local signal=$1
    local pid=$2
    local child
    local child_pids=()
    mapfile -t child_pids < <(pgrep -P "$pid" 2>/dev/null || true)
    for child in "${child_pids[@]}"; do
        signal_process_tree "$signal" "$child"
    done
    if process_exists "$pid"; then
        "${SUDO[@]}" kill -s "$signal" "$pid" 2>/dev/null || true
    fi
}

handle_shutdown_return_confirmation() {
    if [[ "$SHUTDOWN_CONFIRMATION_HANDLED" == "1" ||
          -z "$STARTUP_SYNC_HOST_DIR" ||
          ! -f "$STARTUP_SYNC_HOST_DIR/shutdown_return.decision_required" ]]; then
        return
    fi

    local answer=""
    echo "[WARN] One or more joints are farther from the task-ready pose than ${SHUTDOWN_TASK_POSE_WARN_RAD} rad." >&2
    while true; do
        if [[ ! -r /dev/tty ]] ||
            ! IFS= read -r -p "Return all leader/follower arms to motor zero? [yes/no]: " answer </dev/tty; then
            echo "[WARN] Interactive confirmation is unavailable; choosing no." >&2
            answer=no
        fi
        case "${answer,,}" in
            yes|y)
                "${SUDO[@]}" touch "$STARTUP_SYNC_HOST_DIR/shutdown_return.approved"
                echo "[INFO] Shutdown return approved."
                break
                ;;
            no|n)
                "${SUDO[@]}" touch "$STARTUP_SYNC_HOST_DIR/shutdown_return.declined"
                echo "[INFO] Shutdown return declined; disabling motors in place."
                break
                ;;
            *)
                echo "Please answer yes or no." >&2
                ;;
        esac
    done
    SHUTDOWN_CONFIRMATION_HANDLED=1
}

wait_for_managed_children() {
    local attempts=$1
    local attempt
    local pid
    local running
    for ((attempt = 0; attempt < attempts; ++attempt)); do
        handle_shutdown_return_confirmation
        running=0
        for pid in "${PIDS[@]}"; do
            if process_exists "$pid"; then
                running=1
                break
            fi
        done
        if [[ $running -eq 0 ]]; then
            return 0
        fi
        sleep 0.1
    done
    return 1
}

stop_children() {
    if [[ $CLEANING_UP -eq 1 ]]; then
        return
    fi
    CLEANING_UP=1

    echo "[INFO] Stopping child processes..."
    for pid in "${PIDS[@]}"; do
        if process_exists "$pid"; then
            signal_process_tree INT "$pid"
        fi
    done

    local graceful_shutdown_attempts=50
    if [[ "$TELEOP_MODE" == "bilateral" &&
          "$STARTUP_TRAJECTORY_PROFILE" != "none" &&
          "$RETURN_TO_ZERO_ON_SHUTDOWN" == "1" ]]; then
        # The default return takes roughly 65 seconds: a 10-second blend followed
        # by the recorded path at 0.25x speed. Allow ample margin before SIGTERM.
        graceful_shutdown_attempts=1800
        echo "[INFO] Waiting for automatic return to motor zero..."
    fi
    if ! wait_for_managed_children "$graceful_shutdown_attempts"; then
        echo "[WARN] Escalating child shutdown to SIGTERM."
        for pid in "${PIDS[@]}"; do
            if process_exists "$pid"; then
                signal_process_tree TERM "$pid"
            fi
        done
    fi

    if ! wait_for_managed_children 30; then
        echo "[WARN] Escalating child shutdown to SIGKILL."
        for pid in "${PIDS[@]}"; do
            if process_exists "$pid"; then
                signal_process_tree KILL "$pid"
            fi
        done
    fi

    for pid in "${PIDS[@]}"; do
        wait "$pid" 2>/dev/null || true
    done

    if [[ -n "$KEEPALIVE_PID" ]]; then
        kill "$KEEPALIVE_PID" 2>/dev/null || true
        wait "$KEEPALIVE_PID" 2>/dev/null || true
    fi

    if [[ -n "$STARTUP_SYNC_HOST_DIR" ]]; then
        "${SUDO[@]}" rm -f -- \
            "$STARTUP_SYNC_HOST_DIR/right_arm.ready" \
            "$STARTUP_SYNC_HOST_DIR/left_arm.ready" \
            "$STARTUP_SYNC_HOST_DIR/right_arm.complete" \
            "$STARTUP_SYNC_HOST_DIR/left_arm.complete" \
            "$STARTUP_SYNC_HOST_DIR/right_arm.shutdown_ready" \
            "$STARTUP_SYNC_HOST_DIR/left_arm.shutdown_ready" \
            "$STARTUP_SYNC_HOST_DIR/right_arm.shutdown_check" \
            "$STARTUP_SYNC_HOST_DIR/left_arm.shutdown_check" \
            "$STARTUP_SYNC_HOST_DIR/shutdown_return.decision_required" \
            "$STARTUP_SYNC_HOST_DIR/shutdown_return.approved" \
            "$STARTUP_SYNC_HOST_DIR/shutdown_return.declined" 2>/dev/null || true
        rmdir -- "$STARTUP_SYNC_HOST_DIR" 2>/dev/null || true
        STARTUP_SYNC_HOST_DIR=""
    fi
}

on_signal() {
    echo
    echo "[INFO] Signal received."
    stop_children
    exit 130
}

trap on_signal INT TERM
trap stop_children EXIT

if [[ "$CONFIGURE_CAN" == "1" ]]; then
    echo "[INFO] Configuring CAN interfaces: $CAN_IFACES"
    read -r -a can_ifaces <<< "$CAN_IFACES"
    for iface in "${can_ifaces[@]}"; do
        "${SUDO[@]}" "$DORA_REPO/apptainer/dora_openarm_exec.sh" \
            openarm-can-cli -i "$iface" can_configure
    done
else
    echo "[INFO] Skipping CAN configuration because CONFIGURE_CAN=$CONFIGURE_CAN"
fi
J7_TRACE_APPTAINER_ARGS="--env 'OPENARM_J7_TRACE_SAMPLES=$J7_TRACE_SAMPLES'"
if [[ "$J7_TRACE_SAMPLES" != "0" ]]; then
    mkdir -p "$J7_TRACE_DIR"
    J7_TRACE_APPTAINER_ARGS+=" --env 'OPENARM_J7_TRACE_DIR=/workspace/j7_trace' --bind '$J7_TRACE_DIR':/workspace/j7_trace"
fi
STARTUP_TRAJECTORY_APPTAINER_ARGS="--env 'OPENARM_STARTUP_TRAJECTORY_PROFILE=$STARTUP_TRAJECTORY_PROFILE' --env 'OPENARM_STARTUP_TRAJECTORY_SPEED=$STARTUP_TRAJECTORY_SPEED' --env 'OPENARM_STARTUP_TRAJECTORY_BLEND_SEC=$STARTUP_TRAJECTORY_BLEND_SEC' --env 'OPENARM_RETURN_TO_ZERO_ON_SHUTDOWN=$RETURN_TO_ZERO_ON_SHUTDOWN' --env 'OPENARM_SHUTDOWN_REPLAY_SPEED=$SHUTDOWN_REPLAY_SPEED' --env 'OPENARM_SHUTDOWN_TASK_POSE_BLEND_SEC=$SHUTDOWN_TASK_POSE_BLEND_SEC' --env 'OPENARM_SHUTDOWN_TASK_POSE_WARN_RAD=$SHUTDOWN_TASK_POSE_WARN_RAD'"
if [[ "$TELEOP_MODE" == "bilateral" && "$STARTUP_TRAJECTORY_PROFILE" != "none" ]]; then
    STARTUP_SYNC_HOST_DIR=$(mktemp -d /tmp/openarm_startup_sync.XXXXXX)
    STARTUP_TRAJECTORY_APPTAINER_ARGS+=" --env 'OPENARM_STARTUP_SYNC_DIR=/workspace/openarm_startup_sync' --bind '$STARTUP_SYNC_HOST_DIR':/workspace/openarm_startup_sync"
fi
wait_for_startup_trajectory_completion() {
    local attempt
    local right_pid=${PIDS[0]}
    local left_pid=${PIDS[1]}
    echo "[INFO] Waiting for synchronized startup trajectory replay to complete..."
    for ((attempt = 0; attempt < 1800; ++attempt)); do
        if [[ -f "$STARTUP_SYNC_HOST_DIR/right_arm.complete" &&
              -f "$STARTUP_SYNC_HOST_DIR/left_arm.complete" ]]; then
            echo "[INFO] Synchronized startup trajectory replay complete."
            return 0
        fi
        if ! process_exists "$right_pid" || ! process_exists "$left_pid"; then
            echo "[ERROR] A teleop process exited before startup trajectory completion." >&2
            return 1
        fi
        sleep 0.1
    done
    echo "[ERROR] Timed out waiting for startup trajectory completion." >&2
    return 1
}
RIGHT_J7_APPTAINER_ARGS="--env 'OPENARM_RIGHT_LEADER_J7_KP=$RIGHT_LEADER_J7_KP' --env 'OPENARM_RIGHT_FOLLOWER_J7_KP=$RIGHT_FOLLOWER_J7_KP' --env 'OPENARM_RIGHT_LEADER_J7_GRAVITY_SCALE=$RIGHT_LEADER_J7_GRAVITY_SCALE' --env 'OPENARM_RIGHT_FOLLOWER_J7_GRAVITY_SCALE=$RIGHT_FOLLOWER_J7_GRAVITY_SCALE' --env 'OPENARM_RIGHT_LEADER_J7_FC_SCALE=$RIGHT_LEADER_J7_FC_SCALE' --env 'OPENARM_RIGHT_FOLLOWER_J7_FC_SCALE=$RIGHT_FOLLOWER_J7_FC_SCALE' --env 'OPENARM_RIGHT_LEADER_J7_FV_SCALE=$RIGHT_LEADER_J7_FV_SCALE' --env 'OPENARM_RIGHT_FOLLOWER_J7_FV_SCALE=$RIGHT_FOLLOWER_J7_FV_SCALE' --env 'OPENARM_RIGHT_LEADER_J7_FO_SCALE=$RIGHT_LEADER_J7_FO_SCALE' --env 'OPENARM_RIGHT_FOLLOWER_J7_FO_SCALE=$RIGHT_FOLLOWER_J7_FO_SCALE' --env 'OPENARM_RIGHT_LEADER_J7_FO=$RIGHT_LEADER_J7_FO' --env 'OPENARM_RIGHT_FOLLOWER_J7_FO=$RIGHT_FOLLOWER_J7_FO'"
LEFT_J7_APPTAINER_ARGS="--env 'OPENARM_LEFT_LEADER_J7_KP=$LEFT_LEADER_J7_KP' --env 'OPENARM_LEFT_FOLLOWER_J7_KP=$LEFT_FOLLOWER_J7_KP' --env 'OPENARM_LEFT_LEADER_J7_GRAVITY_SCALE=$LEFT_LEADER_J7_GRAVITY_SCALE' --env 'OPENARM_LEFT_FOLLOWER_J7_GRAVITY_SCALE=$LEFT_FOLLOWER_J7_GRAVITY_SCALE' --env 'OPENARM_LEFT_LEADER_J7_FC_SCALE=$LEFT_LEADER_J7_FC_SCALE' --env 'OPENARM_LEFT_FOLLOWER_J7_FC_SCALE=$LEFT_FOLLOWER_J7_FC_SCALE' --env 'OPENARM_LEFT_LEADER_J7_FV_SCALE=$LEFT_LEADER_J7_FV_SCALE' --env 'OPENARM_LEFT_FOLLOWER_J7_FV_SCALE=$LEFT_FOLLOWER_J7_FV_SCALE' --env 'OPENARM_LEFT_LEADER_J7_FO_SCALE=$LEFT_LEADER_J7_FO_SCALE' --env 'OPENARM_LEFT_FOLLOWER_J7_FO_SCALE=$LEFT_FOLLOWER_J7_FO_SCALE' --env 'OPENARM_LEFT_LEADER_J7_FO=$LEFT_LEADER_J7_FO' --env 'OPENARM_LEFT_FOLLOWER_J7_FO=$LEFT_FOLLOWER_J7_FO'"
echo "[INFO] Dataset NAME=$NAME"
echo "[INFO] Output base directory=$OUTPUT_BASE_DIR"
echo "[INFO] Teleop mode=$TELEOP_MODE"
echo "[INFO] Dataflow=$DORA_DATAFLOW"
echo "[INFO] UI URL=http://127.0.0.1:$PORT"
if [[ "$ENABLE_CAMERA" == "1" ]]; then
    echo "[INFO] Cameras enabled: size=${CAMERA_WIDTH}x${CAMERA_HEIGHT} fps=$CAMERA_FPS fourcc=$CAMERA_FOURCC jpeg_quality=$CAMERA_JPEG_QUALITY"
    echo "[INFO] Browser camera preview: enabled=$ENABLE_CAMERA_PREVIEW fps=$CAMERA_PREVIEW_FPS"
    for idx in "${!CAMERA_NAMES[@]}"; do
        echo "       ${CAMERA_NAMES[$idx]}=${CAMERA_PATHS[$idx]}"
    done
fi
if [[ "$ENABLE_RERUN_PREVIEW" == "1" ]]; then
    echo "[WARN] Optional Rerun preview enabled: server=$RERUN_SERVER_ADDR node=dora-rerun@$DORA_RERUN_VERSION"
    echo "       Rerun retains temporal frames; keep the viewer memory limit bounded."
fi
echo "[INFO] CAN mapping:"
echo "       right: leader=$RIGHT_LEADER_CAN follower=$RIGHT_FOLLOWER_CAN telemetry_udp=50100"
echo "       left : leader=$LEFT_LEADER_CAN follower=$LEFT_FOLLOWER_CAN telemetry_udp=50101"
echo "[INFO] Home position: J1=${HOME_J1_BACK_DEG} deg backward, J2=${HOME_J2_OUT_DEG} deg outward, J4=${HOME_J4_RAD} rad"
if [[ "$TELEOP_MODE" == "bilateral" ]]; then
    echo "[INFO] Startup trajectory: profile=$STARTUP_TRAJECTORY_PROFILE speed=$STARTUP_TRAJECTORY_SPEED blend=${STARTUP_TRAJECTORY_BLEND_SEC}s"
    if [[ "$STARTUP_TRAJECTORY_PROFILE" != "none" &&
          "$RETURN_TO_ZERO_ON_SHUTDOWN" == "1" ]]; then
        echo "[INFO] Shutdown return: enabled reverse_speed=$SHUTDOWN_REPLAY_SPEED task_pose_blend=${SHUTDOWN_TASK_POSE_BLEND_SEC}s warn=${SHUTDOWN_TASK_POSE_WARN_RAD}rad"
    else
        echo "[INFO] Shutdown return: disabled"
    fi
else
    echo "[INFO] Startup trajectory: unsupported in unilateral mode (ignored)"
    echo "[INFO] Shutdown return: unsupported in unilateral mode (disabled)"
fi
echo "[INFO] ${TELEOP_MODE^} J7 tuning profile: $J7_TUNING_PROFILE"
log_j7_pd_setting() {
    local side=$1
    local role=$2
    local kp=$3
    if [[ -n "$kp" ]]; then
        echo "[WARN] $side $role J7 PD gains: Kp=$kp Kd=0.2 (official Kp=25.0 Kd=0.2)"
    else
        echo "[INFO] $side $role J7 PD gains: official Kp=25.0 Kd=0.2"
    fi
}
log_j7_pd_setting Left leader "$LEFT_LEADER_J7_KP"
log_j7_pd_setting Left follower "$LEFT_FOLLOWER_J7_KP"
log_j7_pd_setting Right leader "$RIGHT_LEADER_J7_KP"
log_j7_pd_setting Right follower "$RIGHT_FOLLOWER_J7_KP"
log_j7_component_scale() {
    local side=$1
    local role=$2
    local component=$3
    local value=$4
    if [[ -n "$value" ]]; then
        echo "[WARN] $side $role J7 $component scale: $value (0 disables, 1 keeps official)"
    fi
}
log_j7_component_scale Left leader gravity "$LEFT_LEADER_J7_GRAVITY_SCALE"
log_j7_component_scale Left follower gravity "$LEFT_FOLLOWER_J7_GRAVITY_SCALE"
log_j7_component_scale Left leader Fc "$LEFT_LEADER_J7_FC_SCALE"
log_j7_component_scale Left follower Fc "$LEFT_FOLLOWER_J7_FC_SCALE"
log_j7_component_scale Left leader Fv "$LEFT_LEADER_J7_FV_SCALE"
log_j7_component_scale Left follower Fv "$LEFT_FOLLOWER_J7_FV_SCALE"
log_j7_component_scale Left leader Fo "$LEFT_LEADER_J7_FO_SCALE"
log_j7_component_scale Left follower Fo "$LEFT_FOLLOWER_J7_FO_SCALE"
log_j7_component_scale Right leader gravity "$RIGHT_LEADER_J7_GRAVITY_SCALE"
log_j7_component_scale Right follower gravity "$RIGHT_FOLLOWER_J7_GRAVITY_SCALE"
log_j7_component_scale Right leader Fc "$RIGHT_LEADER_J7_FC_SCALE"
log_j7_component_scale Right follower Fc "$RIGHT_FOLLOWER_J7_FC_SCALE"
log_j7_component_scale Right leader Fv "$RIGHT_LEADER_J7_FV_SCALE"
log_j7_component_scale Right follower Fv "$RIGHT_FOLLOWER_J7_FV_SCALE"
log_j7_component_scale Right leader Fo "$RIGHT_LEADER_J7_FO_SCALE"
log_j7_component_scale Right follower Fo "$RIGHT_FOLLOWER_J7_FO_SCALE"
log_j7_fo_setting() {
    local side=$1
    local role=$2
    local scale=$3
    local absolute=$4
    if [[ -n "$absolute" ]]; then
        echo "[WARN] $side $role J7 Fo override: $absolute Nm (official: -0.059 Nm)"
    elif [[ -n "$scale" ]]; then
        local effective
        effective=$(awk -v scale="$scale" 'BEGIN { value = -0.059 * scale; if (value == 0) value = 0; printf "%.9g", value }')
        echo "[WARN] Effective ${side,,} $role J7 Fo: $effective Nm (official -0.059 Nm * scale $scale)"
    else
        echo "[INFO] $side $role J7 Fo: official value (-0.059 Nm)"
    fi
}
log_j7_fo_setting Left leader "$LEFT_LEADER_J7_FO_SCALE" "$LEFT_LEADER_J7_FO"
log_j7_fo_setting Left follower "$LEFT_FOLLOWER_J7_FO_SCALE" "$LEFT_FOLLOWER_J7_FO"
log_j7_fo_setting Right leader "$RIGHT_LEADER_J7_FO_SCALE" "$RIGHT_LEADER_J7_FO"
log_j7_fo_setting Right follower "$RIGHT_FOLLOWER_J7_FO_SCALE" "$RIGHT_FOLLOWER_J7_FO"
if [[ "$RIGHT_LEADER_J7_KP" == "$LEFT_LEADER_J7_KP" &&
      "$RIGHT_FOLLOWER_J7_KP" == "$LEFT_FOLLOWER_J7_KP" &&
      "$RIGHT_LEADER_J7_GRAVITY_SCALE" == "$LEFT_LEADER_J7_GRAVITY_SCALE" &&
      "$RIGHT_FOLLOWER_J7_GRAVITY_SCALE" == "$LEFT_FOLLOWER_J7_GRAVITY_SCALE" &&
      "$RIGHT_LEADER_J7_FC_SCALE" == "$LEFT_LEADER_J7_FC_SCALE" &&
      "$RIGHT_FOLLOWER_J7_FC_SCALE" == "$LEFT_FOLLOWER_J7_FC_SCALE" &&
      "$RIGHT_LEADER_J7_FV_SCALE" == "$LEFT_LEADER_J7_FV_SCALE" &&
      "$RIGHT_FOLLOWER_J7_FV_SCALE" == "$LEFT_FOLLOWER_J7_FV_SCALE" &&
      "$RIGHT_LEADER_J7_FO_SCALE" == "$LEFT_LEADER_J7_FO_SCALE" &&
      "$RIGHT_FOLLOWER_J7_FO_SCALE" == "$LEFT_FOLLOWER_J7_FO_SCALE" &&
      "$RIGHT_LEADER_J7_FO" == "$LEFT_LEADER_J7_FO" &&
      "$RIGHT_FOLLOWER_J7_FO" == "$LEFT_FOLLOWER_J7_FO" ]]; then
    echo "[INFO] Right J7 settings mirror the resolved left J7 settings."
else
    echo "[WARN] Right J7 settings contain explicit differences from the left J7 settings."
fi
if [[ "$J7_TRACE_SAMPLES" != "0" ]]; then
    echo "[WARN] Bilateral J7 startup trace: samples=$J7_TRACE_SAMPLES per controller"
    echo "       host directory=$J7_TRACE_DIR"
    echo "       files=right_arm_{leader,follower}_j7_startup.csv"
    echo "             left_arm_{leader,follower}_j7_startup.csv"
elif [[ "$TELEOP_MODE" == "bilateral" ]]; then
    echo "[INFO] Bilateral J7 startup trace: disabled"
else
    echo "[INFO] Unilateral J7 startup trace: unsupported (disabled)"
fi
start_bg "openarm_teleop $TELEOP_MODE right" \
    bash -lc "cd '$OPENARM_TELEOP_REPO' && exec ${SUDO[*]} apptainer exec $J7_TRACE_APPTAINER_ARGS $STARTUP_TRAJECTORY_APPTAINER_ARGS $RIGHT_J7_APPTAINER_ARGS --env 'OPENARM_URDF_TMPDIR=/tmp/openarm_urdf_gen_right_arm_${UID}_$$' --env 'OPENARM_HOME_J1_BACK_DEG=$HOME_J1_BACK_DEG' --env 'OPENARM_HOME_J2_OUT_DEG=$HOME_J2_OUT_DEG' --env 'OPENARM_HOME_J4_RAD=$HOME_J4_RAD' --bind '$OPENARM_TELEOP_REPO':/workspace/openarm_teleop '$OPENARM_TELEOP_SIF' '$OPENARM_TELEOP_CONTAINER_LAUNCHER' right_arm '$RIGHT_LEADER_CAN' '$RIGHT_FOLLOWER_CAN'"

sleep "$START_DELAY_SEC"

start_bg "openarm_teleop $TELEOP_MODE left" \
    bash -lc "cd '$OPENARM_TELEOP_REPO' && exec ${SUDO[*]} apptainer exec $J7_TRACE_APPTAINER_ARGS $STARTUP_TRAJECTORY_APPTAINER_ARGS $LEFT_J7_APPTAINER_ARGS --env 'OPENARM_URDF_TMPDIR=/tmp/openarm_urdf_gen_left_arm_${UID}_$$' --env 'OPENARM_HOME_J1_BACK_DEG=$HOME_J1_BACK_DEG' --env 'OPENARM_HOME_J2_OUT_DEG=$HOME_J2_OUT_DEG' --env 'OPENARM_HOME_J4_RAD=$HOME_J4_RAD' --bind '$OPENARM_TELEOP_REPO':/workspace/openarm_teleop '$OPENARM_TELEOP_SIF' '$OPENARM_TELEOP_CONTAINER_LAUNCHER' left_arm '$LEFT_LEADER_CAN' '$LEFT_FOLLOWER_CAN'"

sleep "$START_DELAY_SEC"

if [[ "$TELEOP_MODE" == "bilateral" && "$STARTUP_TRAJECTORY_PROFILE" != "none" ]]; then
    wait_for_startup_trajectory_completion
fi

start_bg "dora UDP recorder" \
    bash -lc "cd '$DORA_REPO' && export NAME='$NAME' DIRECTORY='$DIRECTORY' OUTPUT_BASE_DIR='$OUTPUT_BASE_DIR' PORT='$PORT' IMAGE_WIDTH='$CAMERA_WIDTH' IMAGE_HEIGHT='$CAMERA_HEIGHT' CAMERA_FPS='$CAMERA_FPS' CAMERA_FOURCC='$CAMERA_FOURCC' JPEG_QUALITY='$CAMERA_JPEG_QUALITY'; if [[ '$DORA_RECORDER_BIND_DEV' == '1' ]]; then export DORA_OPENARM_BIND_DEV=1; else unset DORA_OPENARM_BIND_DEV; fi; if [[ '$DORA_RECORDER_WITH_SUDO' == '1' ]]; then exec ${SUDO_E[*]} ./apptainer/dora_openarm_exec.sh dora run '$DORA_DATAFLOW'; else exec ./apptainer/dora_openarm_exec.sh dora run '$DORA_DATAFLOW'; fi"

DORA_PID=${PIDS[-1]}

echo "[INFO] Batch startup complete."
echo "[INFO] Manual episode controls:"
echo "       curl -X POST http://127.0.0.1:$PORT/start"
echo "       curl -X POST http://127.0.0.1:$PORT/success"
echo "       curl -X POST http://127.0.0.1:$PORT/quit"
echo "[INFO] Waiting for dora recorder to finish. /quit will stop the batch."

set +e
wait "$DORA_PID"
DORA_STATUS=$?
set -e

echo "[INFO] Dora recorder exited with status $DORA_STATUS."
stop_children

POSTPROCESS_STATUS=0
if [[ "$DORA_STATUS" -eq 0 ]]; then
    set +e
    run_lerobot_postprocess
    POSTPROCESS_STATUS=$?
    set -e
    if [[ "$POSTPROCESS_STATUS" -ne 0 ]]; then
        echo "[ERROR] LeRobot postprocess failed with status $POSTPROCESS_STATUS." >&2
        exit "$POSTPROCESS_STATUS"
    fi
else
    echo "[WARN] Skipping LeRobot postprocess because Dora recorder failed." >&2
fi

exit "$DORA_STATUS"
