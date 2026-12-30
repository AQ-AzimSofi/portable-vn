"""Serves the phone page and connects it to the game window."""

import asyncio
import collections
import ctypes
import hmac
import json
import os
import secrets
import socket
import subprocess
import threading
import time
import traceback
from pathlib import Path

PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)
# Must run before any window call, otherwise positions are wrong on scaled displays.
ctypes.windll.user32.SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)

import qrcode
import win32api
import win32gui
from aiohttp import WSMsgType, web

import game_window
import pc_input
from capture import AudioCapture, ScreenCapture
from ruby import add_ruby, join_wrapped_lines

PORT = 47810
STATIC_DIR = Path(__file__).parent / "static"
DATA_DIR = Path(os.environ["LOCALAPPDATA"]) / "portable-vn"
TOKEN_PATH = DATA_DIR / "token.txt"
AUDIO_LOG_PATH = DATA_DIR / "phone-audio.log"

FRAME_HEADER = b"\x00\x00\x00\x00"
AUDIO_HEADER = b"\x01\x00\x00\x00"
MAX_UNACKED_FRAMES = 2
MAX_QUEUED_AUDIO_CHUNKS = 25

# Games read the mouse once per drawn frame, so hover and press must each last a few frames.
HOVER_SECS = 0.05
PRESS_SECS = 0.06

ES_CONTINUOUS = 0x80000000
ES_DISPLAY_REQUIRED = 0x00000002


def load_token():
    if TOKEN_PATH.exists():
        return TOKEN_PATH.read_text().strip()
    TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(16)
    TOKEN_PATH.write_text(token)
    return token


class Viewer:
    """One connected phone. Skips frames when the network is slow instead of falling behind."""

    def __init__(self, websocket, address):
        self.websocket = websocket
        self.address = address
        self.messages = collections.deque()
        self.audio = collections.deque(maxlen=MAX_QUEUED_AUDIO_CHUNKS)
        self.frame = None
        self.unacked_frames = 0
        self.wake = asyncio.Event()
        self.inputs = asyncio.Queue()
        self.held_since = {}

    def queue_message(self, message):
        self.messages.append(json.dumps(message))
        self.wake.set()

    def queue_frame(self, jpeg):
        self.frame = jpeg
        self.wake.set()

    def queue_audio(self, chunk):
        self.audio.append(chunk)
        self.wake.set()

    def acknowledge_frame(self):
        self.unacked_frames = max(0, self.unacked_frames - 1)
        self.wake.set()

    async def send_forever(self):
        while True:
            await self.wake.wait()
            self.wake.clear()
            while self.messages:
                await self.websocket.send_str(self.messages.popleft())
            while self.audio:
                await self.websocket.send_bytes(AUDIO_HEADER + self.audio.popleft())
            if self.frame is None or self.unacked_frames >= MAX_UNACKED_FRAMES:
                continue
            jpeg, self.frame = self.frame, None
            self.unacked_frames += 1
            await self.websocket.send_bytes(FRAME_HEADER + jpeg)


