"""Shared helpers for the test-suite (synthetic media only - no network, no real providers)."""
from __future__ import annotations

import math
import struct
import subprocess
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def ffmpeg_exe() -> str:
    import app
    return app.get_ffmpeg()


def make_clip(path: Path, seconds: float = 3.0, hue: int = 0, size: str = "640x360") -> Path:
    subprocess.run([ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"testsrc2=size={size}:rate=24:duration={seconds}", "-vf", f"hue=h={hue}",
                    "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def make_wav(path: Path, seconds: float, rate: int = 22050) -> Path:
    frames = int(seconds * rate)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * 220 * i / rate))) for i in range(frames)))
    return path
