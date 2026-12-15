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
    """Choose only between the two supported Qwen3 model sizes.

    4B is recommended only on a 7+ GB machine with at least 4.2 GB available.
    Every other or unknown profile defaults to 1.7B; the app never silently
    substitutes a third model.
    """
    if total_ram_gb is not None and total_ram_gb >= 7.0 and available_ram_gb is not None and available_ram_gb >= 4.2:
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


def _probe_ollama_registry(progress: Callable[[str], None] | None = None) -> None:
    """Advisory reachability check for Ollama's public registry.

    A 401 response from the registry root is a normal auth challenge and proves
    that DNS/TLS/host connectivity work. Ollama can use a separate proxy setting,
    so a failed Python probe is reported but never prevents the real local pull.
    """
    try:
        response = requests.get(
            "https://registry.ollama.ai/v2/",
            headers={"User-Agent": "Mehdi-YouTube-AI-Studio/1.4.3"},
            timeout=(8, 15),
        )
        if response.status_code >= 500:
            raise requests.HTTPError(f"Registry returned HTTP {response.status_code}.")
        if progress:
            progress(
                f"Ollama registry reachable (HTTP {response.status_code}); "
                "checking model download through the local Ollama service."
            )
    except requests.RequestException as exc:
        if progress:
            progress(
                f"Registry connectivity probe could not confirm access ({exc}). "
                "The local Ollama pull will still be attempted; check VPN, proxy, DNS or firewall if it stalls."
            )


def _pull_model(
    model: str,
    progress: Callable[[str], None] | None = None,
    *,
    stall_timeout_seconds: float = 120.0,
) -> None:
    """Pull a model with buffered NDJSON reads, a byte-progress watchdog and retries.

    Ollama retains completed layers on disk. A retry therefore asks the local
    service to reuse completed blobs rather than starting the model download over.
    """
    attempts = 3
    last_error: Exception | None = None

    for attempt in range(1, attempts + 1):
        layer_progress: dict[str, tuple[int, float]] = {}
        last_any_byte_progress = time.monotonic()
        completed_successfully = False
        if progress:
            progress(
                f"Connecting to local Ollama for {model}; attempt {attempt} of {attempts}. "
                "Large model layers can take time; byte-progress monitoring is active."
            )

        try:
            with requests.post(
                f"{OLLAMA_API}/api/pull",
                json={"name": model, "stream": True},
                stream=True,
                timeout=(20, 60),
            ) as response:
                try:
                    response.raise_for_status()
                except requests.HTTPError as exc:
                    status_code = getattr(getattr(exc, "response", None), "status_code", None)
                    if status_code not in (408, 429) and not (status_code is not None and status_code >= 500):
                        raise RuntimeError(
                            f"Ollama rejected the model download (HTTP {status_code or 'error'}): {exc}"
                        ) from exc
                    raise

                # One-byte chunks cause excessive Python/urllib3 overhead on multi-GB layers.
                # 1 KiB retains prompt UI updates without iterating once for every response byte.
                for line in response.iter_lines(chunk_size=1024, decode_unicode=True):
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                    except (json.JSONDecodeError, TypeError):
                        continue
                    if item.get("error"):
                        raise RuntimeError(str(item["error"]))

                    status = str(item.get("status", "Downloading model"))
                    if status.strip().lower() == "success":
                        completed_successfully = True

                    completed = int(item.get("completed") or 0)
                    total = int(item.get("total") or 0)
                    digest = str(item.get("digest") or "")

                    if total and status.lower().startswith("pulling"):
                        now = time.monotonic()
                        previous_completed, previous_tick = layer_progress.get(digest, (0, now))
                        if digest not in layer_progress:
                            speed_mib = 0.0
                            layer_progress[digest] = (completed, now)
                            if completed > 0:
                                last_any_byte_progress = now
                        elif completed > previous_completed:
                            speed_mib = (completed - previous_completed) / max(0.001, now - previous_tick) / (1024 ** 2)
                            layer_progress[digest] = (completed, now)
                            last_any_byte_progress = now
                        elif completed < previous_completed:
                            speed_mib = 0.0
                            layer_progress[digest] = (completed, now)
                            last_any_byte_progress = now
                        else:
                            speed_mib = 0.0

                        stalled_for = now - last_any_byte_progress
                        if stalled_for >= stall_timeout_seconds:
                            layer_mb = completed / (1024 ** 2)
                            total_mb = total / (1024 ** 2)
                            raise requests.Timeout(
                                f"No model bytes received for {stalled_for:.0f} seconds "
                                f"(last layer {layer_mb:.0f}/{total_mb:.0f} MB)."
                            )

                        percent = max(0.0, min(100.0, completed / total * 100.0))
                        downloaded_mb = sum(value[0] for value in layer_progress.values()) / (1024 ** 2)
                        if progress:
                            progress(
                                f"{status}: current layer {percent:.1f}% "
                                f"({completed / 1024**2:.0f}/{total / 1024**2:.0f} MB); "
                                f"downloaded layers {downloaded_mb:.0f} MB; speed {speed_mib:.2f} MB/s."
                            )
                    elif progress:
                        progress(status)

            if completed_successfully:
                return
            raise requests.ConnectionError("Ollama closed the pull stream before reporting final success.")

        except RuntimeError:
            raise
        except requests.RequestException as exc:
            last_error = exc
        except OSError as exc:
            last_error = exc

        if attempt < attempts:
            if progress:
                progress(
                    f"Model transfer stopped or stalled ({last_error}). "
                    f"Retrying {attempt + 1} of {attempts}; completed Ollama layers are retained."
                )
            time.sleep(min(2 * attempt, 4))
        else:
            break

    raise RuntimeError(
        f"Could not finish downloading {model} after {attempts} attempts. "
        f"Last Ollama/registry transfer error: {last_error}. "
        "Check access to registry.ollama.ai plus VPN, proxy, DNS and firewall settings."
    ) from last_error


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
    model = str(model).strip().lower()
    if model not in {"qwen3:1.7b", "qwen3:4b"}:
        raise ValueError("Only qwen3:1.7b and qwen3:4b are supported by this application.")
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
            _probe_ollama_registry(progress)
        _pull_model(model, progress)
    else:
        if progress:
            progress(f"Reusing existing model {model}; no model download needed.")
    if model not in installed_models() and target not in installed_models():
        raise RuntimeError(f"Ollama finished the pull but {model} is not listed as installed.")
    return {"ollama_installed_now": installed_now, "model": model,
            "ollama_executable": str(executable) if executable else "", "model_ready": True}
