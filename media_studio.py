"""Original Tkinter media workspace: editable scene timeline, asset library and rights review.

This module is an independent implementation. It does not import or copy code from
GPL-licensed editors. All timeline edits are applied to the scene/footage structures
consumed by the existing renderer.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
import tkinter as tk
import uuid
from datetime import datetime, timezone
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any, Callable


def asset_key(item: dict[str, Any]) -> str:
    """Stable identity for a downloaded source, even if its display title changes."""
    provider = str(item.get("provider") or "Unknown")
    identity = item.get("file_sha256") or item.get("id") or item.get("local_path") or item.get("url") or ""
    return f"{provider}:{identity}"


def estimate_scene_seconds(scene: dict[str, Any]) -> float:
    """Approximate pre-TTS scene length from spoken English words; never treated as final timing."""
    words = len(str(scene.get("narration") or "").split())
    return max(2.0, words / 2.5)


_FACT_CLAIM_PATTERN = re.compile(
    r"\b(\d+(?:[.,]\d+)?%?|first|largest|smallest|only|invented|founded|launched|announced|"
    r"billion|million|trillion|record|world's first|acquired|released|approved|banned|because|caused|resulted in)\b",
    re.IGNORECASE,
)


def ensure_scene_ids(data: dict[str, Any]) -> None:
    """Assign persistent scene identities so review records survive timeline reordering."""
    for scene in data.get("scenes", []) or []:
        if not str(scene.get("scene_id") or "").strip():
            scene["scene_id"] = uuid.uuid4().hex


def claim_review_key(scene_no: int, claim_text: str, scene_id: str | None = None) -> str:
    """Stable key for one claim sentence in a persistent scene identity."""
    digest = hashlib.sha256(str(claim_text).strip().encode("utf-8")).hexdigest()[:16]
    return f"{str(scene_id or scene_no)}:{digest}"


def research_claims(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Build a review queue for factual-risk sentences; this is triage, never verification."""
    ensure_scene_ids(data)
    reviews = data.setdefault("claim_reviews", {})
    results = []
    for scene_no, scene in enumerate(data.get("scenes", []) or [], 1):
        narration = str(scene.get("narration") or "")
        for sentence in re.split(r"(?<=[.!?])\s+", narration):
            sentence = sentence.strip()
            if not sentence or not _FACT_CLAIM_PATTERN.search(sentence):
                continue
            key = claim_review_key(scene_no, sentence, str(scene.get("scene_id") or ""))
            review = reviews.get(key, {})
            numeric = bool(re.search(r"\d", sentence))
            absolute = bool(re.search(r"\b(first|largest|smallest|only|world's first|record)\b", sentence, re.I))
            results.append({
                "key": key, "scene": scene_no, "text": sentence,
                "priority": "High" if numeric or absolute else "Review",
                "confirmed": bool(review.get("confirmed", False)),
                "reviewed_at_utc": review.get("reviewed_at_utc", ""),
                "source_url": review.get("source_url", ""),
            })
    return results


def _source_candidates_for_claim(claim: str, sources: list[dict[str, Any]], limit: int = 6) -> list[dict[str, Any]]:
    """Rank possible reading links lexically; scores indicate relevance only, not evidence support."""
    tokens = set(re.findall(r"[a-z0-9]{3,}", claim.lower()))
    ranked = []
    for source in sources:
        text = " ".join(str(source.get(k) or "") for k in ("title", "excerpt", "full_text_excerpt")).lower()
        overlap = tokens.intersection(re.findall(r"[a-z0-9]{3,}", text))
        score = len(overlap) / max(1, len(tokens))
        ranked.append((score, source))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    positive = [item for score, item in ranked if score > 0]
    return positive[:limit] if positive else [item for _, item in ranked[:limit]]


def _estimated_clip_weights(items: list[dict[str, Any]]) -> list[float]:
    weights = []
    for item in items:
        try:
            value = max(0.3, min(10.0, float(item.get("value_score", item.get("scene_match_score", 5.0)) or 5.0)))
        except (TypeError, ValueError):
            value = 5.0
        weights.append(max(0.05, value ** 1.45))
    return weights or [1.0]


def sync_scene_asset_links(data: dict[str, Any]) -> None:
    """Refresh scene index metadata after scene reorder/removal."""
    all_items = data.get("all_footage", []) or []
    scene_map: dict[str, list[int]] = {}
    for scene_index, scene in enumerate(data.get("scenes", []) or [], 1):
        for item in scene.get("footage", []) or []:
            scene_map.setdefault(asset_key(item), []).append(scene_index)
    for item in all_items:
        scenes = scene_map.get(asset_key(item), [])
        item["source_scenes"] = scenes
        item["reuse_scene_count"] = len(scenes)


