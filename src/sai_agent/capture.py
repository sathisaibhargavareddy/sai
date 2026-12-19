"""Screen capture: fast, downscaled, change-gated frames.

Latency design (Skydive/Freefall parity): capture with mss (DXGI on
Windows), downscale to ~1280px wide, JPEG-encode, and skip frames whose
perceptual hash is unchanged so we never pay a model round-trip for a
static screen.
"""
from __future__ import annotations

import base64
import hashlib
import io
from dataclasses import dataclass
from typing import Optional, Protocol


@dataclass
class Frame:
    jpeg_b64: str
    width: int
    height: int          # dimensions of the *sent* image
    screen_w: int
    screen_h: int        # real desktop pixels (for coordinate mapping)
    digest: str

    @property
    def data_uri(self) -> str:
        return f"data:image/jpeg;base64,{self.jpeg_b64}"


class Capture(Protocol):
    def grab(self) -> Frame: ...
    def screen_size(self) -> tuple[int, int]: ...


def encode_frame(img, screen_w: int, screen_h: int,
                 target_width: int = 1280, quality: int = 70) -> Frame:
    """img: PIL.Image. Downscale + JPEG + hash."""
    if img.width > target_width:
        h = round(img.height * target_width / img.width)
        img = img.resize((target_width, h))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=quality)
    raw = buf.getvalue()
    # Cheap change hash on a tiny grayscale thumbnail
    thumb = img.convert("L").resize((32, 18))
    digest = hashlib.sha1(thumb.tobytes()).hexdigest()
    return Frame(base64.b64encode(raw).decode(), img.width, img.height,
                 screen_w, screen_h, digest)


class MssCapture:
    """Real desktop capture via mss (Windows DXGI / X11 / macOS)."""

    def __init__(self, target_width: int = 1280, quality: int = 70, monitor: int = 1):
        self.target_width = target_width
        self.quality = quality
        self.monitor = monitor
        self._sct = None

    def _ensure(self):
        if self._sct is None:
            import mss
            self._sct = mss.mss()
        return self._sct

    def screen_size(self) -> tuple[int, int]:
        mon = self._ensure().monitors[self.monitor]
        return mon["width"], mon["height"]

    def grab(self) -> Frame:
        from PIL import Image
        sct = self._ensure()
        mon = sct.monitors[self.monitor]
        shot = sct.grab(mon)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        return encode_frame(img, mon["width"], mon["height"],
                            self.target_width, self.quality)


class FakeCapture:
    """Simulated desktop for tests and the offline demo (no display needed).
    Draws a simple fake window with a button so the loop is exercisable."""

    def __init__(self, w: int = 1920, h: int = 1080, target_width: int = 1280):
        self.w, self.h, self.target_width = w, h, target_width
        self.clicks: list[tuple[int, int]] = []
        self.typed = ""

    def screen_size(self) -> tuple[int, int]:
        return self.w, self.h

    def grab(self) -> Frame:
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (self.w, self.h), (24, 26, 34))
        d = ImageDraw.Draw(img)
        d.rectangle([560, 240, 1360, 840], fill=(38, 41, 54))
        d.rectangle([860, 640, 1060, 720], fill=(64, 140, 255))
        d.text((900, 672), "Search", fill="white")
        d.rectangle([660, 340, 1260, 400], fill=(255, 255, 255))
        if self.typed:
            d.text((680, 360), self.typed, fill="black")
        d.text((660, 280), "SAI Demo App", fill="white")
        return encode_frame(img, self.w, self.h, self.target_width)
