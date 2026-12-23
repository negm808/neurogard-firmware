"""Run this when the ESP32-CAM is on the network:  python scripts/camera_test.py [--save out.jpg]"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2  # noqa: E402

from ai.esp32_camera import ESP32Camera  # noqa: E402
from config.camera_settings import CameraSettings  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", help="save one frame to this path")
    ap.add_argument("--frames", type=int, default=30, help="frames to read for FPS estimate")
    a = ap.parse_args()
    cam = ESP32Camera(CameraSettings.from_env())
    ok, msg = cam.test_connection()
    print(("OK: " if ok else "FAILED: ") + msg)
    if ok and cam.settings.stream_url:
        t, n = time.time(), 0
        for _ in range(a.frames):
            f = cam.read_stream_frame()
            n += f is not None
        print(f"{n}/{a.frames} frames, ~{n / (time.time() - t):.1f} fps (includes decode)")
    if ok and a.save:
        f = cam.read_snapshot() if cam.settings.snapshot_url else cam.read_stream_frame()
        cv2.imwrite(a.save, f)
        print("saved", a.save)
    cam.close()
    sys.exit(0 if ok else 1)
