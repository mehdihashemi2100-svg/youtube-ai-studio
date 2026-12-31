from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image


REQUIRED_SIZES = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def build_icon(output_dir: Path) -> tuple[Path, Path]:
    """Build the Windows ICO from the approved YOUTUBE AI STUDIO artwork."""
    output_dir.mkdir(parents=True, exist_ok=True)
    source_path = output_dir / "app_icon_source.jpg"
    ico_path = output_dir / "app_icon.ico"
    png_path = output_dir / "app_icon.png"

    if not source_path.is_file():
        raise FileNotFoundError(f"Approved YOUTUBE AI STUDIO artwork is missing: {source_path}")

    with Image.open(source_path) as source:
        if source.format != "JPEG" or source.size != (128, 128):
            raise ValueError(f"Expected approved 128x128 JPEG icon source, got {source.format} {source.size}")
        artwork = source.convert("RGBA")
        artwork.resize((256, 256), Image.Resampling.LANCZOS).save(
            png_path, format="PNG", optimize=True
        )
        png_path_as_image = Image.open(png_path)
        try:
            png_path_as_image.save(
                ico_path,
                format="ICO",
                sizes=REQUIRED_SIZES,
            )
        finally:
            png_path_as_image.close()

    with Image.open(ico_path) as icon:
        if icon.format != "ICO":
            raise ValueError(f"Expected a Windows ICO file, got {icon.format!r}")
        missing = set(REQUIRED_SIZES) - set(icon.ico.sizes())
        if missing:
            raise ValueError(f"Generated application icon is missing sizes: {sorted(missing)}")

    if png_path.stat().st_size < 10_000 or ico_path.stat().st_size < 5_000:
        raise ValueError("Generated application icon or preview is unexpectedly small.")
    return png_path, ico_path


def main():
    parser = argparse.ArgumentParser(description="Build the approved YOUTUBE AI STUDIO Windows icon.")
    parser.add_argument("--output-dir", default="assets", help="Directory containing app_icon_source.jpg")
    args = parser.parse_args()
    png_path, ico_path = build_icon(Path(args.output_dir))
    print(f"Built approved icon: {ico_path} ({ico_path.stat().st_size} bytes)")
    print(f"Generated preview: {png_path} ({png_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