class Remote:
    def __init__(self, token):
        self.token = token
        self.viewers = set()
        self.last_frame = None
        self.state = "no_window"
        self.audio_format = None
        self.game_text = None
        self.game_text_sent_at = 0
        self.loop = None
        self.capture = ScreenCapture(
            on_frame=lambda jpeg: self.loop.call_soon_threadsafe(self.broadcast_frame, jpeg),
            on_state=lambda state: self.loop.call_soon_threadsafe(self.broadcast_state, state),
        )

    async def start(self, _app):
        self.loop = asyncio.get_running_loop()
        audio_capture = AudioCapture(
            on_audio=lambda chunk: self.loop.call_soon_threadsafe(self.broadcast_audio, chunk),
            on_format=lambda audio_format: self.loop.call_soon_threadsafe(self.broadcast_format, audio_format),
        )
        threading.Thread(target=self.run_or_exit, args=(self.capture,), daemon=True).start()
        threading.Thread(target=self.run_or_exit, args=(audio_capture,), daemon=True).start()

    def run_or_exit(self, capture):
        try:
            capture.run()
        except Exception:
            # Without capture the phone would freeze or go silent, so stop visibly instead.
            traceback.print_exc()
            os._exit(1)

    def broadcast_frame(self, jpeg):
        self.last_frame = jpeg
        for viewer in self.viewers:
            viewer.queue_frame(jpeg)

    def broadcast_audio(self, chunk):
        for viewer in self.viewers:
            viewer.queue_audio(chunk)

    def broadcast_format(self, audio_format):
        self.audio_format = audio_format
        for viewer in self.viewers:
            viewer.queue_message({"type": "audio_format", **audio_format})

    def broadcast_state(self, state):
        self.state = state
        for viewer in self.viewers:
            viewer.queue_message({"type": "state", "state": state})

    def has_valid_token(self, request):
        return hmac.compare_digest(request.query.get("token", "").encode(), self.token.encode())

    async def handle_page(self, request):
        if not self.has_valid_token(request):
            raise web.HTTPForbidden(text="Open the link printed by the server on the PC.")
        return web.FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})

    async def handle_text(self, request):
        if not self.has_valid_token(request) or request.remote != "127.0.0.1":
            raise web.HTTPForbidden()
        message = await request.json()
        # Requests can overtake each other while the game is skipping text.
        if message["sentAt"] < self.game_text_sent_at:
            return web.Response(status=204)
        self.game_text_sent_at = message["sentAt"]
        self.game_text = self.describe_text(message)
        for viewer in self.viewers:
            viewer.queue_message(self.game_text)
        return web.Response(status=204)

    def describe_text(self, message):
        if message["kind"] == "choices":
            shown = self.game_text or {"type": "text", "speaker": [], "text": []}
            return {**shown, "choices": [add_ruby(choice) for choice in message["choices"]]}
        return {
            "type": "text",
            "speaker": add_ruby(message["speaker"]),
            "text": add_ruby(join_wrapped_lines(message["text"])),
            "choices": [],
        }

    async def handle_socket(self, request):
        if not self.has_valid_token(request):
            raise web.HTTPForbidden()
        websocket = web.WebSocketResponse(heartbeat=10, compress=False)
        await websocket.prepare(request)

        viewer = Viewer(websocket, request.remote)
        if self.audio_format is not None:
            viewer.queue_message({"type": "audio_format", **self.audio_format})
        viewer.queue_message({"type": "state", "state": self.state})
        if self.game_text is not None:
            viewer.queue_message(self.game_text)
        if self.last_frame is not None and self.state == "live":
            viewer.queue_frame(self.last_frame)
        self.add_viewer(viewer)
        tasks = [
            asyncio.create_task(viewer.send_forever()),
            asyncio.create_task(self.apply_inputs(viewer)),
        ]
        try:
            async for message in websocket:
                if message.type == WSMsgType.TEXT:
                    self.receive(viewer, json.loads(message.data))
        finally:
            for task in tasks:
                task.cancel()
            self.remove_viewer(viewer)
        return websocket

    def add_viewer(self, viewer):
        self.viewers.add(viewer)
        self.capture.has_viewers.set()
        # A VN left on one page would otherwise let the monitor sleep, which stops capture.
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_DISPLAY_REQUIRED)

    def remove_viewer(self, viewer):
        self.viewers.discard(viewer)
        for kind, name in viewer.held_since:
            release = pc_input.set_button if kind == "button" else pc_input.set_key
            release(name, "up")
        if self.viewers:
            return
        self.capture.has_viewers.clear()
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)

    def receive(self, viewer, message):
        if message["type"] == "ack":
            viewer.acknowledge_frame()
            return
        if message["type"] == "audio_report":
            with AUDIO_LOG_PATH.open("a", encoding="utf-8") as log:
                log.write(f"{time.strftime('%H:%M:%S')} {viewer.address} {json.dumps(message)}\n")
            return
        if message["type"] == "list_windows":
            viewer.queue_message({"type": "windows", "windows": game_window.list_windows()})
            return
        viewer.inputs.put_nowait(message)

    async def apply_inputs(self, viewer):
        handlers = {
            "select": self.select_window,
            "focus": self.focus_window,
            "move": self.move,
            "button": self.button,
            "click": self.click,
            "scroll": self.scroll,
            "key": self.key,
            "text": self.text,
        }
        while True:
            message = await viewer.inputs.get()
            try:
                await handlers[message["type"]](viewer, message)
            except (OSError, win32gui.error, KeyError, ValueError, TypeError):
                traceback.print_exc()

    def game_accepts_input(self):
        """Input goes to whatever is in front, so never send it while another app is there."""
        hwnd = self.capture.target_hwnd
        return bool(hwnd) and win32gui.IsWindow(hwnd) and game_window.is_in_front(hwnd)

    async def select_window(self, _viewer, message):
        self.capture.target_hwnd = int(message["hwnd"])
        pc_input.bring_to_front(self.capture.target_hwnd)

    async def focus_window(self, _viewer, _message):
        if self.capture.target_hwnd:
            pc_input.bring_to_front(self.capture.target_hwnd)

    def move_to(self, message):
        region = self.capture.region
        x_ratio = min(1, max(0, float(message["x"])))
        y_ratio = min(1, max(0, float(message["y"])))
        pc_input.move_mouse(
            region.left + round(x_ratio * (region.width - 1)),
            region.top + round(y_ratio * (region.height - 1)),
        )

    async def ensure_pointer_in_game(self):
        """Clicks and scrolls land under the pointer, which may be over another window."""
        region = self.capture.region
        x, y = win32api.GetCursorPos()
        if region.left <= x < region.right and region.top <= y < region.bottom:
            return
        self.move_to({"x": 0.5, "y": 0.5})
        await asyncio.sleep(HOVER_SECS)

    async def move(self, _viewer, message):
        if self.game_accepts_input() and self.capture.region:
            self.move_to(message)

    async def button(self, viewer, message):
        self.hold_or_release(viewer, ("button", message["button"]), message["state"])

    async def click(self, viewer, message):
        if not self.game_accepts_input() or not self.capture.region:
            return
        if "x" in message:
            self.move_to(message)
            await asyncio.sleep(HOVER_SECS)
        await self.ensure_pointer_in_game()
        await self.press(viewer, ("button", message["button"]))

    async def scroll(self, _viewer, message):
        if self.game_accepts_input() and self.capture.region:
            await self.ensure_pointer_in_game()
            pc_input.scroll(int(message["notches"]))

    async def key(self, viewer, message):
        held_input = ("key", message["key"])
        if message["state"] == "press":
            await self.press(viewer, held_input)
            return
        if message["state"] == "up" and held_input in viewer.held_since:
            # A quick tap can arrive as down and up together, too short for a game to notice.
            held_secs = time.monotonic() - viewer.held_since[held_input]
            await asyncio.sleep(max(0, PRESS_SECS - held_secs))
        self.hold_or_release(viewer, held_input, message["state"])

    async def text(self, _viewer, message):
        if self.game_accepts_input():
            pc_input.type_text(message["text"])

    async def press(self, viewer, held_input):
        self.hold_or_release(viewer, held_input, "down")
        await asyncio.sleep(PRESS_SECS)
        self.hold_or_release(viewer, held_input, "up")

    def hold_or_release(self, viewer, held_input, state):
        kind, name = held_input
        apply = pc_input.set_button if kind == "button" else pc_input.set_key
        if state == "up" and held_input in viewer.held_since:
            apply(name, "up")
            del viewer.held_since[held_input]
        if state == "down" and held_input not in viewer.held_since and self.game_accepts_input():
            apply(name, "down")
            viewer.held_since[held_input] = time.monotonic()


