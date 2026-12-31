"""Responsive first-paint launcher for Mehdi Smart Studio.

A small Tk-only splash screen is shown immediately. Importing the larger GUI
module happens in a worker thread so the splash remains responsive; all Tk
widgets are created and updated only by the main thread.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path
import ctypes
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
import traceback

APP_NAME = "Mehdi Smart Studio"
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
    return "1.4.7"


APP_VERSION = _read_app_version()


def main() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    root.title(APP_NAME)
    # Match the splash icon to the packaged application icon.
    icon_candidates = []
    if getattr(sys, "_MEIPASS", None):
        icon_candidates.append(Path(sys._MEIPASS) / "assets" / "app_icon.ico")
    icon_candidates.append(Path(sys.executable).resolve().parent / "assets" / "app_icon.ico")
    icon_candidates.append(Path(__file__).resolve().parent / "assets" / "app_icon.ico")
    for icon_path in icon_candidates:
        if icon_path.is_file():
            try:
                root.iconbitmap(str(icon_path))
                break
            except Exception:
                pass
    root.geometry("500x205")
    root.resizable(False, False)
    root.configure(background="#0F172A")

    try:
        root.update_idletasks()
        width, height = 500, 205
        x = max(0, (root.winfo_screenwidth() - width) // 2)
        y = max(0, (root.winfo_screenheight() - height) // 2)
        root.geometry(f"{width}x{height}+{x}+{y}")
    except Exception:
        pass

    panel = tk.Frame(root, bg="#0F172A", padx=28, pady=22)
    panel.pack(fill="both", expand=True)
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

    loaded: queue.Queue = queue.Queue(maxsize=1)

    def import_main_app() -> None:
        try:
            loaded.put((importlib.import_module("app"), None))
        except BaseException as exc:
            # Import-time SystemExit and other fatal initialization errors
            # must be reported on the Tk thread instead of silently killing
            # the background loader thread.
            message = f"{type(exc).__name__}: {exc}"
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
            for child in root.winfo_children():
                child.destroy()
            app_module.main(root=root, run_loop=False)
        except Exception as exc:
            detail = traceback.format_exc()
            messagebox.showerror(
                "Application startup failed",
                f"The application could not finish starting.\n\n{exc}\n\n{detail[-4500:]}",
                parent=root,
            )
            root.destroy()

    def begin_import() -> None:
        threading.Thread(target=import_main_app, name="StudioModuleLoader", daemon=True).start()
        root.after(80, poll_import_result)

    # Paint the splash before starting module loading, and keep the window event loop alive.
    root.after(180, begin_import)
    root.mainloop()


if __name__ == "__main__":
    main()
