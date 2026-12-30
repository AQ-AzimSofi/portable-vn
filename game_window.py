"""Finds the game's window and the part of the screen it occupies."""

import ctypes
from dataclasses import dataclass

import win32api
import win32con
import win32gui
import win32process

DWMWA_CLOAKED = 14
MENU_POPUP_CLASS = "#32768"
SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd"}


@dataclass(frozen=True)
class Region:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self):
        return self.right - self.left

    @property
    def height(self):
        return self.bottom - self.top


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


def content_rect(hwnd):
    """The client area plus the classic menu bar, which older VNs use for save and settings."""
    left, top = win32gui.ClientToScreen(hwnd, (0, 0))
    _, _, width, height = win32gui.GetClientRect(hwnd)
    menu_height = win32api.GetSystemMetrics(win32con.SM_CYMENU) if win32gui.GetMenu(hwnd) else 0
    return (left, top - menu_height, left + width, top + height)


def popup_rects(hwnd):
    """Dialogs and menus are separate windows that can stick out of the game's own window."""
    game_process = process_id(hwnd)
    return [
        win32gui.GetWindowRect(other)
        for other in top_level_windows()
        if win32gui.IsWindowVisible(other)
        and process_id(other) == game_process
        and (
            win32gui.GetWindow(other, win32con.GW_OWNER) == hwnd
            or win32gui.GetClassName(other) == MENU_POPUP_CLASS
        )
    ]


def visible_region(hwnd):
    """Returns the region on the primary monitor, or None when nothing of it is visible."""
    rects = [content_rect(hwnd), *popup_rects(hwnd)]
    region = Region(
        max(0, min(rect[0] for rect in rects)),
        max(0, min(rect[1] for rect in rects)),
        min(win32api.GetSystemMetrics(win32con.SM_CXSCREEN), max(rect[2] for rect in rects)),
        min(win32api.GetSystemMetrics(win32con.SM_CYSCREEN), max(rect[3] for rect in rects)),
    )
    return region if region.width > 0 and region.height > 0 else None


def is_in_front(hwnd):
    foreground = win32gui.GetForegroundWindow()
    return bool(foreground) and process_id(foreground) == process_id(hwnd)
