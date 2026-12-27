# Mehdi Smart Studio 1.4.7

Windows x64 desktop application for researching and producing English-language technology videos, with a separate 2D animation mode and Persian user interface.

## Startup and built-in help
- A lightweight launcher paints the application window first; research, media, model setup and rendering modules load only when needed.
- The Help button opens a multi-section guide inside the application. It does not launch Notepad or an external text editor.
- The built-in voice sample is played directly on Windows and has a stop control.

## Main workflow
- **Documentary:** researches a topic and finds real video footage. At least two distinct source video files must actually be used in the final timeline. Vertical 9:16 through 3:00; 16:9 above 3:00.
- **Full 2D Animation:** separate opt-in mode; no real documentary footage is mixed into it.
- 3D generation is not included.
- The UI is organized into three Persian tabs: project/output, sources/API keys, and voice/music. Documentary duration is entered in seconds (60–1800); standalone 2D duration is 60–180 seconds.

## Media Studio review workspace
- After footage discovery, an in-app Media Studio opens with Timeline, Assets, License & Credits, and Research & Fact Check tabs.
- Reorder whole scenes and reorder clips inside a scene; the edited scene/clip order is passed to the renderer. The timeline is an editorial planning view: scene time is estimated from narration until voice synthesis establishes the exact timing.
- Preview a local video, open its original source and licence pages, inspect creator/licence metadata and copy a credit line.
- Each asset's manual page-review declaration and UTC timestamp are stored in the project's copyright CSV/text provenance reports. This records the user's review, not legal clearance.
- Numbered, milestone, superlative and causal claims are placed in a human-review queue. Candidate source matching is navigation help only; the user must open authoritative source material and mark each claim reviewed before rendering.
- The timeline is not yet a full nonlinear editor: it does not provide freehand trimming, audio wave editing, keyframes or frame-accurate clip dragging.

## Resuming an interrupted documentary
- After script, footage, item-rights and claim reviews are approved, the app writes a local `PROJECT_RESUME_STATE.json` checkpoint.
- Use **ادامه پروژه نیمه‌تمام** and select that project's folder to resume the voice/render stage without repeating research or footage downloads.
- Before resuming, the app checks that the original media files still exist inside the project and that their SHA-256 hashes have not changed.
- The manifest stores only a small allowlist of rendering preferences; API keys and OAuth tokens are not stored.
- The initial resume checkpoint is created only after footage and editorial review. Earlier research/download interruptions still require a new run.
## YouTube Publishing Center
- After a successful render, choose **Yes** to open the in-app Publishing Center, or **No** to open the project folder.
- Connect one or more channels with a Google Cloud **OAuth Client ID — Desktop app** JSON file. The existing YouTube API key is for Creative Commons discovery and does not authorize uploads.
- Select multiple connected channels to upload a separate copy of the same video to each. Uploading requires a final confirmation; nothing is published automatically.
- The editor shows the exact title, public description/caption, visible hashtags, hidden YouTube tags and scheduled local date/time. All fields can be reviewed and edited before upload.
- A scheduled upload is sent to YouTube as a private video with `status.publishAt`; YouTube handles the public release at the selected time, so the app does not need to stay open after the upload finishes.
- CC BY creator/source/licence credits are added to the public description and cannot be removed accidentally in the editor. Provider-recommended credits are added where metadata is available. Internal rights declarations, SHA-256 hashes and review timestamps stay in the local project reports and are never uploaded as the video description.
- OAuth refresh tokens are stored in the operating-system credential vault, not in the project folder. `YOUTUBE_PUBLISH_QUEUE.json` stores only channel/video IDs, scheduled times and upload status.
- The schedule field uses the Windows computer's local time in `YYYY-MM-DD HH:MM` format. A future date is mandatory for scheduled publishing; scheduled videos remain private until YouTube releases them.
- The initial suggested time is tomorrow at 18:00 local PC time. This is only a convenient editable default, not a channel-analytics prediction.
- Keep hashtags relevant. YouTube may show up to three hashtags above a video title; more than 60 hashtags causes all hashtags on that video to be ignored.

## Media search boundaries
- Automatic video discovery: Pexels (API key), Pixabay (API key), Wikimedia Commons, DVIDS (API key), NASA, Library of Congress and selected Internet Archive records. API and licence restrictions limit what can be downloaded.
- Openverse and Unsplash are not automatic documentary video providers in this build. Their useful role is optional image/cover discovery, not substituting still images for real documentary footage.

