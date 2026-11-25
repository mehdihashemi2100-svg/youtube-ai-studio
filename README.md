# YouTube AI Studio 1.2.4 — Release Candidate Source

Windows-first desktop application source for English technology documentary production, plus a strictly separate opt-in 2D animation mode.

## Project modes
- **Documentary:** real licensed/rights-reviewed footage only. No generated animation inserts. Requires at least two distinct source video files in the final timeline. Duration-aware 9:16 up to and including 3:00; 16:9 above 3:00.
- **Full 2D Animation:** a separate 1–3 minute vertical project, only when explicitly selected. Never imports documentary footage.

## 2D engine
Primary engine: HyperFrames `0.9.92` (Apache-2.0), GSAP `3.15.1`, private Node.js `24.22.3`, pinned Chromium headless, private FFmpeg. Low-memory machines use the Pillow/FFmpeg fallback. The app uses the current documented CLI (`doctor`, `render --output`).

## Runtime packaging
Python and Node are private to the app; the build does not install or replace system Python/Node. The Windows build downloads pinned dependencies, verifies hashes/licenses, packages them through PyInstaller and Inno Setup, and runs smoke tests. End users should not need CMD or manual HyperFrames setup.

## Current status
This is **source RC**, not the final installer. In the current build sandbox, DNS resolution for `registry.npmjs.org` fails with `EAI_AGAIN`; therefore the actual HyperFrames runtime could not be downloaded or rendered here. The Windows GitHub Actions workflow is configured to install the runtime, render before/after packaging, test real Piper WAV and Whisper word timestamps, then install/launch/uninstall the Setup. That workflow has not yet run successfully.

See `START_HERE_FA.txt`, `HYPERFRAMES_INSTALL_FA.txt`, `RELEASE_STATUS_FA.txt`, and `.studio_internal/` for full details.

## Local AI model selection
The app defaults to `Auto`: around 4 GB RAM it selects `qwen3:1.7b` (or `qwen3:0.6b` if less than 1.35 GB is currently free); on an 8 GB PC it selects `qwen3:4b` only with at least 4.2 GB free, otherwise `qwen3:1.7b`. Context length is reduced on low-memory machines. Qwen3 open-weight models are Apache-2.0 according to the official Qwen3 repository. Ollama model weights are downloaded on first use; they are not embedded in the offline installer.


Voice installation note (Windows): the selected Piper model is stored in the per-user folder %LOCALAPPDATA%\YouTube AI Studio\voices. The app includes an in-GUI download button and an Open voice folder button; manual copying requires both the .onnx model and its .onnx.json config. The Whisper tiny.en model is a separate offline caption-alignment component bundled with the Windows release.
