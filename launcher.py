"""Responsive launcher for Mehdi Smart Studio.

The splash is kept visible while the application module and main window are
prepared. Startup timings are written locally for diagnosis; no data is sent
over the network.
"""
from __future__ import annotations

import importlib
import json
import os
import sys
import time
from pathlib import Path
import ctypes
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
import traceback

APP_NAME = "Mehdi Smart Studio"
APP_USER_MODEL_ID = "Mehdi.SmartStudio.Desktop"


def _read_app_version() -> str:
    """Read the single source-of-truth version from VERSION.txt in source and frozen builds."""
    candidates: list[Path] = []
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir:
        candidates.append(Path(bundle_dir) / "VERSION.txt")
    # In a PyInstaller one-folder build, VERSION.txt is collected beside the EXE,
    # while imported Python modules live under the _internal directory.
    candidates.append(Path(sys.executable).resolve().parent / "VERSION.txt")
    candidates.append(Path(__file__).resolve().parent / "VERSION.txt")
    for candidate in candidates:
        try:
            version = candidate.read_text(encoding="utf-8-sig").strip()
        except (OSError, UnicodeError):
            continue
        parts = version.split(".")
        if len(parts) == 3 and all(part.isdigit() for part in parts):
            return version
    return "1.4.8"


APP_VERSION = _read_app_version()


def _process_elapsed_seconds() -> float | None:
    """Measure wall time since Windows created this process, including the PyInstaller bootloader."""
    if os.name != "nt":
        return None

    class _FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]

    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        get_process_times = kernel32.GetProcessTimes
        get_process_times.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(_FILETIME),
            ctypes.POINTER(_FILETIME),
            ctypes.POINTER(_FILETIME),
            ctypes.POINTER(_FILETIME),
        ]
        get_process_times.restype = ctypes.c_int
        created, exited, kernel, user = _FILETIME(), _FILETIME(), _FILETIME(), _FILETIME()
        if not get_process_times(
            kernel32.GetCurrentProcess(),
            ctypes.byref(created), ctypes.byref(exited),
            ctypes.byref(kernel), ctypes.byref(user),
        ):
            return None
        now = _FILETIME()
        kernel32.GetSystemTimeAsFileTime(ctypes.byref(now))

        def ticks(value: _FILETIME) -> int:
            return (int(value.dwHighDateTime) << 32) | int(value.dwLowDateTime)

        return max(0.0, (ticks(now) - ticks(created)) / 10_000_000.0)
    except Exception:
        return None


def _default_metrics_path() -> Path | None:
    """Keep a small, private startup timing report under the user's local app data."""
    custom = os.environ.get("MEHDI_STUDIO_STARTUP_METRICS", "").strip()
    if custom:
        return Path(custom)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "YouTube AI Studio" / "STARTUP_DIAGNOSTICS.json"
    return None


