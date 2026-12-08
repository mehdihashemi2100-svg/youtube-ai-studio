"""Real Windows smoke test for packaged PiperWorker output and Whisper word timestamps."""
from __future__ import annotations
import argparse
import json
import os
import subprocess
import sys
import wave
from pathlib import Path

NARRATION = "This test verifies natural English narration and accurate word timestamps."

def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the packaged voice pipeline.")
    parser.add_argument("--worker", required=True, type=Path)
    parser.add_argument("--voice-dir", required=True, type=Path)
    parser.add_argument("--work-dir", required=True, type=Path)
    args = parser.parse_args()
    worker = args.worker.resolve()
    voice_dir = args.voice_dir.resolve()
    work_dir = args.work_dir.resolve()
    voice_name = "en_US-ljspeech-medium"
    model = voice_dir / f"{voice_name}.onnx"
    config = Path(str(model) + ".json")
    model_card = voice_dir / f"{voice_name}.MODEL_CARD"
    for required in (worker, model, config, model_card):
        if not required.is_file():
            raise FileNotFoundError(f"Required voice smoke-test file is missing: {required}")
    work_dir.mkdir(parents=True, exist_ok=True)
    audio_path = work_dir / "piper-worker-smoke.wav"
    manifest_path = work_dir / "piper-worker-smoke.json"
    manifest_path.write_text(json.dumps({
        "model": str(model),
        "jobs": [{"text": NARRATION, "output": str(audio_path)}],
    }, ensure_ascii=True), encoding="utf-8")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    completed = subprocess.run(
        [str(worker), "--manifest", str(manifest_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=240, creationflags=creationflags,
    )
    if completed.returncode != 0:
        raise RuntimeError("Packaged PiperWorker failed: " +
            (completed.stderr or completed.stdout or f"exit code {completed.returncode}")[-3000:])
    if not audio_path.is_file() or audio_path.stat().st_size < 2000:
        raise RuntimeError("Packaged PiperWorker did not produce a valid WAV file.")
    with wave.open(str(audio_path), "rb") as wav:
        duration = wav.getnframes() / float(wav.getframerate())
    if duration <= 0.1:
        raise RuntimeError("PiperWorker WAV duration is implausibly short.")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from whisper_alignment import write_word_level_timing
    timing_dir = work_dir / "timing"
    report = write_word_level_timing(
        scenes=[{"narration": NARRATION}],
        audio_files=[audio_path],
        durations=[duration],
        csv_path=timing_dir / "WORD_TIMING.csv",
        srt_path=timing_dir / "CAPTIONS.srt",
        model_cache=work_dir / "whisper-cache",
        cpu_threads=2,
    )
    methods = report.get("timing_methods", {})
    recognized = int(methods.get("whisper_word_timestamp", 0)) + int(methods.get("whisper_span_interpolated", 0))
    if int(report.get("word_count", 0)) < 5 or recognized < 1:
        raise RuntimeError("Whisper produced no usable word timestamps from the real Piper WAV: " +
            json.dumps(report, ensure_ascii=True))
    print(f"PiperWorker WAV synthesis: PASS ({audio_path.stat().st_size} bytes)")
    print(f"Whisper word timestamps: PASS ({report['word_count']} words; {recognized} mapped to recognized audio intervals)")
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"VOICE PIPELINE SMOKE TEST FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
