"""Sends real mouse and keyboard input, so any game engine accepts it."""

import ctypes
from ctypes import wintypes

import win32api
import win32con
import win32gui

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
WHEEL_NOTCH = 120

KEYS = {
    "ctrl": win32con.VK_CONTROL,
    "backspace": win32con.VK_BACK,
    "shift": win32con.VK_SHIFT,
    "a": ord("A"),
    "z": ord("Z"),
    "x": ord("X"),
    "left": win32con.VK_LEFT,
    "right": win32con.VK_RIGHT,
    "up": win32con.VK_UP,
    "down": win32con.VK_DOWN,
}

# Without the extended flag, games that read scan codes see arrows as numpad keys.
EXTENDED_KEYS = {"left", "right", "up", "down"}

BUTTON_FLAGS = {
    ("left", "down"): win32con.MOUSEEVENTF_LEFTDOWN,
    ("left", "up"): win32con.MOUSEEVENTF_LEFTUP,
    ("right", "down"): win32con.MOUSEEVENTF_RIGHTDOWN,
    ("right", "up"): win32con.MOUSEEVENTF_RIGHTUP,
}


class MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class InputUnion(ctypes.Union):
    _fields_ = [("mouse", MouseInput), ("keyboard", KeyboardInput)]


class Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("payload", InputUnion)]


def send(event):
    if ctypes.windll.user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(Input)) != 1:
        raise ctypes.WinError()


def send_mouse(flags, dx=0, dy=0, wheel=0):
    mouse = MouseInput(dx, dy, wheel & 0xFFFFFFFF, flags, 0, 0)
    send(Input(INPUT_MOUSE, InputUnion(mouse=mouse)))


def send_key(virtual_key, scan_code, flags):
    keyboard = KeyboardInput(virtual_key, scan_code, flags, 0, 0)
    send(Input(INPUT_KEYBOARD, InputUnion(keyboard=keyboard)))


def move_mouse(x, y):
    # SendInput takes positions on the primary monitor as 0..65535, aimed at the pixel centre.
    dx = int((x + 0.5) * 65536 / win32api.GetSystemMetrics(win32con.SM_CXSCREEN))
    dy = int((y + 0.5) * 65536 / win32api.GetSystemMetrics(win32con.SM_CYSCREEN))
    send_mouse(win32con.MOUSEEVENTF_MOVE | win32con.MOUSEEVENTF_ABSOLUTE, dx, dy)


def set_button(button, state):
    send_mouse(BUTTON_FLAGS[(button, state)])


def scroll(notches):
    send_mouse(win32con.MOUSEEVENTF_WHEEL, wheel=notches * WHEEL_NOTCH)


def set_key(name, state):
    virtual_key = KEYS[name]
    release_flag = win32con.KEYEVENTF_KEYUP if state == "up" else 0
    extended_flag = win32con.KEYEVENTF_EXTENDEDKEY if name in EXTENDED_KEYS else 0
    send_key(virtual_key, win32api.MapVirtualKey(virtual_key, 0), release_flag | extended_flag)


def type_text(text):
    encoded = text.encode("utf-16-le")
    for offset in range(0, len(encoded), 2):
        code_unit = int.from_bytes(encoded[offset : offset + 2], "little")
        send_key(0, code_unit, win32con.KEYEVENTF_UNICODE)
        send_key(0, code_unit, win32con.KEYEVENTF_UNICODE | win32con.KEYEVENTF_KEYUP)


def bring_to_front(hwnd):
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    # Windows only lets the process that sent the latest input change the front window.
    send_mouse(0)
    ctypes.windll.user32.SetForegroundWindow(hwnd)
