"""Standalone, CPU-first 2D animation renderer for YouTube AI Studio.

This is an original built-in renderer, not a vendored copy of the upstream Claude
Animation Skill. It follows a storyboard/beat-based workflow and uses Pillow +
FFmpeg, so it needs no dedicated GPU, JavaScript runtime, API key, or external footage.
"""
from __future__ import annotations

import math
import os
import random
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from gis_map import draw_natural_earth_world_map, dataset_status as world_map_dataset_status

RENDERER_VERSION = "0.2.0"
SOURCE_FPS = 12  # two-drawing animation; encoded at 24 fps for standard YouTube delivery
OUTPUT_FPS = 24

_KEYWORDS: dict[str, tuple[str, ...]] = {
    "chip": ("chip", "processor", "semiconductor", "cpu", "gpu", "silicon", "transistor", "microchip"),
    "network": ("network", "neural", "artificial intelligence", "machine learning", "data", "algorithm", "internet", "cloud"),
    "server": ("server", "data center", "datacenter", "rack", "storage", "database", "computing"),
    "robot": ("robot", "robotic", "automation", "machine arm", "humanoid", "actuator"),
    "phone": ("phone", "smartphone", "mobile", "screen", "display", "camera", "app"),
    "cyber": ("cyber", "security", "privacy", "encryption", "password", "hacker", "malware", "ransomware", "firewall"),
    "space": ("space", "satellite", "orbit", "rocket", "nasa", "planet", "mars", "launch"),
    "energy": ("energy", "battery", "power", "electric", "solar", "charging", "grid", "renewable"),
    "map": ("global", "worldwide", "around the world", "international", "global supply chain", "undersea cable", "global internet", "global network", "across countries", "world map", "trade route"),
}

_PALETTE = {
    "chip": ((9, 20, 42), (20, 71, 112), (63, 224, 210), (255, 180, 88)),
    "network": ((10, 18, 43), (34, 54, 103), (95, 205, 255), (194, 155, 255)),
    "server": ((8, 24, 38), (21, 73, 78), (78, 224, 181), (255, 191, 104)),
    "robot": ((18, 22, 42), (61, 62, 105), (99, 224, 220), (255, 169, 114)),
    "phone": ((20, 18, 42), (76, 49, 97), (110, 216, 255), (246, 179, 112)),
    "cyber": ((10, 22, 38), (35, 69, 78), (82, 231, 186), (255, 105, 126)),
    "space": ((9, 14, 40), (39, 46, 108), (116, 196, 255), (240, 171, 122)),
    "energy": ((13, 28, 44), (39, 80, 83), (116, 239, 172), (255, 204, 107)),
    "map": ((8, 19, 42), (20, 55, 88), (87, 208, 221), (255, 183, 113)),
    "generic": ((12, 20, 39), (40, 56, 88), (103, 210, 232), (255, 183, 113)),
}


# Style-level palettes keep the four GUI choices distinct even when the
# lightweight Pillow renderer is selected instead of HyperFrames.
_STYLE_PALETTE = {
    "cinematic": ((3, 9, 20), (15, 29, 49), (71, 225, 211), (255, 161, 91)),
    "character_cartoon": ((12, 24, 35), (26, 52, 67), (92, 224, 185), (255, 190, 96)),
    "anime_motion_comic": ((18, 8, 35), (62, 18, 68), (92, 207, 255), (255, 166, 105)),
}


def classify_scene(scene: dict[str, Any]) -> str:
    text = " ".join([
        str(scene.get("heading", "")),
        str(scene.get("narration", ""))[:1200],
        str(scene.get("visual_summary", "")),
        " ".join(map(str, scene.get("visual_queries", []) or [])),
    ]).lower()
    scores = {kind: sum(1 for term in terms if term in text) for kind, terms in _KEYWORDS.items()}
    best = max(scores, key=scores.get) if scores else "generic"
    return best if scores.get(best, 0) else "generic"


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        ] if bold else [
            "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, max(10, int(size)))
        except Exception:
            pass
    return ImageFont.load_default()


def _text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> int:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0]


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int, max_lines: int = 2) -> list[str]:
    words = str(text or "Technology in motion").split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and _text_width(draw, candidate, font) > max_width:
            lines.append(current)
            current = word
            if len(lines) >= max_lines:
                break
        else:
            current = candidate
    if len(lines) < max_lines and current:
        lines.append(current)
    if words and len(lines) == max_lines:
        rendered = " ".join(lines)
        if len(rendered) < len(" ".join(words)):
            while lines[-1] and _text_width(draw, lines[-1] + "…", font) > max_width:
                lines[-1] = lines[-1][:-1]
            lines[-1] = lines[-1].rstrip() + "…"
    return lines or ["Technology in motion"]