def active_assets(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Return unique asset records actually assigned to at least one scene."""
    used = {asset_key(item) for scene in data.get("scenes", []) or []
            for item in scene.get("footage", []) or []}
    seen: set[str] = set()
    result = []
    for item in data.get("all_footage", []) or []:
        key = asset_key(item)
        if key in used and key not in seen:
            seen.add(key)
            result.append(item)
    return result


def move_scene_data(data: dict[str, Any], index: int, direction: int) -> bool:
    """Move a complete scene record; narration and footage stay attached to it."""
    scenes = data.get("scenes", []) or []
    target = int(index) + int(direction)
    if not (0 <= int(index) < len(scenes) and 0 <= target < len(scenes)):
        return False
    scenes[int(index)], scenes[target] = scenes[target], scenes[int(index)]
    sync_scene_asset_links(data)
    return True


def move_clip_data(scene: dict[str, Any], index: int, direction: int) -> bool:
    """Move a clip within its scene; the renderer's footage sequence is the final order."""
    items = scene.get("footage", []) or []
    target = int(index) + int(direction)
    if not (0 <= int(index) < len(items) and 0 <= target < len(items)):
        return False
    items[int(index)], items[target] = items[target], items[int(index)]
    return True


def review_blockers(data: dict[str, Any]) -> list[str]:
    """Pure validation used by the UI and unit tests."""
    scenes = data.get("scenes", []) or []
    missing = [str(i) for i, scene in enumerate(scenes, 1) if not scene.get("footage")]
    if missing:
        return ["برای صحنه‌های " + ", ".join(missing) + " هنوز ویدئویی انتخاب نشده است."]
    assets = active_assets(data)
    distinct = set()
    for item in assets:
        path = str(item.get("local_path") or "")
        if path and Path(path).is_file():
            distinct.add(str(item.get("file_sha256") or item.get("id") or Path(path).resolve()))
    if len(distinct) < 2:
        return ["برای مستند حداقل دو فایل ویدئویی مستقل و موجود در پوشهٔ پروژه لازم است."]
    pending = [
        str(item.get("title") or item.get("id") or "بدون عنوان")
        for item in assets
        if item.get("rights_review_required", True) and not item.get("rights_user_confirmed", False)
    ]
    if pending:
        return ["بررسی صفحهٔ اصلی و مجوز این موارد هنوز تأیید نشده است: " + "، ".join(pending[:8])
                + (f" و {len(pending) - 8} مورد دیگر" if len(pending) > 8 else "")]
    claims = research_claims(data)
    unreviewed = [claim for claim in claims if not claim["confirmed"]]
    if unreviewed:
        high = sum(1 for claim in unreviewed if claim["priority"] == "High")
        return [f"{len(unreviewed)} جملهٔ دارای ادعای قابل‌بررسی هنوز تأیید انسانی نشده‌اند"
                + (f"؛ {high} مورد اولویت بالا" if high else "")
                + ". در زبانهٔ Research & Fact Check منبع اصلی را باز و بررسی را ثبت کن."]
    return []


class MediaStudioReview:
    """Dark, project-centred review workspace with timeline, assets and rights tabs."""

    def __init__(
        self,
        parent: tk.Misc,
        data: dict[str, Any],
        *,
        on_continue: Callable[[], None],
        on_cancel: Callable[[], None],
        open_media: Callable[[Path], None],
        open_url: Callable[[str], None],
    ) -> None:
        self.parent = parent
        self.data = data
        self.on_continue = on_continue
        self.on_cancel = on_cancel
        self.open_media = open_media
        self.open_url = open_url
        self.current_scene = 0
        self.current_asset_key: str | None = None
        self._preview_photo = None
        self._updating_rights = False

        self.window = tk.Toplevel(parent)
        self.window.title("Media Studio — Timeline, Assets & Rights")
        screen_w = int(parent.winfo_screenwidth())
        screen_h = int(parent.winfo_screenheight())
        window_w = max(900, min(1280, screen_w - 80))
        window_h = max(620, min(820, screen_h - 100))
        self.window.geometry(f"{window_w}x{window_h}")
        self.window.minsize(min(900, window_w), min(620, window_h))
        self.window.configure(background="#0B1220")
        self.window.transient(parent)
        self._configure_styles()
        self._build()
        self._refresh_all()
        self.window.protocol("WM_DELETE_WINDOW", self.cancel)
        self.window.grab_set()

    def _configure_styles(self) -> None:
        style = ttk.Style(self.window)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Media.TFrame", background="#0B1220")
        style.configure("Media.Panel.TFrame", background="#111C2E")
        style.configure("Media.Card.TFrame", background="#142239", relief="flat")
        style.configure("Media.Title.TLabel", background="#0B1220", foreground="#F8FAFC",
                         font=("Segoe UI", 16, "bold"))
        style.configure("Media.Sub.TLabel", background="#0B1220", foreground="#A9B8CD",
                         font=("Segoe UI", 9))
        style.configure("Media.CardTitle.TLabel", background="#142239", foreground="#F8FAFC",
                         font=("Segoe UI", 10, "bold"))
        style.configure("Media.Info.TLabel", background="#142239", foreground="#CBD5E1",
                         font=("Segoe UI", 9))
        style.configure("Media.Accent.TButton", background="#2563EB", foreground="#FFFFFF",
                         padding=(13, 8), font=("Segoe UI", 9, "bold"))
        style.map("Media.Accent.TButton", background=[("active", "#1D4ED8")])
        style.configure("Media.TButton", background="#26364D", foreground="#E2E8F0",
                         padding=(10, 7), font=("Segoe UI", 9))
        style.map("Media.TButton", background=[("active", "#334B69")])
        style.configure("Media.TNotebook", background="#0B1220", borderwidth=0)
        style.configure("Media.TNotebook.Tab", background="#17263B", foreground="#D7E1EE",
                         padding=(20, 10), font=("Segoe UI", 9, "bold"))
        style.map("Media.TNotebook.Tab",
                  background=[("selected", "#2563EB"), ("active", "#243A58")],
                  foreground=[("selected", "#FFFFFF")])
        style.configure("Media.Treeview", background="#111C2E", fieldbackground="#111C2E",
                         foreground="#E2E8F0", rowheight=29, borderwidth=0)
        style.configure("Media.Treeview.Heading", background="#1D304B", foreground="#F8FAFC",
                         font=("Segoe UI", 9, "bold"), relief="flat")
        style.map("Media.Treeview", background=[("selected", "#2455A6")],
                  foreground=[("selected", "#FFFFFF")])

    def _build(self) -> None:
        outer = ttk.Frame(self.window, style="Media.TFrame", padding=14)
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer, style="Media.TFrame")
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="Media Studio", style="Media.Title.TLabel").pack(anchor="e")
        ttk.Label(
            header,
            text="مدیریت فوتیج، چیدمان صحنه‌ها و بررسی مجوزها — ترتیب این پنجره در رندر نهایی اعمال می‌شود.",
            style="Media.Sub.TLabel",
        ).pack(anchor="e", pady=(3, 0))

        self.summary_var = tk.StringVar(value="")
        ttk.Label(header, textvariable=self.summary_var, style="Media.Sub.TLabel").pack(anchor="w", pady=(6, 0))

        self.notebook = ttk.Notebook(outer, style="Media.TNotebook")
        self.notebook.pack(fill="both", expand=True)
        self.timeline_tab = ttk.Frame(self.notebook, style="Media.TFrame", padding=8)
        self.assets_tab = ttk.Frame(self.notebook, style="Media.TFrame", padding=8)
        self.rights_tab = ttk.Frame(self.notebook, style="Media.TFrame", padding=8)
        self.research_tab = ttk.Frame(self.notebook, style="Media.TFrame", padding=8)
        self.notebook.add(self.timeline_tab, text="Timeline")
        self.notebook.add(self.assets_tab, text="Assets")
        self.notebook.add(self.rights_tab, text="License & Credits")
        self.notebook.add(self.research_tab, text="Research & Fact Check")
        self._build_timeline_tab()
        self._build_assets_tab()
        self._build_rights_tab()
        self._build_research_tab()

        footer = ttk.Frame(outer, style="Media.TFrame")
        footer.pack(fill="x", pady=(10, 0))
        ttk.Label(
            footer,
            text="مجوزها توسط نرم‌افزار تضمین نمی‌شوند؛ تأیید هر فایل، اعلام بررسی دستی شماست.",
            style="Media.Sub.TLabel",
        ).pack(side="left")
        ttk.Button(footer, text="لغو پروژه", style="Media.TButton", command=self.cancel).pack(side="right", padx=(8, 0))
        ttk.Button(footer, text="تأیید بازبینی و ادامهٔ رندر", style="Media.Accent.TButton",
                   command=self.continue_review).pack(side="right")

    def _build_timeline_tab(self) -> None:
        top = ttk.Frame(self.timeline_tab, style="Media.TFrame")
        top.pack(fill="x", pady=(0, 8))
        ttk.Label(top, text="چیدمان صحنه‌ها و کلیپ‌ها", style="Media.Sub.TLabel").pack(side="right")
        ttk.Label(top, text="زمان‌ها تقریبی‌اند؛ زمان دقیق پس از تولید گویندگی محاسبه می‌شود.",
                  style="Media.Sub.TLabel").pack(side="left")

        body = ttk.Panedwindow(self.timeline_tab, orient="vertical")
        body.pack(fill="both", expand=True)

        editor = ttk.Panedwindow(body, orient="horizontal")
        body.add(editor, weight=3)
        scene_panel = ttk.Frame(editor, style="Media.Panel.TFrame", padding=8)
        clip_panel = ttk.Frame(editor, style="Media.Panel.TFrame", padding=8)
        editor.add(scene_panel, weight=1)
        editor.add(clip_panel, weight=3)

        ttk.Label(scene_panel, text="Scenes", style="Media.CardTitle.TLabel").pack(anchor="e", pady=(0, 6))
        self.scene_list = tk.Listbox(scene_panel, height=8, bg="#111C2E", fg="#E2E8F0",
                                     selectbackground="#2455A6", relief="flat", borderwidth=0,
                                     font=("Segoe UI", 9), activestyle="none")
        self.scene_list.pack(fill="both", expand=True)
        self.scene_list.bind("<<ListboxSelect>>", self._on_scene_select)
        scene_buttons = ttk.Frame(scene_panel, style="Media.Panel.TFrame")
        scene_buttons.pack(fill="x", pady=(7, 0))
        ttk.Button(scene_buttons, text="↑", width=4, style="Media.TButton",
                   command=lambda: self.move_scene(-1)).pack(side="left")
        ttk.Button(scene_buttons, text="↓", width=4, style="Media.TButton",
                   command=lambda: self.move_scene(1)).pack(side="left", padx=4)

        ttk.Label(clip_panel, text="Video clips in selected scene", style="Media.CardTitle.TLabel").pack(anchor="e", pady=(0, 6))
        self.clip_tree = ttk.Treeview(clip_panel, columns=("provider", "title", "score", "license"),
                                      show="headings", selectmode="browse", style="Media.Treeview", height=7)
        for col, title, width in (
            ("provider", "Source", 110), ("title", "Clip", 300),
            ("score", "Fit", 65), ("license", "Declared license", 230),
        ):
            self.clip_tree.heading(col, text=title)
            self.clip_tree.column(col, width=width, anchor="w")
        self.clip_tree.pack(fill="both", expand=True)
        self.clip_tree.bind("<<TreeviewSelect>>", self._on_clip_select)
        clip_buttons = ttk.Frame(clip_panel, style="Media.Panel.TFrame")
        clip_buttons.pack(fill="x", pady=(7, 0))
        for label, callback in (
            ("Move earlier", lambda: self.move_clip(-1)),
            ("Move later", lambda: self.move_clip(1)),
            ("Remove from scene", self.remove_from_scene),
            ("Open preview", self.preview_selected),
        ):
            ttk.Button(clip_buttons, text=label, style="Media.TButton", command=callback).pack(side="left", padx=(0, 5))

        timeline_card = ttk.Frame(body, style="Media.Panel.TFrame", padding=8)
        body.add(timeline_card, weight=2)
        ttk.Label(timeline_card, text="Video / narration / music tracks", style="Media.CardTitle.TLabel").pack(anchor="e")
        canvas_frame = ttk.Frame(timeline_card, style="Media.Panel.TFrame")
        canvas_frame.pack(fill="both", expand=True, pady=(6, 0))
        self.timeline_canvas = tk.Canvas(canvas_frame, background="#0F1929", highlightthickness=0, height=230)
        self.timeline_hbar = ttk.Scrollbar(canvas_frame, orient="horizontal", command=self.timeline_canvas.xview)
        self.timeline_vbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=self.timeline_canvas.yview)
        self.timeline_canvas.configure(xscrollcommand=self.timeline_hbar.set, yscrollcommand=self.timeline_vbar.set)
        self.timeline_canvas.grid(row=0, column=0, sticky="nsew")
        self.timeline_vbar.grid(row=0, column=1, sticky="ns")
        self.timeline_hbar.grid(row=1, column=0, sticky="ew")
        canvas_frame.rowconfigure(0, weight=1)
        canvas_frame.columnconfigure(0, weight=1)

    def _build_assets_tab(self) -> None:
        pane = ttk.Panedwindow(self.assets_tab, orient="horizontal")
        pane.pack(fill="both", expand=True)
        left = ttk.Frame(pane, style="Media.Panel.TFrame", padding=8)
        right = ttk.Frame(pane, style="Media.Panel.TFrame", padding=10)
        pane.add(left, weight=3)
        pane.add(right, weight=2)
        ttk.Label(left, text="Project asset library", style="Media.CardTitle.TLabel").pack(anchor="e", pady=(0, 6))
        self.asset_tree = ttk.Treeview(left, columns=("provider", "title", "scenes", "rights"),
                                       show="headings", selectmode="browse", style="Media.Treeview")
        for col, title, width in (
            ("provider", "Source", 105), ("title", "Asset", 270),
            ("scenes", "Scenes", 80), ("rights", "Rights", 150),
        ):
            self.asset_tree.heading(col, text=title)
            self.asset_tree.column(col, width=width, anchor="w")
        self.asset_tree.pack(fill="both", expand=True)
        self.asset_tree.bind("<<TreeviewSelect>>", self._on_asset_select)
        self.scene_target_var = tk.StringVar(value="")
        add_row = ttk.Frame(left, style="Media.Panel.TFrame")
        add_row.pack(fill="x", pady=(8, 0))
        ttk.Label(add_row, text="Add selected asset to scene:", style="Media.Info.TLabel").pack(side="left")
        self.scene_target_combo = ttk.Combobox(add_row, textvariable=self.scene_target_var, state="readonly", width=18)
        self.scene_target_combo.pack(side="left", padx=6)
        ttk.Button(add_row, text="Add to timeline", style="Media.Accent.TButton",
                   command=self.add_asset_to_scene).pack(side="left")

        ttk.Label(right, text="Selected asset", style="Media.CardTitle.TLabel").pack(anchor="e")
        self.preview_label = tk.Label(right, text="برای دیدن پیش‌نمایش یک کلیپ انتخاب کن",
                                      bg="#08111E", fg="#94A3B8", width=42, height=10)
        self.preview_label.pack(fill="x", pady=(8, 8))
        self.asset_details = tk.Text(right, height=15, wrap="word", bg="#0B1626", fg="#D9E5F4",
                                     insertbackground="#FFFFFF", relief="flat", borderwidth=0,
                                     font=("Segoe UI", 9), padx=8, pady=8)
        self.asset_details.pack(fill="both", expand=True)
        self.asset_details.configure(state="disabled")
        buttons = ttk.Frame(right, style="Media.Panel.TFrame")
        buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(buttons, text="Preview clip", style="Media.TButton", command=self.preview_selected).pack(side="left")
        ttk.Button(buttons, text="Open source page", style="Media.TButton", command=self.open_source_page).pack(side="left", padx=5)
        ttk.Button(buttons, text="Open license", style="Media.TButton", command=self.open_license_page).pack(side="left")
        ttk.Button(buttons, text="Copy credit", style="Media.TButton", command=self.copy_credit).pack(side="left", padx=5)

    def _build_rights_tab(self) -> None:
        pane = ttk.Panedwindow(self.rights_tab, orient="horizontal")
        pane.pack(fill="both", expand=True)
        left = ttk.Frame(pane, style="Media.Panel.TFrame", padding=8)
        right = ttk.Frame(pane, style="Media.Panel.TFrame", padding=10)
        pane.add(left, weight=3)
        pane.add(right, weight=2)
        ttk.Label(left, text="Per-asset rights checklist", style="Media.CardTitle.TLabel").pack(anchor="e", pady=(0, 6))
        self.rights_tree = ttk.Treeview(left, columns=("provider", "title", "license", "review"),
                                        show="headings", selectmode="browse", style="Media.Treeview")
        for col, title, width in (
            ("provider", "Source", 100), ("title", "Asset", 235),
            ("license", "Declared license", 190), ("review", "Your review", 100),
        ):
            self.rights_tree.heading(col, text=title)
            self.rights_tree.column(col, width=width, anchor="w")
        self.rights_tree.pack(fill="both", expand=True)
        self.rights_tree.bind("<<TreeviewSelect>>", self._on_rights_select)
        ttk.Label(right, text="Manual verification", style="Media.CardTitle.TLabel").pack(anchor="e")
        self.rights_asset_title = tk.StringVar(value="یک فایل را انتخاب کن")
        ttk.Label(right, textvariable=self.rights_asset_title, style="Media.Info.TLabel",
                  wraplength=410, justify="right").pack(anchor="e", pady=(8, 8))
        self.rights_var = tk.BooleanVar(value=False)
        self.rights_check = ttk.Checkbutton(
            right, text="صفحهٔ همان فایل، مجوز استفادهٔ تجاری/ویرایش و حقوق محتوای شخص ثالث را بررسی کردم.",
            variable=self.rights_var, command=self._apply_rights_confirmation)
        self.rights_check.pack(anchor="e", fill="x", pady=6)
        ttk.Label(
            right,
            text="این علامت فقط ثبت می‌کند که شما صفحهٔ منبع را بررسی کرده‌اید؛ برنامه مالکیت بارگذار، موسیقی داخل کلیپ، اشخاص، علائم تجاری یا نبود Content ID claim را تضمین نمی‌کند.",
            style="Media.Info.TLabel", wraplength=420, justify="right",
        ).pack(anchor="e", pady=(4, 12))
        ttk.Button(right, text="Open source page", style="Media.TButton",
                   command=self.open_source_page).pack(anchor="e")
        ttk.Button(right, text="Open license terms", style="Media.TButton",
                   command=self.open_license_page).pack(anchor="e", pady=(6, 0))
        self._rights_detail = ttk.Label(right, text="", style="Media.Info.TLabel", wraplength=420, justify="right")
        self._rights_detail.pack(anchor="e", pady=(12, 0))

    def _build_research_tab(self) -> None:
        pane = ttk.Panedwindow(self.research_tab, orient="horizontal")
        pane.pack(fill="both", expand=True)
        left = ttk.Frame(pane, style="Media.Panel.TFrame", padding=8)
        right = ttk.Frame(pane, style="Media.Panel.TFrame", padding=10)
        pane.add(left, weight=3)
        pane.add(right, weight=2)
        ttk.Label(left, text="Claims requiring editorial verification", style="Media.CardTitle.TLabel").pack(anchor="e", pady=(0, 6))
        self.claim_tree = ttk.Treeview(left, columns=("scene", "priority", "status", "claim"),
                                       show="headings", selectmode="browse", style="Media.Treeview")
        for col, title, width in (
            ("scene", "Scene", 55), ("priority", "Priority", 75),
            ("status", "Manual review", 100), ("claim", "Claim / factual sentence", 470),
        ):
            self.claim_tree.heading(col, text=title)
            self.claim_tree.column(col, width=width, anchor="w")
        self.claim_tree.pack(fill="both", expand=True)
        self.claim_tree.bind("<<TreeviewSelect>>", self._on_claim_select)

        ttk.Label(right, text="Candidate research links — not a fact-check verdict",
                  style="Media.CardTitle.TLabel").pack(anchor="e")
        self.claim_source_tree = ttk.Treeview(
            right, columns=("kind", "date", "title"), show="headings",
            selectmode="browse", style="Media.Treeview", height=7,
        )
        for col, title, width in (("kind", "Type", 100), ("date", "Date", 90), ("title", "Source", 280)):
            self.claim_source_tree.heading(col, text=title)
            self.claim_source_tree.column(col, width=width, anchor="w")
        self.claim_source_tree.pack(fill="both", expand=True, pady=(6, 6))
        self.claim_source_tree.bind("<<TreeviewSelect>>", self._on_claim_source_select)
        self.claim_source_detail = tk.Text(right, height=8, wrap="word", bg="#0B1626", fg="#D9E5F4",
                                           insertbackground="#FFFFFF", relief="flat", borderwidth=0,
                                           font=("Segoe UI", 9), padx=8, pady=8)
        self.claim_source_detail.pack(fill="both", expand=True)
        self.claim_source_detail.configure(state="disabled")
        self.claim_review_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            right, text="منبع اصلی، تاریخ، عدد و متن دقیق این ادعا را شخصاً بررسی کردم.",
            variable=self.claim_review_var, command=self._apply_claim_confirmation,
        ).pack(anchor="e", pady=(8, 4))
        row = ttk.Frame(right, style="Media.Panel.TFrame")
        row.pack(fill="x")
        ttk.Button(row, text="Open selected source", style="Media.TButton",
                   command=self.open_claim_source).pack(side="left")
        ttk.Label(
            right,
            text="امتیاز تطابق فقط برای پیدا کردن لینک‌های احتمالی است؛ نه تأیید صحت ادعا. برای ادعاهای مهم، منبع اولیه را بررسی کن.",
            style="Media.Info.TLabel", wraplength=430, justify="right",
        ).pack(anchor="e", pady=(8, 0))

    def _assets(self) -> list[dict[str, Any]]:
        return self.data.setdefault("all_footage", [])

    def _scenes(self) -> list[dict[str, Any]]:
        return self.data.setdefault("scenes", [])

    def _find_asset(self, key: str | None) -> dict[str, Any] | None:
        if not key:
            return None
        return next((item for item in self._assets() if asset_key(item) == key), None)

    def _current_scene_obj(self) -> dict[str, Any] | None:
        scenes = self._scenes()
        return scenes[self.current_scene] if 0 <= self.current_scene < len(scenes) else None

    def _refresh_all(self) -> None:
        sync_scene_asset_links(self.data)
        self._refresh_scenes()
        self._refresh_assets()
        self._refresh_rights()
        self._refresh_research()
        self._refresh_summary()
        self._draw_timeline()

    def _refresh_summary(self) -> None:
        assets = active_assets(self.data)
        reviewed = sum(1 for x in assets if not x.get("rights_review_required", True) or x.get("rights_user_confirmed"))
        claims = research_claims(self.data)
        reviewed_claims = sum(1 for claim in claims if claim["confirmed"])
        self.summary_var.set(
            f"{len(self._scenes())} scenes  •  {len(assets)} active assets  •  "
            f"{reviewed}/{len(assets)} rights checks  •  {reviewed_claims}/{len(claims)} claim checks"
        )

    def _refresh_scenes(self) -> None:
        self.scene_list.delete(0, "end")
        scenes = self._scenes()
        values = []
        for i, scene in enumerate(scenes, 1):
            values.append(f"{i:02d}  {str(scene.get('heading') or 'Scene')[:42]}")
        for value in values:
            self.scene_list.insert("end", value)
        if scenes:
            self.current_scene = max(0, min(self.current_scene, len(scenes) - 1))
            self.scene_list.selection_set(self.current_scene)
            self.scene_list.activate(self.current_scene)
        self._refresh_scene_clips()
        self.scene_target_combo["values"] = [f"Scene {i+1}: {str(s.get('heading') or '')[:22]}"
                                              for i, s in enumerate(scenes)]
        if scenes:
            self.scene_target_var.set(self.scene_target_combo["values"][self.current_scene])

    def _refresh_scene_clips(self) -> None:
        self.clip_tree.delete(*self.clip_tree.get_children())
        scene = self._current_scene_obj()
        if not scene:
            return
        selected_iid = None
        for index, item in enumerate(scene.get("footage", []) or []):
            iid = f"clip{index}"
            self.clip_tree.insert("", "end", iid=iid, values=(
                str(item.get("provider") or ""),
                str(item.get("title") or Path(str(item.get("local_path") or "")).name)[:72],
                str(item.get("scene_match_score", item.get("value_score", "—"))),
                str(item.get("license") or "Needs manual review")[:48],
            ))
            if asset_key(item) == self.current_asset_key:
                selected_iid = iid
        if selected_iid:
            self.clip_tree.selection_set(selected_iid)
        elif self.clip_tree.get_children():
            self.clip_tree.selection_set(self.clip_tree.get_children()[0])

    def _refresh_assets(self) -> None:
        self.asset_tree.delete(*self.asset_tree.get_children())
        self._asset_index_by_iid: dict[str, str] = {}
        scene_map: dict[str, list[int]] = {}
        for scene_i, scene in enumerate(self._scenes(), 1):
            for item in scene.get("footage", []) or []:
                scene_map.setdefault(asset_key(item), []).append(scene_i)
        for index, item in enumerate(self._assets()):
            key = asset_key(item)
            iid = f"asset{index}"
            scenes = ", ".join(str(x) for x in scene_map.get(key, [])) or "not assigned"
            rights = "Reviewed" if item.get("rights_user_confirmed") else (
                "Check required" if item.get("rights_review_required", True) else "Screened")
            self.asset_tree.insert("", "end", iid=iid, values=(
                str(item.get("provider") or ""), str(item.get("title") or Path(str(item.get("local_path") or "")).name)[:70],
                scenes, rights,
            ))
            self._asset_index_by_iid[iid] = key
        if self.current_asset_key:
            self._select_tree_item_by_key(self.asset_tree, self._asset_index_by_iid, self.current_asset_key)

    def _refresh_research(self) -> None:
        prior_key = getattr(getattr(self, "current_claim", None), "get", lambda _k: None)("key")
        self.claim_tree.delete(*self.claim_tree.get_children())
        self._claim_by_iid: dict[str, dict[str, Any]] = {}
        claims = research_claims(self.data)
        for index, claim in enumerate(claims):
            iid = f"claim{index}"
            self.claim_tree.insert("", "end", iid=iid, values=(
                claim["scene"], claim["priority"],
                "Reviewed" if claim["confirmed"] else "Needs review",
                claim["text"][:180],
            ))
            self._claim_by_iid[iid] = claim
        if claims:
            selected_iid = next((iid for iid, claim in self._claim_by_iid.items()
                                 if claim["key"] == prior_key), "claim0")
            self.claim_tree.selection_set(selected_iid)
            self._show_claim_sources(self._claim_by_iid[selected_iid])
        else:
            self.current_claim = None
            self.claim_source_tree.delete(*self.claim_source_tree.get_children())
            self.claim_source_detail.configure(state="normal")
            self.claim_source_detail.delete("1.0", "end")
            self.claim_source_detail.insert("end", "No high-risk factual sentences were flagged by the review heuristic.")
            self.claim_source_detail.configure(state="disabled")
            self.claim_review_var.set(False)

    def _show_claim_sources(self, claim: dict[str, Any]) -> None:
        self.current_claim = claim
        self.claim_review_var.set(bool(claim.get("confirmed")))
        self.claim_source_tree.delete(*self.claim_source_tree.get_children())
        self._claim_source_by_iid: dict[str, dict[str, Any]] = {}
        candidates = _source_candidates_for_claim(
            str(claim.get("text") or ""), self.data.get("research_sources", []) or []
        )
        for index, source in enumerate(candidates):
            iid = f"source{index}"
            self.claim_source_tree.insert("", "end", iid=iid, values=(
                str(source.get("source_type") or ""),
                str(source.get("date") or "")[:20],
                str(source.get("title") or source.get("url") or "Research source")[:110],
            ))
            self._claim_source_by_iid[iid] = source
        if self.claim_source_tree.get_children():
            self.claim_source_tree.selection_set(self.claim_source_tree.get_children()[0])
            self._on_claim_source_select()
        else:
            self.current_claim_source_url = ""
            self.claim_source_detail.configure(state="normal")
            self.claim_source_detail.delete("1.0", "end")
            self.claim_source_detail.insert("end", "No candidate source link was returned. Search for a primary source manually before marking this claim reviewed.")
            self.claim_source_detail.configure(state="disabled")

    def _on_claim_select(self, _event=None) -> None:
        selection = self.claim_tree.selection()
        if not selection:
            return
        claim = getattr(self, "_claim_by_iid", {}).get(selection[0])
        if claim:
            self._show_claim_sources(claim)

    def _on_claim_source_select(self, _event=None) -> None:
        selection = self.claim_source_tree.selection()
        if not selection:
            return
        source = getattr(self, "_claim_source_by_iid", {}).get(selection[0])
        if not source:
            return
        self.current_claim_source_url = str(source.get("url") or "")
        self.claim_source_detail.configure(state="normal")
        self.claim_source_detail.delete("1.0", "end")
        self.claim_source_detail.insert(
            "end",
            f"{source.get('title', '')}\n{source.get('source_type', '')} | {source.get('date', '')}\n"
            f"{source.get('url', '')}\n\n{source.get('excerpt', '') or source.get('full_text_excerpt', '')}\n\n"
            "این فقط نامزد منبع است. متن اصلی را باز کن و ببین دقیقاً همین ادعا را پشتیبانی می‌کند یا نه.",
        )
        self.claim_source_detail.configure(state="disabled")

    def open_claim_source(self) -> None:
        url = str(getattr(self, "current_claim_source_url", "") or "")
        if url:
            self.open_url(url)
        else:
            messagebox.showwarning("Source link missing", "برای این ادعا لینک منبعی پیدا نشد.", parent=self.window)

    def _apply_claim_confirmation(self) -> None:
        claim = getattr(self, "current_claim", None)
        if not claim:
            return
        reviews = self.data.setdefault("claim_reviews", {})
        key = str(claim["key"])
        if self.claim_review_var.get():
            reviews[key] = {
                "confirmed": True,
                "reviewed_at_utc": datetime.now(timezone.utc).isoformat(),
                "source_url": str(getattr(self, "current_claim_source_url", "") or ""),
                "scene": int(claim["scene"]),
                "claim": str(claim["text"]),
            }
        else:
            reviews.pop(key, None)
        self._refresh_research()
        self._refresh_summary()

    def _refresh_rights(self) -> None:
        self.rights_tree.delete(*self.rights_tree.get_children())
        self._rights_index_by_iid: dict[str, str] = {}
        for index, item in enumerate(active_assets(self.data)):
            key = asset_key(item)
            iid = f"right{index}"
            review = "Reviewed" if item.get("rights_user_confirmed") else (
                "Required" if item.get("rights_review_required", True) else "Not required")
            self.rights_tree.insert("", "end", iid=iid, values=(
                str(item.get("provider") or ""), str(item.get("title") or "")[:65],
                str(item.get("license") or "Unknown")[:52], review,
            ))
            self._rights_index_by_iid[iid] = key
        self.rights_check.configure(state="normal" if self._find_asset(self.current_asset_key) else "disabled")
        self._show_rights_status()

    def _select_tree_item_by_key(self, tree, mapping: dict[str, str], key: str) -> None:
        for iid, candidate in mapping.items():
            if candidate == key:
                tree.selection_set(iid)
                tree.see(iid)
                break

    def _on_scene_select(self, _event=None) -> None:
        selection = self.scene_list.curselection()
        if selection:
            self.current_scene = int(selection[0])
            self._refresh_scene_clips()
            self.scene_target_var.set(self.scene_target_combo["values"][self.current_scene]
                                      if self.scene_target_combo["values"] else "")
            self._draw_timeline()

    def _on_clip_select(self, _event=None) -> None:
        selection = self.clip_tree.selection()
        if not selection:
            return
        index = int(selection[0].replace("clip", ""))
        scene = self._current_scene_obj()
        if scene and index < len(scene.get("footage", [])):
            self.current_asset_key = asset_key(scene["footage"][index])
            self._select_tree_item_by_key(self.asset_tree, getattr(self, "_asset_index_by_iid", {}), self.current_asset_key)
            self._select_tree_item_by_key(self.rights_tree, getattr(self, "_rights_index_by_iid", {}), self.current_asset_key)
            self._update_asset_details(scene["footage"][index])
            self._show_rights_status(scene["footage"][index])

    def _on_asset_select(self, _event=None) -> None:
        selection = self.asset_tree.selection()
        if not selection:
            return
        key = getattr(self, "_asset_index_by_iid", {}).get(selection[0])
        item = self._find_asset(key)
        if item:
            self.current_asset_key = key
            self._update_asset_details(item)
            self._show_rights_status(item)
            self._select_tree_item_by_key(self.rights_tree, getattr(self, "_rights_index_by_iid", {}), key)

    def _on_rights_select(self, _event=None) -> None:
        selection = self.rights_tree.selection()
        if not selection:
            return
        key = getattr(self, "_rights_index_by_iid", {}).get(selection[0])
        item = self._find_asset(key)
        if item:
            self.current_asset_key = key
            self._update_asset_details(item)
            self._show_rights_status(item)
            self._select_tree_item_by_key(self.asset_tree, getattr(self, "_asset_index_by_iid", {}), key)

    def _update_asset_details(self, item: dict[str, Any]) -> None:
        self.asset_details.configure(state="normal")
        self.asset_details.delete("1.0", "end")
        details = [
            ("Provider", item.get("provider")), ("Title", item.get("title")),
            ("Creator / credit", item.get("creator")), ("Declared license", item.get("license")),
            ("License URL", item.get("license_url")), ("Original page", item.get("page")),
            ("Attribution", item.get("attribution")), ("Rights status", item.get("rights_status")),
            ("Manual review reason", item.get("rights_review_reason")),
            ("Local file", item.get("local_path")), ("SHA-256", item.get("file_sha256")),
            ("Downloaded UTC", item.get("downloaded_at_utc")),
            ("Visual score", item.get("vision_score", "not scored")),
            ("Visual note", item.get("vision_reason")),
        ]
        for label, value in details:
            self.asset_details.insert("end", f"{label}\n{value or '—'}\n\n")
        self.asset_details.configure(state="disabled")
        self._render_preview(item)

    def _render_preview(self, item: dict[str, Any]) -> None:
        path = Path(str(item.get("local_path") or ""))
        if not path.is_file():
            self.preview_label.configure(image="", text="فایل ویدئو روی دیسک پیدا نشد")
            self._preview_photo = None
            return
        try:
            import cv2
            from PIL import Image, ImageTk
            cap = cv2.VideoCapture(str(path))
            try:
                cap.set(cv2.CAP_PROP_POS_MSEC, 1000)
                ok, frame = cap.read()
                if not ok:
                    cap.set(cv2.CAP_PROP_POS_MSEC, 0)
                    ok, frame = cap.read()
            finally:
                cap.release()
            if not ok or frame is None:
                raise RuntimeError("No decodable preview frame")
            h, w = frame.shape[:2]
            scale = min(480 / max(1, w), 220 / max(1, h), 1.0)
            if scale < 1:
                frame = cv2.resize(frame, (max(1, int(w * scale)), max(1, int(h * scale))))
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            self._preview_photo = ImageTk.PhotoImage(Image.fromarray(rgb))
            self.preview_label.configure(image=self._preview_photo, text="")
        except Exception:
            self._preview_photo = None
            self.preview_label.configure(image="", text="پیش‌نمایش داخلی در دسترس نیست؛ از Open preview استفاده کن")

    def _show_rights_status(self, item: dict[str, Any] | None = None) -> None:
        item = item or self._find_asset(self.current_asset_key)
        if not hasattr(self, "rights_asset_title"):
            return
        self._updating_rights = True
        try:
            if not item:
                self.rights_asset_title.set("یک فایل را انتخاب کن")
                self.rights_var.set(False)
                self.rights_check.configure(state="disabled")
                self._rights_detail.configure(text="")
                return
            self.rights_asset_title.set(str(item.get("title") or item.get("provider") or "Selected asset"))
            required = bool(item.get("rights_review_required", True))
            self.rights_check.configure(state="normal" if required else "disabled")
            self.rights_var.set(bool(item.get("rights_user_confirmed", False)))
            self._rights_detail.configure(
                text=("Manual item-page review required." if required else "Provider metadata screening passed.")
                     + f"\nStatus: {item.get('rights_review_status', 'MANUAL_ITEM_PAGE_REVIEW_REQUIRED')}"
            )
        finally:
            self._updating_rights = False

    def _apply_rights_confirmation(self) -> None:
        item = self._find_asset(self.current_asset_key)
        if not item or self._updating_rights:
            return
        if not item.get("rights_review_required", True):
            return
        confirmed = bool(self.rights_var.get())
        item["rights_user_confirmed"] = confirmed
        if confirmed:
            item["rights_user_reviewed_at_utc"] = datetime.now(timezone.utc).isoformat()
        else:
            item.pop("rights_user_reviewed_at_utc", None)
        self._refresh_summary()
        self._refresh_assets()
        self._refresh_rights()

    def _draw_timeline(self) -> None:
        if not hasattr(self, "timeline_canvas"):
            return
        canvas = self.timeline_canvas
        canvas.delete("all")
        scenes = self._scenes()
        estimates = [estimate_scene_seconds(scene) for scene in scenes]
        total = sum(estimates)
        scale = 8.0
        left = 150.0
        content_width = max(1000.0, left + total * scale + 80)
        canvas.create_text(16, 16, anchor="w", text="ESTIMATED TIME", fill="#9FB2C8",
                           font=("Segoe UI", 8, "bold"))
        tick = 0
        while tick <= total:
            x = left + tick * scale
            canvas.create_line(x, 30, x, 38 + len(scenes) * 55 + 90, fill="#23344B", dash=(2, 4))
            canvas.create_text(x + 2, 22, anchor="w", text=f"{int(tick // 60):02d}:{int(tick % 60):02d}",
                               fill="#95A9C0", font=("Segoe UI", 8))
            tick += 10
        cursor = 0.0
        palette = ["#2563EB", "#0D9488", "#7C3AED", "#C47A2C", "#0F766E", "#A23D5B"]
        for scene_index, scene in enumerate(scenes):
            y = 48 + scene_index * 55
            scene_seconds = estimates[scene_index]
            start_x = left + cursor * scale
            end_x = start_x + scene_seconds * scale
            canvas.create_text(8, y + 15, anchor="w",
                               text=f"S{scene_index+1:02d} {str(scene.get('heading') or '')[:13]}",
                               fill="#D9E5F4", font=("Segoe UI", 8, "bold"))
            items = scene.get("footage", []) or []
            weights = _estimated_clip_weights(items)
            weight_total = sum(weights) or 1.0
            x = start_x
            for clip_index, (item, weight) in enumerate(zip(items, weights)):
                width = max(5.0, scene_seconds * (weight / weight_total) * scale)
                if clip_index == len(items) - 1:
                    width = max(5.0, end_x - x)
                color = palette[hash(str(item.get("provider") or "")) % len(palette)]
                selected = (scene_index == self.current_scene and asset_key(item) == self.current_asset_key)
                canvas.create_rectangle(x, y, x + width - 2, y + 31,
                                        fill=color, outline="#F8FAFC" if selected else "#42536B",
                                        width=2 if selected else 1,
                                        tags=(f"scene_{scene_index}_clip_{clip_index}",))
                title = str(item.get("title") or item.get("provider") or "Clip")
                label = title[:max(3, int(width // 7))]
                canvas.create_text(x + 5, y + 15, anchor="w", text=label,
                                   fill="#FFFFFF", font=("Segoe UI", 8),
                                   tags=(f"scene_{scene_index}_clip_{clip_index}",))
                tag = f"scene_{scene_index}_clip_{clip_index}"
                canvas.tag_bind(tag, "<Button-1>",
                                lambda _e, si=scene_index, ci=clip_index: self._select_timeline_clip(si, ci))
                x += width
            if not items:
                canvas.create_rectangle(start_x, y, end_x, y + 31, fill="#3B4657", outline="#64748B")
                canvas.create_text(start_x + 6, y + 15, anchor="w", text="No clip assigned",
                                   fill="#E2E8F0", font=("Segoe UI", 8))
            cursor += scene_seconds

        audio_y = 48 + len(scenes) * 55 + 10
        if total > 0:
            audio_width = total * scale
            canvas.create_text(8, audio_y + 13, anchor="w", text="VOICE", fill="#C7D2E2",
                               font=("Segoe UI", 8, "bold"))
            canvas.create_rectangle(left, audio_y, left + audio_width, audio_y + 25,
                                    fill="#334155", outline="#64748B")
            canvas.create_text(left + 8, audio_y + 12, anchor="w",
                               text="Narration from reviewed script — generated after approval",
                               fill="#E2E8F0", font=("Segoe UI", 8))
            music_y = audio_y + 34
            canvas.create_text(8, music_y + 13, anchor="w", text="MUSIC", fill="#C7D2E2",
                               font=("Segoe UI", 8, "bold"))
            canvas.create_rectangle(left, music_y, left + audio_width, music_y + 25,
                                    fill="#14532D", outline="#4D7C5E")
            canvas.create_text(left + 8, music_y + 12, anchor="w",
                               text="YouTube Audio Library track or locally generated fallback",
                               fill="#E2E8F0", font=("Segoe UI", 8))
        canvas.configure(scrollregion=(0, 0, content_width, max(280, 48 + len(scenes) * 55 + 110)))
        if hasattr(self, "summary_var"):
            self.summary_var.set(
                f"{len(scenes)} scenes  •  {len(active_assets(self.data))} active assets  •  "
                f"estimated duration {int(total//60):02d}:{int(total%60):02d}"
            )

    def _select_timeline_clip(self, scene_index: int, clip_index: int) -> None:
        if not (0 <= scene_index < len(self._scenes())):
            return
        self.current_scene = scene_index
        self.current_asset_key = asset_key(self._scenes()[scene_index]["footage"][clip_index])
        self.scene_list.selection_clear(0, "end")
        self.scene_list.selection_set(scene_index)
        self._refresh_scene_clips()
        iid = f"clip{clip_index}"
        if iid in self.clip_tree.get_children():
            self.clip_tree.selection_set(iid)
        self._refresh_assets()
        self._refresh_rights()
        item = self._find_asset(self.current_asset_key)
        if item:
            self._update_asset_details(item)
            self._show_rights_status(item)
        self._draw_timeline()

    def move_scene(self, direction: int) -> None:
        scenes = self._scenes()
        target = self.current_scene + int(direction)
        if not move_scene_data(self.data, self.current_scene, direction):
            return
        self.current_scene = target
        self._refresh_all()

    def _selected_clip_index(self) -> int | None:
        selection = self.clip_tree.selection()
        if not selection:
            return None
        try:
            return int(selection[0].replace("clip", ""))
        except ValueError:
            return None

    def move_clip(self, direction: int) -> None:
        scene = self._current_scene_obj()
        index = self._selected_clip_index()
        if not scene or index is None:
            return
        items = scene.get("footage", [])
        target = index + int(direction)
        if not move_clip_data(scene, index, direction):
            return
        self.current_asset_key = asset_key(items[target])
        self._refresh_all()

    def remove_from_scene(self) -> None:
        scene = self._current_scene_obj()
        index = self._selected_clip_index()
        if not scene or index is None:
            return
        items = scene.get("footage", [])
        if index < len(items):
            removed = items.pop(index)
            self.current_asset_key = asset_key(removed)
            sync_scene_asset_links(self.data)
            self._refresh_all()

    def add_asset_to_scene(self) -> None:
        selection = self.asset_tree.selection()
        if not selection:
            return
        key = getattr(self, "_asset_index_by_iid", {}).get(selection[0])
        item = self._find_asset(key)
        scenes = self._scenes()
        if not item or not scenes:
            return
        scene_index = self.scene_target_combo.current()
        if scene_index < 0:
            scene_index = self.current_scene
        footage = scenes[scene_index].setdefault("footage", [])
        if any(asset_key(x) == asset_key(item) for x in footage):
            messagebox.showinfo("Already assigned", "این فایل از قبل در این صحنه وجود دارد.", parent=self.window)
            return
        footage.append(item)
        self.current_scene = scene_index
        self.current_asset_key = key
        sync_scene_asset_links(self.data)
        self._refresh_all()
        self.notebook.select(self.timeline_tab)

    def preview_selected(self) -> None:
        item = self._find_asset(self.current_asset_key)
        if not item:
            selection = self.clip_tree.selection()
            if selection:
                index = int(selection[0].replace("clip", ""))
                scene = self._current_scene_obj()
                if scene and index < len(scene.get("footage", [])):
                    item = scene["footage"][index]
        if not item:
            messagebox.showinfo("Select a clip", "ابتدا یک کلیپ را انتخاب کن.", parent=self.window)
            return
        path = Path(str(item.get("local_path") or ""))
        if not path.is_file():
            messagebox.showwarning("Missing clip", "فایل ویدئو در پوشهٔ پروژه پیدا نشد.", parent=self.window)
            return
        self.open_media(path)

    def open_source_page(self) -> None:
        item = self._find_asset(self.current_asset_key)
        if item and item.get("page"):
            self.open_url(str(item["page"]))
        else:
            messagebox.showwarning("Source page missing", "پیوند صفحهٔ اصلی این فایل موجود نیست.", parent=self.window)

    def open_license_page(self) -> None:
        item = self._find_asset(self.current_asset_key)
        if item and item.get("license_url"):
            self.open_url(str(item["license_url"]))
        else:
            messagebox.showwarning("License link missing", "پیوند مجوز این فایل موجود نیست.", parent=self.window)

    def copy_credit(self) -> None:
        item = self._find_asset(self.current_asset_key)
        if not item:
            return
        credit = str(item.get("attribution") or item.get("creator") or "Unknown creator")
        credit += f" — {item.get('title') or 'Video'} — {item.get('page') or ''}"
        credit += f" — {item.get('license') or 'Check source licence'} ({item.get('license_url') or ''})"
        try:
            self.window.clipboard_clear()
            self.window.clipboard_append(credit)
            self.window.update_idletasks()
            messagebox.showinfo("Credit copied", "متن اعتباردهی کپی شد.", parent=self.window)
        except Exception as exc:
            messagebox.showerror("Clipboard error", str(exc), parent=self.window)

    def continue_review(self) -> None:
        sync_scene_asset_links(self.data)
        blockers = review_blockers(self.data)
        if blockers:
            messagebox.showwarning("Review incomplete", "\n\n".join(blockers), parent=self.window)
            return
        # Only assets actually present on the final timeline enter the provenance and copyright reports.
        self.data["all_footage"] = active_assets(self.data)
        self.on_continue()
        self.window.destroy()

    def cancel(self) -> None:
        self.on_cancel()
        self.window.destroy()
