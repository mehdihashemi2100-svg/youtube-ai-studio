"""Separate-process Kokoro TTS worker for the YouTube AI Studio GUI.

The ONNX model and eSpeak/phonemizer stack stay out of the main process. One
worker loads the model once and synthesizes all scene narration in the batch.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
import wave
from pathlib import Path

# Keep the int8 model usable on the user's older low-memory PCs.
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OMP_WAIT_POLICY", "PASSIVE")
os.environ.setdefault("OMP_DYNAMIC", "TRUE")


def _write_wav(path: Path, samples, sample_rate: int) -> None:
    import numpy as np

    audio = np.asarray(samples, dtype=np.float32).reshape(-1)
    if audio.size < int(sample_rate * 0.1):
        raise RuntimeError("Kokoro returned an empty or implausibly short audio segment.")
    audio = np.nan_to_num(audio, nan=0.0, posinf=0.0, neginf=0.0)
    pcm = (np.clip(audio, -1.0, 1.0) * 32767.0).astype("<i2", copy=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(int(sample_rate))
        wav.writeframes(pcm.tobytes())
    if not path.is_file() or path.stat().st_size < 2000:
        raise RuntimeError(f"Kokoro did not create a valid WAV file: {path.name}")


def synthesize_manifest(manifest_path: str | Path) -> int:
    manifest_path = Path(manifest_path)
    error_path = manifest_path.with_suffix(".error.txt")
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        model = Path(data["model"]).resolve()
        voices = Path(data["voices"]).resolve()
        for asset in (model, voices):
            if not asset.is_file():
                raise FileNotFoundError(f"Kokoro model asset is missing: {asset}")
        jobs = data.get("jobs") or []
        if not jobs:
            raise ValueError("The Kokoro worker received an empty narration batch.")

        # Keep the Windows DLL search-directory handle alive for the whole worker.
        # os.add_dll_directory() removes the path when its returned handle is garbage-collected.
        import espeakng_loader
        if os.name == "nt" and hasattr(os, "add_dll_directory"):
            dll_directory = Path(espeakng_loader.get_library_path()).resolve().parent
            _espeak_dll_handle = os.add_dll_directory(str(dll_directory))
        from kokoro_onnx import Kokoro

        engine = Kokoro(str(model), str(voices))
        available = set(engine.get_voices())
        for index, job in enumerate(jobs, start=1):
            text = str(job.get("text") or "").strip()
            voice = str(job.get("voice") or "af_heart")
            output = Path(job["output"]).resolve()
            if not text:
                raise ValueError(f"Job {index} contains empty narration text.")
            if voice not in available:
                raise RuntimeError(f"Requested voice '{voice}' is not in the installed Kokoro voice pack.")
            samples, sample_rate = engine.create(
                text,
                voice=voice,
                speed=1.0,
                lang="en-us",
            )
            _write_wav(output, samples, sample_rate)

        error_path.unlink(missing_ok=True)
        return 0
    except Exception as exc:
        try:
            error_path.write_text(
                f"{type(exc).__name__}: {exc}\n\n{traceback.format_exc()[-12000:]}",
                encoding="utf-8",
            )
        except Exception:
            pass
        print(f"KOKORO WORKER FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Kokoro AF Heart batch voice worker")
    parser.add_argument("--manifest", required=True, type=Path)
    args = parser.parse_args()
    return synthesize_manifest(args.manifest)


if __name__ == "__main__":
    raise SystemExit(main())
