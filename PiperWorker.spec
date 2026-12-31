# Separate PyInstaller package for the GPL-licensed Piper engine.
# Build on Windows, separately from the main app, and call it with CREATE_NO_WINDOW.
from PyInstaller.utils.hooks import collect_all
from pathlib import Path
root = Path(SPECPATH)
datas = [(str(root / name), '.') for name in ['PIPER_GPL-3.0.txt', 'PIPER_SOURCE_NOTICE_FA.txt'] if (root / name).is_file()]
binaries = []
hidden = []
for package in ['piper', 'onnxruntime', 'numpy']:
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hidden += h
a = Analysis(
    ['piper_worker.py'], pathex=[str(root)], binaries=binaries, datas=datas,
    hiddenimports=hidden + ['onnxruntime.capi._pybind_state'],
    hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=['torch', 'tensorflow'], noarchive=False,
)
pyz = PYZ(a.pure)
# One-folder worker: keep Python extensions and DLLs in the collected _internal folder.
exe = EXE(
    pyz, a.scripts, [], name='PiperWorker', debug=False,
    bootloader_ignore_signals=False, strip=False, upx=False, console=False,
    disable_windowed_traceback=True, argv_emulation=False, target_arch=None,
    codesign_identity=None, entitlements_file=None, exclude_binaries=True,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='PiperWorker')
