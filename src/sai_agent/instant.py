"""Instant commands: no model call, ~1ms, same safety gate.

"scroll down", "next tab", "press ctrl+t", "type hello", "open notepad",
"click", "zoom in" — handled locally like Freefall's instant grammar.
Anything else goes to the planner.
"""
from __future__ import annotations

import re
from typing import Optional

from .actions import Action

_PATTERNS: list[tuple[re.Pattern, callable]] = [
    (re.compile(r"^scroll (down|up)( a little| more)?$"),
     lambda m: Action("scroll", amount=-5 if m.group(1) == "down" else 5)),
    (re.compile(r"^next tab$"), lambda m: Action("hotkey", keys=["ctrl", "tab"])),
    (re.compile(r"^previous tab$"),
     lambda m: Action("hotkey", keys=["ctrl", "shift", "tab"])),
    (re.compile(r"^zoom in$"), lambda m: Action("hotkey", keys=["ctrl", "+"])),
    (re.compile(r"^zoom out$"), lambda m: Action("hotkey", keys=["ctrl", "-"])),
    (re.compile(r"^click$"), lambda m: Action("click", x=None, y=None)),
    (re.compile(r"^press (.+)$"),
     lambda m: Action("hotkey", keys=[k.strip() for k in m.group(1).split("+")])),
    (re.compile(r"^type (.+)$", re.S), lambda m: Action("type", text=m.group(1))),
    (re.compile(r"^open (.+)$"), lambda m: Action("open_app", text=m.group(1).strip())),
    (re.compile(r"^(go to|visit) ((https?://|www\.)\S+)$"),
     lambda m: Action("open_url", text=m.group(2))),
    (re.compile(r"^copy$"), lambda m: Action("hotkey", keys=["ctrl", "c"])),
    (re.compile(r"^paste$"), lambda m: Action("hotkey", keys=["ctrl", "v"])),
    (re.compile(r"^select all$"), lambda m: Action("hotkey", keys=["ctrl", "a"])),
    (re.compile(r"^save$"), lambda m: Action("hotkey", keys=["ctrl", "s"])),
    (re.compile(r"^undo$"), lambda m: Action("hotkey", keys=["ctrl", "z"])),
    (re.compile(r"^close (window|tab)$"), lambda m: Action("hotkey", keys=["ctrl", "w"])),
]


def parse_instant(text: str) -> Optional[Action]:
    t = " ".join(text.strip().lower().rstrip(".!").split())
    for pattern, make in _PATTERNS:
        m = pattern.match(t)
        if m:
            return make(m)
    return None
