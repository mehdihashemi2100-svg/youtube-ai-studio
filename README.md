# YouTube AI Studio 1.3.0 — Windows x64 Release Candidate

Windows desktop app for English-language technology documentary production, with a separate, explicit Full 2D Animation mode and a Persian-language interface.

## Main workflow
- **Documentary:** automatically researches topics and finds licensed real video footage. At least two distinct source video files must actually be used in the final timeline. Vertical 9:16 through 3:00; 16:9 above 3:00.
- **Full 2D Animation:** separate opt-in mode; no documentary footage is mixed into it.
- 3D generation is not included.
- The UI is organized into three Persian steps: project/output, sources/API keys, and voice/music.

## Narration
- **Default voice:** Kokoro AF Heart (`af_heart`) using the compact int8 ONNX model.
- Kokoro's ONNX/eSpeak stack runs in a separate worker process to keep the main GUI memory footprint smaller.
- The app downloads the official model and voice pack on first use and verifies both with pinned SHA-256 hashes.
- **Fallback:** Piper LJSpeech remains selectable; Windows SAPI is also optional.
- Whisper tiny.en is bundled for real word-level caption alignment.

## Private Windows runtime
The Windows build prepares a private Python runtime, Node.js, HyperFrames, GSAP, Chromium, and FFmpeg/FFprobe. The user should install the app with one Setup.exe and should not need to install Python, Node, or HyperFrames manually. Qwen3/Ollama model weights are downloaded on first use and are not part of the offline Setup.

## License and source handling
Kokoro-ONNX is MIT-licensed and the Kokoro model is distributed under Apache-2.0 according to upstream project/model notices. Keep THIRD_PARTY_NOTICES.txt with the distribution. Rights for every downloaded video/audio asset must still be checked in the generated project report before publishing.

## Release status
This branch is the 1.3.0 release candidate. Do not treat it as a final installer until Windows CI completes the unit/2D tests, documentary render tests, packaged HyperFrames render, real Kokoro AF Heart WAV smoke test, Piper fallback WAV, Whisper word timestamps, Setup build, silent install, GUI startup, and uninstall.

After all checks pass, the workflow publishes YouTubeAIStudio_Setup_v1.3.0.exe and BUILD_MANIFEST.txt to the private GitHub Release. Actions artifacts are a secondary copy; the Release is the primary download route.
