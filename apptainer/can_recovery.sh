#!/usr/bin/env bash

set -Eeuo pipefail

BITRATE=1000000
DBITRATE=5000000

for iface in can{0..3}; do
    echo "=== ${iface} を設定します ==="

    # インターフェースが存在するか確認
    if ! ip link show "${iface}" > /dev/null 2>&1; then
        echo "警告: ${iface} が存在しないためスキップします"
        continue
    fi

    ip link set "${iface}" down
    ip link set "${iface}" type can \
        bitrate "${BITRATE}" \
        dbitrate "${DBITRATE}" \
        fd on
    ip link set "${iface}" up

    echo "${iface} の設定が完了しました"
    ip -details link show "${iface}"
    echo
done