# YouTube AI Studio 1.2.4 — Windows x64 Release Candidate

Windows desktop source for technology documentary production, with a separate, explicit Full 2D Animation mode.

## Modes
- **Documentary:** real footage only; at least two distinct source video files must actually be used in the final timeline. Vertical 9:16 through 3:00; 16:9 above 3:00.
- **Full 2D Animation:** separate opt-in mode; no documentary footage is mixed into it.
- 3D generation is not included.

## Private Windows runtime
The Windows build prepares a private Python runtime, Node.js 24.22.3, HyperFrames 0.9.92, GSAP 3.15.1, Chromium, and FFmpeg/FFprobe. The user should install the app with one Setup.exe and should not need to install Python, Node, or HyperFrames manually.

Piper's selected English voice is intentionally downloaded after installation through the app's voice setup. The Whisper tiny.en caption model, private 2D renderer runtime, and FFmpeg are prepared and verified during the Windows build.

## Release status
This is still a release candidate until the current Windows workflow completes every stage: source tests, documentary render tests, packaging, a real HyperFrames render from the packaged runtime, PiperWorker WAV generation, real Whisper word timestamps, silent install, GUI startup, and uninstall.

Latest confirmed Windows test run: 169 unit/2D tests and 5 isolated documentary render tests passed. That run was cancelled during packaging when a newer commit arrived, so it did **not** produce a verified Setup.exe. The current workflow run is [48024829884](https://github.com/mehdihashemi2100-svg/youtube-ai-studio/actions/runs/48024829884).

## Downloads
After all Windows checks pass, the workflow publishes the Setup.exe and BUILD_MANIFEST.txt as assets in the private GitHub Release. Actions artifacts remain a secondary copy; they are not required for the release download because the Actions artifact quota has previously blocked uploads.

The Piper voice model is not included in Setup by design. Ollama/Qwen model weights are also first-run downloads, not offline installer contents.

See START_HERE_FA.txt, RELEASE_STATUS_FA.txt, WINDOWS_AUTOMATION_GUIDE_FA.txt, and VOICE_INSTALL_GUIDE_FA.txt for setup and release details.
