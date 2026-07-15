#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
from pathlib import Path

import cv2


def read_sysfs_name(index: int) -> str:
    name_path = Path(f"/sys/class/video4linux/video{index}/name")
    try:
        return name_path.read_text().strip()
    except OSError:
        return ""


def list_by_id_links() -> None:
    by_id = Path("/dev/v4l/by-id")
    if not by_id.exists():
        print("/dev/v4l/by-id: not found")
        return

    print("/dev/v4l/by-id:")
    for link in sorted(by_id.iterdir()):
        try:
            target = os.path.realpath(link)
        except OSError:
            target = "unresolved"
        print(f"  {link.name} -> {target}")


def check_device(index: int, width: int, height: int) -> bool:
    path = f"/dev/video{index}"
    exists = Path(path).exists()
    name = read_sysfs_name(index)

    cap = cv2.VideoCapture(path, cv2.CAP_V4L2)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"YUYV"))
    if width:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    if height:
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    cap.set(cv2.CAP_PROP_FPS, 30)

    ok = False
    frame = None
    for _ in range(5):
        ok, frame = cap.read()
        if ok:
            break
    opened = cap.isOpened()
    shape = None if frame is None else tuple(frame.shape)
    cap.release()

    is_color = bool(ok and frame is not None and len(frame.shape) == 3 and frame.shape[2] == 3)
    marker = "CANDIDATE" if is_color else "-"
    print(
        f"{marker:9} {path}: exists={exists} opened={opened} "
        f"read={ok} shape={shape} name={name}"
    )
    return is_color


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-index", type=int, default=10)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    args = parser.parse_args()

    list_by_id_links()
    print()
    print(f"Checking /dev/video0..{args.max_index} at {args.width}x{args.height}")

    candidates = []
    for index in range(args.max_index + 1):
        if check_device(index, args.width, args.height):
            candidates.append(f"/dev/video{index}")

    print()
    if candidates:
        print("OpenCV-readable candidates:")
        for path in candidates:
            print(f"  {path}")
        recommended = "/dev/video4" if "/dev/video4" in candidates else candidates[0]
        print(f"Recommended CAMERA_PATH={recommended}")
        if "/dev/video2" in candidates and "/dev/video4" in candidates:
            print("Note: /dev/video2 is usually an IR stream on D435; /dev/video4 is the color stream.")
    else:
        print("No OpenCV-readable color camera was found.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
