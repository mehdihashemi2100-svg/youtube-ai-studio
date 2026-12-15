"""HyperFrames-backed 2D explainer renderer.

The app authors a self-contained HTML/SVG/GSAP composition and delegates the
frame-accurate browser capture and MP4 encoding to the Apache-2.0 HyperFrames
CLI. This backend is strictly 2D: it emits SVG/HTML/CSS only, never Three.js,
WebGL or external footage. The built-in Pillow renderer remains a fallback.
"""
from __future__ import annotations

import html
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

HYPERFRAMES_VERSION = "0.9.92"
HYPERFRAMES_LICENSE = "Apache-2.0"
DEFAULT_FPS = 24


class HyperFramesUnavailable(RuntimeError):
    """Raised when the bundled or developer HyperFrames runtime is not found."""


class HyperFramesRenderError(RuntimeError):
    """Raised when HyperFrames fails to render a valid MP4."""


class HyperFramesCancelled(InterruptedError):
    """Raised when the user cancels an active HyperFrames render."""


def should_use_hyperframes(total_ram_gb: float | None, available_ram_gb: float | None,
                           minimum_total_gb: float = 7.0, minimum_available_gb: float = 2.5) -> bool:
    """Use headless Chromium only when the machine has enough RAM headroom.

    The user's 4 GB computer should use the lightweight Pillow fallback. The
    8 GB computer can use HyperFrames after local LLMs are unloaded, provided
    at least 2.5 GB RAM is available. Unknown RAM information fails safely.
    """
    try:
        total = float(total_ram_gb) if total_ram_gb is not None else 0.0
        available = float(available_ram_gb) if available_ram_gb is not None else 0.0
    except (TypeError, ValueError):
        return False
    return total >= minimum_total_gb and available >= minimum_available_gb


@dataclass(frozen=True)
class HyperFramesRuntime:
    node: Path
    cli: Path
    browser_cache: Path | None = None
    version: str = HYPERFRAMES_VERSION
    gsap: Path | None = None


def resolve_hyperframes_runtime(resource_dir: str | Path | None = None) -> HyperFramesRuntime | None:
    """Find the app-private Node/HyperFrames runtime, then optional dev installs."""
    roots: list[Path] = []
    if resource_dir:
        roots.append(Path(resource_dir).resolve())
    if getattr(sys, "frozen", False):
        roots.append(Path(sys.executable).resolve().parent)
    roots.append(Path(__file__).resolve().parent)
    seen: set[Path] = set()
    for root in roots:
        if root in seen:
            continue
        seen.add(root)
        base = root / "runtime"
        node_name = "node.exe" if os.name == "nt" else "node"
        node = base / "node" / node_name
        cli = base / "hyperframes" / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs"
        browser = base / "hyperframes-browser"
        gsap = base / "hyperframes" / "node_modules" / "gsap" / "dist" / "gsap.min.js"
        if node.is_file() and cli.is_file():
            return HyperFramesRuntime(node=node, cli=cli, browser_cache=browser if browser.is_dir() else None,
                                      gsap=gsap if gsap.is_file() else None)

    # Developer mode can use a locally installed Node and HyperFrames CLI.
    # Also look for a colocated GSAP package; without it, the legacy renderer is
    # used rather than trying to fetch JavaScript from a CDN at render time.
    node_on_path = shutil.which("node.exe" if os.name == "nt" else "node")
    hf_on_path = shutil.which("hyperframes.cmd" if os.name == "nt" else "hyperframes")
    if node_on_path and hf_on_path:
        cli_path = Path(hf_on_path).resolve()
        candidates = [cli_path.parent.parent / "gsap" / "dist" / "gsap.min.js",
                      cli_path.parent.parent.parent / "gsap" / "dist" / "gsap.min.js"]
        gsap = next((candidate for candidate in candidates if candidate.is_file()), None)
        return HyperFramesRuntime(node=Path(node_on_path).resolve(), cli=cli_path, browser_cache=None, gsap=gsap)
    return None


def _esc(value: Any) -> str:
    return html.escape(str(value or ""), quote=True)


