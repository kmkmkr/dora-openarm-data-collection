#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="${DORA_OPENARM_DATA_COLLECTION_DIR:-$(pwd)}"
VENV="${DORA_OPENARM_VENV:-${REPO_ROOT}/.venv}"

if [ "$#" -eq 0 ]; then
    DATAFLOWS=(dataflow_dummy.yaml)
else
    DATAFLOWS=("$@")
fi

cd "${REPO_ROOT}"

if [ ! -x "${VENV}/bin/python" ]; then
    python3 -m venv "${VENV}"
fi

# shellcheck source=/dev/null
. "${VENV}/bin/activate"

python -m pip install --upgrade pip setuptools wheel
python -m pip install \
    "dora-rs-cli==0.5.0" \
    "dora-rs==0.5.0" \
    "fastapi[standard]" \
    "numpy" \
    "opencv-python-headless" \
    "opencv-video-capture" \
    "pyarrow" \
    "pyyaml>=6.0" \
    "uvicorn"


if [ "${DORA_OPENARM_SKIP_DORA_BUILD:-0}" != "1" ]; then
    for dataflow in "${DATAFLOWS[@]}"; do
        dora build "${dataflow}"
    done
fi

python - <<'EOF'
import importlib.metadata as md

packages = ["dora-rs", "dora-rs-cli", "pyarrow", "pyyaml"]
for package in packages:
    print(f"{package}: {md.version(package)}")
EOF
