# Separate ONNX/Kokoro worker. Keep the model engine outside the main GUI process.
from PyInstaller.utils.hooks import collect_all
from pathlib import Path

root = Path(SPECPATH)
datas = []
binaries = []
hidden = []
for package in ["kokoro_onnx", "onnxruntime", "numpy", "phonemizer", "espeakng_loader"]:
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hidden += h

extra_hidden = [
    "kokoro_onnx.tokenizer",
    "kokoro_onnx.session",
    "phonemizer.backend.espeak",
    "phonemizer.backend.espeak.wrapper",
    "espeakng_loader",
    "onnxruntime.capi._pybind_state",
]
a = Analysis(
    ["kokoro_worker.py"],
    pathex=[str(root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden + extra_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["torch", "tensorflow", "matplotlib", "piper", "faster_whisper"],
    noarchive=False,
)
pyz = PYZ(a.pure)
# One-folder worker: keep Python extensions and DLLs in the collected _internal folder.
exe = EXE(
    pyz, a.scripts, [],
    name="KokoroWorker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=True,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    exclude_binaries=True,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="KokoroWorker")
