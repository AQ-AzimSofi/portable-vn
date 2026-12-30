"""Serves the phone page and connects it to the game window."""

import asyncio
import collections
import ctypes
import hmac
import json
import os
import secrets
import socket
import threading
import time
import traceback
from pathlib import Path

PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)
# Must run before any window call, otherwise positions are wrong on scaled displays.
ctypes.windll.user32.SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)

import qrcode
import win32gui
from aiohttp import WSMsgType, web

import game_window
import pc_input
from capture import ScreenCapture

PORT = 47810
STATIC_DIR = Path(__file__).parent / "static"
DATA_DIR = Path(os.environ["LOCALAPPDATA"]) / "portable-vn"
TOKEN_PATH = DATA_DIR / "token.txt"

FRAME_HEADER = b"\x00\x00\x00\x00"
MAX_UNACKED_FRAMES = 2


def load_token():
    if TOKEN_PATH.exists():
        return TOKEN_PATH.read_text().strip()
    TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(16)
    TOKEN_PATH.write_text(token)
    return token


class Viewer:
    """One connected phone. Skips frames when the network is slow instead of falling behind."""

    def __init__(self, websocket):
        self.websocket = websocket
        self.messages = collections.deque()
        self.frame = None
        self.unacked_frames = 0
        self.wake = asyncio.Event()
        self.inputs = asyncio.Queue()

    def queue_message(self, message):
        self.messages.append(json.dumps(message))
        self.wake.set()

    def queue_frame(self, jpeg):
        self.frame = jpeg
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
            if self.frame is None or self.unacked_frames >= MAX_UNACKED_FRAMES:
                continue
            jpeg, self.frame = self.frame, None
            self.unacked_frames += 1
            await self.websocket.send_bytes(FRAME_HEADER + jpeg)
