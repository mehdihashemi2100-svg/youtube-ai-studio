"""Local thumbnail design engine for YouTube AI Studio.

Original implementation inspired by editorial principles used in the MIT-licensed
YouTube Agent Skill package: evaluate title and thumbnail as one promise, avoid
repeated words, and favor clarity over hype. This module does not copy that code.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

WIDTH, HEIGHT = 1280, 720


def _font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "C:/Windows/Fonts/impact.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/seguisb.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        ] if bold else [
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        ]
    )
    for candidate in candidates:
        if Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, size=size)
            except OSError:
                pass
    return ImageFont.load_default()


def _extract_frame(video: Path, ratio: float = 0.42) -> Image.Image:
    """Extract a representative frame with OpenCV; seek away from black transitions."""
    try:
        import cv2
        cap = cv2.VideoCapture(str(video))
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open video: {video}")
        frame_count = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0)
        if frame_count > 0 and fps > 0:
            total = frame_count / fps
            cap.set(cv2.CAP_PROP_POS_MSEC, max(0.15, min(total - 0.1, total * ratio)) * 1000)
        ok, frame = cap.read()
        cap.release()
        if not ok:
            raise RuntimeError(f"Could not extract frame: {video}")
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        return Image.fromarray(frame).convert("RGB")
    except Exception as exc:
        raise RuntimeError(f"Frame extraction failed for {video.name}: {exc}") from exc


def _safe_image(frame: Image.Image) -> Image.Image:
    frame = ImageOps.fit(frame.convert("RGB"), (WIDTH, HEIGHT), method=Image.Resampling.LANCZOS)
    frame = ImageEnhance.Color(frame).enhance(1.08)
    frame = ImageEnhance.Contrast(frame).enhance(1.08)
    return frame


def _gradient_overlay(size: tuple[int, int], direction: str = "left", strength: int = 205) -> Image.Image:
    """Dark gradient overlay. Vectorised with numpy: the old per-pixel Python loop needed ~1 M
    iterations per overlay, which is slow on older CPUs."""
    import numpy as np
    w, h = size
    xs = (np.arange(w, dtype=np.float32) / max(1, w - 1))[None, :]
    ys = (np.arange(h, dtype=np.float32) / max(1, h - 1))[:, None]
    if direction == "left":
        t = np.broadcast_to(1.0 - xs, (h, w))
    elif direction == "bottom":
        t = np.broadcast_to(ys, (h, w))
    elif direction == "right":
        t = np.broadcast_to(xs, (h, w))
    else:  # diagonal / full cinematic vignette (normalised by w and h, as in the original loop)
        dx = (np.arange(w, dtype=np.float32) / w)[None, :]
        dy = (np.arange(h, dtype=np.float32) / h)[:, None]
        t = np.maximum(0.0, 1.0 - (dx * 0.55 + dy * 0.45))
    alpha = np.clip((t ** 1.5) * strength, 0, strength).astype(np.uint8)
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2], arr[..., 3] = 3, 8, 18, alpha
    return Image.fromarray(arr, "RGBA")


def _wrap_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int,
                max_lines: int = 3) -> list[str]:
    words = re.sub(r"\s+", " ", text).strip().split()
    if not words:
        return ["TECHNOLOGY EXPLAINED"]
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = (current + " " + word).strip()
        if draw.textbbox((0, 0), candidate, font=font)[2] <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        # Keep the complete wording, but use a smaller font in _draw_headline.
        return lines
    return lines


def _draw_headline(draw: ImageDraw.ImageDraw, text: str, x: int, y: int, max_width: int,
                   max_height: int, color=(255, 255, 255, 255), accent=(42, 215, 235, 255),
                   align: str = "left") -> tuple[int, int]:
    """Draw exact headline text, fitting it rather than silently truncating it."""
    size = 92
    while size >= 42:
        font = _font(size, True)
        lines = _wrap_lines(draw, text, font, max_width, max_lines=3)
        bbox_h = sum((draw.textbbox((0, 0), line, font=font)[3] + 3) for line in lines)
        bbox_w = max((draw.textbbox((0, 0), line, font=font)[2] for line in lines), default=0)
        if bbox_w <= max_width and bbox_h <= max_height and len(lines) <= 3:
            break
        size -= 4
    font = _font(max(38, size), True)
    lines = _wrap_lines(draw, text, font, max_width, max_lines=5)
    line_height = int(size * 1.06)
    total_h = line_height * len(lines)
    cy = y + max(0, (max_height - total_h) // 2)
    # Accent rule gives the title a deliberate visual anchor.
    if align == "left":
        draw.rounded_rectangle((x, cy - 22, x + 76, cy - 12), radius=5, fill=accent)
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font, stroke_width=2)
        line_w = bbox[2] - bbox[0]
        tx = x if align == "left" else x + max(0, (max_width - line_w) // 2)
        draw.text((tx + 3, cy + 4), line, font=font, fill=(0, 0, 0, 215), stroke_width=6, stroke_fill=(0, 0, 0, 210))
        draw.text((tx, cy), line, font=font, fill=color, stroke_width=2, stroke_fill=(4, 8, 16, 230))
        cy += line_height
    return (max_width, total_h)


def _draw_eyebrow(draw: ImageDraw.ImageDraw, text: str = "TECHNOLOGY EXPLAINED", x: int = 58, y: int = 52,
                   accent=(42, 215, 235, 255)) -> None:
    font = _font(23, True)
    label = text.upper()[:30]
    box = draw.textbbox((0, 0), label, font=font)
    width = box[2] + 36
    draw.rounded_rectangle((x, y, x + width, y + 48), radius=10,
                           fill=(4, 13, 25, 205), outline=accent, width=2)
    draw.text((x + 18, y + 9), label, font=font, fill=(245, 250, 255, 255))


def _save(image: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(path, format="JPEG", quality=94, optimize=True, progressive=True, subsampling=0)


def _variant_hero(frame: Image.Image, headline: str, output: Path) -> None:
    im = _safe_image(frame).convert("RGBA")
    im = Image.alpha_composite(im, _gradient_overlay((WIDTH, HEIGHT), "left", 225))
    im = Image.alpha_composite(im, _gradient_overlay((WIDTH, HEIGHT), "bottom", 95))
    draw = ImageDraw.Draw(im, "RGBA")
    _draw_eyebrow(draw)
    _draw_headline(draw, headline, 60, 300, 720, 340, accent=(50, 220, 240, 255))
    # Small branded marker only; no fake product logo or factual claim.
    draw.rounded_rectangle((60, 655, 218, 663), radius=4, fill=(50, 220, 240, 255))
    _save(im, output)


def _variant_split(frame_a: Image.Image, frame_b: Image.Image, headline: str, output: Path) -> None:
    a = ImageOps.fit(frame_a.convert("RGB"), (790, HEIGHT), method=Image.Resampling.LANCZOS)
    b = ImageOps.fit(frame_b.convert("RGB"), (490, HEIGHT), method=Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (5, 10, 20))
    canvas.paste(a, (0, 0))
    canvas.paste(b, (790, 0))
    # Dark lower band keeps headline legible without obscuring the subjects.
    band = Image.new("RGBA", (WIDTH, 265), (3, 8, 18, 225))
    canvas = canvas.convert("RGBA")
    canvas.alpha_composite(band, (0, HEIGHT - 265))
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.rectangle((786, 0, 797, HEIGHT), fill=(255, 177, 64, 255))
    _draw_eyebrow(draw, "TECHNOLOGY • EXPLAINED", 48, 42, accent=(255, 177, 64, 255))
    _draw_headline(draw, headline, 54, 465, 1160, 205, accent=(255, 177, 64, 255))
    _save(canvas, output)


def _variant_triptych(frames: list[Image.Image], headline: str, output: Path) -> None:
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (4, 9, 18))
    left = ImageOps.fit(frames[0].convert("RGB"), (820, HEIGHT), method=Image.Resampling.LANCZOS)
    top = ImageOps.fit(frames[1].convert("RGB"), (460, 354), method=Image.Resampling.LANCZOS)
    bottom = ImageOps.fit(frames[2].convert("RGB"), (460, 354), method=Image.Resampling.LANCZOS)
    canvas.paste(left, (0, 0))
    canvas.paste(top, (820, 0))
    canvas.paste(bottom, (820, 366))
    canvas = canvas.convert("RGBA")
    # Lower-left cinematic plate with a soft fade.
    plate = Image.new("RGBA", (850, 365), (3, 8, 18, 220))
    canvas.alpha_composite(plate, (0, 355))
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.rectangle((810, 0, 828, HEIGHT), fill=(52, 216, 174, 255))
    draw.rectangle((820, 354, WIDTH, 366), fill=(52, 216, 174, 255))
    _draw_eyebrow(draw, "INSIDE TECHNOLOGY", 52, 44, accent=(52, 216, 174, 255))
    _draw_headline(draw, headline, 55, 420, 735, 275, accent=(52, 216, 174, 255))
    _save(canvas, output)


def make_thumbnail_prompts(title: str, headline: str, topic: str) -> dict[str, str]:
    common = (
        "Create a premium, photorealistic 16:9 YouTube thumbnail background for a faceless technology documentary. "
        "No presenter, no invented people, no fake logos, no watermark, no UI text, and no fabricated specifications. "
        "Use the attached documentary frame as the factual subject reference. Preserve the identity of the actual device/object. "
        "Use dramatic but believable cinematic lighting, a clear focal point, crisp subject detail, and uncluttered negative space. "
        "Do not add any words; the desktop app will place the exact headline with a real font. Avoid placing important details "
        "in the bottom-right timestamp area."
    )
    return {
        "A_HERO": f"{common} Composition: one dominant macro hero object, strong close-up, dark clean negative space on the left. Topic: {topic}. Video: {title}. Headline to overlay later: {headline}.",
        "B_SPLIT": f"{common} Composition: cinematic split scene showing two genuinely related aspects of the same technology, with negative space along the lower band. Topic: {topic}. Video: {title}. Headline to overlay later: {headline}.",
        "C_TRIPTYCH": f"{common} Composition: editorial triptych with one dominant image and two smaller supporting views, energetic but uncluttered. Topic: {topic}. Video: {title}. Headline to overlay later: {headline}.",
    }


def generate_thumbnail_set(videos: Iterable[Path], title: str, headline: str, out_dir: Path,
                           topic: str = "Technology") -> dict[str, Path]:
    """Generate three truly distinct 1280x720 local designs and a comparison sheet."""
    paths = [Path(p) for p in videos if Path(p).is_file()]
    if not paths:
        raise RuntimeError("Thumbnail creator needs at least one rendered video segment.")
    # Use different source clips when possible. Sampling ratios also avoids using the same opening frame.
    frames: list[Image.Image] = []
    sample_ratios = (0.38, 0.57, 0.72)
    for idx in range(3):
        source = paths[min(idx, len(paths) - 1)]
        try:
            frames.append(_extract_frame(source, sample_ratios[idx]))
        except Exception:
            if frames:
                frames.append(frames[-1].copy())
            else:
                raise
    out_dir.mkdir(parents=True, exist_ok=True)
    hero_raw = out_dir / "thumbnail_hero_frame.jpg"
    _save(_safe_image(frames[0]), hero_raw)

    variants = {
        "A_HERO": out_dir / "THUMBNAIL_A_HERO.jpg",
        "B_SPLIT": out_dir / "THUMBNAIL_B_SPLIT.jpg",
        "C_TRIPTYCH": out_dir / "THUMBNAIL_C_TRIPTYCH.jpg",
    }
    _variant_hero(frames[0], headline or title, variants["A_HERO"])
    _variant_split(frames[0], frames[1], headline or title, variants["B_SPLIT"])
    _variant_triptych(frames, headline or title, variants["C_TRIPTYCH"])

    # Default final thumbnail is A; user can replace it with B or C after comparison.
    final_thumbnail = out_dir / "THUMBNAIL.jpg"
    with Image.open(variants["A_HERO"]) as hero_file:
        hero_file.convert("RGB").save(final_thumbnail, quality=95, optimize=True)

    # Compact visual comparison sheet for quick selection.
    sheet = Image.new("RGB", (1200, 300), (9, 14, 23))
    labels = ["A  HERO OBJECT", "B  SPLIT STORY", "C  TRIPTYCH"]
    for i, (key, path) in enumerate(variants.items()):
        with Image.open(path) as thumb_file:
            thumb = thumb_file.convert("RGB")
        thumb.thumbnail((384, 216), Image.Resampling.LANCZOS)
        x = 12 + i * 398
        sheet.paste(thumb, (x, 8))
        draw = ImageDraw.Draw(sheet)
        draw.text((x + 4, 232), labels[i], font=_font(21, True), fill=(238, 246, 255))
    options_path = out_dir / "THUMBNAIL_OPTIONS.jpg"
    _save(sheet, options_path)

    prompts = make_thumbnail_prompts(title, headline, topic)
    for key, prompt in prompts.items():
        (out_dir / f"THUMBNAIL_CHATGPT_PROMPT_{key}.txt").write_text(prompt, encoding="utf-8")
    # The active default prompt remains easy to find for the manual ChatGPT Images workflow.
    (out_dir / "THUMBNAIL_CHATGPT_PROMPT.txt").write_text(prompts["A_HERO"], encoding="utf-8")

    report = [
        "THUMBNAIL DESIGN REPORT",
        f"Video title: {title}",
        f"Headline: {headline or title}",
        f"Topic: {topic}",
        "Canvas: 1280x720 (16:9)",
        "A: One dominant hero frame; B: two-scene split; C: three-panel editorial triptych.",
        "The exact headline is overlaid with a local font; image models are not trusted for exact text.",
        "Default selected output: THUMBNAIL.jpg (copy of A_HERO). Compare THUMBNAIL_OPTIONS.jpg and replace with B or C if preferred.",
        "Editorial note: these are design alternatives, not measured CTR predictions.",
    ]
    (out_dir / "THUMBNAIL_DESIGN_REPORT.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    return {**variants, "DEFAULT": final_thumbnail, "OPTIONS": options_path, "HERO_FRAME": hero_raw}
