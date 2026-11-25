# Tech Documentary Thumbnail Designer

Version: 1.0  
Type: Local thumbnail-production skill for YouTube AI Studio  
Runtime: Python 3.11+, Pillow, OpenCV, FFmpeg (already included in the application requirements)

## Purpose

Turn the actual footage selected for a technology documentary into three distinct, legible, honest YouTube thumbnail options. This skill does not require Claude, ChatGPT, an OpenAI API key, a cloud image model, or an image-generation subscription.

## Design brief

The channel covers the full technology landscape: AI, chips, computers, phones, robotics, networks, cybersecurity, vehicles, space technology, consumer devices, and future inventions. The visual identity is cinematic, factual, high-contrast, and faceless. Do not force every topic into an AI-only look.

## Inputs

- Actual video title.
- Short headline generated for the thumbnail (prefer 2–5 words; do not simply repeat the title).
- A set of downloaded and rights-screened video clips from the current project.
- Optional topic category for internal labeling.

## Workflow

1. **Extract factual frames.** Sample representative frames from several different selected clips. Prefer high-relevance footage when vision scores exist. Do not invent products, people, logos, UI screens, specifications, or events.
2. **Create three genuinely different compositions.**
   - **A — Hero object:** one dominant close-up or strong wide shot; generous negative space for the headline.
   - **B — Split story:** two distinct, related footage sources; a strong visual contrast between them; headline on a clean band.
   - **C — Editorial triptych:** one dominant frame plus two supporting frames; headline on a dark, legible plate.
3. **Pair title and thumbnail.** The title explains the subject or promise; the thumbnail adds a curiosity angle. Avoid repeating the same key phrase in both. Keep the headline concise and readable on a phone.
4. **Render exact text locally.** Never rely on image-generation text rendering for the final headline. Use a real font, fit the exact text, and do not silently truncate it.
5. **Protect factual accuracy.** No fake product marks, fake UI, fake people, fake statistics, misleading before/after claims, or sensational claims unsupported by the script.
6. **Respect YouTube layout.** Use a 16:9 canvas at 1280×720. Avoid placing essential information in the bottom-right timestamp area.
7. **Save comparison outputs.** Generate A, B, C, a comparison sheet, the default file, prompts for optional ChatGPT Images enhancement, and a design report.

## Output files

- `THUMBNAIL.jpg` — default A concept, ready for upload.
- `THUMBNAIL_A_HERO.jpg`
- `THUMBNAIL_B_SPLIT.jpg`
- `THUMBNAIL_C_TRIPTYCH.jpg`
- `THUMBNAIL_OPTIONS.jpg` — visual comparison sheet.
- `thumbnail_hero_frame.jpg` — factual visual reference frame.
- `THUMBNAIL_CHATGPT_PROMPT.txt` and per-concept prompt files — optional manual enhancement in normal ChatGPT Images.
- `THUMBNAIL_DESIGN_REPORT.txt` — design and output notes.

## Editorial scorecard (review before upload)

Score each item 0–2: (a) one clear focal subject, (b) headline readable at small size, (c) title and thumbnail complement rather than duplicate, (d) image is faithful to the documentary, (e) composition is visually distinct from the other two. A total below 8/10 should be revised manually. This is an editorial checklist, not a prediction of click-through rate.

## What this skill does not do

- It does not claim to predict CTR or virality.
- It does not publish to YouTube.
- It does not generate new photorealistic objects. The local designs are composites of actual project footage.
- ChatGPT Images enhancement is optional and manual: the app writes a prompt and keeps a reference frame. Normal ChatGPT UI sessions are not exposed as an API to unrelated desktop apps. Fully automatic OpenAI image generation requires an OpenAI API key and separate API billing.

## Inspiration and attribution

The title/thumbnail pairing checklist is informed by the editorial approach documented in the MIT-licensed `youtube-agent-skill` project (`/yt-package`). This skill is an original implementation; it does not copy the upstream thumbnail code, and the upstream project is a linter/workflow skill rather than an image-rendering engine.
