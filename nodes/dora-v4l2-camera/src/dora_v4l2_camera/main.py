import argparse
import os
import time

import cv2
import dora
import pyarrow as pa


def _camera_path(value):
    if isinstance(value, str) and value.isnumeric():
        return int(value)
    return value


def _open_capture(path, width, height, fps, fourcc):
    capture = cv2.VideoCapture(path, cv2.CAP_V4L2)
    if fourcc:
        capture.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fourcc))
    if width:
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    if height:
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    if fps:
        capture.set(cv2.CAP_PROP_FPS, fps)
    return capture


def _read_frame(capture, attempts, delay_sec):
    for _ in range(attempts):
        ok, frame = capture.read()
        if ok and frame is not None:
            return frame
        if delay_sec > 0:
            time.sleep(delay_sec)
    return None


def main():
    parser = argparse.ArgumentParser(description="Capture a V4L2 camera and publish Dora image events.")
    parser.add_argument("--name", default="dora-v4l2-camera")
    parser.add_argument("--path", default="/dev/video4")
    parser.add_argument("--image-width", type=int, default=640)
    parser.add_argument("--image-height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--fourcc", default="YUYV")
    parser.add_argument("--encoding", default="jpeg")
    parser.add_argument("--jpeg-quality", type=int, default=90)
    parser.add_argument("--read-attempts", type=int, default=5)
    parser.add_argument("--read-delay-sec", type=float, default=0.02)
    args = parser.parse_args()

    path = _camera_path(os.getenv("CAPTURE_PATH", args.path))
    width = int(os.getenv("IMAGE_WIDTH", args.image_width))
    height = int(os.getenv("IMAGE_HEIGHT", args.image_height))
    fps = int(os.getenv("CAMERA_FPS", args.fps))
    fourcc = os.getenv("CAMERA_FOURCC", args.fourcc)
    encoding = os.getenv("ENCODING", args.encoding)
    jpeg_quality = int(os.getenv("JPEG_QUALITY", args.jpeg_quality))

    capture = _open_capture(path, width, height, fps, fourcc)
    print(
        f"Opened V4L2 camera path={path} opened={capture.isOpened()} "
        f"size={capture.get(cv2.CAP_PROP_FRAME_WIDTH)}x{capture.get(cv2.CAP_PROP_FRAME_HEIGHT)} "
        f"fps={capture.get(cv2.CAP_PROP_FPS)} fourcc={fourcc}",
        flush=True,
    )

    pending_frame = _read_frame(capture, args.read_attempts, args.read_delay_sec)
    if pending_frame is None:
        capture.release()
        raise RuntimeError(f"cannot read frame from V4L2 camera at path {path}")

    node = dora.Node(args.name)
    pa.array([])

    for event in node:
        event_type = event["type"]
        if event_type == "STOP":
            break
        if event_type == "INPUT_CLOSED":
            if event.get("id") == "tick":
                break
            continue
        if event_type == "ERROR":
            raise RuntimeError(event["error"])
        if event_type != "INPUT" or event.get("id") != "tick":
            continue

        if pending_frame is not None:
            frame = pending_frame
            pending_frame = None
        else:
            frame = _read_frame(capture, args.read_attempts, args.read_delay_sec)
        if frame is None:
            raise RuntimeError(f"cannot read frame from V4L2 camera at path {path}")

        metadata = event["metadata"]
        metadata.pop("timestamp", None)
        metadata["primitive"] = "image"
        metadata["width"] = int(frame.shape[1])
        metadata["height"] = int(frame.shape[0])
        metadata["encoding"] = encoding

        if encoding == "rgb8":
            output = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).ravel()
        elif encoding in ["jpeg", "jpg", "jpe", "bmp", "webp", "png"]:
            params = []
            if encoding in ["jpeg", "jpg", "jpe"]:
                params = [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality]
            ok, encoded = cv2.imencode("." + encoding, frame, params)
            if not ok:
                raise RuntimeError(f"failed to encode frame as {encoding}")
            output = encoded.ravel()
        else:
            output = frame.ravel()

        node.send_output("image", pa.array(output), metadata)

    capture.release()


if __name__ == "__main__":
    main()