def main() -> None:
    started = time.perf_counter()
    metrics_path = _default_metrics_path()
    stages: dict[str, float] = {}
    process_stages: dict[str, float] = {}
    metrics_lock = threading.Lock()

    def record(stage: str, status: str = "starting", error: str | None = None) -> None:
        now = time.perf_counter()
        process_elapsed = _process_elapsed_seconds()
        with metrics_lock:
            stages[stage] = round(now - started, 3)
            if process_elapsed is not None:
                process_stages[stage] = round(process_elapsed, 3)
            import_done = stages.get("app_import_complete")
            ui_ready = stages.get("main_window_ready")
            payload = {
                "app": APP_NAME,
                "version": APP_VERSION,
                "status": status,
                "timings_seconds": {
                    "process_start_to_splash": process_stages.get("splash_visible"),
                    "process_start_to_app_import": process_stages.get("app_import_complete"),
                    "app_import_seconds": (
                        round(import_done - stages["splash_visible"], 3)
                        if import_done is not None and "splash_visible" in stages else None
                    ),
                    "gui_build_seconds": (
                        round(ui_ready - import_done, 3)
                        if ui_ready is not None and import_done is not None else None
                    ),
                    "process_start_to_main_window_ready": process_stages.get("main_window_ready"),
                    "launcher_entry_to_main_window_ready": ui_ready,
                },
                "stages_seconds_from_process_start": dict(process_stages),
                "stages_seconds_from_launcher_entry": dict(stages),
                "error": error,
            }
            if metrics_path is not None:
                try:
                    metrics_path.parent.mkdir(parents=True, exist_ok=True)
                    temporary = metrics_path.with_suffix(metrics_path.suffix + ".tmp")
                    temporary.write_text(
                        json.dumps(payload, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                    temporary.replace(metrics_path)
                except OSError:
                    pass

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:
        pass

    root = tk.Tk()
    root.title(APP_NAME)
    icon_candidates = []
    if getattr(sys, "_MEIPASS", None):
        icon_candidates.append(Path(sys._MEIPASS) / "assets" / "app_icon.ico")
    icon_candidates.append(Path(sys.executable).resolve().parent / "assets" / "app_icon.ico")
    icon_candidates.append(Path(__file__).resolve().parent / "assets" / "app_icon.ico")
    icon_path = next((path for path in icon_candidates if path.is_file()), None)
    if icon_path is not None:
        try:
            root.iconbitmap(str(icon_path))
        except Exception:
            pass
    png_candidates = [path.with_suffix(".png") for path in icon_candidates]
    png_path = next((path for path in png_candidates if path.is_file()), None)
    if png_path is not None:
        try:
            root._studio_icon_photo = tk.PhotoImage(file=str(png_path))
            root.iconphoto(True, root._studio_icon_photo)
        except Exception:
            pass

    root.geometry("500x205")
    root.resizable(False, False)
    root.configure(background="#0F172A")
    try:
        width, height = 500, 205
        x = max(0, (root.winfo_screenwidth() - width) // 2)
        y = max(0, (root.winfo_screenheight() - height) // 2)
        root.geometry(f"{width}x{height}+{x}+{y}")
    except Exception:
        pass

    panel = tk.Frame(root, bg="#0F172A", padx=28, pady=22)
    panel.place(relx=0, rely=0, relwidth=1, relheight=1)
    tk.Label(
        panel, text=APP_NAME, bg="#0F172A", fg="#F8FAFC",
        font=("Segoe UI", 18, "bold"), anchor="center",
    ).pack(fill="x", pady=(8, 3))
    tk.Label(
        panel, text="در حال آماده‌سازی محیط برنامه و موتورهای موردنیاز...",
        bg="#0F172A", fg="#CBD5E1", font=("Segoe UI", 10), anchor="center",
    ).pack(fill="x", pady=(3, 14))
    progress = ttk.Progressbar(panel, mode="indeterminate", length=390)
    progress.pack(pady=(0, 7))
    progress.start(11)
    tk.Label(
        panel, text=f"Version {APP_VERSION}", bg="#0F172A", fg="#94A3B8",
        font=("Segoe UI", 8), anchor="center",
    ).pack(fill="x")
    try:
        root.update_idletasks()
    except Exception:
        pass
    record("splash_visible")

    loaded: queue.Queue = queue.Queue(maxsize=1)

    def import_main_app() -> None:
        try:
            module = importlib.import_module("app")
            record("app_import_complete")
            loaded.put((module, None))
        except BaseException as exc:
            message = f"{type(exc).__name__}: {exc}"
            record("startup_error", status="error", error=message)
            loaded.put((None, (message, traceback.format_exc())))

    def poll_import_result() -> None:
        try:
            app_module, error = loaded.get_nowait()
        except queue.Empty:
            root.after(80, poll_import_result)
            return
        if error:
            message, detail = error
            progress.stop()
            messagebox.showerror(
                "Application startup failed",
                f"The application could not finish starting.\n\n{message}\n\n{detail[-4500:]}",
                parent=root,
            )
            root.destroy()
            return
        try:
            progress.stop()
            # place() keeps the splash visible without consuming the root's
            # geometry while the main interface is built underneath it.
            app_module.main(root=root, run_loop=False)
            if panel.winfo_exists():
                panel.destroy()
            root.update_idletasks()
            record("main_window_ready", status="ready")
        except Exception as exc:
            detail = traceback.format_exc()
            record("startup_error", status="error", error=f"{type(exc).__name__}: {exc}")
            messagebox.showerror(
                "Application startup failed",
                f"The application could not finish starting.\n\n{exc}\n\n{detail[-4500:]}",
                parent=root,
            )
            root.destroy()

    def begin_import() -> None:
        threading.Thread(target=import_main_app, name="StudioModuleLoader", daemon=True).start()
        root.after(80, poll_import_result)

    root.after(180, begin_import)
    root.mainloop()


if __name__ == "__main__":
    main()
