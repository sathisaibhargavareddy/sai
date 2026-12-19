"""Settings: pluggable OpenAI-compatible LLM endpoint.

Bhargav is testing a free LLM API — nothing is hardcoded. Point
base_url/model/api_key at any OpenAI-compatible vision endpoint
(OpenRouter, Gemini OpenAI-compat, Groq, Ollama, LM Studio, vLLM, ...)
via the Settings dialog, settings.json, or SAI_LLM_* env vars.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path


def config_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home()))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "SAIAgent"


@dataclass
class Settings:
    base_url: str = "https://openrouter.ai/api/v1"   # any OpenAI-compatible API
    model: str = ""                                  # e.g. a free vision model id
    api_key: str = ""
    mode: str = "drive"                              # dry-run | drive | guide
    max_steps: int = 25
    screenshot_width: int = 1280                     # downscale target (latency)
    jpeg_quality: int = 70
    confirm_risky: bool = True
    stream_actions: bool = True                      # execute lines as they stream
    temperature: float = 0.1
    extra_headers: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or (config_dir() / "settings.json")
        data = {}
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                data = {}
        known = {f for f in cls.__dataclass_fields__}
        s = cls(**{k: v for k, v in data.items() if k in known})
        # Env overrides (never persisted back unless user saves in UI)
        s.base_url = os.environ.get("SAI_LLM_BASE_URL", s.base_url)
        s.model = os.environ.get("SAI_LLM_MODEL", s.model)
        s.api_key = os.environ.get("SAI_LLM_API_KEY", s.api_key)
        return s

    def save(self, path: Path | None = None) -> Path:
        path = path or (config_dir() / "settings.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        return path

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.model)
