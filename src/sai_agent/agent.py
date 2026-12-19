"""Agent loop: capture -> plan (streamed) -> safety gate -> execute -> repeat.

Low-latency choices:
- instant commands bypass the model entirely
- actions execute as each streamed line completes, not after full reply
- screenshots downscaled/JPEG; unchanged frames skip the model call
- one round-trip per 1-3 actions, fresh frame verifies outcome
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from .actions import Action, ActionStream
from .capture import Capture, Frame
from .control import Executor
from .instant import parse_instant
from .llm import Planner
from .safety import KillSwitch, Verdict, classify
from .settings import Settings

# confirm(action, reason) -> True to proceed
ConfirmFn = Callable[[Action, str], bool]
EventFn = Callable[[str, str], None]     # (kind, message)


@dataclass
class RunResult:
    status: str                # done | fail | stopped | max_steps | blocked
    message: str = ""
    actions: list[Action] = field(default_factory=list)
    steps: int = 0
    timings: list[dict] = field(default_factory=list)


class Agent:
    def __init__(self, settings: Settings, planner: Planner,
                 capture: Capture, executor: Executor,
                 confirm: Optional[ConfirmFn] = None,
                 on_event: Optional[EventFn] = None,
                 kill: Optional[KillSwitch] = None):
        self.s = settings
        self.planner = planner
        self.capture = capture
        self.executor = executor
        self.confirm = confirm or (lambda a, r: False)
        self.on_event = on_event or (lambda k, m: None)
        self.kill = kill or KillSwitch()

    def _emit(self, kind: str, msg: str) -> None:
        self.on_event(kind, msg)

    def _run_action(self, action: Action, frame: Frame,
                    result: RunResult) -> Optional[str]:
        """Gate + execute one action. Returns terminal status or None."""
        if self.kill.stopped:
            return "stopped"
        gate = classify(action)
        if gate.verdict is Verdict.BLOCK:
            self._emit("blocked", f"Blocked: {action.describe()} ({gate.reason})")
            return "blocked"
        if gate.verdict is Verdict.CONFIRM and self.s.confirm_risky:
            self._emit("confirm", f"Confirm: {action.describe()} ({gate.reason})")
            if not self.confirm(action, gate.reason):
                self._emit("info", "Skipped by user")
                return None
        if self.s.mode == "guide" and action.kind not in (
                "say", "point", "move", "done", "fail", "wait"):
            self._emit("guide", f"Would {action.describe()}")
            result.actions.append(action)
            return None
        out = self.executor.execute(action, frame.screen_w, frame.screen_h)
        result.actions.append(action)
        self._emit("action", out)
        if action.kind == "say":
            self._emit("say", action.text)
        if action.kind == "done":
            result.message = action.text
            return "done"
        if action.kind == "fail":
            result.message = action.text
            return "fail"
        return None

    def run(self, task: str) -> RunResult:
        self.kill.reset()
        result = RunResult(status="max_steps")
        history: list[str] = []

        instant = parse_instant(task)
        if instant is not None:
            frame = self.capture.grab()
            status = self._run_action(instant, frame, result)
            result.status = status or "done"
            result.steps = 1
            return result

        last_digest = ""
        for step in range(1, self.s.max_steps + 1):
            if self.kill.stopped:
                result.status = "stopped"
                break
            result.steps = step
            t0 = time.perf_counter()
            frame = self.capture.grab()
            t_capture = time.perf_counter() - t0
            if frame.digest == last_digest and step > 1:
                time.sleep(0.4)          # screen unchanged; wait, re-check
                frame = self.capture.grab()
            last_digest = frame.digest

            stream = ActionStream()
            t_plan0 = time.perf_counter()
            first_action_at: Optional[float] = None
            terminal: Optional[str] = None
            try:
                for chunk in self.planner.plan(task, frame, history):
                    if self.kill.stopped:
                        terminal = "stopped"
                        break
                    for action in stream.feed(chunk):
                        if first_action_at is None:
                            first_action_at = time.perf_counter() - t_plan0
                        terminal = self._run_action(action, frame, result)
                        history.append(action.describe())
                        if terminal:
                            break
                    if terminal:
                        break
                if not terminal:
                    for action in stream.flush():
                        terminal = self._run_action(action, frame, result)
                        history.append(action.describe())
                        if terminal:
                            break
            except Exception as exc:     # network/model errors surface, not crash
                result.status = "fail"
                result.message = f"Planner error: {exc}"
                self._emit("error", result.message)
                return result

            result.timings.append({
                "step": step,
                "capture_ms": round(t_capture * 1000),
                "first_action_ms": round((first_action_at or 0) * 1000),
                "plan_ms": round((time.perf_counter() - t_plan0) * 1000),
            })
            if terminal:
                result.status = terminal
                break
            time.sleep(0.25)             # let UI settle before next frame
        self._emit("status", f"{result.status}: {result.message}".strip(": "))
        return result
