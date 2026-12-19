"""CLI entry: sai-agent [--demo] [--dry-run] [--task "..."]"""
from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sai-agent",
                                     description="Sai for Windows")
    parser.add_argument("--demo", action="store_true",
                        help="offline demo: simulated screen + mock model")
    parser.add_argument("--task", help="run one task headlessly and exit")
    parser.add_argument("--dry-run", action="store_true",
                        help="plan and log actions, click nothing")
    args = parser.parse_args(argv)

    if args.task or args.demo and args.task:
        from .agent import Agent
        from .capture import FakeCapture, MssCapture
        from .control import DryRunExecutor, PyAutoGuiExecutor
        from .llm import MockPlanner, OpenAICompatiblePlanner
        from .settings import Settings

        settings = Settings.load()
        if args.dry_run:
            settings.mode = "dry-run"
        if args.demo:
            planner = MockPlanner([
                '{"action":"click","x":480,"y":360}\n'
                '{"action":"type","text":"hello from SAI"}\n',
                '{"action":"click","x":500,"y":630}\n'
                '{"action":"done","text":"Demo task complete"}\n'])
            capture, executor = FakeCapture(), DryRunExecutor()
        else:
            if not settings.configured:
                print("LLM not configured. Set SAI_LLM_BASE_URL / "
                      "SAI_LLM_MODEL / SAI_LLM_API_KEY or use the UI settings.")
                return 2
            planner = OpenAICompatiblePlanner(settings)
            capture = MssCapture(settings.screenshot_width, settings.jpeg_quality)
            executor = DryRunExecutor() if settings.mode == "dry-run" \
                else PyAutoGuiExecutor()
        agent = Agent(settings, planner, capture, executor,
                      on_event=lambda k, m: print(f"[{k}] {m}"))
        result = agent.run(args.task)
        print(f"status={result.status} steps={result.steps} "
              f"actions={len(result.actions)} {result.message}")
        for t in result.timings:
            print(f"  step {t['step']}: capture {t['capture_ms']}ms, "
                  f"first action {t['first_action_ms']}ms, plan {t['plan_ms']}ms")
        return 0 if result.status == "done" else 1

    from .app import main as ui_main
    return ui_main(["--demo"] if args.demo else [])


if __name__ == "__main__":
    sys.exit(main())
