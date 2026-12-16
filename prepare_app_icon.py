from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image


REQUIRED_SIZES = {(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)}


def build_icon(output_dir: Path) -> tuple[Path, Path]:
    """Validate the user-approved YOUTUBE AI STUDIO artwork packaged as app_icon.ico.

    The approved artwork is committed as a multi-resolution ICO. This build step
    must never redraw it or replace it with a procedural placeholder.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    ico_path = output_dir / "app_icon.ico"
    png_path = output_dir / "app_icon.png"
    if not ico_path.is_file():
        raise FileNotFoundError(f"Approved application icon is missing: {ico_path}")

    with Image.open(ico_path) as icon:
        if icon.format != "ICO":
            raise ValueError(f"Expected a Windows ICO file, got {icon.format!r}")
        available = set(icon.ico.sizes())
        missing = REQUIRED_SIZES - available
        if missing:
            raise ValueError(f"Application icon is missing sizes: {sorted(missing)}")
        icon.ico.getimage((256, 256)).convert("RGB").save(png_path, format="PNG", optimize=True)

    if png_path.stat().st_size < 10_000:
        raise ValueError("Extracted application icon preview is unexpectedly small.")
    return png_path, ico_path


def main():
    parser = argparse.ArgumentParser(description="Validate the approved YOUTUBE AI STUDIO Windows icon.")
    parser.add_argument("--output-dir", default="assets", help="Directory containing app_icon.ico")
    args = parser.parse_args()
    png_path, ico_path = build_icon(Path(args.output_dir))
    print(f"Validated approved icon: {ico_path} ({ico_path.stat().st_size} bytes)")
    print(f"Generated preview: {png_path} ({png_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
