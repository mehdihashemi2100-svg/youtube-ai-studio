from __future__ import annotations

import argparse
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


def _bezier(p0, p1, p2, p3, count: int = 150):
    points = []
    for i in range(count + 1):
        t = i / count
        u = 1.0 - t
        x = u**3*p0[0] + 3*u*u*t*p1[0] + 3*u*t*t*p2[0] + t**3*p3[0]
        y = u**3*p0[1] + 3*u*u*t*p1[1] + 3*u*t*t*p2[1] + t**3*p3[1]
        points.append((int(x), int(y)))
    return points


def _glow_line(image: Image.Image, points, color, width: int, blur: int = 20):
    layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).line(points, fill=color, width=width, joint="curve")
    image.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))
    image.alpha_composite(layer)


def _glow_dot(draw, x: int, y: int, radius: int, color):
    draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=color)


def build_icon(output_dir: Path) -> tuple[Path, Path]:
    """Create the approved film-strip / AI-network / play-button brand icon."""
    output_dir.mkdir(parents=True, exist_ok=True)
    size = 768
    image = Image.new("RGBA", (size, size), (4, 9, 24, 255))
    px = image.load()

    # Deep navy gradient with blue and warm-orange pools of light.
    for y in range(size):
        for x in range(size):
            nx, ny = x / size, y / size
            blue = max(0.0, 1.0 - math.sqrt(((nx-.77)/.58)**2 + ((ny-.25)/.55)**2))
            warm = max(0.0, 1.0 - math.sqrt(((nx-.80)/.65)**2 + ((ny-.88)/.34)**2))
            base = (4 + int(5*blue), 8 + int(13*blue), 23 + int(27*blue))
            r = min(255, base[0] + int(90*warm))
            g = min(255, base[1] + int(36*warm))
            b = min(255, base[2] + int(12*warm))
            px[x, y] = (r, g, b, 255)

    border = ImageDraw.Draw(image, "RGBA")
    border.rounded_rectangle((7, 7, size-8, size-8), radius=82,
                             outline=(26, 115, 255, 220), width=7)
    border.rounded_rectangle((16, 16, size-17, size-17), radius=74,
                             outline=(62, 177, 255, 75), width=2)

    # Circuit-board traces on the left.
    circuit = [
        [(65, 160), (126, 160), (126, 255), (190, 255)],
        [(62, 255), (100, 255), (100, 342), (158, 342)],
        [(70, 430), (132, 430), (132, 500), (190, 500)],
        [(110, 585), (154, 585), (154, 650), (236, 650)],
        [(250, 72), (250, 132), (295, 132)],
    ]
    for path in circuit:
        _glow_line(image, path, (15, 134, 255, 130), 8, 14)
    d = ImageDraw.Draw(image, "RGBA")
    for path in circuit:
        d.line(path, fill=(35, 155, 255, 225), width=5, joint="curve")
        for x, y in (path[0], path[-1]):
            d.ellipse((x-8, y-8, x+8, y+8), outline=(79, 205, 255, 240), width=5)

    # Neural-network hemisphere in the upper-right.
    cx, cy, rx, ry = 492, 180, 214, 143
    nodes = []
    for row in range(5):
        for col in range(7):
            x = cx - rx + col * (rx*2/6) + (row % 2)*13
            y = cy - ry + row * (ry*2/4) + math.sin(col*1.35+row)*12
            inside = ((x-cx)/rx)**2 + ((y-cy)/ry)**2 <= 1.08
            if inside:
                nodes.append((int(x), int(y)))
    net = Image.new("RGBA", image.size, (0, 0, 0, 0))
    nd = ImageDraw.Draw(net, "RGBA")
    for i, (x1, y1) in enumerate(nodes):
        for x2, y2 in nodes[i+1:]:
            dist = math.hypot(x2-x1, y2-y1)
            if 65 < dist < 132:
                nd.line((x1, y1, x2, y2), fill=(24, 150, 255, 115), width=3)
    image.alpha_composite(net.filter(ImageFilter.GaussianBlur(9)))
    image.alpha_composite(net)
    d = ImageDraw.Draw(image, "RGBA")
    for i, (x, y) in enumerate(nodes):
        radius = 8 if i % 4 else 11
        _glow_line(image, [(x, y), (x+1, y+1)], (28, 180, 255, 180), radius*2, 12)
        d.ellipse((x-radius, y-radius, x+radius, y+radius),
                  fill=(66, 203, 255, 235), outline=(207, 250, 255, 250), width=3)

    # A metallic film ribbon curls around the play mark.
    film = _bezier((95, 565), (170, 390), (370, 210), (520, 265), 130)
    film += _bezier((520, 265), (680, 315), (620, 560), (690, 650), 130)[1:]
    _glow_line(image, film, (46, 155, 255, 100), 108, 24)
    d = ImageDraw.Draw(image, "RGBA")
    d.line(film, fill=(225, 238, 255, 255), width=94, joint="curve")
    d.line(film, fill=(54, 75, 110, 255), width=76, joint="curve")
    d.line(film, fill=(12, 24, 49, 255), width=63, joint="curve")

    # Sprocket apertures along both edges, rotated to follow the film.
    for idx in range(8, len(film)-8, 13):
        x, y = film[idx]
        x0, y0 = film[idx-3]
        x1, y1 = film[idx+3]
        angle = math.atan2(y1-y0, x1-x0)
        nx, ny = -math.sin(angle), math.cos(angle)
        for side in (-1, 1):
            hx, hy = x + nx*29*side, y + ny*29*side
            tx, ty = math.cos(angle), math.sin(angle)
            hw, hh = 7, 15
            corners = []
            for a, b in ((-1,-1),(1,-1),(1,1),(-1,1)):
                corners.append((int(hx + a*hw*tx + b*hh*nx),
                                 int(hy + a*hw*ty + b*hh*ny)))
            d.polygon(corners, fill=(3, 10, 28, 255), outline=(9, 16, 34, 255))
    d.line(_bezier((110, 548), (195, 384), (380, 230), (514, 285), 100),
           fill=(245, 251, 255, 210), width=5, joint="curve")

    # Glowing central play emblem.
    glow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    tri = [(280, 300), (280, 510), (470, 405)]
    gd.polygon(tri, fill=(0, 148, 255, 185))
    image.alpha_composite(glow.filter(ImageFilter.GaussianBlur(30)))
    d = ImageDraw.Draw(image, "RGBA")
    d.rounded_rectangle((240, 275, 515, 535), radius=54,
                        fill=(4, 17, 47, 245), outline=(30, 147, 255, 255), width=10)
    d.polygon([(295, 320), (295, 490), (455, 405)],
              fill=(0, 155, 255, 255), outline=(177, 249, 255, 255))
    d.line([(305, 333), (305, 477)], fill=(116, 244, 255, 190), width=5)

    # Warm orange light trail across the lower edge.
    ribbon1 = _bezier((75, 650), (220, 520), (445, 675), (690, 455), 140)
    _glow_line(image, ribbon1, (255, 114, 22, 210), 18, 30)
    _glow_line(image, ribbon1, (255, 185, 68, 220), 7, 11)
    d = ImageDraw.Draw(image, "RGBA")
    d.line(ribbon1, fill=(255, 143, 42, 245), width=9, joint="curve")
    d.line(ribbon1, fill=(255, 225, 133, 255), width=3, joint="curve")

    # Tiny blue/orange reflections at the lower edge.
    d.line((160, 718, 365, 718), fill=(29, 130, 255, 190), width=5)
    d.line((410, 718, 610, 718), fill=(255, 135, 44, 190), width=5)

    # Downsample with high-quality antialiasing and generate Windows icon sizes.
    image = image.resize((512, 512), Image.Resampling.LANCZOS)
    png_path = output_dir / "app_icon.png"
    ico_path = output_dir / "app_icon.ico"
    image.save(png_path, format="PNG", optimize=True)
    image.save(ico_path, format="ICO", sizes=[(256,256),(128,128),(64,64),(48,48),(32,32),(16,16)])
    return png_path, ico_path


def main():
    parser = argparse.ArgumentParser(description="Generate the Mehdi's YouTube AI Studio Windows application icon.")
    parser.add_argument("--output-dir", default="assets", help="Output directory for app_icon.png and app_icon.ico")
    args = parser.parse_args()
    png_path, ico_path = build_icon(Path(args.output_dir))
    print(f"Generated icon: {png_path} ({png_path.stat().st_size} bytes)")
    print(f"Generated Windows ICO: {ico_path} ({ico_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