def _background(width: int, height: int, kind: str, seed: int, art_style: str = "sketchbook") -> Image.Image:
    """Create one textured background per scene and reuse it for every frame."""
    if art_style in _STYLE_PALETTE:
        c0, c1, _, _ = _STYLE_PALETTE[art_style]
    else:
        c0, c1, _, _ = _PALETTE.get(kind, _PALETTE["generic"])
    y = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None, None]
    x = np.linspace(-1.0, 1.0, width, dtype=np.float32)[None, :, None]
    top = np.asarray(c0, dtype=np.float32)[None, None, :]
    bottom = np.asarray(c1, dtype=np.float32)[None, None, :]
    vignette = np.clip(1.08 - 0.22 * (x * x + (y - 0.43) ** 2), 0.68, 1.0)
    arr = top * (1.0 - y) + bottom * y
    arr = arr * vignette
    rng = np.random.default_rng(seed)
    noise = rng.normal(0.0, 2.2, size=(height, width, 1)).astype(np.float32)
    arr = np.clip(arr + noise, 0, 255).astype(np.uint8)
    image = Image.fromarray(arr, mode="RGB").convert("RGBA")
    draw = ImageDraw.Draw(image, "RGBA")
    # Fine drafting grid, restrained enough not to fight the narration captions.
    step = max(42, min(width, height) // 14)
    grid = (195, 220, 255, 15)
    for gx in range(0, width, step):
        draw.line((gx, 0, gx, height), fill=grid, width=1)
    for gy in range(0, height, step):
        draw.line((0, gy, width, gy), fill=grid, width=1)
    # Small static specks create a paper/film surface rather than a flat gradient.
    for _ in range(max(80, (width * height) // 18000)):
        px = int(rng.integers(0, width)); py = int(rng.integers(0, height))
        alpha = int(rng.integers(12, 38))
        draw.ellipse((px, py, px + 1, py + 1), fill=(235, 244, 255, alpha))
    return image


def _panel(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], fill=(6, 16, 32, 185), outline=(150, 220, 255, 75), radius=24, width=2) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _hatch(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], color: tuple[int, int, int, int], gap: int = 18) -> None:
    x0, y0, x1, y1 = box
    for x in range(x0 - (y1 - y0), x1, gap):
        draw.line((x, y1, x + (y1-y0), y0), fill=color, width=1)


def _draw_chip(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float, t: float, accent: tuple[int, int, int], warm: tuple[int, int, int]) -> None:
    size = int(scale * 0.9); half = size // 2
    box = (cx-half, cy-half, cx+half, cy+half)
    # Board and socket, with double sketch edges.
    draw.rounded_rectangle((box[0]-24, box[1]-24, box[2]+24, box[3]+24), radius=34, fill=(9, 23, 43, 225), outline=(*accent, 210), width=5)
    draw.rounded_rectangle(box, radius=26, fill=(24, 43, 67, 255), outline=(223, 234, 249, 205), width=4)
    _hatch(draw, (box[0]+10, box[1]+10, box[2]-10, box[3]-10), (180, 213, 236, 26), max(12, size//18))
    # Contact pins and traces.
    for i in range(10):
        p = -half + int((i + .5) * size / 10)
        for side in (-1, 1):
            x = cx + p; y = cy + side * (half + 27)
            draw.line((x, y-11*side, x, y+10*side), fill=(*warm, 215), width=4)
            draw.ellipse((x-4, y-4, x+4, y+4), fill=(*warm, 230))
            x2 = cx + side * (half + 27); y2 = cy + p
            draw.line((x2-11*side, y2, x2+10*side, y2), fill=(*warm, 215), width=4)
    inner = int(size * .57); ih = inner // 2
    ib = (cx-ih, cy-ih, cx+ih, cy+ih)
    draw.rounded_rectangle(ib, radius=15, fill=(5, 16, 31, 245), outline=(*accent, 255), width=5)
    scan_y = cy - ih + int((0.5 + 0.5*math.sin(t*1.8)) * inner)
    draw.line((ib[0]+10, scan_y, ib[2]-10, scan_y), fill=(*accent, 220), width=4)
    f = _font(max(15, int(size*.075)), True)
    label = "NEURAL CORE" if size > 250 else "SILICON"
    bb = draw.textbbox((0,0), label, font=f)
    draw.text((cx-(bb[2]-bb[0])//2, cy-14), label, font=f, fill=(240, 247, 255, 245))
    # Data traces radiate from the package.
    for i in range(8):
        angle = (i/8)*math.tau + t*.08
        x1 = cx + math.cos(angle)*(half+40); y1 = cy + math.sin(angle)*(half+40)
        x2 = cx + math.cos(angle)*(half+92); y2 = cy + math.sin(angle)*(half+92)
        draw.line((x1, y1, x2, y2), fill=(*accent, 120), width=3)
        r = 5 + int(2*math.sin(t*3+i))
        draw.ellipse((x2-r,y2-r,x2+r,y2+r), fill=(*warm, 210))


def _draw_network(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float, t: float, accent: tuple[int, int, int], warm: tuple[int, int, int], seed: int) -> None:
    rng = random.Random(seed)
    radius = scale * .88
    points = []
    for i in range(19):
        angle = (i/19)*math.tau + math.sin(t*.25+i)*.04
        rr = radius*(.36 + .58*rng.random())
        points.append((int(cx+math.cos(angle)*rr), int(cy+math.sin(angle)*rr*.78)))
    # Cross-links; glow paths use a second soft stroke.
    for i, p in enumerate(points):
        q = points[(i+1)%len(points)]
        draw.line((p,q), fill=(*accent,65), width=7)
        draw.line((p,q), fill=(*accent,165), width=2)
        for j in (i+4, i+9):
            if j < len(points):
                draw.line((p,points[j]), fill=(*warm,65), width=2)
    for i, (x,y) in enumerate(points):
        pulse = .5 + .5*math.sin(t*2.8+i*.9)
        r = int(7 + pulse*7)
        draw.ellipse((x-r-4,y-r-4,x+r+4,y+r+4), fill=(*accent,32))
        draw.ellipse((x-r,y-r,x+r,y+r), fill=(*accent,215), outline=(240,248,255,220), width=2)
    draw.ellipse((cx-64,cy-64,cx+64,cy+64), fill=(8,19,42,245), outline=(*warm,240), width=5)
    f = _font(25, True);label="AI"
    bb=draw.textbbox((0,0),label,font=f);draw.text((cx-(bb[2]-bb[0])/2,cy-17),label,font=f,fill=(255,255,255,255))


def _draw_servers(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float, t: float, accent: tuple[int,int,int], warm: tuple[int,int,int]) -> None:
    racks = 3; rack_w=int(scale*.42); rack_h=int(scale*1.25); gap=int(scale*.11)
    start=cx-(racks*rack_w+(racks-1)*gap)//2; top=cy-rack_h//2
    for r in range(racks):
        x=start+r*(rack_w+gap)
        draw.rounded_rectangle((x,top,x+rack_w,top+rack_h),radius=18,fill=(7,18,35,235),outline=(*accent,220),width=4)
        for n in range(5):
            yy=top+18+n*int((rack_h-45)/5)
            draw.rounded_rectangle((x+13,yy,x+rack_w-13,yy+int(rack_h*.13)),radius=7,fill=(25,44,66,245),outline=(150,210,240,100),width=1)
            pulse=.5+.5*math.sin(t*3.2+n+r*1.4)
            for led in range(3):
                lc=accent if led==0 else warm
                xx=x+rack_w-29-led*17
                draw.ellipse((xx-4,yy+10,xx+4,yy+18),fill=(*lc,int(100+150*pulse)))
    # Fibre/data lanes.
    for i in range(5):
        yy=top-22-i*10
        draw.arc((start-35,yy,start+racks*rack_w+(racks-1)*gap+35,yy+65),180,355,fill=(*warm,105),width=3)


def _draw_robot(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float, t: float, accent: tuple[int,int,int], warm: tuple[int,int,int]) -> None:
    body_w=int(scale*.48);body_h=int(scale*.58);head=int(scale*.38)
    # torso and chest window
    draw.rounded_rectangle((cx-body_w//2,cy-body_h//5,cx+body_w//2,cy+body_h),radius=38,fill=(21,43,65,255),outline=(*accent,245),width=5)
    draw.rounded_rectangle((cx-head//2,cy-body_h//5-head-15,cx+head//2,cy-body_h//5-15),radius=28,fill=(28,50,72,255),outline=(235,241,248,225),width=4)
    draw.rounded_rectangle((cx-head*.34,cy-body_h//5-head*.55,cx+head*.34,cy-body_h//5-head*.24),radius=14,fill=(5,19,35,255),outline=(*warm,220),width=3)
    for dx in (-head*.17,head*.17):
        y=cy-body_h//5-head*.39; r=8+int(3*math.sin(t*4))
        draw.ellipse((cx+dx-r,y-r,cx+dx+r,y+r),fill=(*accent,255))
    # arms with shoulder/elbow joints
    for side in (-1,1):
        shoulder=(cx+side*(body_w//2-5),cy+10)
        a1=math.sin(t*1.8+side)*.28
        elbow=(int(shoulder[0]+side*scale*.28),int(shoulder[1]+scale*(.28+a1)))
        wrist=(int(elbow[0]+side*scale*.17),int(elbow[1]+scale*(.24-a1*.45)))
        draw.line((shoulder,elbow),fill=(215,230,244,235),width=23)
        draw.line((elbow,wrist),fill=(*accent,235),width=18)
        for x,y in (shoulder,elbow,wrist):draw.ellipse((x-16,y-16,x+16,y+16),fill=(16,32,53,255),outline=(*warm,230),width=4)
        draw.line((wrist[0],wrist[1],wrist[0]+side*28,wrist[1]+8),fill=(240,245,250,245),width=7)
    # heart of machine
    pulse= .5+.5*math.sin(t*2.4)
    r=int(scale*.08+4*pulse)
    draw.ellipse((cx-r,cy+body_h*.36-r,cx+r,cy+body_h*.36+r),fill=(*warm,235),outline=(255,255,255,210),width=2)


def _draw_phone(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float, t: float, accent: tuple[int,int,int], warm: tuple[int,int,int]) -> None:
    w=int(scale*.57);h=int(scale*1.23);box=(cx-w//2,cy-h//2,cx+w//2,cy+h//2)
    draw.rounded_rectangle((box[0]-8,box[1]-8,box[2]+8,box[3]+8),radius=48,fill=(232,238,247,255),outline=(*warm,200),width=3)
    draw.rounded_rectangle(box,radius=42,fill=(5,13,30,255),outline=(*accent,255),width=5)
    draw.rounded_rectangle((box[0]+18,box[1]+28,box[2]-18,box[3]-28),radius=26,fill=(22,42,67,255))
    # UI cards move upward like a scrolling interface.
    for i in range(4):
        yy=box[1]+75+i*int(h*.19)+int((t*28)%22)
        yy=min(yy,box[3]-90)
        draw.rounded_rectangle((box[0]+34,yy,box[2]-34,yy+int(h*.12)),radius=13,fill=(36,65,92,245),outline=(*accent,145),width=2)
        draw.rounded_rectangle((box[0]+52,yy+16,box[0]+52+int(w*.32),yy+25),radius=5,fill=(*warm,210))
        draw.rounded_rectangle((box[0]+52,yy+38,box[2]-56,yy+45),radius=4,fill=(180,209,232,150))
    draw.rounded_rectangle((cx-32,box[1]+10,cx+32,box[1]+17),radius=5,fill=(170,187,204,220))


def _draw_cyber(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float, t: float, accent: tuple[int,int,int], warm: tuple[int,int,int]) -> None:
    r=int(scale*.78);points=[(cx,cy-r),(cx+r*.66,cy-r*.65),(cx+r*.58,cy+r*.36),(cx,cy+r),(cx-r*.58,cy+r*.36),(cx-r*.66,cy-r*.65)]
    draw.polygon(points,fill=(9,29,48,230),outline=(*accent,255),width=5)
    draw.line(points+[points[0]],fill=(236,246,255,190),width=3,joint="curve")
    # Lock
    lock_w=int(scale*.42);lock_h=int(scale*.34);ly=cy-int(scale*.1)
    draw.arc((cx-lock_w*.32,ly-lock_h*.65,cx+lock_w*.32,ly+lock_h*.25),180,360,fill=(*warm,255),width=12)
    draw.rounded_rectangle((cx-lock_w//2,ly,cx+lock_w//2,ly+lock_h),radius=18,fill=(*accent,225),outline=(245,250,255,245),width=3)
    draw.ellipse((cx-9,ly+lock_h*.30,cx+9,ly+lock_h*.48),fill=(8,26,43,255))
    draw.rounded_rectangle((cx-5,ly+lock_h*.43,cx+5,ly+lock_h*.78),radius=3,fill=(8,26,43,255))
    # scanning arcs
    scan=(t*50)%360
    draw.arc((cx-r-25,cy-r-25,cx+r+25,cy+r+25),scan,scan+110,fill=(*warm,210),width=5)


def _draw_space(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float, t: float, accent: tuple[int,int,int], warm: tuple[int,int,int], seed:int) -> None:
    rng=random.Random(seed)
    for _ in range(34):
        x=int(cx-scale*1.05+rng.random()*scale*2.1);y=int(cy-scale*.75+rng.random()*scale*1.5)
        rr=1+int(rng.random()*3)
        draw.ellipse((x-rr,y-rr,x+rr,y+rr),fill=(226,237,255,int(110+100*rng.random())))
    pr=int(scale*.34);px=cx-int(scale*.20);py=cy+int(scale*.09)
    draw.ellipse((px-pr,py-pr,px+pr,py+pr),fill=(49,77,137,255),outline=(*accent,255),width=4)
    draw.arc((px-pr*.72,py-pr*.85,px+pr*.72,py+pr*.85),70,290,fill=(*warm,190),width=6)
    # orbital path and moving satellite
    orbit=(cx-scale*.92,cy-scale*.50,cx+scale*.92,cy+scale*.50)
    draw.ellipse(orbit,outline=(*accent,180),width=4)
    a=t*.75; sx=cx+math.cos(a)*scale*.92;sy=cy+math.sin(a)*scale*.5
    draw.line((sx-36,sy,sx+36,sy),fill=(230,242,255,235),width=8)
    draw.line((sx,sy-25,sx,sy+25),fill=(230,242,255,235),width=7)
    for sign in (-1,1):
        draw.polygon([(sx+sign*35,sy-20),(sx+sign*75,sy-30),(sx+sign*75,sy+30),(sx+sign*35,sy+20)],fill=(*accent,200),outline=(240,248,255,220))


def _draw_energy(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float, t: float, accent: tuple[int,int,int], warm: tuple[int,int,int]) -> None:
    w=int(scale*1.18);h=int(scale*.68);box=(cx-w//2,cy-h//2,cx+w//2,cy+h//2)
    draw.rounded_rectangle(box,radius=28,fill=(7,26,44,235),outline=(*accent,255),width=7)
    nub_w=int(scale*.11);draw.rounded_rectangle((box[2],cy-h*.2,box[2]+nub_w,cy+h*.2),radius=8,fill=(*warm,245))
    fill_w=int((w-35)*(.38+.58*(.5+.5*math.sin(t*1.4))))
    draw.rounded_rectangle((box[0]+16,box[1]+16,box[0]+16+fill_w,box[3]-16),radius=16,fill=(*accent,210))
    # lightning mark
    pts=[(cx+12,cy-h*.32),(cx-18,cy+4),(cx+6,cy+4),(cx-8,cy+h*.32),(cx+28,cy-h*.02),(cx+5,cy-h*.02)]
    draw.polygon(pts,fill=(255,244,213,245))


def _draw_generic(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float, t: float, accent: tuple[int,int,int], warm: tuple[int,int,int], seed:int) -> None:
    rng=random.Random(seed)
    radius=int(scale*.74)
    draw.ellipse((cx-radius,cy-radius,cx+radius,cy+radius),fill=(6,17,37,220),outline=(*accent,220),width=4)
    for i in range(4):
        rr=int(radius*(.35+i*.19));offset=int(8*math.sin(t*1.4+i))
        draw.ellipse((cx-rr-offset,cy-rr,cx+rr+offset,cy+rr),outline=(*(warm if i%2 else accent),120+i*25),width=3)
    for i in range(12):
        angle=math.tau*i/12+t*.2;rr=radius*(.48+.12*math.sin(t+i))
        x=int(cx+math.cos(angle)*rr);y=int(cy+math.sin(angle)*rr)
        draw.ellipse((x-7,y-7,x+7,y+7),fill=(*accent,230))



@lru_cache(maxsize=12)
def _cached_natural_earth_layer(width: int, height: int, cx: int, cy: int, scale_key: int,
                               accent: tuple[int, int, int], warm: tuple[int, int, int]) -> Image.Image | None:
    """Rasterize static country outlines once per scene geometry, not once per frame."""
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    layer_draw = ImageDraw.Draw(layer, "RGBA")
    if not draw_natural_earth_world_map(layer_draw, cx, cy, scale_key / 100.0, accent, warm):
        return None
    return layer


def _draw_global_map(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float, t: float,
                     accent: tuple[int, int, int], warm: tuple[int, int, int],
                     country_layer_drawn: bool = False) -> None:
    """Draw country polygons from Natural Earth; use a labelled schematic fallback only if absent."""
    if country_layer_drawn or draw_natural_earth_world_map(draw, cx, cy, scale, accent, warm):
        # Abstract links are illustrative overlays, not authoritative cable or trade routes.
        nodes=[(-.78,-.10),(-.48,.20),(.04,-.20),(.10,.23),(.65,-.12),(.88,.46)]
        routes=[(0,2),(2,4),(4,5),(0,1),(1,3),(3,4)]
        def xy(point): return (int(cx + point[0]*scale), int(cy + point[1]*scale))
        for k,(a,b) in enumerate(routes):
            x1,y1=xy(nodes[a]);x2,y2=xy(nodes[b]); bend=(y1+y2)//2-int(scale*.20)
            pts=[]
            for n in range(25):
                u=n/24;v=1-u
                pts.append((int(v*v*x1+2*v*u*((x1+x2)//2)+u*u*x2), int(v*v*y1+2*v*u*bend+u*u*y2)))
            draw.line(pts,fill=(*warm,65),width=2)
            u=(t*.20+k*.17)%1.0;v=1-u
            mx=int(v*v*x1+2*v*u*((x1+x2)//2)+u*u*x2);my=int(v*v*y1+2*v*u*bend+u*u*y2)
            draw.ellipse((mx-7,my-7,mx+7,my+7),fill=(*warm,220))
        label="COUNTRY BOUNDARIES • ILLUSTRATIVE LINKS";font=_font(max(12,int(scale*.055)),True)
        box=draw.textbbox((0,0),label,font=font);draw.text((cx-(box[2]-box[0])//2,cy-int(.78*scale)),label,font=font,fill=(241,248,255,235))
        return
    # Coarse continent silhouettes are intentionally schematic: they communicate global
    # connectivity but must never be presented as precise borders, routes or coordinates.
    shapes = [
        [(-1.12,-.24),(-.98,-.43),(-.72,-.48),(-.55,-.35),(-.45,-.15),(-.62,.02),(-.77,.10),(-.92,.02)],
        [(-.67,.10),(-.48,.03),(-.33,.18),(-.40,.42),(-.51,.62),(-.60,.43),(-.68,.22)],
        [(-.20,-.30),(-.03,-.40),(.19,-.35),(.28,-.20),(.15,-.10),(-.05,-.12)],
        [(-.10,-.08),(.14,-.12),(.28,.05),(.22,.38),(.08,.61),(-.08,.47),(-.18,.19)],
        [(.18,-.35),(.48,-.46),(.88,-.32),(1.13,-.10),(1.03,.11),(.86,.16),(.75,.34),(.48,.26),(.34,.08),(.19,-.08)],
        [(.70,.39),(.94,.34),(1.02,.51),(.87,.65),(.70,.57)],
    ]
    def xy(point): return (int(cx + point[0]*scale), int(cy + point[1]*scale))
    # Graticule is a visual aid only; no latitude/longitude values are implied.
    for frac in (-.48,-.24,0,.24,.48):
        y=cy+int(frac*scale)
        draw.arc((cx-int(1.16*scale),y-int(.25*scale),cx+int(1.16*scale),y+int(.25*scale)),0,180,fill=(*accent,38),width=2)
    for shape in shapes:
        pts=[xy(point) for point in shape]
        draw.polygon(pts,fill=(*accent,48),outline=(*accent,215))
        draw.line(pts+[pts[0]],fill=(230,244,255,120),width=2,joint="curve")
    # Generic network nodes on broad continental regions, not city pins.
    nodes=[(-.78,-.10),(-.48,.20),(.04,-.20),(.10,.23),(.65,-.12),(.88,.46)]
    routes=[(0,2),(2,4),(4,5),(0,1),(1,3),(3,4)]
    for k,(a,b) in enumerate(routes):
        x1,y1=xy(nodes[a]);x2,y2=xy(nodes[b])
        bend=(y1+y2)//2-int(scale*.20)
        pts=[]
        for n in range(25):
            u=n/24;v=1-u
            x=int(v*v*x1+2*v*u*((x1+x2)//2)+u*u*x2)
            y=int(v*v*y1+2*v*u*bend+u*u*y2)
            pts.append((x,y))
        draw.line(pts,fill=(*warm,82),width=3)
        u=(t*.20+k*.17)%1.0;v=1-u
        mx=int(v*v*x1+2*v*u*((x1+x2)//2)+u*u*x2)
        my=int(v*v*y1+2*v*u*bend+u*u*y2)
        r=7+int(3*(.5+.5*math.sin(t*3+k)))
        draw.ellipse((mx-r-6,my-r-6,mx+r+6,my+r+6),fill=(*warm,40))
        draw.ellipse((mx-r,my-r,mx+r,my+r),fill=(*warm,245),outline=(255,255,255,220),width=2)
    for i,(nx,ny) in enumerate(nodes):
        x,y=xy((nx,ny));r=8+(i%3)*2
        draw.ellipse((x-r-5,y-r-5,x+r+5,y+r+5),fill=(*accent,42))
        draw.ellipse((x-r,y-r,x+r,y+r),fill=(*accent,235),outline=(240,248,255,220),width=2)
    label="GLOBAL CONNECTIONS";font=_font(max(15,int(scale*.085)),True)
    box=draw.textbbox((0,0),label,font=font);draw.text((cx-(box[2]-box[0])//2,cy-int(.78*scale)),label,font=font,fill=(241,248,255,235))



def _draw_anime_motion_comic_guide(draw: ImageDraw.ImageDraw, x: int, y: int, scale: float,
                            t: float, accent: tuple[int, int, int],
                            warm: tuple[int, int, int]) -> None:
    """Draw a recurring anime-inspired guide character with simple animated gestures.

    This is an original procedural motion-comic character, not a full frame-by-frame anime rig.
    """
    s = max(24.0, float(scale))
    bounce = math.sin(t * 2.0) * s * 0.035
    head_y = int(y - s * 0.72 + bounce)
    head_w, head_h = int(s * 0.66), int(s * 0.72)
    hair = [(x-head_w//2, head_y+head_h//2), (x-head_w//2+int(s*.04), head_y-int(s*.18)),
            (x-int(s*.28), head_y-int(s*.52)), (x-int(s*.08), head_y-int(s*.36)),
            (x+int(s*.05), head_y-int(s*.60)), (x+int(s*.18), head_y-int(s*.34)),
            (x+head_w//2, head_y-int(s*.12)), (x+head_w//2, head_y+head_h//2)]
    draw.polygon(hair, fill=(26, 22, 52, 255), outline=(8, 8, 20, 255))
    draw.ellipse((x-head_w//2, head_y, x+head_w//2, head_y+head_h),
                 fill=(255, 220, 190, 255), outline=(35, 25, 45, 255), width=max(2, int(s*.025)))
    draw.rectangle((x-int(s*.10), head_y+head_h-int(s*.04),
                    x+int(s*.10), head_y+head_h+int(s*.20)), fill=(237, 177, 144, 255))
    eye_y = head_y + int(head_h*.48)
    eye_w, eye_h = max(3, int(s*.11)), max(4, int(s*.16))
    for eye_x in (x-int(s*.17), x+int(s*.17)):
        draw.ellipse((eye_x-eye_w, eye_y-eye_h, eye_x+eye_w, eye_y+eye_h),
                     fill=(255,255,255,255), outline=(30,25,48,255), width=2)
        draw.ellipse((eye_x-int(s*.035), eye_y-int(s*.025),
                      eye_x+int(s*.035), eye_y+int(s*.085)), fill=(31,72,112,255))
        draw.ellipse((eye_x-int(s*.015), eye_y-int(s*.065),
                      eye_x+int(s*.012), eye_y-int(s*.035)), fill=(255,255,255,255))
    mouth_h = int(s*(.035 + .045*(.5+.5*math.sin(t*7.0))))
    draw.ellipse((x-int(s*.07), head_y+int(head_h*.77),
                  x+int(s*.07), head_y+int(head_h*.77)+mouth_h), fill=(124,42,63,255))
    shoulder_y = head_y + head_h + int(s*.22)
    torso_bottom = shoulder_y + int(s*1.05)
    draw.polygon([(x-int(s*.37), shoulder_y), (x-int(s*.17), shoulder_y-int(s*.08)),
                  (x, shoulder_y+int(s*.05)), (x+int(s*.17), shoulder_y-int(s*.08)),
                  (x+int(s*.37), shoulder_y), (x+int(s*.31), torso_bottom),
                  (x-int(s*.31), torso_bottom)],
                 fill=(28, 62, 104, 255), outline=(9, 14, 35, 255))
    draw.polygon([(x, shoulder_y+int(s*.06)), (x-int(s*.11), shoulder_y+int(s*.25)),
                  (x, shoulder_y+int(s*.50)), (x+int(s*.11), shoulder_y+int(s*.25))],
                 fill=(238,244,255,255), outline=(80,95,130,255))
    draw.line((x, shoulder_y+int(s*.50), x, torso_bottom-int(s*.05)),
              fill=(*warm,245), width=max(3,int(s*.035)))
    swing = math.sin(t*2.6) * s * .18
    shoulder = (x-int(s*.29), shoulder_y+int(s*.18))
    elbow = (x-int(s*.52), shoulder_y+int(s*.55)+int(swing*.25))
    hand = (x-int(s*.66), shoulder_y+int(s*.42)+int(swing))
    draw.line((shoulder, elbow, hand), fill=(255,220,190,255), width=max(5,int(s*.12)), joint="curve")
    draw.ellipse((hand[0]-int(s*.07),hand[1]-int(s*.07),hand[0]+int(s*.07),hand[1]+int(s*.07)),
                 fill=(255,220,190,255), outline=(35,25,45,255), width=2)
    shoulder2 = (x+int(s*.29), shoulder_y+int(s*.18))
    elbow2 = (x+int(s*.49), shoulder_y+int(s*.48)-int(swing*.18))
    hand2 = (x+int(s*.58), shoulder_y+int(s*.36)-int(swing*.36))
    draw.line((shoulder2, elbow2, hand2), fill=(255,220,190,255), width=max(5,int(s*.12)), joint="curve")
    draw.ellipse((hand2[0]-int(s*.07),hand2[1]-int(s*.07),hand2[0]+int(s*.07),hand2[1]+int(s*.07)),
                 fill=(255,220,190,255), outline=(35,25,45,255), width=2)
    for j in range(3):
        px = x + int(s*(.43 + j*.12))
        py = head_y - int(s*(.12 + .10*math.sin(t*1.7+j)))
        r = max(2, int(s*.025))
        draw.line((px-r*2,py,px+r*2,py), fill=(*warm,190), width=2)
        draw.line((px,py-r*2,px,py+r*2), fill=(*warm,190), width=2)



def _draw_character_cartoon_guide(draw: ImageDraw.ImageDraw, x: int, y: int, scale: float,
                                  t: float, accent: tuple[int, int, int],
                                  warm: tuple[int, int, int]) -> None:
    """Draw a separate friendly 2D cartoon presenter with rounded shapes and expressive motion."""
    s = max(24.0, float(scale))
    bounce = math.sin(t * 2.7) * s * 0.025
    hy = int(y - s * 0.76 + bounce)
    hw, hh = int(s * .76), int(s * .78)
    outline = (31, 35, 48, 255)
    skin = (255, 211, 166, 255)
    ear = max(5, int(s * .10))
    draw.ellipse((x-hw//2-ear, hy+int(s*.30), x-hw//2+ear, hy+int(s*.52)),
                 fill=skin, outline=outline, width=max(2,int(s*.025)))
    draw.ellipse((x+hw//2-ear, hy+int(s*.30), x+hw//2+ear, hy+int(s*.52)),
                 fill=skin, outline=outline, width=max(2,int(s*.025)))
    draw.ellipse((x-hw//2, hy, x+hw//2, hy+hh),
                 fill=skin, outline=outline, width=max(2,int(s*.035)))
    # Rounded hair cap and side locks: a softer, simpler silhouette than the anime mode.
    hair = (43, 48, 72, 255)
    draw.pieslice((x-hw//2-int(s*.02), hy-int(s*.06),
                   x+hw//2+int(s*.02), hy+int(s*.60)),
                  180, 360, fill=hair, outline=outline, width=max(2,int(s*.025)))
    draw.ellipse((x-hw//2-int(s*.01),hy+int(s*.27),x-hw//2+int(s*.16),hy+int(s*.64)),
                 fill=hair, outline=outline, width=2)
    draw.ellipse((x+hw//2-int(s*.15),hy+int(s*.27),x+hw//2+int(s*.01),hy+int(s*.64)),
                 fill=hair, outline=outline, width=2)
    eye_y = hy + int(hh*.48)
    spacing = int(s*.19)
    blink = abs(math.sin(t*2.9)) > .985
    for eye_x in (x-spacing, x+spacing):
        brow_y = eye_y - int(s*.17) + int(math.sin(t*1.6+eye_x)*s*.008)
        draw.arc((eye_x-int(s*.105),brow_y-int(s*.025),eye_x+int(s*.105),brow_y+int(s*.10)),
                 190,350,fill=outline,width=max(2,int(s*.035)))
        if blink:
            draw.line((eye_x-int(s*.075),eye_y,eye_x+int(s*.075),eye_y),
                      fill=outline,width=max(2,int(s*.04)))
        else:
            draw.ellipse((eye_x-int(s*.075),eye_y-int(s*.10),eye_x+int(s*.075),eye_y+int(s*.10)),
                         fill=(255,255,255,255),outline=outline,width=2)
            pupil_x = eye_x + int(math.sin(t*1.1)*s*.018)
            draw.ellipse((pupil_x-int(s*.035),eye_y-int(s*.045),pupil_x+int(s*.035),eye_y+int(s*.045)),
                         fill=(50,91,117,255))
            draw.ellipse((pupil_x-int(s*.014),eye_y-int(s*.065),pupil_x+int(s*.008),eye_y-int(s*.045)),
                         fill=(255,255,255,255))
    draw.ellipse((x-int(s*.025),hy+int(s*.49),x+int(s*.025),hy+int(s*.55)),
                 fill=(218,143,112,190))
    blush = (242,125,125,95)
    draw.ellipse((x-int(s*.29),hy+int(s*.59),x-int(s*.19),hy+int(s*.67)),fill=blush)
    draw.ellipse((x+int(s*.19),hy+int(s*.59),x+int(s*.29),hy+int(s*.67)),fill=blush)
    smile = int(s*(.055+.035*(.5+.5*math.sin(t*4.0))))
    draw.arc((x-int(s*.12),hy+int(s*.61),x+int(s*.12),hy+int(s*.61)+smile*2),
             8,172,fill=(126,53,62,255),width=max(2,int(s*.035)))
    shoulder_y = hy + hh + int(s*.16)
    torso_bottom = shoulder_y + int(s*.92)
    draw.rounded_rectangle((x-int(s*.13),shoulder_y-int(s*.03),x+int(s*.13),shoulder_y+int(s*.28)),
                           radius=max(3,int(s*.04)),fill=skin,outline=outline,width=2)
    draw.rounded_rectangle((x-int(s*.39),shoulder_y,x+int(s*.39),torso_bottom),
                           radius=max(8,int(s*.16)),fill=(31,119,135,255),
                           outline=outline,width=max(2,int(s*.035)))
    draw.polygon([(x,shoulder_y+int(s*.10)),(x-int(s*.12),shoulder_y+int(s*.25)),
                  (x,shoulder_y+int(s*.68)),(x+int(s*.12),shoulder_y+int(s*.25))],
                 fill=(255,246,220,255),outline=outline)
    draw.ellipse((x-int(s*.035),shoulder_y+int(s*.36),x+int(s*.035),shoulder_y+int(s*.43)),
                 fill=(*warm,255))
    swing = math.sin(t*2.2)*s*.22
    left_shoulder=(x-int(s*.31),shoulder_y+int(s*.17))
    left_elbow=(x-int(s*.50),shoulder_y+int(s*.43)+int(swing*.25))
    left_hand=(x-int(s*.59),shoulder_y+int(s*.23)+int(swing))
    right_shoulder=(x+int(s*.31),shoulder_y+int(s*.17))
    right_elbow=(x+int(s*.51),shoulder_y+int(s*.48)-int(swing*.22))
    right_hand=(x+int(s*.62),shoulder_y+int(s*.30)-int(swing*.55))
    for shoulder,elbow,hand in ((left_shoulder,left_elbow,left_hand),(right_shoulder,right_elbow,right_hand)):
        draw.line((shoulder,elbow,hand),fill=skin,width=max(5,int(s*.12)),joint="curve")
        palm=max(4,int(s*.075))
        draw.ellipse((hand[0]-palm,hand[1]-palm,hand[0]+palm,hand[1]+palm),
                     fill=skin,outline=outline,width=2)
    for j in range(3):
        px=x+int(s*(.48+j*.12))
        py=hy-int(s*(.06+.06*math.sin(t*1.9+j)))
        r=max(2,int(s*.025))
        draw.ellipse((px-r,py-r,px+r,py+r),fill=(*accent,210))


def render_scene_frame(scene: dict[str, Any], scene_index: int, local_time: float, duration: float,
                       width: int, height: int, background: Image.Image | None = None,
                       art_style: str = "sketchbook") -> Image.Image:
    kind = classify_scene(scene)
    seed = (scene_index + 1) * 7919
    _, _, accent, warm = (_STYLE_PALETTE[art_style] if art_style in _STYLE_PALETTE else _PALETTE[kind])
    image = background.copy() if background is not None else _background(width, height, kind, seed, art_style)
    draw = ImageDraw.Draw(image, "RGBA")
    portrait = height > width
    margin = int(min(width, height) * .075)

    # Header hierarchy: small editorial eyebrow and a short, legible title.
    eyebrow_font = _font(max(15, int(min(width,height)*.026)), True)
    title_size = max(26, int(min(width,height)*(.066 if portrait else .055)))
    title_font = _font(title_size, True)
    eyebrow = f"FIELD NOTES  /  {scene_index:02d}"
    draw.text((margin, margin), eyebrow, font=eyebrow_font, fill=(*accent,245))
    heading = str(scene.get("heading") or "A system in motion").strip()
    max_title_width = width - 2*margin
    lines = _wrap_text(draw, heading, title_font, max_title_width, max_lines=2)
    title_y = margin + int(min(width,height)*.065)
    for line in lines:
        draw.text((margin+2,title_y+3),line,font=title_font,fill=(0,0,0,125),stroke_width=0)
        draw.text((margin,title_y),line,font=title_font,fill=(247,250,255,250),stroke_width=0)
        title_y += int(title_size*1.14)

    # Visual field sits between title and lower-third area. The safe composition
    # changes with aspect ratio rather than stretching a landscape design vertically.
    field_top = int(height*(.30 if portrait else .27))
    field_bottom = int(height*(.78 if portrait else .83))
    cx = width//2 + int(math.sin(local_time*.18+scene_index)*width*.012)
    cy = (field_top+field_bottom)//2 + int(math.sin(local_time*.55)*height*.012)
    scale = min(width*.34, (field_bottom-field_top)*.39)
    anime_motion_comic = art_style == "anime_motion_comic"
    character_cartoon = art_style == "character_cartoon"
    presenter_style = anime_motion_comic or character_cartoon
    if presenter_style:
        cx = int(width * .36) + int(math.sin(local_time*.22)*width*.008)
        scale = min(width*.24, (field_bottom-field_top)*.30)
    country_layer_drawn = False
    if kind == "map" and world_map_dataset_status().get("available"):
        # Keep the geographical layer stable and cached; animate only illustrative links.
        cx, cy = width//2, (field_top+field_bottom)//2
        layer = _cached_natural_earth_layer(width, height, cx, cy, int(round(scale*1.18*100)), accent, warm)
        if layer is not None:
            image = Image.alpha_composite(image, layer)
            draw = ImageDraw.Draw(image, "RGBA")
            country_layer_drawn = True

    # Orbit lines and tiny live markers give even a static metaphor a sense of motion.
    draw.ellipse((cx-scale*1.3,cy-scale*.88,cx+scale*1.3,cy+scale*.88),outline=(*accent,42),width=2)
    pulse=.5+.5*math.sin(local_time*2.1)
    dot_x=cx+math.cos(local_time*.9)*scale*1.3;dot_y=cy+math.sin(local_time*.9)*scale*.88
    draw.ellipse((dot_x-5-pulse*3,dot_y-5-pulse*3,dot_x+5+pulse*3,dot_y+5+pulse*3),fill=(*warm,210))

    factor = .78 if anime_motion_comic else (.82 if character_cartoon else 1.0)
    if kind == "chip": _draw_chip(draw,cx,cy,scale*1.05*factor,local_time,accent,warm)
    elif kind == "network": _draw_network(draw,cx,cy,scale*1.25*factor,local_time,accent,warm,seed)
    elif kind == "server": _draw_servers(draw,cx,cy,scale*1.20*factor,local_time,accent,warm)
    elif kind == "robot": _draw_robot(draw,cx,cy,scale*1.28*factor,local_time,accent,warm)
    elif kind == "phone": _draw_phone(draw,cx,cy,scale*1.25*factor,local_time,accent,warm)
    elif kind == "cyber": _draw_cyber(draw,cx,cy,scale*1.22*factor,local_time,accent,warm)
    elif kind == "space": _draw_space(draw,cx,cy,scale*1.28*factor,local_time,accent,warm,seed)
    elif kind == "energy": _draw_energy(draw,cx,cy,scale*1.32*factor,local_time,accent,warm)
    elif kind == "map": _draw_global_map(draw,cx,cy,scale*1.18*factor,local_time,accent,warm,country_layer_drawn)
    else: _draw_generic(draw,cx,cy,scale*1.3*factor,local_time,accent,warm,seed)
    if presenter_style:
        guide_x = int(width * .77)
        guide_scale = min(width*.205, (field_bottom-field_top)*.285)
        guide_y = cy + int(guide_scale*.95)
        if anime_motion_comic:
            _draw_anime_motion_comic_guide(draw, guide_x, guide_y, guide_scale, local_time, accent, warm)
        else:
            _draw_character_cartoon_guide(draw, guide_x, guide_y, guide_scale, local_time, accent, warm)
        draw.arc((int(width*.43), field_top+int(height*.08), int(width*.88), field_bottom-int(height*.06)),
                 190, 340, fill=(*warm,155), width=max(2,int(min(width,height)*.006)))
        draw.ellipse((int(width*.54), cy-int(scale*.20), int(width*.54)+12, cy-int(scale*.20)+12),
                     fill=(*warm,220))

    # Hand-drafted accent marks and two short context tags, not generated statistics.
    ax = margin; ay = field_bottom + int(height*.025)
    draw.line((ax,ay,ax+int(width*.16),ay),fill=(*accent,190),width=4)
    tags = [kind.upper().replace("_"," "), "ANIMATED EXPLAINER"]
    tag_font=_font(max(13,int(min(width,height)*.022)),True)
    for j,tag in enumerate(tags):
        x=margin+j*int(width*.48)
        bb=draw.textbbox((0,0),tag,font=tag_font)
        draw.rounded_rectangle((x,ay+14,x+(bb[2]-bb[0])+26,ay+51),radius=14,fill=(5,14,30,155),outline=(*accent,105),width=1)
        draw.text((x+13,ay+20),tag,font=tag_font,fill=(222,237,249,225))

    # Gentle hand-drawn hatch accents in the corners, away from the subtitle safe area.
    hatch_y = min(height-int(height*.15), field_bottom+int(height*.10))
    for i in range(5):
        x=width-margin-int(width*.19)+i*16
        draw.line((x,hatch_y,x+32,hatch_y-24),fill=(*warm,58),width=2)

    if art_style == "sketchbook":
        # Procedural hand-drafted details: offset ink echoes, paper specks and restrained hatch
        # accents. This is an original illustrated style, not a copy of the upstream Skill.
        rng = random.Random(seed + int(local_time * 2.0))
        sketch = ImageDraw.Draw(image, "RGBA")
        for _ in range(max(12, width // 24)):
            px = rng.randint(margin, max(margin, width - margin))
            py = rng.randint(field_top, max(field_top, field_bottom))
            length = rng.randint(3, 10)
            sketch.line((px, py, px + length, py - rng.randint(1, 4)), fill=(*warm, 25), width=1)
        for j in range(3):
            ox = margin + j * 13
            sketch.line((ox, field_top + 10, ox + 32, field_top + 10 - 5), fill=(*accent, 55), width=2)
    # Fade only the first/last few frames of each beat to make scene changes calm.
    fade = min(1.0, max(0.0, local_time/.38), max(0.0,(duration-local_time)/.34))
    if fade < .999:
        black=Image.new("RGBA",image.size,(2,6,14,255))
        image=Image.blend(black,image,fade)
    return image.convert("RGB")


def render_2d_video(ffmpeg: str, scenes: list[dict[str, Any]], durations: list[float], output: str | Path,
                    width: int, height: int, cancel_event: Any = None,
                    progress: Callable[[str], None] | None = None,
                    source_fps: int = SOURCE_FPS, output_fps: int = OUTPUT_FPS,
                    art_style: str = "sketchbook") -> dict[str, Any]:
    """Render a standalone 2D picture track by streaming raw frames to FFmpeg."""
    if not scenes or len(scenes) != len(durations):
        raise ValueError("2D renderer needs matching non-empty scene and duration arrays.")
    if width < 320 or height < 320 or width > 3840 or height > 3840:
        raise ValueError("Unsupported 2D render dimensions.")
    if source_fps not in (8, 10, 12, 15, 24):
        raise ValueError("Unsupported 2D source frame rate.")
    target=Path(output);target.parent.mkdir(parents=True,exist_ok=True)
    temp=target.with_name(target.stem+".partial"+target.suffix)
    total_seconds=sum(max(.1,float(x)) for x in durations)
    frame_acc=0.0;frames_total=0
    for d in durations:
        frame_acc += max(.1,float(d))*source_fps
        frames_total += max(1,round(frame_acc)-frames_total)
    cmd=[ffmpeg,"-y","-hide_banner","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24",
         "-s",f"{width}x{height}","-r",str(source_fps),"-i","-","-an","-vf",f"fps={output_fps}",
         "-c:v","libx264","-preset","veryfast","-crf","22","-pix_fmt","yuv420p",
         "-movflags","+faststart","-t",f"{total_seconds:.3f}",str(temp)]
    flags=getattr(subprocess,"CREATE_NO_WINDOW",0) if os.name=="nt" else 0
    process=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
                              creationflags=flags)
    written=0;acc=0.0
    try:
        assert process.stdin is not None
        for scene_index,(scene,duration_raw) in enumerate(zip(scenes,durations),1):
            duration=max(.1,float(duration_raw));kind=classify_scene(scene)
            bg=_background(width,height,kind,(scene_index+1)*7919,art_style)
            acc += duration*source_fps
            count=max(1,round(acc)-written)
            for frame_no in range(count):
                if cancel_event is not None and cancel_event.is_set():
                    raise AnimationCancelledError("2D animation rendering cancelled by user.")
                t=min(duration,(frame_no/max(1,count-1))*duration)
                frame=render_scene_frame(scene,scene_index,t,duration,width,height,bg,art_style)
                process.stdin.write(frame.tobytes())
                written+=1
                if progress and (written % max(1,source_fps*8)==0 or written==frames_total):
                    progress(f"2D animation: scene {scene_index}/{len(scenes)}, frame {written}/{frames_total}.")
        process.stdin.close()
        stderr=process.stderr.read() if process.stderr else b""
        code=process.wait(timeout=max(120,total_seconds*10))
        if process.stderr:
            process.stderr.close()
        if code != 0:
            raise RuntimeError(f"FFmpeg 2D render failed ({code}): {stderr.decode('utf-8','replace')[-2500:]}")
        if not temp.is_file() or temp.stat().st_size < 10000:
            raise RuntimeError("FFmpeg completed but the 2D picture track is missing or too small.")
        temp.replace(target)
    except Exception:
        try:
            if process.stdin and not process.stdin.closed: process.stdin.close()
        except Exception: pass
        if process.poll() is None: process.terminate()
        try: process.wait(timeout=10)
        except Exception: process.kill()
        for stream in (process.stdin, process.stderr):
            try:
                if stream and not stream.closed: stream.close()
            except Exception:
                pass
        temp.unlink(missing_ok=True)
        raise
    return {"file":str(target),"duration_s":round(total_seconds,3),"frames_rendered":written,
            "source_fps":source_fps,"output_fps":output_fps,"width":width,"height":height,
            "renderer_version":RENDERER_VERSION,"gpu_required":False,"art_style":art_style,"scene_kinds":[classify_scene(x) for x in scenes],
            "world_map_dataset":world_map_dataset_status(),
            "map_route_semantics":"Animated links are illustrative only; they are not verified cable, shipping or data routes."}

class AnimationCancelledError(InterruptedError):
    """Raised when the user cancels a 2D render."""
