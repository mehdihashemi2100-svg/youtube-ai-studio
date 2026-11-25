"""Separate-process Piper TTS worker.

This keeps the GPL-licensed Piper runtime out of the main desktop application's process.
The worker is distributed as a separate executable/folder and invoked without a visible console.
"""
from __future__ import annotations
import argparse
import json
import sys
import traceback
import wave
from pathlib import Path


def synthesize_manifest(manifest_path: str | Path) -> int:
    manifest_path = Path(manifest_path)
    error_path = manifest_path.with_suffix(".error.txt")
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        model = Path(data["model"]).resolve()
        if not model.is_file() or not model.with_suffix(model.suffix + ".json").is_file():
            raise FileNotFoundError(f"Piper model/config pair is missing: {model}")
        jobs = data.get("jobs") or []
        if not jobs:
            raise ValueError("The TTS worker received an empty job list.")
        from piper import PiperVoice
        # Load once per batch, keeping memory bounded to a single voice model.
        voice = PiperVoice.load(str(model))
        for index, job in enumerate(jobs, start=1):
            text = str(job.get("text") or "").strip()
            output = Path(job["output"]).resolve()
            if not text:
                raise ValueError(f"Job {index} contains empty narration text.")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.unlink(missing_ok=True)
            with wave.open(str(output), "wb") as wav_file:
                voice.synthesize_wav(text, wav_file)
            if not output.is_file() or output.stat().st_size < 1000:
                raise RuntimeError(f"Piper did not create a valid WAV for job {index}.")
        error_path.unlink(missing_ok=True)
        return 0
    except Exception as exc:
        try:
            error_path.write_text(
                f"{type(exc).__name__}: {exc}\n\n{traceback.format_exc()[-8000:]}", encoding="utf-8")
        except Exception:
            pass
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--manifest", required=True)
    args = parser.parse_args(argv)
    return synthesize_manifest(args.manifest)


if __name__ == "__main__":
    raise SystemExit(main())
