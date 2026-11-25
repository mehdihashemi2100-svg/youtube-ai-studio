"""One-click, hidden-window preparation of local Ollama + Qwen on Windows.

Python is NOT installed system-wide by this helper: PyInstaller ships a private
runtime. Ollama is installed only when missing; an existing installation and
its models are reused. Qwen weights are fetched on first setup because their
size depends on the hardware profile and can already exist on the PC.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

import requests

OLLAMA_INSTALLER_URL = "https://ollama.com/download/OllamaSetup.exe"
OLLAMA_API = "http://127.0.0.1:11434"
MAX_OLLAMA_INSTALLER_BYTES = 3 * 1024 * 1024 * 1024


def recommended_model(total_ram_gb: float | None, available_ram_gb: float | None = None) -> str:
    """Select an Apache-2.0 Qwen3 tag using both installed and currently free RAM.

    The 4B Q4 model is only recommended on a 7+ GB machine with at least
    4.2 GB currently available. On low-memory systems use 1.7B; if the PC is
    already under memory pressure, use 0.6B as a safe fallback. Unknown RAM
    telemetry deliberately chooses 1.7B instead of risking a failed load.
    """
    if total_ram_gb is None:
        return "qwen3:1.7b"
    if total_ram_gb <= 5.0:
        if available_ram_gb is not None and available_ram_gb < 1.35:
            return "qwen3:0.6b"
        return "qwen3:1.7b"
    if total_ram_gb >= 7.0 and available_ram_gb is not None and available_ram_gb >= 4.2:
        return "qwen3:4b"
    return "qwen3:1.7b"


def has_known_noncommercial_qwen_license(model: str) -> bool:
    """Known Qwen2.5 variants whose published license is non-commercial only."""
    tag = str(model or "").strip().lower()
    return tag.startswith("qwen2.5:3b") or tag.endswith("qwen2.5-3b")


def find_ollama_executable() -> Path | None:
    candidates: list[Path] = []
    for command in ("ollama.exe", "ollama"):
        found = shutil.which(command)
        if found:
            candidates.append(Path(found))
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    candidates.extend([
        local / "Programs" / "Ollama" / "ollama.exe",
        local / "Ollama" / "ollama.exe",
        program_files / "Ollama" / "ollama.exe",
    ])
    return next((p for p in candidates if p.is_file()), None)


def api_available(timeout: float = 1.5) -> bool:
    try:
        response = requests.get(f"{OLLAMA_API}/api/tags", timeout=timeout)
        return response.ok
    except requests.RequestException:
        return False


def installed_models() -> set[str]:
    try:
        response = requests.get(f"{OLLAMA_API}/api/tags", timeout=5)
        response.raise_for_status()
        return {str(x.get("name", "")) for x in response.json().get("models", [])}
    except (requests.RequestException, ValueError, TypeError):
        return set()


def _verify_authenticode(path: Path) -> str:
    """Require a valid Windows Authenticode signature from an Ollama publisher."""
    if os.name != "nt":
        raise RuntimeError("The Ollama installer can only be verified and launched on Windows.")
    powershell = shutil.which("powershell.exe") or shutil.which("pwsh.exe") or "powershell.exe"
    script = (
        "$s=Get-AuthenticodeSignature -LiteralPath " + json.dumps(str(path)) + "; "
        "if ($s.Status -ne 'Valid') { exit 3 }; "
        "$s.SignerCertificate.Subject"
    )
    result = subprocess.run([powershell, "-NoProfile", "-NonInteractive", "-Command", script],
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0:
        raise RuntimeError("Ollama installer signature is missing or invalid; installation was stopped.")
    subject = (result.stdout or "").strip()
    if "ollama" not in subject.lower():
        raise RuntimeError(f"Unexpected installer publisher: {subject or 'unknown'}")
    return subject


def _download_official_installer(target: Path, progress: Callable[[str], None] | None = None) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + ".part")
    total = 0
    try:
        with requests.get(OLLAMA_INSTALLER_URL, stream=True, timeout=(30, 180),
                          headers={"User-Agent": "YouTubeAIStudio-DependencySetup/1.1.0"}) as response:
            response.raise_for_status()
            final = urlparse(response.url)
            # The request starts at Ollama's official download endpoint. Its CDN may
            # change hostnames, so require HTTPS here and then independently verify
            # the downloaded executable's Authenticode publisher before launch.
            if final.scheme != "https" or not final.hostname:
                raise RuntimeError("Ollama installer did not resolve to a secure HTTPS download.")
            declared = int(response.headers.get("Content-Length") or 0)
            if declared and declared > MAX_OLLAMA_INSTALLER_BYTES:
                raise RuntimeError("Ollama installer is larger than the allowed download limit.")
            with temp.open("wb") as file:
                for block in response.iter_content(1024 * 1024):
                    if not block:
                        continue
                    total += len(block)
                    if total > MAX_OLLAMA_INSTALLER_BYTES:
                        raise RuntimeError("Ollama installer exceeded the allowed download limit.")
                    file.write(block)
                    if progress and total % (16 * 1024 * 1024) < len(block):
                        progress(f"Downloading official Ollama installer: {total / 1024**2:.0f} MB")
        if total < 1_000_000:
            raise RuntimeError("Downloaded Ollama installer is unexpectedly small.")
        temp.replace(target)
        return target
    finally:
        temp.unlink(missing_ok=True)


def _start_ollama(executable: Path, progress: Callable[[str], None] | None = None) -> None:
    if api_available():
        return
    if os.name != "nt":
        raise RuntimeError("Automatic Ollama startup is currently supported by the Windows desktop release only.")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen([str(executable), "serve"], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=flags, close_fds=True)
    for attempt in range(60):
        if api_available(timeout=1.2):
            return
        if progress and attempt % 5 == 0:
            progress("Starting Ollama in the background...")
        time.sleep(1)
    raise RuntimeError("Ollama was installed but its local service did not start. Check its Windows application/logs.")


def _pull_model(model: str, progress: Callable[[str], None] | None = None) -> None:
    try:
        with requests.post(f"{OLLAMA_API}/api/pull", json={"name": model, "stream": True},
                           stream=True, timeout=(20, 180)) as response:
            response.raise_for_status()
            for line in response.iter_lines(decode_unicode=True):
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if item.get("error"):
                    raise RuntimeError(str(item["error"]))
                status = str(item.get("status", "Downloading model"))
                completed = int(item.get("completed") or 0)
                total = int(item.get("total") or 0)
                if progress:
                    if total:
                        progress(f"{status}: {completed / total * 100:.1f}% ({completed / 1024**2:.0f}/{total / 1024**2:.0f} MB)")
                    else:
                        progress(status)
    except requests.RequestException as exc:
        raise RuntimeError(f"Could not download the local language model: {exc}") from exc


def prepare_local_ai(
    model: str,
    cache_dir: str | Path,
    progress: Callable[[str], None] | None = None,
) -> dict[str, str | bool]:
    """Install Ollama only when absent, reuse existing copies, then ensure model exists."""
    if os.name != "nt":
        raise RuntimeError("The automatic local-AI installer is available in the Windows desktop build.")
    if not str(model or "").strip() or str(model).strip().lower() in {"auto", "automatic", "خودکار"}:
        try:
            import psutil
            vm = psutil.virtual_memory()
            model = recommended_model(vm.total / (1024**3), vm.available / (1024**3))
        except Exception:
            model = recommended_model(None, None)
    model = str(model).strip()
    if not model or ":" not in model:
        raise ValueError("Enter a complete Ollama model tag, for example qwen3:1.7b.")
    executable = find_ollama_executable()
    installed_now = False
    if not api_available() and executable is None:
        cache = Path(cache_dir)
        installer = _download_official_installer(cache / "OllamaSetup.exe", progress)
        publisher = _verify_authenticode(installer)
        if progress:
            progress(f"Verified signed installer ({publisher}); installing Ollama silently...")
        args = [str(installer), "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES"]
        result = subprocess.run(args, capture_output=True, timeout=900,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode != 0:
            raise RuntimeError(f"Ollama installer returned exit code {result.returncode}.")
        installed_now = True
        executable = find_ollama_executable()
        if executable is None:
            raise RuntimeError("Ollama installer completed but ollama.exe could not be located.")
    if api_available():
        # The service is already running; the API is sufficient even when the
        # executable is outside PATH (for example, a managed installation).
        executable = executable or find_ollama_executable()
    elif executable:
        _start_ollama(executable, progress)
    else:
        raise RuntimeError("Ollama is not installed and could not be installed.")

    existing = installed_models()
    target = model if model.endswith(":latest") else model
    if target not in existing:
        if progress:
            progress(f"Downloading {model}; model weights are about 0.5–2.5 GB depending on the selected Qwen3 size.")
        _pull_model(model, progress)
    else:
        if progress:
            progress(f"Reusing existing model {model}; no model download needed.")
    if model not in installed_models() and target not in installed_models():
        raise RuntimeError(f"Ollama finished the pull but {model} is not listed as installed.")
    return {"ollama_installed_now": installed_now, "model": model,
            "ollama_executable": str(executable) if executable else "", "model_ready": True}
