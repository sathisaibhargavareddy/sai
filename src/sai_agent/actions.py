"""Action protocol: one JSON object per line, streamed by the planner.

Coordinates are normalized to 0..1000 on both axes (like most computer-use
models), so the same action works at any resolution / DPI scaling.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Iterator, Optional

VALID_ACTIONS = {
    "click", "double_click", "right_click", "move", "drag", "scroll",
    "type", "press", "hotkey", "open_app", "open_url", "wait",
    "say", "point", "done", "fail",
}


@dataclass
class Action:
    kind: str
    x: Optional[float] = None          # 0..1000
    y: Optional[float] = None
    x2: Optional[float] = None
    y2: Optional[float] = None
    text: str = ""
    keys: list[str] = field(default_factory=list)
    amount: float = 0.0                # scroll notches / wait seconds
    button: str = "left"
    raw: str = ""

    def describe(self) -> str:
        if self.kind in ("click", "double_click", "right_click", "move", "point"):
            return f"{self.kind} @ ({self.x:.0f}, {self.y:.0f})" if self.x is not None else self.kind
        if self.kind == "type":
            return f"type {self.text!r}"
        if self.kind in ("press", "hotkey"):
            return f"{self.kind} {'+'.join(self.keys)}"
        if self.kind == "scroll":
            return f"scroll {self.amount:+.0f}"
        if self.kind in ("open_app", "open_url", "say", "done", "fail"):
            return f"{self.kind}: {self.text}"
        if self.kind == "wait":
            return f"wait {self.amount:.1f}s"
        if self.kind == "drag":
            return f"drag ({self.x:.0f},{self.y:.0f}) -> ({self.x2:.0f},{self.y2:.0f})"
        return self.kind


def _clamp(v: Any) -> Optional[float]:
    try:
        return max(0.0, min(1000.0, float(v)))
    except (TypeError, ValueError):
        return None


def parse_action(obj: dict[str, Any], raw: str = "") -> Optional[Action]:
    kind = str(obj.get("action", "")).strip().lower().replace(" ", "_")
    aliases = {"doubleclick": "double_click", "rightclick": "right_click",
               "key": "press", "keypress": "press", "open": "open_app",
               "finish": "done", "complete": "done", "answer": "say"}
    kind = aliases.get(kind, kind)
    if kind not in VALID_ACTIONS:
        return None
    keys = obj.get("keys") or obj.get("key") or []
    if isinstance(keys, str):
        keys = [k.strip() for k in re.split(r"[+ ]", keys) if k.strip()]
    return Action(
        kind=kind,
        x=_clamp(obj.get("x")), y=_clamp(obj.get("y")),
        x2=_clamp(obj.get("x2")), y2=_clamp(obj.get("y2")),
        text=str(obj.get("text") or obj.get("app") or obj.get("url")
                 or obj.get("message") or obj.get("reason") or ""),
        keys=[str(k).lower() for k in keys],
        amount=float(obj.get("amount") or obj.get("seconds") or 0),
        button=str(obj.get("button") or "left").lower(),
        raw=raw,
    )


_JSON_RE = re.compile(r"\{.*\}", re.S)


def parse_line(line: str) -> Optional[Action]:
    """Parse one planner line; tolerates code fences and prose around JSON."""
    line = line.strip().strip("`")
    if not line:
        return None
    m = _JSON_RE.search(line)
    if not m:
        return None
    try:
        return parse_action(json.loads(m.group(0)), raw=line)
    except (json.JSONDecodeError, ValueError):
        return None


class ActionStream:
    """Incrementally parse streamed planner text, yielding actions as soon
    as each line completes — this is the main latency trick: the first
    click happens while the model is still writing step two."""

    def __init__(self) -> None:
        self._buf = ""

    def feed(self, chunk: str) -> Iterator[Action]:
        self._buf += chunk
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            act = parse_line(line)
            if act:
                yield act

    def flush(self) -> Iterator[Action]:
        act = parse_line(self._buf)
        self._buf = ""
        if act:
            yield act


def parse_actions(text: str) -> list[Action]:
    stream = ActionStream()
    return list(stream.feed(text)) + list(stream.flush())
