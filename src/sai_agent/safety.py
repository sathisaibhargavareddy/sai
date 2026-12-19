"""Safety gate: every action passes here before the executor sees it.

Mirrors Skydive/Freefall behavior: act freely for ordinary navigation,
pause for confirmation before sending, deleting, paying, or entering
credentials; hard-block a small set of destructive system actions.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from .actions import Action


class Verdict(Enum):
    ALLOW = "allow"
    CONFIRM = "confirm"
    BLOCK = "block"


@dataclass
class GateResult:
    verdict: Verdict
    reason: str = ""


_RISKY_TEXT = re.compile(
    r"\b(delete|remove|erase|format|send|submit|pay|purchase|buy|checkout|"
    r"transfer|password|otp|pin|cvv|card number|uninstall|factory reset|"
    r"empty (the )?recycle|permanently)\b", re.I)
_RISKY_KEYS = {("alt", "f4"), ("ctrl", "shift", "delete")}
_BLOCKED_HOTKEYS = {("win", "r")}  # Run dialog -> arbitrary command entry
_TERMINAL_APPS = {"cmd", "command prompt", "powershell", "windows terminal",
                  "terminal", "regedit", "registry editor"}


def classify(action: Action, context_text: str = "") -> GateResult:
    """context_text: planner's stated intent / target label, if any."""
    hay = f"{action.text} {context_text}"
    if action.kind in ("hotkey", "press"):
        combo = tuple(action.keys)
        if combo in _BLOCKED_HOTKEYS:
            return GateResult(Verdict.BLOCK, "Run dialog is blocked")
        if combo in _RISKY_KEYS or combo == ("delete",):
            return GateResult(Verdict.CONFIRM, "destructive key")
    if action.kind == "open_app" and action.text.strip().lower() in _TERMINAL_APPS:
        return GateResult(Verdict.CONFIRM, "opening a terminal/registry tool")
    if action.kind == "type" and _RISKY_TEXT.search(action.text):
        return GateResult(Verdict.CONFIRM, "typing sensitive/destructive text")
    if action.kind in ("click", "double_click", "right_click") and _RISKY_TEXT.search(hay):
        return GateResult(Verdict.CONFIRM, "click target looks like send/delete/pay")
    if action.kind == "open_url" and re.search(r"(pay|checkout|bank|wallet)", action.text, re.I):
        return GateResult(Verdict.CONFIRM, "payment/banking page")
    return GateResult(Verdict.ALLOW)


class KillSwitch:
    """Esc twice within a second stops everything (Freefall/Skydive parity),
    plus a programmatic stop flag the UI and hotkey listener share."""

    def __init__(self, window_s: float = 1.0) -> None:
        import threading
        self._stop = threading.Event()
        self._last_esc = 0.0
        self._window = window_s

    def stop(self) -> None:
        self._stop.set()

    def reset(self) -> None:
        self._stop.clear()
        self._last_esc = 0.0

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    def esc_pressed(self, now: float) -> bool:
        if now - self._last_esc <= self._window:
            self.stop()
            return True
        self._last_esc = now
        return False
