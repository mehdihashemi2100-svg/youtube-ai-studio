"""Optional CPU-only English word timestamps using faster-whisper.

The engine recognizes the already synthesized narration, then aligns the original
script tokens to the recognized word intervals. Unmatched tokens retain explicit
estimated timestamps; the output never claims perfect forced alignment.
"""
from __future__ import annotations

import csv
import hashlib
import json
import difflib
import re
from pathlib import Path
import sys
from typing import Any, Callable

EXPECTED_MODEL_REVISION = "0d3d19a32d3338f10357c0889762bd8d64bbdeba"
_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z0-9]+)?(?:[-/][A-Za-z0-9]+)?[.,!?;:]?")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalise(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower().replace("’", "'"))


def _word_weight(token: str) -> float:
    base = _normalise(token)
    weight = max(2.0, len(base) ** 0.72)
    if token.endswith((".", "?", "!")):
        weight += 4.0
    elif token.endswith((",", ";", ":")):
        weight += 2.0
    return weight


def align_reference_words(
    reference_text: str,
    recognised_words: list[dict[str, Any]],
    duration: float,
    scene_no: int,
    global_offset: float = 0.0,
) -> list[dict[str, Any]]:
    """Map ASR word intervals to the authored script, preserving original spelling."""
    tokens = _TOKEN_RE.findall(str(reference_text or ""))
    duration = max(0.0, float(duration))
    if not tokens or duration <= 0:
        return []
    weights = [_word_weight(x) for x in tokens]
    weight_total = sum(weights) or 1.0
    rows: list[dict[str, Any]] = []
    cursor = 0.0
    for index, (token, weight) in enumerate(zip(tokens, weights), 1):
        start = duration * cursor / weight_total
        cursor += weight
        end = duration if index == len(tokens) else duration * cursor / weight_total
        rows.append({
            "scene": scene_no, "word_index": index, "word": token,
            "start_s": global_offset + start, "end_s": global_offset + max(start + 0.025, end),
            "confidence": "", "timing_method": "fallback_estimate_unmatched_to_audio",
        })

    recognised = []
    for item in recognised_words:
        token = _normalise(str(item.get("word", "")))
        try:
            start = max(0.0, float(item.get("start", 0.0)))
            end = min(duration, max(start + 0.025, float(item.get("end", start + 0.03))))
        except (TypeError, ValueError):
            continue
        if token:
            recognised.append({"token": token, "start": start, "end": end,
                               "probability": item.get("probability", "")})

    ref_norm = [_normalise(x) for x in tokens]
    hyp_norm = [x["token"] for x in recognised]
    matcher = difflib.SequenceMatcher(a=ref_norm, b=hyp_norm, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag not in ("equal", "replace") or j1 == j2 or i1 == i2:
            continue
        target_indices = list(range(i1, i2))
        heard = recognised[j1:j2]
        span_start = min(x["start"] for x in heard)
        span_end = max(x["end"] for x in heard)
        segment_weights = [weights[k] for k in target_indices]
        denom = sum(segment_weights) or 1.0
        local = 0.0
        for idx, weight in zip(target_indices, segment_weights):
            start = span_start + (span_end - span_start) * local / denom
            local += weight
            end = span_end if idx == target_indices[-1] else span_start + (span_end - span_start) * local / denom
            probs = [x.get("probability") for x in heard if isinstance(x.get("probability"), (int, float))]
            rows[idx].update({
                "start_s": global_offset + start,
                "end_s": global_offset + max(start + 0.025, end),
                "confidence": round(sum(probs) / len(probs), 3) if probs else "",
                "timing_method": "whisper_word_timestamp" if tag == "equal" else "whisper_span_interpolated",
            })

    # Enforce monotonic, non-negative intervals without shifting recognized words
    # backwards. Keep every token present even when ASR misses a technical term.
    last_end = global_offset
    for row in rows:
        start = max(global_offset, float(row["start_s"]), last_end - 0.01)
        end = max(start + 0.025, float(row["end_s"]))
        row["start_s"] = round(start, 3)
        row["end_s"] = round(end, 3)
        last_end = end
    return rows


def transcribe_words(audio_path: str | Path, model: Any) -> list[dict[str, Any]]:
    """Return word start/end from faster-whisper for one English voice WAV."""
    segments, info = model.transcribe(
        str(audio_path), language="en", beam_size=1, word_timestamps=True,
        vad_filter=False, condition_on_previous_text=False,
    )
    result: list[dict[str, Any]] = []
    for segment in segments:
        for word in (getattr(segment, "words", None) or []):
            if word.start is None or word.end is None:
                continue
            result.append({"word": word.word, "start": word.start, "end": word.end,
                           "probability": getattr(word, "probability", None)})
    if not result:
        raise RuntimeError("Whisper returned no word timestamps for the synthesized narration.")
    return result


def write_word_level_timing(
    scenes: list[dict[str, Any]],
    audio_files: list[str | Path],
    durations: list[float],
    csv_path: str | Path,
    srt_path: str | Path,
    model_cache: str | Path,
    cpu_threads: int = 2,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Load tiny.en once, timestamp each scene WAV and write word CSV + grouped SRT."""
    if not (len(scenes) == len(audio_files) == len(durations)):
        raise ValueError("Scene, audio and duration counts must match for word alignment.")
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("Precise word captions need the bundled faster-whisper component. Reinstall/repair the application.") from exc
    cache = Path(model_cache)
    cache.mkdir(parents=True, exist_ok=True)
    if progress:
        progress("Preparing the compact English Whisper tiny.en model on CPU...")
    bundled_model = Path(__file__).resolve().parent / "assets" / "whisper_tiny_en"
    if not bundled_model.is_dir() and getattr(sys, "frozen", False):
        bundled_model = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "assets" / "whisper_tiny_en"
    if (bundled_model / "model.bin").is_file():
        model_source = str(bundled_model)
    elif getattr(sys, "frozen", False):
        raise RuntimeError(
            "The offline Whisper tiny.en model is missing from this installation. "
            "Repair/reinstall the application; it will not download a speech model silently."
        )
    else:
        model_source = "tiny.en"
    if model_source != "tiny.en":
        manifest_path = bundled_model / "BUNDLE_MANIFEST.json"
        if not manifest_path.is_file():
            raise RuntimeError("Bundled Whisper model manifest is missing; repair/reinstall the application.")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("revision") != EXPECTED_MODEL_REVISION:
            raise RuntimeError("Bundled Whisper model revision is not the approved pinned snapshot. Repair/reinstall the application.")
        model_card = bundled_model / "README.md"
        expected_card_hash = manifest.get("model_card_sha256")
        if not model_card.is_file() or not expected_card_hash or _sha256_file(model_card) != expected_card_hash:
            raise RuntimeError("Bundled Whisper model card failed SHA-256 validation. Repair/reinstall the application.")
        for name, expected in manifest.get("files", {}).items():
            candidate = bundled_model / name
            if not candidate.is_file() or _sha256_file(candidate) != expected:
                raise RuntimeError(f"Bundled Whisper model file failed SHA-256 validation: {name}. Repair/reinstall the application.")
    model = WhisperModel(model_source, device="cpu", compute_type="int8",
                         cpu_threads=max(1, min(4, int(cpu_threads))), num_workers=1,
                         download_root=str(cache), local_files_only=(model_source != "tiny.en"))
    rows: list[dict[str, Any]] = []
    offset = 0.0
    for index, (scene, audio, duration) in enumerate(zip(scenes, audio_files, durations), 1):
        if progress:
            progress(f"Finding spoken word positions: scene {index}/{len(scenes)}...")
        recognised = transcribe_words(audio, model)
        rows.extend(align_reference_words(scene.get("narration", ""), recognised,
                                           float(duration), index, offset))
        offset += float(duration)

    csv_target = Path(csv_path)
    csv_target.parent.mkdir(parents=True, exist_ok=True)
    fields = ["scene", "word_index", "word", "start_s", "end_s", "confidence", "timing_method"]
    with csv_target.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    # Readable captions: at most five words per cue and a short two-line wrap.
    srt_target = Path(srt_path)
    cues: list[str] = []
    for cue_no, start in enumerate(range(0, len(rows), 5), 1):
        group = rows[start:start + 5]
        if not group:
            continue
        words = [str(x["word"]) for x in group]
        if len(words) > 3:
            text = " ".join(words[:3]) + "\n" + " ".join(words[3:])
        else:
            text = " ".join(words)
        begin = max(0.0, float(group[0]["start_s"]))
        end = max(begin + 0.08, float(group[-1]["end_s"]))
        cues.append(f"{cue_no}\n{_srt_time(begin)} --> {_srt_time(end)}\n{text}\n")
    srt_target.write_text("\n".join(cues), encoding="utf-8")

    methods = {}
    for row in rows:
        methods[row["timing_method"]] = methods.get(row["timing_method"], 0) + 1
    report = {
        "method": "faster-whisper tiny.en word-level timestamps mapped to the reviewed script",
        "engine": "faster-whisper",
        "model": "tiny.en",
        "device": "cpu",
        "compute_type": "int8",
        "word_count": len(rows),
        "timing_methods": methods,
        "warning": "Word timestamps are ASR-derived, not a phoneme-level forced aligner. Review technical names and low-confidence words.",
    }
    report_path = csv_target.with_name("WORD_TIMING_REPORT.json")
    import json
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def _srt_time(seconds: float) -> str:
    total_ms = max(0, int(round(float(seconds) * 1000)))
    hours, rest = divmod(total_ms, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"
