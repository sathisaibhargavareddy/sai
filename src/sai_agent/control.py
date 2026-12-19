"""Executor: mouse/keyboard control on Windows.

Primary backend: pyautogui (SendInput under the hood). Optional fast
path: Windows UI Automation via pywinauto when installed — clicking a
named element through UIA is more reliable than coordinates and does
not need the pointer to travel. DryRunExecutor records instead of acting.
"""
from __future__ import annotations

import os
import subprocess
import time
from typing import Optional, Protocol

from .actions import Action


class Executor(Protocol):
    def execute(self, action: Action, screen_w: int, screen_h: int) -> str: ...


def to_pixels(x1000: float, y1000: float, w: int, h: int) -> tuple[int, int]:
    return round(x1000 / 1000 * (w - 1)), round(y1000 / 1000 * (h - 1))


class DryRunExecutor:
    """Records actions, touches nothing. Used by tests and Dry-run mode."""

    def __init__(self) -> None:
        self.log: list[Action] = []

    def execute(self, action: Action, screen_w: int, screen_h: int) -> str:
        self.log.append(action)
        return f"dry-run: {action.describe()}"


class PyAutoGuiExecutor:
    def __init__(self, move_duration: float = 0.12):
        import pyautogui
        pyautogui.FAILSAFE = True       # slam mouse to corner = abort
        pyautogui.PAUSE = 0.02          # minimal inter-action latency
        self._pg = pyautogui
        self.move_duration = move_duration

    def execute(self, action: Action, screen_w: int, screen_h: int) -> str:
        pg = self._pg
        k = action.kind
        if k in ("click", "double_click", "right_click", "move", "point"):
            x, y = to_pixels(action.x or 500, action.y or 500, screen_w, screen_h)
            if k == "move" or k == "point":
                pg.moveTo(x, y, duration=self.move_duration)
            elif k == "click":
                pg.click(x, y, button=action.button)
            elif k == "double_click":
                pg.doubleClick(x, y)
            else:
                pg.rightClick(x, y)
        elif k == "drag":
            x, y = to_pixels(action.x or 0, action.y or 0, screen_w, screen_h)
            x2, y2 = to_pixels(action.x2 or 0, action.y2 or 0, screen_w, screen_h)
            pg.moveTo(x, y, duration=self.move_duration)
            pg.dragTo(x2, y2, duration=0.35, button="left")
        elif k == "scroll":
            pg.scroll(int(action.amount) * 3)   # notches -> wheel clicks
        elif k == "type":
            pg.typewrite(action.text, interval=0.005) if action.text.isascii() \
                else self._type_unicode(action.text)
        elif k in ("press", "hotkey"):
            if len(action.keys) == 1:
                pg.press(action.keys[0])
            elif action.keys:
                pg.hotkey(*action.keys)
        elif k == "open_app":
            self._open_app(action.text)
        elif k == "open_url":
            self._open_url(action.text)
        elif k == "wait":
            time.sleep(min(max(action.amount, 0.1), 10))
        elif k in ("say", "done", "fail"):
            pass
        return action.describe()

    def _type_unicode(self, text: str) -> None:
        # pyautogui can't type non-ASCII; clipboard paste is the reliable path
        try:
            import pyperclip
            pyperclip.copy(text)
            self._pg.hotkey("ctrl", "v")
        except Exception:
            self._pg.typewrite(text.encode("ascii", "ignore").decode())

    @staticmethod
    def _open_app(name: str) -> None:
        if os.name == "nt":
            # Start-menu style launch via shell; falls back to PATH lookup
            try:
                os.startfile(name)  # type: ignore[attr-defined]
                return
            except OSError:
                subprocess.Popen(["cmd", "/c", "start", "", name], shell=False)
        else:
            subprocess.Popen([name])

    @staticmethod
    def _open_url(url: str) -> None:
        import webbrowser
        webbrowser.open(url)


def uia_click_by_name(name: str, timeout: float = 2.0) -> Optional[str]:
    """Windows UI Automation fast path: click a named control without
    coordinates. Returns description on success, None if unavailable."""
    if os.name != "nt":
        return None
    try:
        from pywinauto import Desktop
    except ImportError:
        return None
    try:
        win = Desktop(backend="uia").window(active_only=True)
        ctrl = win.child_window(title=name, found_index=0)
        ctrl.wait("exists enabled visible", timeout=timeout)
        ctrl.click_input()
        return f"uia click {name!r}"
    except Exception:
        return None
