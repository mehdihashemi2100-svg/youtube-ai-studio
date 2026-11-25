"""Generate original, sample-free documentary music and subtle scene-transition FX."""
from __future__ import annotations

import math
import wave
from pathlib import Path


def _write_stereo_pcm(path: Path, chunks, sample_rate: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        for stereo in chunks:
            clipped = stereo.clip(-0.98, 0.98)
            wf.writeframes((clipped * 32767).astype("<i2").tobytes())
    return path


def generate_ambient_bed(path: str | Path, seconds: int = 180, sample_rate: int = 22050) -> Path:
    """Create a restrained electronic-cinematic underscore with pads, bass and soft pulses.

    It uses only synthesized oscillators and deterministic envelopes; it contains no
    third-party samples. The result is a useful automatic fallback, not a substitute
    for a professionally composed or licensed music track.
    """
    import numpy as np

    target = Path(path)
    seconds = max(60, min(1800, int(seconds)))
    block_seconds = 6
    total = seconds * sample_rate
    fade_samples = sample_rate * 5
    roots = np.array([55.0, 65.406, 49.0, 73.416], dtype=np.float64)  # A, C, G, D
    ratios = (1.0, 1.2, 1.5, 2.0, 2.4)
    chunks = []

    for offset in range(0, total, block_seconds * sample_rate):
        count = min(block_seconds * sample_rate, total - offset)
        t = (np.arange(count, dtype=np.float64) + offset) / sample_rate
        chord_idx = (t // 16.0).astype(np.int64) % len(roots)
        root = roots[chord_idx]
        pad_l = np.zeros(count, dtype=np.float64)
        pad_r = np.zeros(count, dtype=np.float64)
        for idx, ratio in enumerate(ratios):
            freq = root * ratio
            amp = 0.075 / (1.0 + idx * 0.42)
            detune_l = 1.0 + 0.0012 * np.sin(2 * math.pi * 0.035 * t + idx)
            detune_r = 1.0 - 0.0010 * np.sin(2 * math.pi * 0.031 * t + idx * 0.7)
            pad_l += np.sin(2 * math.pi * freq * detune_l * t + idx * 0.31) * amp
            pad_r += np.sin(2 * math.pi * freq * detune_r * t + idx * 0.47) * amp
            # A very quiet upper harmonic adds definition on laptop speakers.
            pad_l += np.sin(2 * math.pi * freq * 2.0 * t + idx * 0.13) * amp * 0.085
            pad_r += np.sin(2 * math.pi * freq * 2.0 * t + idx * 0.19) * amp * 0.085

        # Slow cinematic breathing and a soft low pulse every two seconds.
        breathe = 0.88 + 0.08 * np.sin(2 * math.pi * t / 21.0) + 0.04 * np.sin(2 * math.pi * t / 37.0)
        beat_phase = np.mod(t, 2.0)
        pulse_env = np.exp(-beat_phase * 3.8)
        bass = np.sin(2 * math.pi * (root * 0.5) * t) * pulse_env * 0.045

        # A soft, high-register pluck at alternate bars, with an exponential decay.
        beat_period = 4.0
        beat_phase = np.mod(t, beat_period)
        pluck_env = np.exp(-beat_phase * 4.2)
        pluck_freq = root * np.where((chord_idx % 2) == 0, 3.0, 2.5)
        pluck = np.sin(2 * math.pi * pluck_freq * t) * pluck_env * 0.018

        sample_positions = offset + np.arange(count)
        envelope = np.ones(count, dtype=np.float64)
        if offset < fade_samples:
            envelope *= np.clip(sample_positions / fade_samples, 0.0, 1.0)
        envelope *= np.clip((total - sample_positions) / fade_samples, 0.0, 1.0)
        left = (pad_l * breathe + bass + pluck) * envelope
        right = (pad_r * breathe + bass * 0.97 + pluck * 0.92) * envelope
        # Gentle saturation is safer than allowing unexpected numerical peaks.
        stereo = np.column_stack((np.tanh(left * 1.8) * 0.52, np.tanh(right * 1.8) * 0.52))
        chunks.append(stereo)

    return _write_stereo_pcm(target, chunks, sample_rate)


def generate_transition_fx(
    path: str | Path,
    scene_durations: list[float] | tuple[float, ...],
    total_seconds: float,
    sample_rate: int = 22050,
) -> Path:
    """Create very quiet original whoosh accents at scene boundaries."""
    import numpy as np

    target = Path(path)
    total_samples = max(1, int(float(total_seconds) * sample_rate))
    audio = np.zeros((total_samples, 2), dtype=np.float64)
    cursor = 0.0
    rng = np.random.default_rng(20261124)
    for duration in list(scene_durations)[:-1]:
        cursor += max(0.0, float(duration))
        start = int(cursor * sample_rate)
        length = min(int(1.15 * sample_rate), total_samples - start)
        if start < 0 or length <= 0:
            continue
        t = np.arange(length, dtype=np.float64) / sample_rate
        # A dark low-frequency impact plus a smoothed noise sweep; no stock sample.
        env = np.sin(np.pi * np.clip(t / 1.15, 0.0, 1.0)) ** 2
        noise = rng.standard_normal(length)
        smooth = np.convolve(noise, np.ones(81, dtype=np.float64) / 81.0, mode="same")
        sweep = np.sin(2 * np.pi * (90.0 * t + 115.0 * t * t))
        impact_env = np.exp(-t * 7.0)
        low = np.sin(2 * np.pi * (68.0 - 20.0 * t / 1.15) * t) * impact_env
        mono = (smooth * 0.10 + sweep * 0.12 + low * 0.14) * env
        end = start + length
        audio[start:end, 0] += mono
        audio[start:end, 1] += np.roll(mono, min(96, length - 1)) * 0.96
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if peak > 0.0:
        audio *= min(1.0, 0.28 / peak)
    return _write_stereo_pcm(target, [audio], sample_rate)