def _summary(narration: str, limit: int = 160) -> str:
    text = " ".join(str(narration or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(".,;: ") + "…"


def _svg_for(kind: str, accent: str, warm: str) -> str:
    """Create original clean 2D vector illustrations for common technology topics."""
    common = f'<svg class="visual" viewBox="0 0 720 470" role="img" aria-label="{_esc(kind)} illustration" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="cardGlow" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{accent}" stop-opacity=".22"/><stop offset="1" stop-color="{warm}" stop-opacity=".06"/></linearGradient></defs>'
    if kind == "timeline":
        xs = (132, 284, 436, 588)
        nodes = []
        for i, x in enumerate(xs, 1):
            y = 230 + (i % 2) * 72
            nodes.append(
                f'<path class="trace draw-line" d="M {x} 230 V {y}" stroke="{warm if i % 2 else accent}"/>'
                f'<circle class="pulse" cx="{x}" cy="230" r="15" fill="{warm if i % 2 else accent}" stroke="#eff8ff" stroke-width="3"/>'
                f'<rect x="{x-54}" y="{y+(-82 if i % 2 else 18)}" width="108" height="54" rx="12" fill="url(#cardGlow)" stroke="{accent}" stroke-opacity=".8"/>'
                f'<text x="{x}" y="{y+(-49 if i % 2 else 51)}" fill="#f5f9ff" text-anchor="middle" font-size="17" font-weight="700">STEP {i}</text>'
            )
        body = f'<g class="diagram"><path class="trace draw-line" d="M 95 230 H 625" stroke="{accent}" stroke-width="6"/>{"".join(nodes)}<text x="360" y="430" fill="#dce9f5" font-size="18" text-anchor="middle">SEQUENCE / MILESTONES</text></g>'
    elif kind == "comparison":
        body = f'''<g class="diagram">
        <rect x="62" y="94" width="250" height="270" rx="24" fill="url(#cardGlow)" stroke="{accent}" stroke-width="4"/>
        <rect x="408" y="94" width="250" height="270" rx="24" fill="url(#cardGlow)" stroke="{warm}" stroke-width="4"/>
        <text x="187" y="145" text-anchor="middle" fill="#f5f9ff" font-size="23" font-weight="800">A</text>
        <text x="533" y="145" text-anchor="middle" fill="#f5f9ff" font-size="23" font-weight="800">B</text>
        <circle class="pulse" cx="187" cy="235" r="58" fill="none" stroke="{accent}" stroke-width="6"/><rect x="493" y="177" width="80" height="116" rx="18" fill="none" stroke="{warm}" stroke-width="6"/>
        <path class="trace draw-line" d="M 312 230 H 352 M 368 230 H 408" stroke="#eaf4ff" stroke-width="5"/><text x="360" y="220" text-anchor="middle" fill="#fff" font-size="20" font-weight="800">VS</text>
        <path d="M 115 315 H 259 M 461 315 H 605" stroke="#d7e8f5" stroke-opacity=".42" stroke-width="4"/>
        <text x="360" y="430" fill="#dce9f5" font-size="18" text-anchor="middle">SIDE-BY-SIDE COMPARISON</text>
        </g>'''
    elif kind == "process_flow":
        blocks = []
        labels = ("INPUT", "PROCESS", "OUTPUT")
        for i, x in enumerate((155, 360, 565)):
            blocks.append(f'<rect x="{x-74}" y="160" width="148" height="150" rx="22" fill="url(#cardGlow)" stroke="{accent if i != 1 else warm}" stroke-width="4"/><circle class="pulse" cx="{x}" cy="222" r="26" fill="{warm if i == 1 else accent}"/><text x="{x}" y="275" fill="#f5f9ff" font-size="17" text-anchor="middle" font-weight="700">{labels[i]}</text>')
        body = f'<g class="diagram">{"".join(blocks)}<path class="trace draw-line" d="M 232 235 H 274 M 437 235 H 487" stroke="{warm}" stroke-width="6"/><path d="M 265 223 L 278 235 L 265 247 M 478 223 L 491 235 L 478 247" fill="none" stroke="{warm}" stroke-width="5"/><text x="360" y="390" fill="#dce9f5" font-size="18" text-anchor="middle">HOW THE SYSTEM WORKS</text></g>'
    elif kind == "chip":
        body = f'''<g class="diagram">
        <rect x="238" y="108" width="244" height="244" rx="32" fill="url(#cardGlow)" stroke="{accent}" stroke-width="4"/>
        <rect x="278" y="148" width="164" height="164" rx="24" fill="#101f36" stroke="#e7f2ff" stroke-opacity=".8" stroke-width="3"/>
        <rect x="312" y="182" width="96" height="96" rx="16" fill="#071528" stroke="{warm}" stroke-width="3"/>
        <text x="360" y="238" fill="#f5f9ff" text-anchor="middle" font-size="22" font-weight="700">CORE</text>
        {''.join(f'<path class="trace draw-line" d="M {260+i*20} 108 V 56 H {190+i*34}" stroke="{accent}"/>' for i in range(8))}
        {''.join(f'<path class="trace draw-line" d="M {260+i*20} 352 V 412 H {190+i*34}" stroke="{warm}"/>' for i in range(8))}
        {''.join(f'<path class="trace draw-line" d="M 238 {132+i*25} H 178 V {118+i*30}" stroke="{accent}"/>' for i in range(8))}
        {''.join(f'<path class="trace draw-line" d="M 482 {132+i*25} H 542 V {118+i*30}" stroke="{warm}"/>' for i in range(8))}
        <circle class="pulse" cx="360" cy="108" r="8" fill="{warm}"/><circle class="pulse" cx="360" cy="352" r="8" fill="{accent}"/>
        </g>'''
    elif kind == "network":
        pts = [(360,70),(225,120),(490,145),(150,270),(310,225),(545,295),(250,390),(430,405),(360,320),(590,90),(100,120)]
        lines = ''.join(f'<line class="trace draw-line" x1="{x}" y1="{y}" x2="{pts[(i+3)%len(pts)][0]}" y2="{pts[(i+3)%len(pts)][1]}" stroke="{accent}"/>' for i,(x,y) in enumerate(pts))
        nodes = ''.join(f'<circle class="pulse" cx="{x}" cy="{y}" r="{13 if i==4 else 9}" fill="{warm if i==4 else accent}" stroke="#eff8ff" stroke-opacity=".75" stroke-width="2"/>' for i,(x,y) in enumerate(pts))
        body = f'<g class="diagram">{lines}<circle cx="310" cy="225" r="72" fill="url(#cardGlow)" stroke="{warm}" stroke-width="3"/><text x="310" y="235" text-anchor="middle" fill="#fff" font-size="30" font-weight="800">AI</text>{nodes}</g>'
    elif kind == "server":
        racks = []
        for n, x in enumerate((160, 300, 440)):
            racks.append(f'<g><rect x="{x}" y="92" width="112" height="286" rx="14" fill="#0c1d34" stroke="{accent}" stroke-width="3"/>')
            for j in range(5):
                y = 114 + j * 49
                racks.append(f'<rect x="{x+12}" y="{y}" width="88" height="35" rx="6" fill="#152c48" stroke="#b9d7ed" stroke-opacity=".3"/><circle class="pulse" cx="{x+79}" cy="{y+17}" r="5" fill="{warm if (j+n)%2 else accent}"/><path d="M {x+24} {y+18} h 32" stroke="#d7e8f5" stroke-opacity=".6" stroke-width="3"/>')
            racks.append('</g>')
        body = '<g class="diagram">' + ''.join(racks) + f'<path class="trace draw-line" d="M 110 420 H 610" stroke="{warm}"/><text x="360" y="455" fill="#dce9f5" font-size="17" text-anchor="middle">COMPUTE • STORAGE • NETWORK</text></g>'
    elif kind == "robot":
        body = f'''<g class="diagram" stroke-linecap="round" stroke-linejoin="round">
        <path class="trace draw-line" d="M 225 355 L 225 270 L 300 210 L 360 245 L 442 160 L 500 192" stroke="{accent}" stroke-width="28" fill="none"/>
        <path class="trace draw-line" d="M 500 192 L 555 145 M 500 192 L 567 224" stroke="{warm}" stroke-width="12" fill="none"/>
        <circle cx="225" cy="355" r="34" fill="#132b48" stroke="{warm}" stroke-width="5"/><circle cx="300" cy="210" r="28" fill="#132b48" stroke="{accent}" stroke-width="5"/>
        <circle cx="442" cy="160" r="25" fill="#132b48" stroke="{warm}" stroke-width="5"/><rect x="176" y="350" width="100" height="56" rx="15" fill="#0e2038" stroke="{accent}" stroke-width="3"/>
        <path d="M 120 420 H 600" stroke="#d9e8f7" stroke-opacity=".4" stroke-width="3"/><circle class="pulse" cx="360" cy="245" r="12" fill="{warm}"/>
        </g>'''
    elif kind == "phone":
        body = f'''<g class="diagram">
        <rect x="267" y="40" width="186" height="380" rx="34" fill="#0a172a" stroke="#eaf4ff" stroke-width="5"/>
        <rect x="282" y="72" width="156" height="315" rx="20" fill="url(#cardGlow)" stroke="{accent}" stroke-width="3"/>
        <rect x="320" y="52" width="80" height="8" rx="4" fill="#eaf4ff" opacity=".8"/>
        <rect x="302" y="112" width="116" height="62" rx="12" fill="#122b49" stroke="{warm}" stroke-width="2"/>
        <circle class="pulse" cx="360" cy="143" r="15" fill="{accent}"/>
        <rect x="302" y="195" width="116" height="18" rx="8" fill="{accent}" opacity=".75"/>
        <rect x="302" y="226" width="90" height="12" rx="6" fill="#e9f4ff" opacity=".55"/>
        <rect x="302" y="250" width="110" height="12" rx="6" fill="#e9f4ff" opacity=".32"/>
        <rect x="302" y="292" width="52" height="52" rx="12" fill="{warm}" opacity=".8"/><rect x="365" y="292" width="53" height="52" rx="12" fill="{accent}" opacity=".8"/>
        </g>'''
    elif kind == "cyber":
        body = f'''<g class="diagram">
        <path d="M 360 52 L 520 112 V 240 Q 505 346 360 416 Q 215 346 200 240 V 112 Z" fill="url(#cardGlow)" stroke="{accent}" stroke-width="5"/>
        <rect x="294" y="205" width="132" height="112" rx="18" fill="#0a1a30" stroke="{warm}" stroke-width="4"/>
        <path d="M 320 205 V 174 A 40 40 0 0 1 400 174 V 205" fill="none" stroke="#ecf6ff" stroke-width="10"/>
        <circle cx="360" cy="255" r="13" fill="{accent}"/><path d="M 360 267 V 290" stroke="{accent}" stroke-width="9"/>
        <path class="trace draw-line" d="M 250 150 L 315 180 M 470 150 L 405 180" stroke="{warm}" stroke-width="4"/>
        <circle class="pulse" cx="520" cy="240" r="8" fill="{warm}"/>
        </g>'''
    elif kind == "space":
        body = f'''<g class="diagram">
        <ellipse cx="360" cy="235" rx="255" ry="112" transform="rotate(-18 360 235)" fill="none" stroke="{accent}" stroke-width="3" stroke-dasharray="10 12"/>
        <circle cx="360" cy="235" r="76" fill="url(#cardGlow)" stroke="{warm}" stroke-width="4"/>
        <circle cx="330" cy="210" r="13" fill="#e9f4ff" opacity=".55"/><circle cx="400" cy="260" r="9" fill="#e9f4ff" opacity=".42"/>
        <g transform="translate(520 120) rotate(18)"><rect x="-30" y="-24" width="60" height="48" rx="8" fill="#102640" stroke="#eaf4ff" stroke-width="3"/><rect x="-112" y="-28" width="72" height="56" fill="{accent}" fill-opacity=".6" stroke="{accent}" stroke-width="3"/><rect x="40" y="-28" width="72" height="56" fill="{accent}" fill-opacity=".6" stroke="{accent}" stroke-width="3"/><path d="M -30 0 H -40 M 30 0 H 40" stroke="{warm}" stroke-width="5"/></g>
        <circle class="pulse" cx="520" cy="120" r="12" fill="{warm}"/>
        </g>'''
    elif kind == "energy":
        body = f'''<g class="diagram">
        <rect x="205" y="122" width="310" height="220" rx="28" fill="#0c2038" stroke="{accent}" stroke-width="5"/>
        <rect x="515" y="190" width="30" height="84" rx="10" fill="{warm}"/>
        <rect x="235" y="152" width="62" height="160" rx="12" fill="{accent}" opacity=".85"/><rect x="315" y="152" width="62" height="160" rx="12" fill="{accent}" opacity=".65"/><rect x="395" y="152" width="62" height="160" rx="12" fill="{warm}" opacity=".75"/>
        <path d="M 350 180 L 326 235 H 364 L 344 286 L 400 220 H 365 L 386 180 Z" fill="#fff"/>
        <path class="trace draw-line" d="M 160 385 H 560" stroke="{warm}" stroke-width="4"/>
        <circle class="pulse" cx="235" cy="430" r="8" fill="{accent}"/><circle class="pulse" cx="485" cy="430" r="8" fill="{warm}"/>
        </g>'''
    elif kind == "map":
        body = f'''<g class="diagram">
        <circle cx="360" cy="230" r="184" fill="url(#cardGlow)" stroke="{accent}" stroke-width="4"/>
        <ellipse cx="360" cy="230" rx="82" ry="184" fill="none" stroke="#d8e9f7" stroke-opacity=".45" stroke-width="3"/>
        <ellipse cx="360" cy="230" rx="184" ry="70" fill="none" stroke="#d8e9f7" stroke-opacity=".45" stroke-width="3"/>
        <path d="M 178 230 H 542 M 360 46 V 414" stroke="#d8e9f7" stroke-opacity=".35" stroke-width="2"/>
        <path class="trace draw-line" d="M 228 180 Q 360 60 480 180 T 480 282 Q 360 390 228 282" fill="none" stroke="{warm}" stroke-width="5"/>
        <circle class="pulse" cx="228" cy="180" r="12" fill="{warm}"/><circle class="pulse" cx="480" cy="282" r="12" fill="{accent}"/>
        </g>'''
    else:
        body = f'''<g class="diagram">
        <circle cx="360" cy="230" r="130" fill="url(#cardGlow)" stroke="{accent}" stroke-width="4"/>
        <circle cx="360" cy="230" r="86" fill="none" stroke="{warm}" stroke-width="4" stroke-dasharray="12 10"/>
        <path class="trace draw-line" d="M 130 355 Q 230 90 360 230 T 590 100" fill="none" stroke="{accent}" stroke-width="7"/>
        <rect x="306" y="176" width="108" height="108" rx="24" fill="#0c1d34" stroke="{warm}" stroke-width="4"/>
        <circle class="pulse" cx="360" cy="230" r="17" fill="{accent}"/>
        <circle class="pulse" cx="130" cy="355" r="9" fill="{warm}"/><circle class="pulse" cx="590" cy="100" r="9" fill="{warm}"/>
        </g>'''
    return common + body + "</svg>"


_STYLE = {
    "sketchbook": {"bg": "#071321", "panel": "#0d2034", "accent": "#5de2d0", "warm": "#ffb46e", "ink": "#eef6ff"},
    "clean_editorial": {"bg": "#0b1220", "panel": "#17243a", "accent": "#71c7ff", "warm": "#f1b77b", "ink": "#f6f8fc"},
    "cinematic": {"bg": "#050d1a", "panel": "#101f35", "accent": "#52e0e0", "warm": "#ffad69", "ink": "#f8fbff"},
    "technical_blueprint": {"bg": "#06182a", "panel": "#0b2a43", "accent": "#8fe5ff", "warm": "#ffd38a", "ink": "#f4fbff"},
    "anime_story": {"bg": "#160d2c", "panel": "#2a1744", "accent": "#6edcff", "warm": "#ffad74", "ink": "#fff5fb"},
}


def build_hyperframes_html(scenes: list[dict[str, Any]], durations: list[float], width: int, height: int,
                           art_style: str = "cinematic", fps: int = DEFAULT_FPS) -> str:
    """Create a deterministic, self-contained 2D HyperFrames composition."""
    if not scenes or len(scenes) != len(durations):
        raise ValueError("HyperFrames needs matching non-empty scene and duration arrays.")
    if not (320 <= width <= 3840 and 320 <= height <= 3840):
        raise ValueError("Unsupported HyperFrames composition dimensions.")
    if fps not in (24, 25, 30, 60):
        raise ValueError("HyperFrames CLI accepts 24, 25, 30 or 60 fps for standard delivery.")
    theme = _STYLE.get(art_style, _STYLE["cinematic"])
    total = sum(max(.1, float(d)) for d in durations)
    sections: list[str] = []
    animations: list[str] = []
    start = 0.0
    for index, (scene, raw_duration) in enumerate(zip(scenes, durations), 1):
        duration = max(.1, float(raw_duration))
        kind = _kind_for_scene(scene)
        heading = _esc(scene.get("heading") or f"Technology explained — {index}")
        summary = _esc(_summary(str(scene.get("visual_summary") or scene.get("narration") or "")))
        visual = _svg_for(kind, theme["accent"], theme["warm"])
        sid = f"scene-{index:02d}"
        sections.append(f'''<section id="{sid}" class="clip scene" data-start="{start:.3f}" data-duration="{duration:.3f}" data-track-index="1">
          <div class="scene-content">
            <div class="eyebrow"><span class="eyebrow-dot"></span><span>TECHNOLOGY / FIELD NOTES</span><span class="scene-count">{index:02d} / {len(scenes):02d}</span></div>
            <h1 class="heading">{heading}</h1>
            <div class="accent-rule"></div>
            <div class="visual-wrap">{visual}</div>
            <p class="summary">{summary}</p>
            <div class="footer-line"><span>EXPLAINED IN MOTION</span><span>{kind.upper()}</span></div>
          </div>
        </section>''')
        animations.append(f'''
          tl.fromTo("#{sid} .eyebrow", {{opacity:0,y:-14}}, {{opacity:1,y:0,duration:.42,ease:"power2.out"}}, {start:.3f});
          tl.fromTo("#{sid} .heading", {{opacity:0,y:38}}, {{opacity:1,y:0,duration:.72,ease:"power3.out"}}, {start+.10:.3f});
          tl.fromTo("#{sid} .accent-rule", {{scaleX:0,transformOrigin:"left center"}}, {{scaleX:1,duration:.62,ease:"power2.out"}}, {start+.34:.3f});
          tl.fromTo("#{sid} .visual", {{opacity:0,scale:.82,transformOrigin:"50% 50%"}}, {{opacity:1,scale:1,duration:.9,ease:"power3.out"}}, {start+.27:.3f});
          tl.fromTo("#{sid} .trace", {{strokeDashoffset:900}}, {{strokeDashoffset:0,duration:1.0,stagger:.035,ease:"power1.out"}}, {start+.52:.3f});
          tl.fromTo("#{sid} .summary", {{opacity:0,y:24}}, {{opacity:1,y:0,duration:.55,ease:"power2.out"}}, {start+.65:.3f});
          tl.fromTo("#{sid} .footer-line", {{opacity:0}}, {{opacity:.72,duration:.5}}, {start+.85:.3f});
        ''')
        # Finite, time-bounded pulses: the root timeline always has a finite duration.
        for pulse_index in range(3):
            pulse_time = start + min(max(.9, duration * (.27 + .2 * pulse_index)), max(.9, duration - .3))
            animations.append(f'tl.to("#{sid} .pulse", {{scale:1.24,transformOrigin:"50% 50%",duration:.22,stagger:.07,yoyo:true,repeat:1,ease:"sine.inOut"}}, {pulse_time:.3f});')
        if duration > .7:
            animations.append(f'tl.to("#{sid} .scene-content", {{opacity:0,y:-12,duration:.24,ease:"power1.in"}}, {start+duration-.28:.3f});')
        start += duration

    css = f'''<style>
      *{{box-sizing:border-box}} html,body{{margin:0;width:100%;height:100%;overflow:hidden;background:{theme['bg']};color:{theme['ink']};font-family:Arial,Helvetica,sans-serif}}
      #root{{position:relative;width:{width}px;height:{height}px;overflow:hidden;background:{theme['bg']}}}
      .clip{{position:absolute;inset:0;overflow:hidden}}
      .scene{{background:radial-gradient(ellipse at 50% 53%,{theme['panel']} 0%,{theme['bg']} 73%);}}
      .scene:before{{content:"";position:absolute;inset:0;background-image:linear-gradient(rgba(210,235,255,.035) 1px,transparent 1px),linear-gradient(90deg,rgba(210,235,255,.035) 1px,transparent 1px);background-size:46px 46px;mask-image:linear-gradient(to bottom,transparent,black 25%,black 78%,transparent)}}
      .scene-content{{position:absolute;inset:0;padding:{int(height*.07)}px {int(width*.075)}px;display:flex;flex-direction:column;align-items:stretch}}
      .eyebrow{{display:flex;align-items:center;gap:12px;font-size:{max(12,int(width*.018))}px;letter-spacing:.2em;color:{theme['accent']};font-weight:700;opacity:.92}}
      .eyebrow-dot{{width:9px;height:9px;border-radius:50%;background:{theme['warm']};box-shadow:0 0 18px {theme['warm']}}}
      .scene-count{{margin-left:auto;color:rgba(239,247,255,.58)}}
      .heading{{margin:{int(height*.055)}px 0 0;font-size:{max(30,int(width*.063))}px;line-height:1.05;letter-spacing:-.035em;font-weight:800;max-width:92%;text-shadow:0 6px 24px rgba(0,0,0,.22)}}
      .accent-rule{{width:30%;height:4px;background:linear-gradient(90deg,{theme['accent']},{theme['warm']},transparent);margin-top:{int(height*.023)}px;border-radius:4px;transform-origin:left center}}
      .visual-wrap{{height:{int(height*.40)}px;display:flex;align-items:center;justify-content:center;margin-top:{int(height*.025)}px}}
      .visual{{width:100%;height:100%;overflow:visible}}
      .trace{{stroke-linecap:round;stroke-linejoin:round;stroke-width:3}}
      .summary{{font-size:{max(18,int(width*.030))}px;line-height:1.42;color:rgba(240,247,255,.88);margin:{int(height*.014)}px 0 0;max-width:94%;min-height:{int(height*.09)}px}}
      .footer-line{{margin-top:auto;display:flex;justify-content:space-between;gap:24px;border-top:1px solid rgba(216,237,255,.20);padding-top:18px;font-size:{max(11,int(width*.015))}px;letter-spacing:.16em;color:rgba(225,239,251,.68)}}
    </style>'''
    root = f'''<div id="root" data-composition-id="main" data-start="0" data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{total:.3f}">{''.join(sections)}</div>'''
    # Ensure the master timeline reaches the complete narration duration even if the last
    # visible tween ends a few frames earlier. HyperFrames derives composition length from GSAP.
    animations.append(f'tl.to({{}}, {{duration:.01}}, {max(0.0, total-.01):.3f});')
    script = '''<script>
      window.__timelines = window.__timelines || {};
      const tl = gsap.timeline({ paused: true });
    ''' + "\n".join(animations) + '''
      window.__timelines.main = tl;
    </script>'''
    # GSAP is copied next to the composition and loaded locally. No CDN or
    # network access is required when a standalone 2D project is rendered.
    local_gsap = '<script src=\"vendor/gsap.min.js\"></script>'
    return "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>YouTube AI Studio 2D Explainer</title>" + css + "</head><body>" + root + local_gsap + script + "</body></html>"


def _kind_for_scene(scene: dict[str, Any]) -> str:
    """Choose an explainer layout from the storyboard before falling back to topic art."""
    # Visual directions are model-generated but grounded in narration/research.
    # These archetypes are structural templates and do not introduce factual data.
    cues = " ".join([
        str(scene.get("heading", "")), str(scene.get("visual_summary", "")),
        " ".join(map(str, scene.get("visual_queries", []) or [])),
    ]).lower()
    if any(token in cues for token in ("timeline", "chronology", "milestone", "historical sequence", "evolution over time")):
        return "timeline"
    if any(token in cues for token in ("comparison", "compare", "versus", " vs ", "side-by-side", "old vs new")):
        return "comparison"
    if any(token in cues for token in ("process flow", "workflow", "step-by-step", "pipeline", "stages", "process diagram")):
        return "process_flow"
    # Local import avoids making the Pillow renderer a hard dependency of this adapter.
    from animation_2d import classify_scene
    return classify_scene(scene)


def write_hyperframes_project(project_dir: str | Path, scenes: list[dict[str, Any]], durations: list[float],
                              width: int, height: int, art_style: str = "cinematic", fps: int = DEFAULT_FPS,
                              gsap_asset: str | Path | None = None) -> Path:
    folder = Path(project_dir)
    folder.mkdir(parents=True, exist_ok=True)
    if gsap_asset is not None:
        source_gsap = Path(gsap_asset)
        if not source_gsap.is_file() or source_gsap.stat().st_size < 50_000:
            raise HyperFramesUnavailable("The private GSAP browser runtime is missing or incomplete.")
        vendor = folder / "vendor"
        vendor.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_gsap, vendor / "gsap.min.js")
    html_path = folder / "index.html"
    html_path.write_text(build_hyperframes_html(scenes, durations, width, height, art_style, fps), encoding="utf-8")
    manifest = {
        "engine": "HyperFrames", "version": HYPERFRAMES_VERSION, "license": HYPERFRAMES_LICENSE,
        "mode": "2d_only", "width": width, "height": height, "fps": fps,
        "duration_seconds": round(sum(max(.1, float(d)) for d in durations), 3),
        "scenes": [{"index": i, "heading": str(s.get("heading", "")), "duration_seconds": round(float(d), 3), "kind": _kind_for_scene(s)}
                   for i, (s, d) in enumerate(zip(scenes, durations), 1)],
        "external_assets": [], "uses_real_footage": False, "uses_threejs": False, "uses_webgl_3d": False,
    }
    (folder / "hyperframes_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return html_path


def render_hyperframes_video(ffmpeg: str, scenes: list[dict[str, Any]], durations: list[float], output: str | Path,
                             width: int, height: int, resource_dir: str | Path | None = None,
                             cancel_event: Any = None, progress: Callable[[str], None] | None = None,
                             art_style: str = "cinematic", output_fps: int = DEFAULT_FPS,
                             quality: str = "standard") -> dict[str, Any]:
    runtime = resolve_hyperframes_runtime(resource_dir)
    if runtime is None:
        raise HyperFramesUnavailable("The bundled HyperFrames runtime is not installed in this build.")
    if runtime.gsap is None or not runtime.gsap.is_file():
        raise HyperFramesUnavailable("The private GSAP browser runtime is missing; use the built-in 2D fallback.")
    target = Path(output).resolve()
    project_dir = target.parent / "hyperframes_project"
    write_hyperframes_project(project_dir, scenes, durations, width, height, art_style, output_fps, runtime.gsap)
    partial = target.with_name(target.stem + ".hyperframes.partial.mp4")
    partial.unlink(missing_ok=True)
    cli_path = runtime.cli
    if cli_path.suffix.lower() in (".cmd", ".bat"):
        command = [str(cli_path), "render", "--output", str(partial), "--fps", str(output_fps), "--quality", quality]
    else:
        command = [str(runtime.node), str(cli_path), "render", "--output", str(partial), "--fps", str(output_fps), "--quality", quality]
    env = os.environ.copy()
    bundled_ffmpeg_dir = (Path(resource_dir).resolve() / "runtime" / "ffmpeg") if resource_dir else (Path(__file__).resolve().parent / "runtime" / "ffmpeg")
    path_parts = [str(runtime.node.parent), str(Path(ffmpeg).resolve().parent)]
    if bundled_ffmpeg_dir.is_dir():
        path_parts.insert(0, str(bundled_ffmpeg_dir))
        bundled_ffmpeg = bundled_ffmpeg_dir / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        bundled_ffprobe = bundled_ffmpeg_dir / ("ffprobe.exe" if os.name == "nt" else "ffprobe")
        if bundled_ffmpeg.is_file() and bundled_ffprobe.is_file():
            # HyperFrames deliberately ignores FFmpeg binaries inside the project
            # tree during auto-discovery; use explicit, verified private paths.
            env["HYPERFRAMES_FFMPEG_PATH"] = str(bundled_ffmpeg)
            env["HYPERFRAMES_FFPROBE_PATH"] = str(bundled_ffprobe)
    env["PATH"] = os.pathsep.join(path_parts + [env.get("PATH", "")])
    if runtime.browser_cache:
        env["PUPPETEER_CACHE_DIR"] = str(runtime.browser_cache)
        env["HYPERFRAMES_CACHE_DIR"] = str(runtime.browser_cache)
    env["HYPERFRAMES_NO_UPDATE_CHECK"] = "1"
    env["HYPERFRAMES_NO_TELEMETRY"] = "1"
    env["HYPERFRAMES_SKIP_SKILLS"] = "1"
    if progress:
        progress(f"HyperFrames {runtime.version}: rendering {len(scenes)} vector scenes at {width}x{height}, {output_fps} fps...")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    timeout = max(300, min(14400, int(sum(max(.1, float(x)) for x in durations) * 70)))
    started = time.monotonic()
    try:
        process = subprocess.Popen(command, cwd=str(project_dir), env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                   creationflags=creationflags)
    except OSError as exc:
        raise HyperFramesRenderError(f"Could not start the bundled HyperFrames renderer: {exc}") from exc
    output_text = ""
    while True:
        if cancel_event is not None and cancel_event.is_set():
            process.terminate()
            try:
                output_text, _ = process.communicate(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill(); output_text, _ = process.communicate()
            partial.unlink(missing_ok=True)
            raise HyperFramesCancelled("HyperFrames rendering was cancelled by the user.")
        try:
            output_text, _ = process.communicate(timeout=1)
            break
        except subprocess.TimeoutExpired as exc:
            if exc.output:
                output_text = str(exc.output)
            if progress and time.monotonic() - started > 0:
                elapsed = int(time.monotonic() - started)
                progress(f"HyperFrames rendering in progress — {elapsed}s elapsed...")
            if time.monotonic() - started > timeout:
                process.kill(); output_text, _ = process.communicate()
                partial.unlink(missing_ok=True)
                raise HyperFramesRenderError(f"HyperFrames timed out after {timeout}s. {str(output_text)[-2500:]}")
    if process.returncode != 0:
        partial.unlink(missing_ok=True)
        raise HyperFramesRenderError(f"HyperFrames exited with code {process.returncode}: {str(output_text)[-3500:]}")
    if not partial.is_file() or partial.stat().st_size < 10000:
        raise HyperFramesRenderError(f"HyperFrames reported success but produced no valid MP4. {str(output_text)[-2000:]}")
    partial.replace(target)
    return {
        "file": str(target), "duration_s": round(sum(max(.1, float(x)) for x in durations), 3),
        "width": width, "height": height, "output_fps": output_fps, "gpu_required": False,
        "backend": "HyperFrames", "hyperframes_version": runtime.version, "license": HYPERFRAMES_LICENSE,
        "elapsed_seconds": round(time.monotonic() - started, 2), "scene_kinds": [_kind_for_scene(s) for s in scenes],
        "source_fps": output_fps, "frames_rendered": round(sum(max(.1, float(x)) for x in durations) * output_fps),
        "real_footage_used": False, "three_d_used": False,
    }
