"""Local setup diagnostic for YouTube AI Studio; does not upload or expose API keys.

It proves only what it tests: the environment, local services and a short real Piper + thumbnail
run. It does not test provider API keys, live downloads or a full documentary render.
Usage:  python health_check.py [piper_voice_name]
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SUPPORTED_PYTHON = ((3, 11), (3, 13))       # inclusive range verified for this requirements set (see README)


def status(label: str, ok: bool, detail: str = "", warn: bool = False) -> str:
    tag = "[OK]" if ok else ("[WARNING]" if warn else "[NEEDS ATTENTION]")
    return f"{tag} {label}" + (f" — {detail}" if detail else "")


def python_supported(version: tuple[int, int] | None = None) -> bool:
    v = version or sys.version_info[:2]
    return SUPPORTED_PYTHON[0] <= tuple(v) <= SUPPORTED_PYTHON[1]


def cpu_features() -> dict[str, bool] | None:
    """Windows only: SSE4.2 / AVX / AVX2 via IsProcessorFeaturePresent. Old CPUs may lack them."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        fn = ctypes.windll.kernel32.IsProcessorFeaturePresent  # type: ignore[attr-defined]
        return {"SSE4.2": bool(fn(38)), "AVX": bool(fn(39)), "AVX2": bool(fn(40))}
    except Exception:
        return None


def ram_gb() -> tuple[float | None, float | None]:
    try:
        import app
        return app.memory_status_gb()
    except Exception:
        return None, None


