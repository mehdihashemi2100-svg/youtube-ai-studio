"""Windows CI smoke test for the packaged Kokoro AF Heart worker.

Downloads the official quantized model/voice pack, verifies immutable SHA-256
hashes and byte sizes, then requires the PyInstaller worker to produce a real WAV.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import wave
from pathlib import Path

import requests

MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/kokoro-v1.0.int8.onnx"
VOICES_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/voices-v1.0.bin"
MODEL_SHA = "ae315a79b623f244700e4afb9246c46a26066782e049ba174bf3ba433970ee9c"
VOICES_SHA = "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"
MODEL_SIZE = 114119327
VOICES_SIZE = 28214398
SAMPLE_TEXT = (
    "Artificial intelligence is transforming the technology industry. "
    "This test checks the Kokoro AF Heart English narration engine."
)


def download_verified(url: str, destination: Path, expected_size: int, expected_sha: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    temporary = destination.with_name(destination.name + ".download")
    try:
        with requests.get(url, timeout=(20, 240), stream=True) as response:
            response.raise_for_status()
            with temporary.open("wb") as stream:
                for block in response.iter_content(1024 * 1024):
                    if not block:
                        continue
                    size += len(block)
                    if size > expected_size:
                        raise RuntimeError(f"Download exceeded expected size: {destination.name}")
                    stream.write(block)
                    digest.update(block)
        if size != expected_size:
            raise RuntimeError(f"Wrong size for {destination.name}: {size} vs {expected_size}")
        if digest.hexdigest() != expected_sha:
            raise RuntimeError(f"SHA-256 mismatch for {destination.name}")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    args = parser.parse_args()
    worker = args.worker.resolve()
    root = args.work_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    model = root / "kokoro-v1.0.int8.onnx"
    voices = root / "voices-v1.0.bin"
    download_verified(MODEL_URL, model, MODEL_SIZE, MODEL_SHA)
    download_verified(VOICES_URL, voices, VOICES_SIZE, VOICES_SHA)
    output = root / "kokoro-af-heart-smoke.wav"
    manifest = root / "kokoro-smoke.json"
    manifest.write_text(json.dumps({
        "model": str(model),
        "voices": str(voices),
        "jobs": [{"text": SAMPLE_TEXT, "voice": "af_heart", "output": str(output)}],
    }, ensure_ascii=False), encoding="utf-8")
    completed = subprocess.run(
        [str(worker), "--manifest", str(manifest)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=360,
    )
    if completed.returncode != 0:
        error_path = manifest.with_suffix(".error.txt")
        detail = error_path.read_text(encoding="utf-8", errors="replace")[-6000:] if error_path.exists() else ""
        raise RuntimeError("Packaged KokoroWorker failed: " +
                           (detail or completed.stderr or completed.stdout)[-6000:])
    if not output.is_file() or output.stat().st_size < 10000:
        raise RuntimeError("KokoroWorker did not produce a valid narration WAV.")
    with wave.open(str(output), "rb") as wav:
        duration = wav.getnframes() / float(wav.getframerate())
        rate = wav.getframerate()
        channels = wav.getnchannels()
    if duration < 1.0 or rate != 24000 or channels != 1:
        raise RuntimeError(f"Unexpected Kokoro WAV properties: {duration:.2f}s, {rate} Hz, {channels} channel(s)")
    print(f"Kokoro AF Heart WAV synthesis: PASS ({output.stat().st_size} bytes, {duration:.2f}s, {rate} Hz)")
    print(f"Kokoro model/voice pack integrity: PASS (SHA-256 verified)")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"KOKORO PIPELINE SMOKE TEST FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