## Narration
- **Kokoro AF Heart** is the default English narration engine. When automatic backup is enabled, failed Kokoro synthesis is retried using the pinned Piper LJSpeech voice. One sample-and-play control follows the selected voice: choose Kokoro to hear Kokoro, or Piper to hear Piper.

## Local AI models
- Only **Qwen3 1.7B** and **Qwen3 4B** are offered.
- Each model has its own download button. The app displays which model is being prepared, current-layer and aggregate download progress, transfer speed, stall detection/retries and registry-connectivity diagnostics.
- Existing Ollama and model installs are reused. The app does not silently substitute a different Qwen model.
- Qwen3 model weights are downloaded on first use and are not embedded in the offline Setup.

## Hooks and research
- 21 hook formulas are available, with Persian guidance and examples in the hook dropdown explanations.
- In Auto mode, Qwen reads the research notes and returns **one** evidence-led hook from the 21 formulas. It does not show a list of alternative hooks.
- A manually selected hook formula remains available.
- Research material is treated as untrusted input; unsupported statistics, dates, quotes or claims must not be invented.

## 2D animation styles
- **Auto** (default): Qwen selects one of the three visual styles after considering the topic, research and story.
- **Sketchbook:** hand-drafted notebook/illustration look.
- **Cinematic:** dramatic contrast and cinematic color treatment.
- **Anime Story:** the recurring anime-inspired host changes gesture and expression for reveal, warning, comparison and question beats; camera push, panel borders, radial accents and short story callouts reinforce the beat.
- Clean Editorial, Technical Blueprint and Character Cartoon are not part of the final selector.
- Anime Story uses a lightweight procedural Pillow renderer with beat-aware gestures, expressions and motion-comic framing. It is not a professional frame-by-frame anime rig, and mouth movement is approximate rather than word-aligned lip sync.

## Narration and captions
- **Default voice:** Kokoro AF Heart (af_heart), using the compact int8 ONNX model.
- Kokoro's ONNX/eSpeak stack runs in a separate worker process to keep the main GUI memory footprint smaller.
- The app downloads the official model and voice pack on first use and verifies both with pinned SHA-256 hashes.
- **Backup:** Piper LJSpeech is the only backup engine. When enabled, Kokoro failures retry narration through Piper; the same sample-and-play button tests whichever voice is currently selected.
- Whisper tiny.en is bundled for real word-level caption alignment.

## API sources
- Pixabay, Pexels, DVIDS and YouTube Data API v3 have separate key fields where applicable.
- Pexels can be downloaded manually from its website without an API key, but automatic app search requires a Pexels API key.
- Google Cloud Console is used to create/enable YouTube Data API v3 credentials; it is not a separate Google Search API key.
- NASA, Wikimedia Commons, Library of Congress and Internet Archive are also searched without a provider key where supported.
- Rights metadata is screened per provider before download. Missing item pages/licence URLs, unknown licences and NC/ND/SA signals are rejected; CC BY requires a named creator. NASA/DVIDS and CC BY assets are explicitly marked for item-level manual review. This screening aid is not legal clearance.

## Windows runtime
The Windows build prepares a private Python runtime, Node.js, HyperFrames, GSAP, Chromium, and FFmpeg/FFprobe. The user should install the app with one Setup.exe and should not need to install Python, Node, or HyperFrames manually.

## Branding
The product name shown by the app window, header, installer, Start Menu and desktop shortcut is **Mehdi Smart Studio**. The original user-data folder/install path remains compatible to preserve existing settings and projects.

## Release status
The product's Persian name is «استودیوی هوشمند مهدی». The approved icon artwork says YOUTUBE AI STUDIO; the Windows build generates a multi-size ICO from the source image.

Version 1.4.7 is under Windows CI validation on the active feature branch. It is not a final installer until the complete test suite, documentary render tests, packaged HyperFrames render, Kokoro and Piper WAV checks, Whisper word timestamps, YouTube Publishing Center dependency/package checks, Setup build, silent install, GUI startup, and uninstall all pass.

## Diagnostics
- Pipeline failures include the failed stage, likely cause and Persian recovery steps. The redacted technical traceback is retained in `ERROR_LOG.txt` inside the project folder.
