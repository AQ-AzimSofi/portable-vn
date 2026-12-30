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