async def revalidate_static_files(_request, response):
    # Safari would otherwise keep running an old copy of the page after an update.
    response.headers.setdefault("Cache-Control", "no-cache")


def home_network_address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        # Connecting a UDP socket sends nothing. It only picks the outgoing network.
        probe.connect(("192.0.2.1", 9))
        return probe.getsockname()[0]


def tailscale_address():
    try:
        result = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() or None


def print_link(label, address, token):
    url = f"http://{address}:{PORT}/?token={token}"
    print(f"\n{label}\n{url}")
    code = qrcode.QRCode(border=2)
    code.add_data(url)
    code.print_ascii(invert=True)


def main():
    token = load_token()
    remote = Remote(token)
    app = web.Application()
    app.router.add_get("/", remote.handle_page)
    app.router.add_get("/socket", remote.handle_socket)
    app.router.add_post("/text", remote.handle_text)
    app.router.add_static("/static", STATIC_DIR)
    app.on_startup.append(remote.start)
    app.on_response_prepare.append(revalidate_static_files)

    print_link("Same Wi-Fi as the PC:", home_network_address(), token)
    tailscale = tailscale_address()
    if tailscale:
        print_link("Anywhere, with Tailscale turned on:", tailscale, token)
    print("\nAnyone with this link can control the selected window. Press Ctrl+C to stop.", flush=True)
    web.run_app(app, host="0.0.0.0", port=PORT, print=None)


if __name__ == "__main__":
    main()
