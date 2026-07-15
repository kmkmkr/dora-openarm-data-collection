#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time

import cv2


def _read_sysfs_name(path: str) -> str:
    name = Path(path).name
    sysfs = Path('/sys/class/video4linux') / name / 'name'
    try:
        return sysfs.read_text().strip()
    except OSError:
        return ''


def _open_and_read(path: str, width: int, height: int, fps: int, fourcc: str, attempts: int, delay_sec: float):
    cap = cv2.VideoCapture(path, cv2.CAP_V4L2)
    if fourcc:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fourcc))
    if width:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    if height:
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    if fps:
        cap.set(cv2.CAP_PROP_FPS, fps)

    frame = None
    ok = False
    for _ in range(attempts):
        ok, frame = cap.read()
        if ok and frame is not None:
            break
        if delay_sec > 0:
            time.sleep(delay_sec)

    info = {
        'path': path,
        'exists': Path(path).exists(),
        'name': _read_sysfs_name(path),
        'opened': cap.isOpened(),
        'read': bool(ok and frame is not None),
        'shape': None if frame is None else tuple(frame.shape),
        'width': cap.get(cv2.CAP_PROP_FRAME_WIDTH),
        'height': cap.get(cv2.CAP_PROP_FRAME_HEIGHT),
        'fps': cap.get(cv2.CAP_PROP_FPS),
    }
    cap.release()

    shape = info['shape']
    info['usable'] = bool(
        info['opened']
        and info['read']
        and shape is not None
        and len(shape) == 3
        and shape[2] == 3
        and (not width or shape[1] == width)
        and (not height or shape[0] == height)
    )
    return info


def _video_paths(max_index: int) -> list[str]:
    paths = []
    for index in range(max_index + 1):
        path = f'/dev/video{index}'
        if Path(path).exists():
            paths.append(path)
    return paths


def _format_info(info: dict) -> str:
    return (
        f"{info['path']}: exists={info['exists']} opened={info['opened']} "
        f"read={info['read']} shape={info['shape']} "
        f"configured={info['width']}x{info['height']}@{info['fps']} name={info['name']}"
    )


def _choose_candidate(candidates: list[dict]) -> dict | None:
    if not candidates:
        return None
    # With a single D435, /dev/video4 is normally the RGB/YUYV color stream.
    # Prefer it over readable IR-like nodes such as /dev/video2.
    for candidate in candidates:
        if candidate['path'] == '/dev/video4':
            return candidate
    return candidates[0]


def main() -> int:
    parser = argparse.ArgumentParser(description='Probe a V4L2 camera path before starting data collection.')
    parser.add_argument('--path', help='Camera path to validate, e.g. /dev/video4')
    parser.add_argument('--auto', action='store_true', help='Scan /dev/video* and print the selected path')
    parser.add_argument('--print-path', action='store_true', help='Only print selected path on stdout; diagnostics go to stderr')
    parser.add_argument('--max-index', type=int, default=10)
    parser.add_argument('--width', type=int, default=640)
    parser.add_argument('--height', type=int, default=480)
    parser.add_argument('--fps', type=int, default=30)
    parser.add_argument('--fourcc', default='YUYV')
    parser.add_argument('--attempts', type=int, default=10)
    parser.add_argument('--delay-sec', type=float, default=0.05)
    args = parser.parse_args()

    diag = sys.stderr if args.print_path else sys.stdout

    if args.auto:
        infos = [
            _open_and_read(path, args.width, args.height, args.fps, args.fourcc, args.attempts, args.delay_sec)
            for path in _video_paths(args.max_index)
        ]
        candidates = [info for info in infos if info['usable']]
        selected = _choose_candidate(candidates)
        for info in infos:
            marker = 'CANDIDATE' if info['usable'] else '-'
            print(f'{marker:9} {_format_info(info)}', file=diag)
        if selected is None:
            print('No readable V4L2 color camera candidate found.', file=diag)
            return 2
        print(selected['path'])
        return 0

    if not args.path:
        print('Either --path or --auto is required.', file=sys.stderr)
        return 2

    info = _open_and_read(args.path, args.width, args.height, args.fps, args.fourcc, args.attempts, args.delay_sec)
    print(_format_info(info), file=diag)
    if info['usable']:
        if args.print_path:
            print(info['path'])
        return 0

    print(f'Camera path is not readable as {args.width}x{args.height} {args.fourcc}: {args.path}', file=diag)
    print('For Intel RealSense D435 in this setup, the color stream has usually been /dev/video4.', file=diag)
    print('Run: ./apptainer/dora_openarm_exec.sh python tools/check_realsense_video.py --max-index 10', file=diag)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
