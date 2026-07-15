# Copyright 2026 Enactic, Inc.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Receive OpenArm teleop telemetry from UDP and publish dora events."""

import argparse
import os
import socket

import dora
import pyarrow as pa


def _parse_packet(data: bytes, side: str, dof: int):
    text = data.decode("ascii", errors="strict").strip()
    if not text:
        return None
    fields = text.split(",")
    expected_len = 2 + 6 * dof
    if len(fields) != expected_len:
        raise ValueError(f"expected {expected_len} fields, got {len(fields)}")
    if fields[0] != side:
        return None

    timestamp = int(fields[1])
    values = [float(x) for x in fields[2:]]

    offset = 0
    leader_qpos = values[offset : offset + dof]
    offset += dof
    leader_qvel = values[offset : offset + dof]
    offset += dof
    leader_qtorque = values[offset : offset + dof]
    offset += dof
    follower_qpos = values[offset : offset + dof]
    offset += dof
    follower_qvel = values[offset : offset + dof]
    offset += dof
    follower_qtorque = values[offset : offset + dof]

    return {
        "timestamp": timestamp,
        "leader_qpos": leader_qpos,
        "leader_qvel": leader_qvel,
        "leader_qtorque": leader_qtorque,
        "follower_qpos": follower_qpos,
        "follower_qvel": follower_qvel,
        "follower_qtorque": follower_qtorque,
    }


def _state_struct(qpos, qvel, qtorque):
    return pa.StructArray.from_arrays(
        [
            pa.array(qpos, type=pa.float32()),
            pa.array(qvel, type=pa.float32()),
            pa.array(qtorque, type=pa.float32()),
        ],
        names=["qpos", "qvel", "qtorque"],
    )


def _telemetry_struct(packet):
    return pa.StructArray.from_arrays(
        [
            pa.array(packet["leader_qpos"], type=pa.float32()),
            pa.array(packet["leader_qvel"], type=pa.float32()),
            pa.array(packet["leader_qtorque"], type=pa.float32()),
            pa.array(packet["follower_qpos"], type=pa.float32()),
            pa.array(packet["follower_qvel"], type=pa.float32()),
            pa.array(packet["follower_qtorque"], type=pa.float32()),
        ],
        names=[
            "action_qpos",
            "action_qvel",
            "action_qtorque",
            "observation_qpos",
            "observation_qvel",
            "observation_qtorque",
        ],
    )


def main():
    parser = argparse.ArgumentParser(description="Receive OpenArm teleop UDP telemetry")
    parser.add_argument("--side", choices=["right_arm", "left_arm"], required=True)
    parser.add_argument("--host", default=os.getenv("OPENARM_TELEMETRY_BIND", "127.0.0.1"))
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--dof", type=int, default=8)
    parser.add_argument("--max-packets-per-tick", type=int, default=100)
    args = parser.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((args.host, args.port))
    sock.setblocking(False)

    node = dora.Node()
    outputs = set(node.node_config().get("outputs", []))
    send_telemetry = "telemetry" in outputs
    send_split_outputs = bool({"action", "observation"} & outputs)

    for event in node:
        if event["type"] != "INPUT":
            continue

        event_id = event["id"]
        if event_id == "command":
            command = event["value"][0].as_py()
            if command == "quit":
                break
            continue

        if event_id != "tick":
            continue

        for _ in range(args.max_packets_per_tick):
            try:
                data, _addr = sock.recvfrom(65535)
            except BlockingIOError:
                break

            try:
                packet = _parse_packet(data, args.side, args.dof)
            except Exception as exc:
                print(f"Failed to parse OpenArm telemetry UDP packet: {exc}", flush=True)
                continue

            if packet is None:
                continue

            metadata = {"timestamp": packet["timestamp"]}
            if send_telemetry:
                node.send_output("telemetry", _telemetry_struct(packet), metadata)
            if send_split_outputs:
                if "action" in outputs:
                    node.send_output(
                        "action",
                        pa.array(packet["leader_qpos"], type=pa.float32()),
                        metadata,
                    )
                if "observation" in outputs:
                    node.send_output(
                        "observation",
                        _state_struct(
                            packet["follower_qpos"],
                            packet["follower_qvel"],
                            packet["follower_qtorque"],
                        ),
                        metadata,
                    )


if __name__ == "__main__":
    main()