def main() -> int:
    voice_name = sys.argv[1] if len(sys.argv) > 1 else "en_US-ljspeech-medium"
    rows: list[str] = ["YOUTUBE AI STUDIO — SYSTEM CHECK", "", f"OS: {platform.platform()}", f"Python: {sys.version.split()[0]}", ""]
    failed = 0

    if python_supported():
        rows.append(status("Python version", True, f"{sys.version_info.major}.{sys.version_info.minor} is inside 3.11–3.13"))
    else:
        rows.append(status("Python version", False,
                           f"{sys.version_info.major}.{sys.version_info.minor} is outside the tested range 3.11–3.13. "
                           "Newer Pythons may have no onnxruntime wheel (Piper cannot install). Use Python 3.12 and re-run INSTALL_WINDOWS.bat."))
        failed += 1

    modules = {"requests": "requests", "Pillow": "PIL", "NumPy": "numpy", "OpenCV": "cv2", "keyring": "keyring",
               "onnxruntime": "onnxruntime", "Piper": "piper", "pyttsx3 (optional)": "pyttsx3"}
    for label, module in modules.items():
        try:
            importlib.import_module(module)       # a real import: find_spec alone does not catch broken DLLs
            ok, detail = True, "imports correctly"
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {str(exc)[:140]}"
        optional = "optional" in label
        rows.append(status(label, ok, detail, warn=optional))
        if not ok and not optional and label in {"requests", "Pillow", "NumPy", "OpenCV", "onnxruntime", "Piper"}:
            failed += 1

    feats = cpu_features()
    if feats is not None:
        rows.append(status("CPU instructions", feats["SSE4.2"],
                           ", ".join(f"{k}={'yes' if v else 'no'}" for k, v in feats.items())
                           + ("" if feats["AVX"] else " — no AVX: Ollama/onnxruntime may be very slow or fail on this CPU"), warn=True))
    total, available = ram_gb()
    if total is not None:
        rows.append(status("RAM", total >= 3.5, f"{total:.1f} GB total, {available:.1f} GB free now"
                           + ("; keep AI vision OFF and close other programs" if total < 5 else ""), warn=True))
    try:
        free = shutil.disk_usage(str(ROOT)).free / 1024**3
        rows.append(status("Disk space (project drive)", free >= 5, f"{free:.1f} GB free", warn=True))
    except Exception:
        pass

    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        p = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True, timeout=15)
        ok = p.returncode == 0
        rows.append(status("FFmpeg", ok, ffmpeg if ok else (p.stderr or "not working")[:180]))
        if not ok:
            failed += 1
        else:
            fp = subprocess.run([ffmpeg,"-hide_banner","-filters"],capture_output=True,text=True,timeout=20)
            subtitles_ok = fp.returncode == 0 and " subtitles " in fp.stdout
            rows.append(status("Burned-in subtitles (libass)", subtitles_ok,
                "available" if subtitles_ok else "not available in this FFmpeg build; install full FFmpeg with libass (SRT sidecar still works)", warn=True))
            duck_ok = fp.returncode == 0 and " sidechaincompress " in fp.stdout
            rows.append(status("Narration-driven music ducking", duck_ok,
                "available" if duck_ok else "not available; app will use a conservative fixed music bed", warn=True))
    except Exception as exc:
        ffmpeg = ""
        rows.append(status("FFmpeg", False, str(exc)))
        failed += 1

    required_files = ["app.py", "research_engine.py", "archive_video_sources.py", "thumbnail_studio.py", "pronunciation.py", "pronunciation_dictionary.json", "hooks.json", "requirements.txt", "SETUP_OLLAMA_8GB.bat"]
    for name in required_files:
        ok = (ROOT / name).is_file()
        rows.append(status(f"File: {name}", ok))
        if not ok:
            failed += 1

    try:
        data = json.loads((ROOT / "pronunciation_dictionary.json").read_text(encoding="utf-8"))
        count = len(data.get("entries", {}))
        rows.append(status("Pronunciation glossary", count >= 100, f"{count} entries"))
        if count < 100:
            failed += 1
        hooks = json.loads((ROOT / "hooks.json").read_text(encoding="utf-8")).get("hooks", [])
        rows.append(status("21 hook formulas", len(hooks) == 21, f"{len(hooks)} found"))
        if len(hooks) != 21:
            failed += 1
    except Exception as exc:
        rows.append(status("JSON configuration", False, str(exc)))
        failed += 1

    # Local Ollama check; no cloud call and no model prompt is sent.
    try:
        import requests
        r = requests.get("http://127.0.0.1:11434/api/tags", timeout=3)
        r.raise_for_status()
        models = [m.get("name", "") for m in r.json().get("models", [])]
        text_models = [m for m in models if m in {"qwen3:0.6b", "qwen3:1.7b", "qwen3:4b", "qwen3:1.7b-q4_K_M", "qwen3:4b-q4_K_M"}]
        text_ok = bool(text_models)
        vision_ok = any(m == "moondream:1.8b-v2-q2_K" for m in models)
        rows.append(status("Ollama local service", True, "responding"))
        rows.append(status("Qwen text model", text_ok, ", ".join(text_models) if text_ok else "run SETUP_OLLAMA.bat or use the in-app Auto setup button"))
        rows.append(status("Vision model Moondream", vision_ok, "installed" if vision_ok else "optional; only for an 8 GB PC", warn=True))
        if not text_ok:
            failed += 1
    except Exception:
        rows.append(status("Ollama local service", False, "not running or not installed; open Ollama or use the in-app Auto setup button"))
        failed += 1
    env_models = os.environ.get("OLLAMA_MODELS", "")
    if not env_models:
        rows.append("[WARNING] OLLAMA_MODELS is not set; Ollama will normally store models under %USERPROFILE%\\.ollama\\models on C:. Run SETUP_OLLAMA.bat to set the project-drive folder before pulling a model.")
    if env_models:
        d = Path(env_models)
        rows.append(status("OLLAMA_MODELS folder", d.is_dir(), f"{env_models}" + ("" if d.is_dir() else " — folder does not exist; restart Ollama after creating it"), warn=True))
        rows.append("[INFO] OLLAMA_MODELS is read when the Ollama SERVER starts: quit Ollama from the tray icon and start it again after changing it. "
                    "Models downloaded before the change stay in the old folder (%USERPROFILE%\\.ollama\\models).")

    try:
        import app as app_module
        voices = app_module.resolve_voice_dir(voice_name)
        voice_data_dir = app_module.USER_DATA_DIR / "voices"
    except Exception:
        voices = ROOT / "voices"
        voice_data_dir = voices
    voice_ok = (voices / f"{voice_name}.onnx").is_file() and (voices / f"{voice_name}.onnx.json").is_file()
    rows.append(status("Piper English voice files", voice_ok, f"{voice_name} installed" if voice_ok else "run DOWNLOAD_PIPER_VOICE.bat"))
    if not voice_ok:
        failed += 1
    card_ok=((voices/f"{voice_name}.MODEL_CARD").is_file() or (voices/voice_name/"MODEL_CARD").is_file()
             or (voice_data_dir/f"{voice_name}.MODEL_CARD").is_file())
    rows.append(status("Piper voice MODEL_CARD",card_ok,"licence metadata file present" if card_ok else "missing; re-run DOWNLOAD_PIPER_VOICE.bat to fetch the upstream card",warn=True))
    if voice_ok and importlib.util.find_spec("piper") is not None:
        # Real synthesis of one short sentence: proves piper + onnxruntime + the voice work together.
        try:
            with tempfile.TemporaryDirectory(prefix="ytai_piper_check_") as temp:
                out = Path(temp) / "check.wav"
                p = subprocess.run([sys.executable, "-m", "piper", "-m", voice_name, "-f", str(out), "--data-dir", str(voices),
                                    "--", "Piper speech check."], capture_output=True, text=True, timeout=180)
                synth_ok = p.returncode == 0 and out.is_file() and out.stat().st_size > 2000
                rows.append(status("Piper real synthesis", synth_ok, "created a WAV" if synth_ok else (p.stderr or "failed")[-200:]))
                if not synth_ok:
                    failed += 1
        except Exception as exc:
            rows.append(status("Piper real synthesis", False, str(exc)[:200]))
            failed += 1
    if voice_name.startswith("en_US-lessac"):
        rows.append("[WARNING] Voice licence: en_US-lessac-medium descends from the Lessac Blizzard 2013 research-only dataset and is not recommended for monetized use.")
    elif voice_name == "en_US-ljspeech-medium":
        rows.append("[INFO] Voice licence: this voice is listed by Piper's current commercial-use guide with a Public Domain training dataset; retain its MODEL_CARD and re-check the current guide.")

    try:
        music_dir = app_module.USER_DATA_DIR / "youtube_audio_library"
    except Exception:
        music_dir = ROOT / "youtube_audio_library"
    music_dir.mkdir(exist_ok=True)
    music_files = [p.name for p in music_dir.iterdir() if p.is_file() and p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg", ".flac"}]
    try:
        from soundtrack import generate_ambient_bed
        with tempfile.TemporaryDirectory(prefix="ytai_music_check_") as temp:
            test_music=Path(temp)/"ambient.wav"
            generate_ambient_bed(test_music,seconds=60)
            music_ok=test_music.is_file() and test_music.stat().st_size>100_000
    except Exception as exc:
        music_ok=False;music_error=str(exc)[:120]
    else:music_error=""
    detail=(f"{len(music_files)} user track(s) found; local ambient fallback available" if music_files and music_ok else
            "No user track is required; local ambient fallback is available" if music_ok else f"automatic music fallback failed: {music_error}")
    rows.append(status("Automatic background music",music_ok,detail))
    if not music_ok:failed+=1

    # Thumbnail module functionality smoke test using generated local clips.
    if ffmpeg:
        try:
            sys.path.insert(0, str(ROOT))
            from thumbnail_studio import generate_thumbnail_set
            from PIL import Image
            with tempfile.TemporaryDirectory(prefix="ytai_thumb_check_") as temp:
                td = Path(temp)
                clips = []
                for i, hue in enumerate((0, 80, 170), 1):
                    clip = td / f"test_{i}.mp4"
                    vf = f"hue=h={hue}:s=1.3,drawbox=x={100*i}:y=80:w=280:h=240:color=white@0.35:t=fill"
                    p = subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=12:duration=1.5", "-vf", vf, "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)], capture_output=True, timeout=60)
                    if p.returncode != 0:
                        raise RuntimeError((p.stderr or b"FFmpeg test clip failed")[-500:].decode("utf-8", "replace"))
                    clips.append(clip)
                outputs = generate_thumbnail_set(clips, "Technology test", "THE TECH TEST", td / "out", "Technology")
                dimensions_ok = True
                for key in ("A_HERO", "B_SPLIT", "C_TRIPTYCH", "DEFAULT"):
                    with Image.open(outputs[key]) as image_file:
                        dimensions_ok = dimensions_ok and image_file.size == (1280, 720)
                thumb_ok = dimensions_ok and outputs["OPTIONS"].is_file() and len({outputs[k].read_bytes()[:4096] for k in ("A_HERO", "B_SPLIT", "C_TRIPTYCH")}) == 3
            rows.append(status("Thumbnail engine A/B/C", thumb_ok, "three 1280×720 designs created in smoke test" if thumb_ok else "output check failed"))
            if not thumb_ok:
                failed += 1
        except Exception as exc:
            rows.append(status("Thumbnail engine A/B/C", False, str(exc)))
            failed += 1
    else:
        rows.append(status("Thumbnail engine A/B/C", False, "FFmpeg unavailable; test skipped"))
        failed += 1

    rows += ["", f"Summary: {failed} required/setup item(s) need attention.",
             "Note: provider API keys, live footage downloads and a full video render are NOT tested here. A passing check is not an end-to-end guarantee."]
    report = "\n".join(rows) + "\n"
    out = ROOT / "SYSTEM_CHECK_REPORT.txt"
    out.write_text(report, encoding="utf-8")
    print(report)
    print(f"Saved: {out}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
