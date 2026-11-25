# HyperFrames Faceless Technology Explainer — YouTube AI Studio Adapter

Version: 1.0.0  
Upstream inspiration: HyperFrames official `faceless-explainer`, `hyperframes-animation`, and `hyperframes-creative` workflows  
Upstream project: https://github.com/heygen-com/hyperframes  
Pinned engine target: HyperFrames 0.9.92 (Apache-2.0) + GSAP 3.15.1  
Purpose: produce a standalone, fully 2D, narrated technology explainer. This file is an original application adapter, not a verbatim copy of upstream skill files.

## When to use

Use this skill only when the user explicitly selects **Full 2D Animation**. The result is a separate 1–3 minute vertical Short. Never activate it automatically in Documentary mode. Never search, download, synthesize, or insert real footage into this project.

## Editorial contract

1. Teach one central idea. Organize the story as hook → context → mechanism → evidence/example → implication → payoff.
2. Every visible element must explain a spoken idea. Do not fill time with decorative motion, random icons, or generic stock-like graphics.
3. Use only facts supported by the research notes. Do not invent measurements, dates, rankings, UI, product details, or chart values.
4. Keep narration natural and concise. Time visual reveals to the sentence being spoken; do not show the complete answer before the narration reaches it.
5. Use one coherent design system for the whole film. Select one style preset and maintain its type scale, palette, stroke, grid, spacing, and transition language.

## Visual planning for each scene

Return these fields when possible:

- `heading`: short editorial scene title.
- `narration`: exact spoken English narration for this scene.
- `visual_summary`: one concise sentence describing the central visual metaphor or diagram.
- `visual_queries`: 1–3 specific 2D art-direction notes. Each note must identify subject, composition, visual layers, action/reveal, and transition or camera movement.

Prefer a changing sequence of visual structures instead of repeating the same centered icon:

- **Exploded/cutaway view:** chips, devices, batteries, processors, machine internals.
- **System/network map:** servers, data centers, AI infrastructure, internet, supply chains.
- **Process flow:** how a model trains, how data moves, how a robot acts, how a battery charges.
- **Timeline:** product generations, research milestones, launches, policy or incident chronology.
- **Comparison:** old vs new, architecture A vs B, advantage vs trade-off; only use sourced comparisons.
- **Data visualization:** bars, lines, proportions, or callouts only when the research contains the exact data and units.
- **Geographic map:** country or region context; route lines must be marked illustrative unless a source verifies the actual route.
- **Kinetic typography:** one short phrase or sourced number, revealed in sync with narration.

## Motion direction

Use controlled, seek-safe motion suitable for frame-accurate rendering:

- reveal labels and diagram layers in narration order;
- draw paths and connectors rather than popping every object at once;
- use restrained parallax, push-in, pan, orbit-like 2D moves, and staggered entrances;
- reserve pulses for the active concept or data point;
- transition with a clean match cut, wipe, mask, or short dissolve;
- avoid constant bouncing, excessive zooms, unreadable micro-text, and rapid decorative movement.

## Composition rules

- Default canvas: 720×1280 on low-memory systems; 1080×1920 only when the runtime and free RAM allow it.
- Keep important text inside mobile-safe margins; leave enough space for captions and YouTube interface overlays.
- Use no more than one headline, one primary visual, and a small number of supporting labels at a time.
- A chart must include units, time period, and source context in the project notes.
- A diagram is an explanatory illustration, not proof of a factual claim.
- Do not use Three.js, WebGL 3D, Blender, 3D models, or real-footage inserts.

## Review and render gates

1. Review the script and storyboard before rendering.
2. Verify every visual query is consistent with its narration and evidence.
3. Generate the composition with local HTML/CSS/SVG and seekable GSAP timelines.
4. Run HyperFrames lint/check and render a short preview before final MP4.
5. Confirm output duration, portrait aspect ratio, audio, subtitles, and that no real footage was mixed in.
6. If HyperFrames is missing or there is insufficient RAM, use the built-in Pillow/FFmpeg fallback and record the fallback reason; never silently claim HyperFrames was used.

## Runtime policy

HyperFrames is the preferred renderer when its private Node/Chromium/FFmpeg runtime is installed and memory headroom is sufficient. On the 4 GB machine or whenever available RAM is below 2.5 GB, use the lightweight renderer. The local AI model must be unloaded before rendering when possible.
