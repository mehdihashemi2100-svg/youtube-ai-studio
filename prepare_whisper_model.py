"""Download and validate the compact faster-whisper tiny.en CPU model for packaging."""
from __future__ import annotations
import hashlib, json, sys
from pathlib import Path
from huggingface_hub import snapshot_download
ROOT=Path(__file__).resolve().parent
TARGET=ROOT/"assets"/"whisper_tiny_en"
REPO="Systran/faster-whisper-tiny.en"
REVISION="0d3d19a32d3338f10357c0889762bd8d64bbdeba"
REQUIRED=("config.json","model.bin","tokenizer.json","vocabulary.txt")
def prepare():
    TARGET.mkdir(parents=True,exist_ok=True)
    snapshot_download(repo_id=REPO, revision=REVISION, local_dir=str(TARGET), allow_patterns=[*REQUIRED,"preprocessor_config.json","README.md"], max_workers=4)
    readme=TARGET/"README.md"
    if not readme.is_file(): raise RuntimeError("Whisper model card/README is missing; cannot record its licence metadata.")
    readme_text=readme.read_text(encoding="utf-8",errors="replace").lower()
    if not ("license: mit" in readme_text or "license: apache-2.0" in readme_text or "license: apache 2.0" in readme_text):
        raise RuntimeError("Whisper model card does not declare an approved permissive licence; review it before bundling.")
    # Metadata files may legitimately be small; require non-empty metadata and
    # a minimally plausible weight file rather than an arbitrary 20-byte floor
    # for every file.
    missing=[name for name in REQUIRED if not (TARGET/name).is_file() or (TARGET/name).stat().st_size<1]
    if missing: raise RuntimeError("Whisper model is incomplete: "+", ".join(missing))
    if (TARGET/"model.bin").stat().st_size < 20:
        raise RuntimeError("Whisper model weight file is unexpectedly small.")
    hashes={name:hashlib.sha256((TARGET/name).read_bytes()).hexdigest() for name in REQUIRED}
    manifest={"repository":REPO,"revision":REVISION,"files":hashes,"model":"tiny.en","device":"CPU int8",
              "license":"MIT/Apache permissive declaration verified in downloaded model card",
              "model_card_sha256":hashlib.sha256(readme.read_bytes()).hexdigest()}
    (TARGET/"BUNDLE_MANIFEST.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return manifest
if __name__=="__main__":
    try:
        result=prepare(); print("Whisper tiny.en packaged:",", ".join(result["files"]))
    except Exception as exc:
        print(f"Whisper model preparation failed: {type(exc).__name__}: {exc}",file=sys.stderr); raise SystemExit(1)
