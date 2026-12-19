# Sai

**Talk or type. Sai sees your Windows screen and does it — clicks, types,
scrolls, switches apps — with any model you choose, including free ones.**

Sai is a Windows desktop agent in the spirit of OpenAI's **Skydive**
(macOS-only, ChatGPT Pro) and the viral open-source **Freefall AI**
(github.com/walidboulanouar/freefall, MIT). Skydive and Freefall are
Mac-first; most people are on Windows. Sai is built Windows-first:
low latency, responsive modern UI, bring your own (free) LLM API.

> Status: v1.0 — full source, tested core loop. Needs a real Windows
> machine run-through for input injection/DPI quirks (see Known limits).

## Why it's fast

- **Instant commands, no model** — "scroll down", "next tab",
  "press ctrl+t", "type hello", "open notepad" run locally in ~1 ms.
- **Streamed actions** — the planner writes one JSON action per line and
  each line executes the moment it completes, while the model is still
  writing the next step. No waiting for the full reply.
- **Change-gated frames** — screenshots are downscaled to 1280 px,
  JPEG-encoded, and unchanged screens skip the model round-trip.
- **One round-trip per 1–3 actions**, then a fresh frame verifies.
- **UI Automation fast path** (optional, pywinauto) for named controls.

## Modes

| Mode | Behavior |
|---|---|
| **Drive** | Real mouse/keyboard. You watch it work; Stop/Esc-Esc kills it. |
| **Dry-run** | Plans and logs every action, clicks nothing. |
| **Guide** | Points and explains, never acts. |

**Safety gate:** ordinary navigation runs freely; Sai pauses for your
confirmation before sending, deleting, paying, typing credentials, or
opening terminals. The Run dialog is hard-blocked. **Esc twice** or the
Stop button halts everything; pyautogui failsafe (mouse to corner) too.

## Quick start (Windows)

```bat
run.bat
```

That creates a venv, installs deps, and opens Sai. Then:

1. Click **⚙ LLM Settings**.
2. Paste your LLM API: **Base URL** (any OpenAI-compatible endpoint),
   **Model** (must support vision/images), **API key**.
3. Type a task, hit **Run**. Try `open notepad` first (instant, no model),
   then something visual like `open the calculator and compute 45*12`.

No key yet? `run.bat --demo` runs an offline simulated-screen demo.

### Plug in a free LLM API

Any OpenAI-compatible chat-completions endpoint with a vision model works:

| Provider | Base URL | Notes |
|---|---|---|
| OpenRouter | `https://openrouter.ai/api/v1` | many `:free` vision models |
| Google Gemini | `https://generativelanguage.googleapis.com/v1beta/openai/` | free tier |
| Groq | `https://api.groq.com/openai/v1` | fast, free tier |
| Ollama (local) | `http://localhost:11434/v1` | fully offline, no key |
| LM Studio / vLLM | `http://localhost:1234/v1` | local |

Or set env vars instead of the dialog:
`SAI_LLM_BASE_URL`, `SAI_LLM_MODEL`, `SAI_LLM_API_KEY`.
Settings persist in `%APPDATA%\SAIAgent\settings.json` (key stored locally,
never logged or sent anywhere except your chosen endpoint).

CLI: `python -m sai_agent --task "open notepad"` (`--dry-run` to preview).

## Build a single .exe

On Windows (PowerShell):

```powershell
.\build\build_windows.ps1
```

Produces `dist\Sai.exe` via PyInstaller — no Python needed to run it.
Unsigned, so SmartScreen will warn on first launch ("More info → Run anyway").

## Architecture

```
src/sai_agent/
  app.py       PySide6 UI: chat/log, modes, settings, companion overlay, Stop
  agent.py     loop: capture → streamed plan → safety gate → execute → verify
  llm.py       OpenAI-compatible streaming vision client (+ mock for tests)
  actions.py   one-JSON-per-line action protocol, incremental stream parser
  capture.py   mss capture, downscale/JPEG, change-hash frame gating
  control.py   pyautogui executor, dry-run executor, UIA fast path
  safety.py    confirmation gate, blocked actions, Esc-Esc kill switch
  instant.py   local command grammar (no model call)
  settings.py  pluggable endpoint/model/key, env overrides
tests/         pytest suite (mock LLM, fake screen — runs anywhere)
```

Stack choice: Python + PySide6. One codebase runs the brain and UI,
packages to a single Windows exe with PyInstaller, and keeps the model
layer a thin HTTP client (no vendor SDKs) so any free API plugs in.
Electron/Tauri were rejected: heavier install, and the agent loop is
Python-native (mss/pyautogui/UIA).

## References & attribution

- **Skydive** (OpenAI, Dec 2026) — behavior/UX/latency reference from
  public sources: continuous screen awareness, voice/text control,
  on-screen companion, pause-before-send/delete, instant interrupt.
  Closed source; no code or assets used. Sai is not affiliated with OpenAI.
- **Freefall AI** (github.com/walidboulanouar/freefall, MIT License,
  ~31k stars) — open-source architecture reference: streamed
  one-command-per-line planner, safety gate, Dry-run/Background/Drive/
  Guide modes, change-gated downscaled frames, any-model config.
  Sai is an original clean-room Windows implementation; no Freefall
  code is copied. Note upstream v0.3.0 already ships an unsigned
  Windows *preview* — Sai is a Windows-first build with its own UI,
  safety model, and free-API-first setup.
- Sai itself is MIT licensed (see LICENSE).

## Known limits (verify on a real Windows laptop)

- Input injection, DPI scaling, multi-monitor, and UIA behavior can only
  be fully verified on Windows; core loop/parser/safety are unit-tested.
- No continuous video stream (Skydive streams live video); Sai uses
  fast change-gated frames — near-live, far cheaper on free APIs.
- Voice input not yet wired (text + instant commands today); push-to-talk
  via a Whisper endpoint is the planned addition.
- Model quality = grounding quality. Weak free vision models will
  misclick; Dry-run first on new tasks.
- Screenshots go to whichever LLM endpoint you configure. Use a local
  model (Ollama) if the screen is sensitive.

## Development

```bash
python -m venv .venv && .venv/bin/pip install PySide6 mss pyautogui pytest
.venv/bin/python -m pytest tests/ -q
PYTHONPATH=src .venv/bin/python -m sai_agent --demo --task "search for hi"
```
