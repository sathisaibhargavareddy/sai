import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sai_agent.actions import ActionStream, parse_actions, parse_line
from sai_agent.agent import Agent
from sai_agent.capture import FakeCapture
from sai_agent.control import DryRunExecutor, to_pixels
from sai_agent.instant import parse_instant
from sai_agent.llm import MockPlanner
from sai_agent.safety import KillSwitch, Verdict, classify
from sai_agent.settings import Settings


def test_parse_line_variants():
    a = parse_line('{"action":"click","x":500,"y":300}')
    assert (a.kind, a.x, a.y) == ("click", 500, 300)
    assert parse_line("```json") is None
    assert parse_line('sure! {"action":"type","text":"hi"} done').text == "hi"
    assert parse_line('{"action":"hotkey","keys":"ctrl+t"}').keys == ["ctrl", "t"]
    assert parse_line('{"action":"bogus"}') is None
    assert parse_line('{"action":"click","x":5000,"y":-3}').x == 1000  # clamped


def test_streaming_parser_chunk_boundaries():
    s = ActionStream()
    got = []
    for chunk in ['{"action":"cl', 'ick","x":10,"y":20}\n{"action":"done",',
                  '"text":"ok"}\n']:
        got += list(s.feed(chunk))
    got += list(s.flush())
    assert [a.kind for a in got] == ["click", "done"]


def test_instant_commands():
    assert parse_instant("scroll down").amount == -5
    assert parse_instant("next tab").keys == ["ctrl", "tab"]
    assert parse_instant("press ctrl+shift+n").keys == ["ctrl", "shift", "n"]
    assert parse_instant("open notepad").kind == "open_app"
    assert parse_instant("write an essay about cats") is None


def test_safety_gate():
    from sai_agent.actions import Action
    assert classify(Action("click", x=1, y=1)).verdict is Verdict.ALLOW
    assert classify(Action("click", x=1, y=1, text="Delete")).verdict is Verdict.CONFIRM
    assert classify(Action("hotkey", keys=["win", "r"])).verdict is Verdict.BLOCK
    assert classify(Action("open_app", text="powershell")).verdict is Verdict.CONFIRM
    assert classify(Action("type", text="my password is x")).verdict is Verdict.CONFIRM


def test_kill_switch_esc_twice():
    k = KillSwitch()
    assert not k.esc_pressed(100.0)
    assert k.esc_pressed(100.5)
    assert k.stopped


def test_coordinate_mapping():
    assert to_pixels(500, 500, 1920, 1080) == (960, 540)
    assert to_pixels(0, 0, 1920, 1080) == (0, 0)
    assert to_pixels(1000, 1000, 1920, 1080) == (1919, 1079)


def test_agent_loop_mock_llm():
    settings = Settings(model="mock")
    planner = MockPlanner([
        '{"action":"click","x":480,"y":360}\n{"action":"type","text":"hi"}\n',
        '{"action":"done","text":"finished"}\n'])
    executor = DryRunExecutor()
    agent = Agent(settings, planner, FakeCapture(), executor)
    result = agent.run("search for hi")
    assert result.status == "done"
    assert [a.kind for a in result.actions] == ["click", "type", "done"]
    assert result.timings and "first_action_ms" in result.timings[0]


def test_agent_instant_bypasses_model():
    planner = MockPlanner([])
    agent = Agent(Settings(model="mock"), planner, FakeCapture(), DryRunExecutor())
    result = agent.run("scroll down")
    assert result.status == "done" and planner.calls == []


def test_agent_confirm_gate_blocks_risky():
    settings = Settings(model="mock")
    planner = MockPlanner([
        '{"action":"click","x":500,"y":500,"text":"Delete file"}\n'
        '{"action":"done","text":"ok"}\n'])
    executor = DryRunExecutor()
    agent = Agent(settings, planner, FakeCapture(), executor,
                  confirm=lambda a, r: False)
    result = agent.run("delete it")
    assert [a.kind for a in result.actions] == ["done"]  # click was skipped


def test_settings_roundtrip(tmp_path):
    p = tmp_path / "settings.json"
    Settings(base_url="https://example.com/v1", model="free-vision",
             api_key="k").save(p)
    loaded = Settings.load(p)
    assert loaded.model == "free-vision" and loaded.configured


def test_fake_capture_frame():
    frame = FakeCapture().grab()
    assert frame.width == 1280 and frame.screen_w == 1920
    assert frame.data_uri.startswith("data:image/jpeg;base64,")
    assert len(frame.digest) == 40
