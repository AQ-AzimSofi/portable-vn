"""Captures the game's picture on a background thread."""

import threading
import time

import cv2
import dxcam
import numpy
import win32gui

import game_window

FRAME_INTERVAL_SECS = 1 / 30
MAX_FRAME_HEIGHT = 1080
JPEG_QUALITY = 82


def current_state(hwnd):
    if hwnd is None or not win32gui.IsWindow(hwnd):
        return "no_window"
    if win32gui.IsIconic(hwnd) or not game_window.is_in_front(hwnd):
        return "background"
    return "live"


def fit_height(image):
    height, width = image.shape[:2]
    if height <= MAX_FRAME_HEIGHT:
        return image
    scale = MAX_FRAME_HEIGHT / height
    return cv2.resize(image, (round(width * scale), MAX_FRAME_HEIGHT), interpolation=cv2.INTER_AREA)


class ScreenCapture:
    """Publishes a JPEG only when the picture changed. A VN is a still image most of the time."""

    def __init__(self, on_frame, on_state):
        self.on_frame = on_frame
        self.on_state = on_state
        self.target_hwnd = None
        self.region = None
        self.has_viewers = threading.Event()

    def run(self):
        camera = dxcam.create(output_color="BGR")
        screen = None
        last_image = None
        last_state = None
        while True:
            self.has_viewers.wait()
            started_at = time.perf_counter()

            grabbed = camera.grab(new_frame_only=True)
            screen = screen if grabbed is None else grabbed
            state, region = self.locate()
            if state != last_state:
                self.on_state(state)
                last_state = state

            if state == "live" and region is not None and screen is not None:
                self.region = region
                image = screen[region.top : region.bottom, region.left : region.right]
                if last_image is None or not numpy.array_equal(image, last_image):
                    last_image = image.copy()
                    self.publish(last_image)

            elapsed_secs = time.perf_counter() - started_at
            time.sleep(max(0, FRAME_INTERVAL_SECS - elapsed_secs))

    def locate(self):
        hwnd = self.target_hwnd
        try:
            state = current_state(hwnd)
            return state, game_window.visible_region(hwnd) if state == "live" else None
        except win32gui.error:
            # The game or one of its dialogs closed between two calls.
            return ("live" if hwnd and win32gui.IsWindow(hwnd) else "no_window"), None

    def publish(self, image):
        encoded_ok, jpeg = cv2.imencode(".jpg", fit_height(image), [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        if not encoded_ok:
            raise RuntimeError("JPEG encoding failed")
        self.on_frame(jpeg.tobytes())
