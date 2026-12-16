"""Fast first-paint launcher for Mehdi's YouTube AI Studio.

The splash screen is created using Tk only. The main application module and its
research/media dependencies are imported after the window is already visible.
"""
from __future__ import annotations

import importlib
import ctypes
import tkinter as tk
from tkinter import ttk, messagebox
import traceback

APP_NAME = "Mehdi's YouTube AI Studio"
APP_VERSION = "1.4.4"


def main() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    root.title(APP_NAME)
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

    def load_main_app() -> None:
        try:
            app_module = importlib.import_module("app")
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

    # Give Tk time to paint the splash window before loading the main application.
    root.after(180, load_main_app)
    root.mainloop()


if __name__ == "__main__":
    main()
