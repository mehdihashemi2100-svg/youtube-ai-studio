# YouTube AI Studio developer rules — 1.2.4 DEV

- Preserve exclusive modes: Documentary = approved real video footage only; Full 2D Animation = separate explicit opt-in and no real footage.
- Never call the 2D renderer from documentary rendering. Documentary >=2 independent source video files must be actually used.
- Documentary duration <=03:00 is portrait 9:16; over 03:00 is landscape 16:9. Full 2D is 1–3 min portrait 9:16.
- No 3D/Blender/Cycles/Eevee or related dependencies.
- Full 2D prefers HyperFrames 0.9.92 + GSAP 3.15.1 with private Node 24.22.3 + Chromium + FFmpeg in the Windows package; GSAP must be vendored locally, never loaded from a CDN. The Pillow/NumPy/FFmpeg engine is the safe low-memory fallback.
- Run HyperFrames only with at least 7 GB total and 2.5 GB free RAM; unload local Ollama models before rendering. The 4 GB PC must use the Pillow fallback. HyperFrames upstream must pass actual render smoke before and after PyInstaller before release.
- Sketchbook/Clean Editorial styles are original procedural/vector artwork, not full hand-drawn rigs or a full clone of the upstream Skill.
- Natural Earth 1:110m country outlines may be included in Windows build; animated data links are illustrative only.
- Optional Whisper tiny.en timestamps are ASR-derived and mapped to reviewed script text; they are not phoneme-level forced alignment. Review technical names and unmatched tokens.
- FACT_CHECK_QUEUE, passage matches and footage scores are editorial aids, not evidence entailment or factual verification. No rights/Content ID guarantee.
- PyInstaller one-folder bundles a private Python runtime; Inno Setup installs beside app; never globally reinstall or replace system Python.
- Keep Piper engine and voice Model Card/licensing separate; preserve exact pinned snapshot and hashes.
- Ollama and Qwen3 weights are first-run online downloads after consent, not offline bundled. Auto model choice uses RAM: 4 GB -> qwen3:1.7b (or qwen3:0.6b below 1.35 GB free); 8 GB -> qwen3:4b only with at least 4.2 GB free, otherwise qwen3:1.7b. Reuse existing installation/model. Qwen3 open-weight models are Apache-2.0 per upstream repository.
- Never claim Windows installer, actual Piper/Whisper model inference or hardware performance is validated until Windows workflow passes and artifact/log are checked.
- Keep API keys, credentials and personal files out of `.studio_internal` and source control.

- Preserve `skills/hyperframes_faceless_explainer/` and `animation_skill.py`. Inject its compact directive only into explicit Full 2D Animation prompts; never load it into Documentary prompts.
- Keep the four style IDs synchronized across GUI, HyperFrames and Pillow fallback: `sketchbook`, `clean_editorial`, `cinematic`, `technical_blueprint`.
- Do not call the local adapter a verbatim upstream skill or claim the upstream HyperFrames renderer has been installed/smoke-tested until the Windows build artifact proves it.
