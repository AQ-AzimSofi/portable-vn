"""Finds the game's window and the part of the screen it occupies."""

import ctypes

import win32gui
import win32process

DWMWA_CLOAKED = 14
SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd"}


def process_id(hwnd):
    return win32process.GetWindowThreadProcessId(hwnd)[1]


def is_cloaked(hwnd):
    cloaked = ctypes.c_int(0)
    ctypes.windll.dwmapi.DwmGetWindowAttribute(
        hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
    )
    return cloaked.value != 0


def top_level_windows():
    handles = []
    win32gui.EnumWindows(lambda hwnd, _: handles.append(hwnd), None)
    return handles


def list_windows():
    return [
        {"hwnd": hwnd, "title": win32gui.GetWindowText(hwnd)}
        for hwnd in top_level_windows()
        if win32gui.IsWindowVisible(hwnd)
        and win32gui.GetWindowText(hwnd)
        and win32gui.GetClassName(hwnd) not in SHELL_CLASSES
        and not is_cloaked(hwnd)
    ]
