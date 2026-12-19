"""Planner LLM client: any OpenAI-compatible vision endpoint, streamed.

Thin HTTP client over stdlib urllib (no vendor SDKs). Streaming SSE so
actions execute line-by-line while the model is still generating —
the core low-latency mechanism. MockPlanner powers tests/demo offline.
"""
from __future__ import annotations

import json
import urllib.request
from typing import Iterable, Iterator, Protocol

from .capture import Frame
from .settings import Settings

SYSTEM_PROMPT = """You are SAI, a desktop agent controlling a Windows PC.
You see a screenshot of the user's screen and a task. Reply ONLY with
action lines, one JSON object per line, no prose, no code fences.

Actions:
{"action":"click","x":500,"y":300}            x,y in 0..1000 of screen size
{"action":"double_click","x":..,"y":..}
{"action":"right_click","x":..,"y":..}
{"action":"drag","x":..,"y":..,"x2":..,"y2":..}
{"action":"scroll","amount":-5}               negative=down, positive=up
{"action":"type","text":"hello"}
{"action":"hotkey","keys":["ctrl","t"]}
{"action":"press","keys":["enter"]}
{"action":"open_app","text":"notepad"}
{"action":"open_url","text":"https://example.com"}
{"action":"wait","amount":1.5}
{"action":"say","text":"short message to user"}
{"action":"done","text":"what was accomplished"}
{"action":"fail","text":"why it cannot be done"}

Rules:
- Ground every click on a visible element; estimate its center in 0..1000.
- Prefer keyboard shortcuts and open_app over clicking through menus.
- Emit the next 1-3 actions only, then stop; you will get a fresh
  screenshot after they run. Never guess state you cannot see.
- If the task is complete in the screenshot, reply {"action":"done",...}.
- Never type passwords or payment details. Ask via "say" + "done" instead.
"""


class Planner(Protocol):
    def plan(self, task: str, frame: Frame,
             history: list[str]) -> Iterator[str]:
        """Yield raw text chunks (streamed)."""
        ...


class OpenAICompatiblePlanner:
    def __init__(self, settings: Settings):
        self.s = settings

    def plan(self, task: str, frame: Frame, history: list[str]) -> Iterator[str]:
        hist = "\n".join(history[-12:]) or "(none yet)"
        payload = {
            "model": self.s.model,
            "temperature": self.s.temperature,
            "stream": True,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": [
                    {"type": "text",
                     "text": f"Task: {task}\nActions already taken:\n{hist}\n"
                             f"Screenshot ({frame.width}x{frame.height} of "
                             f"{frame.screen_w}x{frame.screen_h} screen):"},
                    {"type": "image_url",
                     "image_url": {"url": frame.data_uri}},
                ]},
            ],
        }
        url = self.s.base_url.rstrip("/") + "/chat/completions"
        req = urllib.request.Request(
            url, data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {self.s.api_key}"}
                        if self.s.api_key else {}),
                     **self.s.extra_headers})
        with urllib.request.urlopen(req, timeout=120) as resp:
            for raw in resp:
                line = raw.decode("utf-8", "ignore").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    obj = json.loads(data)
                    delta = obj["choices"][0]["delta"].get("content") or ""
                except (json.JSONDecodeError, KeyError, IndexError):
                    continue
                if delta:
                    yield delta


class MockPlanner:
    """Scripted planner for tests and the offline demo. Each call pops the
    next scripted reply; chunks it to exercise the streaming parser."""

    def __init__(self, replies: Iterable[str]):
        self._replies = list(replies)
        self.calls: list[str] = []

    def plan(self, task: str, frame: Frame, history: list[str]) -> Iterator[str]:
        self.calls.append(task)
        text = self._replies.pop(0) if self._replies else \
            '{"action":"done","text":"mock finished"}\n'
        for i in range(0, len(text), 17):   # awkward chunk boundaries
            yield text[i:i + 17]
