"""YouTube multi-channel publishing, metadata preview and server-side scheduling.

OAuth refresh tokens are stored in the OS credential vault (Windows Credential Manager
on Windows). Project files contain only publication metadata and upload results.
"""
from __future__ import annotations

import json
import re
import time
import tkinter as tk
from datetime import datetime, time as datetime_time, timedelta, timezone
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable


SERVICE_NAME = "MehdiSmartStudio.YouTubeOAuth"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
ATTRIBUTION_PROVIDERS = {
    "pexels", "pixabay", "dvids", "nasa", "library of congress",
    "internet archive", "wikimedia commons",
}


def _local_data_file(data_dir: Path) -> Path:
    return Path(data_dir).expanduser() / "youtube_channels.json"


def _queue_file(project: Path) -> Path:
    return Path(project) / "YOUTUBE_PUBLISH_QUEUE.json"


def load_connected_channels(data_dir: Path) -> list[dict[str, str]]:
    path = _local_data_file(data_dir)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except Exception as exc:
        raise RuntimeError(f"Could not read the connected-channel list: {exc}") from exc
    channels = raw.get("channels", []) if isinstance(raw, dict) else []
    return [
        {"channel_id": str(x.get("channel_id", "")), "title": str(x.get("title", "")),
         "custom_url": str(x.get("custom_url", ""))}
        for x in channels if isinstance(x, dict) and x.get("channel_id")
    ]


def _save_connected_channels(data_dir: Path, channels: list[dict[str, str]]) -> None:
    path = _local_data_file(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema": 1, "channels": channels}
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def connect_youtube_channels(client_secret_path: Path, data_dir: Path) -> list[dict[str, str]]:
    """Run Google Desktop OAuth, enumerate the authorized YouTube channel(s), vault credentials."""
    secret_path = Path(client_secret_path).expanduser()
    if not secret_path.is_file():
        raise FileNotFoundError("Select the OAuth Desktop client JSON downloaded from Google Cloud.")
    try:
        secret_doc = json.loads(secret_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(f"The selected OAuth JSON is not valid: {exc}") from exc
    if not isinstance(secret_doc, dict) or not (secret_doc.get("installed") or secret_doc.get("web")):
        raise ValueError("Use an OAuth client JSON for a Desktop app (not an API key or service-account file).")

    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
        import keyring
    except Exception as exc:
        raise RuntimeError(
            "YouTube publishing components are not installed. Reinstall this build or install its requirements."
        ) from exc

    flow = InstalledAppFlow.from_client_secrets_file(
        str(secret_path), SCOPES, autogenerate_code_verifier=True,
    )
    credentials = flow.run_local_server(
        host="localhost", port=0, open_browser=True, prompt="consent",
        authorization_prompt_message="Authorize Mehdi Smart Studio in the browser that opens.",
    )
    youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    response = youtube.channels().list(part="id,snippet", mine=True, maxResults=50).execute()
    items = response.get("items", []) or []
    if not items:
        raise RuntimeError(
            "Google authorization succeeded, but YouTube returned no channel for this account. "
            "Check that the Google account has a YouTube channel and that YouTube Data API v3 is enabled."
        )

    existing = {x["channel_id"]: x for x in load_connected_channels(data_dir)}
    connected: list[dict[str, str]] = []
    token_json = credentials.to_json()
    for item in items:
        channel_id = str(item.get("id") or "").strip()
        snippet = item.get("snippet") or {}
        title = str(snippet.get("title") or channel_id)
        if not channel_id:
            continue
        account = f"channel:{channel_id}"
        # Never fall back to a plain-text token file. If the OS vault is unavailable, stop.
        keyring.set_password(SERVICE_NAME, account, token_json)
        record = {
            "channel_id": channel_id,
            "title": title,
            "custom_url": str(snippet.get("customUrl") or ""),
        }
        existing[channel_id] = record
        connected.append(record)
    _save_connected_channels(data_dir, list(existing.values()))
    return connected


def disconnect_youtube_channel(channel_id: str, data_dir: Path) -> None:
    """Remove a channel token from the OS vault and its non-secret metadata."""
    import keyring
    account = f"channel:{channel_id}"
    try:
        keyring.delete_password(SERVICE_NAME, account)
    except keyring.errors.PasswordDeleteError:
        # No token was stored; metadata can still be cleaned up.
        pass
    channels = [x for x in load_connected_channels(data_dir) if x["channel_id"] != channel_id]
    _save_connected_channels(data_dir, channels)


def _youtube_service(channel_id: str, data_dir: Path):
    try:
        import keyring
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
    except Exception as exc:
        raise RuntimeError(f"YouTube publishing dependencies are not installed: {exc}") from exc
    raw = keyring.get_password(SERVICE_NAME, f"channel:{channel_id}")
    if not raw:
        raise RuntimeError(f"No secure OAuth credential is saved for channel {channel_id}. Connect it again.")
    info = json.loads(raw)
    credentials = Credentials.from_authorized_user_info(info, SCOPES)
    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
        keyring.set_password(SERVICE_NAME, f"channel:{channel_id}", credentials.to_json())
    if not credentials.valid:
        raise RuntimeError("The YouTube sign-in has expired. Connect this channel again.")
    return build("youtube", "v3", credentials=credentials, cache_discovery=False)


def hashtags_from_tags(tags: list[str] | str, topic: str = "", limit: int = 5) -> list[str]:
    """Build a small, relevant set of public hashtags; these are not the private YouTube tags."""
    if isinstance(tags, str):
        values = re.split(r"[,;\n]", tags)
    else:
        values = list(tags or [])
    values.append(topic)
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        words = re.findall(r"[A-Za-z0-9]+", str(value or ""))
        if not words:
            continue
        tag = "#" + "".join(word[:1].upper() + word[1:] for word in words)
        key = tag.casefold()
        if len(tag) < 3 or key in seen:
            continue
        seen.add(key)
        result.append(tag)
        if len(result) >= max(1, min(int(limit), 10)):
            break
    return result


def public_credit_lines(data: dict[str, Any]) -> list[str]:
    """Return descriptive source credits for the public description, not the private audit trail."""
    credits: list[str] = []
    seen: set[str] = set()
    for item in data.get("all_footage", []) or []:
        if not isinstance(item, dict):
            continue
        provider = str(item.get("provider") or "").strip()
        license_name = str(item.get("license") or "").strip()
        needs_credit = (
            "cc by" in license_name.lower()
            or "wikimedia" in provider.lower()
            or provider.lower() in ATTRIBUTION_PROVIDERS
            or bool(item.get("attribution_required"))
        )
        if not needs_credit:
            continue
        creator = str(item.get("creator") or "Creator not supplied").strip()
        title = str(item.get("title") or "Untitled video").strip()
        page = str(item.get("page") or item.get("source_url") or "").strip()
        license_url = str(item.get("license_url") or "").strip()
        line = f"{creator} — {title}"
        if page:
            line += f" — Source: {page}"
        if license_name:
            line += f" — Licence: {license_name}"
        if license_url:
            line += f" ({license_url})"
        key = line.casefold()
        if key not in seen:
            seen.add(key)
            credits.append(line)
    return credits

def required_public_credit_lines(data: dict[str, Any]) -> list[str]:
    """Identify licence-required credits that must survive user edits to the description."""
    required: list[str] = []
    for item in data.get("all_footage", []) or []:
        if not isinstance(item, dict):
            continue
        license_name = str(item.get("license") or "").strip().lower()
        if "cc by" not in license_name and not item.get("attribution_required"):
            continue
        creator = str(item.get("creator") or "").strip()
        if not creator or creator.casefold() in {"unknown", "anonymous", "creator not supplied"}:
            raise ValueError(
                f"Required attribution is missing a named creator for source: {item.get('title') or item.get('id') or 'Untitled'}."
            )
        candidates = public_credit_lines({"all_footage": [item]})
        required.extend(candidates)
    return list(dict.fromkeys(required))


def build_publication_metadata(data: dict[str, Any], project: Path) -> dict[str, Any]:
    """Create the editable default upload metadata with source attributions and readable hashtags."""
    title = str(data.get("title") or data.get("topic") or "Technology documentary").strip()
    description = str(data.get("description") or "").strip()
    tags_raw = data.get("tags", []) or []
    if isinstance(tags_raw, str):
        tags_raw = re.split(r"[,;\n]", tags_raw)
    tags: list[str] = []
    seen_tags: set[str] = set()
    for tag in tags_raw:
        clean = re.sub(r"\s+", " ", str(tag or "")).strip()
        if clean and clean.casefold() not in seen_tags and len(clean) <= 100:
            seen_tags.add(clean.casefold())
            tags.append(clean)

    hashtags = hashtags_from_tags(tags, str(data.get("topic") or ""), limit=5)
    credits = public_credit_lines(data)
    blocks = [description] if description else []
    # Add only source information that should be visible to viewers. Full rights evidence,
    # timestamps and hashes remain in the private project reports.
    already = description.casefold()
    missing_credits = [line for line in credits if line.casefold() not in already]
    if missing_credits:
        blocks.extend(["", "FOOTAGE CREDITS", *missing_credits])
    existing_hashtags = re.findall(r"(?<!\w)#[A-Za-z0-9_]+", description)
    combined = []
    for tag in existing_hashtags + hashtags:
        if tag.casefold() not in {x.casefold() for x in combined}:
            combined.append(tag)
    if combined:
        blocks.extend(["", " ".join(combined)])
    public_description = "\n".join(blocks).strip()
    return {
        "title": title,
        "description": public_description,
        "tags": tags,
        "hashtags": combined,
        "credit_lines": credits,
        "required_credit_lines": required_public_credit_lines(data),
        "category_id": "28",
    }


def validate_publication_metadata(metadata: dict[str, Any]) -> None:
    title = str(metadata.get("title") or "").strip()
    description = str(metadata.get("description") or "").strip()
    tags = [str(x).strip() for x in (metadata.get("tags") or []) if str(x).strip()]
    if not title:
        raise ValueError("Video title cannot be empty.")
    if len(title) > 100:
        raise ValueError(f"Video title is {len(title)} characters; YouTube allows at most 100.")
    if any(ch in title for ch in "<>"):
        raise ValueError("YouTube titles cannot contain < or > characters.")
    if len(description) > 5000:
        raise ValueError(
            f"Description is {len(description)} characters; YouTube allows 5,000. "
            "Shorten the text or source-credit block before publishing."
        )
    if any(ch in description for ch in "<>"):
        raise ValueError("YouTube descriptions cannot contain < or > characters.")
    missing_credits = [
        line for line in (metadata.get("required_credit_lines") or [])
        if str(line).casefold() not in description.casefold()
    ]
    if missing_credits:
        raise ValueError(
            "A licence-required creator/source credit was removed from the public description. "
            "Restore the required attribution before publishing."
        )
    if len([x for x in re.findall(r"(?<!\w)#[A-Za-z0-9_]+", description)]) > 60:
        raise ValueError("YouTube ignores hashtags when a video has more than 60. Reduce the hashtag count.")
    tag_length = sum(len(tag) + (2 if " " in tag else 0) for tag in tags) + max(0, len(tags) - 1)
    if tag_length > 500:
        raise ValueError(f"YouTube tags use {tag_length} characters; the combined limit is 500.")
    if any(len(tag) > 100 for tag in tags):
        raise ValueError("Each YouTube tag must be 100 characters or fewer.")


def local_schedule_to_utc(value: str, now_utc: datetime | None = None) -> str:
    """Interpret YYYY-MM-DD HH:MM in the PC's local timezone and return YouTube UTC ISO-8601."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError("Enter the schedule as YYYY-MM-DD HH:MM (local computer time).") from exc
    if parsed.tzinfo is not None:
        scheduled_utc = parsed.astimezone(timezone.utc)
    else:
        # mktime applies the operating system's timezone and daylight-saving rules for that date.
        timestamp = time.mktime(parsed.timetuple())
        scheduled_utc = datetime.fromtimestamp(timestamp, timezone.utc)
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    if scheduled_utc <= now.astimezone(timezone.utc):
        raise ValueError("The scheduled publication time must be in the future.")
    return scheduled_utc.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def suggested_default_local_schedule(now: datetime | None = None) -> str:
    """A transparent starter schedule: 18:00 tomorrow in the PC timezone, not analytics-based advice."""
    current = now or datetime.now().astimezone()
    if current.tzinfo is None:
        current = current.astimezone()
    tomorrow = current.date() + timedelta(days=1)
    suggested = datetime.combine(tomorrow, datetime_time(hour=18, minute=0))
    return suggested.strftime("%Y-%m-%d %H:%M")


def write_publication_preview(project: Path, metadata: dict[str, Any], publish_local: str = "") -> Path:
    validate_publication_metadata(metadata)
    path = Path(project) / "YOUTUBE_PUBLISH_PREVIEW.txt"
    path.write_text(
        "YOUTUBE PUBLICATION PREVIEW — REVIEW BEFORE UPLOAD\n\n"
        f"TITLE ({len(metadata['title'])}/100)\n{metadata['title']}\n\n"
        f"DESCRIPTION ({len(metadata['description'])}/5000)\n{metadata['description']}\n\n"
        f"HIDDEN VIDEO TAGS ({sum(len(x) for x in metadata['tags'])} characters before API quoting)\n"
        + ", ".join(metadata["tags"]) + "\n\n"
        "PUBLIC HASHTAGS\n" + " ".join(metadata["hashtags"]) + "\n\n"
        f"SCHEDULE (local computer time)\n{publish_local or 'Not scheduled — upload will use the selected privacy setting.'}\n\n"
        "Private provenance reports and SHA-256 records remain in this project folder and are not uploaded as video metadata.\n",
        encoding="utf-8",
    )
    return path


def load_publish_queue(project: Path) -> list[dict[str, Any]]:
    path = _queue_file(project)
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except Exception as exc:
        raise RuntimeError(f"Could not read publication queue: {exc}") from exc
    rows = value.get("items", []) if isinstance(value, dict) else []
    return rows if isinstance(rows, list) else []


def save_publish_queue(project: Path, rows: list[dict[str, Any]]) -> Path:
    """Persist statuses and video IDs only; never persist OAuth credentials or API tokens."""
    path = _queue_file(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    allowed_fields = {
        "channel_id", "channel_title", "title", "publish_at_utc", "privacy_status",
        "status", "video_id", "video_url", "error", "warning",
    }
    safe_rows = [
        {key: value for key, value in row.items() if key in allowed_fields}
        for row in rows if isinstance(row, dict)
    ]
    payload = {"schema": 1, "items": safe_rows}
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)
    return path


def upload_video_to_channel(
    channel_id: str,
    data_dir: Path,
    video_path: Path,
    metadata: dict[str, Any],
    *,
    publish_at_utc: str = "",
    privacy_status: str = "private",
    thumbnail_path: Path | None = None,
    progress: Callable[[float], None] | None = None,
) -> dict[str, str]:
    """Upload one video and optionally schedule it on the selected authorized channel."""
    validate_publication_metadata(metadata)
    path = Path(video_path)
    if not path.is_file() or path.stat().st_size <= 0:
        raise FileNotFoundError(f"Final video file is missing or empty: {path}")
    if privacy_status not in {"private", "unlisted", "public"}:
        raise ValueError("Privacy must be private, unlisted or public.")
    if publish_at_utc and not publish_at_utc.endswith("Z"):
        raise ValueError("Scheduled publishAt must be a UTC timestamp ending in Z.")
    if publish_at_utc:
        privacy_status = "private"

    try:
        from googleapiclient.http import MediaFileUpload
    except Exception as exc:
        raise RuntimeError(f"YouTube upload dependencies are missing: {exc}") from exc

    youtube = _youtube_service(channel_id, data_dir)
    body = {
        "snippet": {
            "title": str(metadata["title"]).strip(),
            "description": str(metadata["description"]).strip(),
            "tags": list(metadata.get("tags") or []),
            "categoryId": str(metadata.get("category_id") or "28"),
        },
        "status": {"privacyStatus": privacy_status},
    }
    if publish_at_utc:
        body["status"]["publishAt"] = publish_at_utc

    media = MediaFileUpload(str(path), mimetype="video/*", chunksize=8 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status is not None and progress is not None:
            progress(float(status.progress()))
    video_id = str((response or {}).get("id") or "")
    if not video_id:
        raise RuntimeError("YouTube upload returned no video ID.")
    thumb = Path(thumbnail_path) if thumbnail_path else None
    warning = ""
    if thumb and thumb.is_file():
        try:
            image = MediaFileUpload(str(thumb), mimetype="image/jpeg", resumable=False)
            youtube.thumbnails().set(videoId=video_id, media_body=image).execute()
        except Exception as exc:
            warning = f"Video uploaded, but custom thumbnail was not set: {exc}"
    return {
        "video_id": video_id,
        "video_url": f"https://www.youtube.com/watch?v={video_id}",
        "channel_id": channel_id,
        "warning": warning,
    }


class PublishingCenter:
    """Tk UI that previews editable metadata and schedules the same video to multiple channels."""

    def __init__(
        self,
        parent: tk.Misc,
        project: Path,
        video_path: Path,
        data: dict[str, Any],
        data_dir: Path,
        on_log: Callable[[str], None] | None = None,
    ) -> None:
        self.parent = parent
        self.project = Path(project)
        self.video_path = Path(video_path)
        self.data = data
        self.data_dir = Path(data_dir)
        self.on_log = on_log or (lambda _message: None)
        self.metadata = build_publication_metadata(data, self.project)
        self.busy = False
        self.window = tk.Toplevel(parent)
        sw, sh = int(parent.winfo_screenwidth()), int(parent.winfo_screenheight())
        width, height = max(900, min(1240, sw - 60)), max(620, min(820, sh - 80))
        self.window.geometry(f"{width}x{height}")
        self.window.minsize(min(900, width), min(620, height))
        self.window.title("YouTube Publishing Center — Preview & Schedule")
        self.window.transient(parent)
        self._build()
        self.refresh_channels()
        self._refresh_preview()
        self.window.protocol("WM_DELETE_WINDOW", self._close_window)

    def _close_window(self) -> None:
        if self.busy:
            messagebox.showwarning(
                "Upload in progress",
                "The current upload must finish before this window is closed.",
                parent=self.window,
            )
            return
        self.window.destroy()

    def _build(self) -> None:
        root = ttk.Frame(self.window, padding=10)
        root.pack(fill="both", expand=True)
        ttk.Label(root, text="YouTube Publishing Center", font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Label(
            root,
            text="Review the exact public title, description, hashtags, hidden tags and local release time. "
                 "Select one or more channels; scheduled uploads are queued by YouTube itself.",
            wraplength=1100,
        ).pack(anchor="w", pady=(2, 8))
        body = ttk.Frame(root)
        body.pack(fill="both", expand=True)
        left = ttk.LabelFrame(body, text="Connected YouTube channels", padding=8)
        left.pack(side="left", fill="y", padx=(0, 8))
        self.channel_list = tk.Listbox(left, selectmode=tk.EXTENDED, width=34, height=16, exportselection=False)
        self.channel_list.pack(fill="both", expand=True)
        ttk.Button(left, text="Connect another channel", command=self.connect_channel).pack(fill="x", pady=(8, 3))
        ttk.Button(left, text="Remove selected connection", command=self.remove_channel).pack(fill="x", pady=3)
        ttk.Label(
            left,
            text="Each channel needs its own Google authorization. The refresh token is kept in the OS credential vault.",
            wraplength=245,
        ).pack(fill="x", pady=(8, 0))

        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)
        ttk.Label(right, text="Video title (max 100 characters)").pack(anchor="w")
        self.title_var = tk.StringVar(value=self.metadata["title"])
        self.title_entry = ttk.Entry(right, textvariable=self.title_var)
        self.title_entry.pack(fill="x", pady=(2, 6))
        self.title_entry.bind("<KeyRelease>", lambda _event: self._refresh_preview())

        ttk.Label(right, text="Public description / caption (max 5,000 characters)").pack(anchor="w")
        self.description_text = tk.Text(right, height=13, wrap="word", font=("Segoe UI", 9))
        self.description_text.pack(fill="both", expand=True, pady=(2, 6))
        self.description_text.insert("1.0", self.metadata["description"])
        self.description_text.bind("<KeyRelease>", lambda _event: self._refresh_preview())

        ttk.Label(right, text="Hidden YouTube tags (comma-separated; not shown publicly)").pack(anchor="w")
        self.tags_var = tk.StringVar(value=", ".join(self.metadata["tags"]))
        self.tags_entry = ttk.Entry(right, textvariable=self.tags_var)
        self.tags_entry.pack(fill="x", pady=(2, 6))
        self.tags_entry.bind("<KeyRelease>", lambda _event: self._refresh_preview())

        timing = ttk.Frame(right)
        timing.pack(fill="x", pady=(2, 6))
        ttk.Label(timing, text="Suggested release — tomorrow 18:00 local (edit as needed)").pack(side="left")
        self.schedule_var = tk.StringVar(value=suggested_default_local_schedule())
        self.schedule_entry = ttk.Entry(timing, textvariable=self.schedule_var, width=20)
        self.schedule_entry.pack(side="right")
        self.schedule_entry.bind("<KeyRelease>", lambda _event: self._refresh_preview())
        options = ttk.Frame(right)
        options.pack(fill="x", pady=(0, 6))
        ttk.Label(options, text="Without a schedule, upload as:").pack(side="left")
        self.privacy_var = tk.StringVar(value="private")
        ttk.Combobox(
            options, textvariable=self.privacy_var, values=["private", "unlisted", "public"],
            state="readonly", width=12,
        ).pack(side="left", padx=6)
        self.status_var = tk.StringVar(value="")
        ttk.Label(right, textvariable=self.status_var, wraplength=820).pack(anchor="w", pady=3)

        preview_frame = ttk.LabelFrame(right, text="Live publication preview", padding=6)
        preview_frame.pack(fill="both", expand=True, pady=(3, 5))
        self.preview = tk.Text(preview_frame, height=8, wrap="word", font=("Consolas", 8), state="disabled")
        self.preview.pack(fill="both", expand=True)

        buttons = ttk.Frame(root)
        buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(buttons, text="Save preview to project", command=self.save_preview).pack(side="left", padx=(0, 6))
        self.publish_button = ttk.Button(buttons, text="Upload / schedule on selected channels", command=self.publish)
        self.publish_button.pack(side="right")

    def refresh_channels(self) -> None:
        try:
            self.channels = load_connected_channels(self.data_dir)
        except Exception as exc:
            self.channels = []
            self.status_var.set(str(exc))
        self.channel_list.delete(0, "end")
        for item in self.channels:
            self.channel_list.insert("end", f"{item['title']}  ({item['channel_id']})")

    def connect_channel(self) -> None:
        if self.busy:
            return
        path = filedialog.askopenfilename(
            parent=self.window, title="Select Google OAuth Desktop client JSON",
            filetypes=[("OAuth client JSON", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        self.busy = True
        self.publish_button.configure(state="disabled")
        self.status_var.set("Opening Google authorization in your browser...")
        def worker() -> None:
            try:
                channels = connect_youtube_channels(Path(path), self.data_dir)
                message = "Connected: " + ", ".join(x["title"] for x in channels)
                self.window.after(0, lambda: self._connect_finished(message, None))
            except Exception as exc:
                self.window.after(0, lambda err=str(exc): self._connect_finished("", err))
        import threading
        threading.Thread(target=worker, daemon=True).start()

    def _connect_finished(self, message: str, error: str | None) -> None:
        self.busy = False
        self.publish_button.configure(state="normal")
        if error:
            self.status_var.set("Connection failed: " + error)
            messagebox.showerror("YouTube connection failed", error, parent=self.window)
        else:
            self.refresh_channels()
            self.status_var.set(message)

    def remove_channel(self) -> None:
        selected = self.channel_list.curselection()
        if not selected:
            return
        channel = self.channels[int(selected[0])]
        if not messagebox.askyesno(
            "Remove channel connection",
            f"Remove the saved sign-in for {channel['title']} from this PC? This does not delete anything on YouTube.",
            parent=self.window,
        ):
            return
        try:
            disconnect_youtube_channel(channel["channel_id"], self.data_dir)
            self.refresh_channels()
            self.status_var.set(f"Removed connection for {channel['title']}.")
        except Exception as exc:
            messagebox.showerror("Could not remove connection", str(exc), parent=self.window)

    def _current_metadata(self) -> dict[str, Any]:
        tags = [x.strip() for x in re.split(r"[,;\n]", self.tags_var.get()) if x.strip()]
        existing = [x for x in re.findall(r"(?<!\w)#[A-Za-z0-9_]+", self.description_text.get("1.0", "end-1c"))]
        return {
            "title": self.title_var.get().strip(),
            "description": self.description_text.get("1.0", "end-1c").strip(),
            "tags": tags,
            "hashtags": existing,
            "category_id": "28",
            "credit_lines": self.metadata.get("credit_lines", []),
            "required_credit_lines": self.metadata.get("required_credit_lines", []),
        }

    def _refresh_preview(self) -> None:
        try:
            meta = self._current_metadata()
            validate_publication_metadata(meta)
            local_time = self.schedule_var.get().strip()
            schedule_line = local_time or "Not scheduled — private by default."
            hashtags = " ".join(meta.get("hashtags") or [])
            content = (
                f"TITLE ({len(meta['title'])}/100)\n{meta['title']}\n\n"
                f"PUBLIC HASHTAGS ({len(meta.get('hashtags') or [])})\n{hashtags or 'No hashtags'}\n"
                "(These are included in the public description below.)\n\n"
                f"PUBLIC DESCRIPTION / CAPTION ({len(meta['description'])}/5000)\n{meta['description']}\n\n"
                f"HIDDEN VIDEO TAGS ({len(', '.join(meta['tags']))}/500 approx.)\n{', '.join(meta['tags'])}\n\n"
                f"RELEASE TIME (local PC time)\n{schedule_line}\n"
            )
            state = "Preview valid. Public hashtags are shown separately and included in the description; hidden tags are not visible to viewers."
        except Exception as exc:
            content = f"PREVIEW NEEDS ATTENTION\n{exc}"
            state = str(exc)
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", content)
        self.preview.configure(state="disabled")
        self.status_var.set(state)

    def save_preview(self) -> None:
        try:
            meta = self._current_metadata()
            validate_publication_metadata(meta)
            path = write_publication_preview(self.project, meta, self.schedule_var.get().strip())
            self.status_var.set(f"Saved preview: {path.name}")
            self.on_log(f"Saved YouTube publication preview: {path}")
        except Exception as exc:
            messagebox.showerror("Publication preview is not valid", str(exc), parent=self.window)

    def publish(self) -> None:
        if self.busy:
            return
        selected = [int(x) for x in self.channel_list.curselection()]
        if not selected:
            messagebox.showwarning("Select a channel", "Connect and select at least one YouTube channel.", parent=self.window)
            return
        channels = [self.channels[i] for i in selected]
        try:
            metadata = self._current_metadata()
            validate_publication_metadata(metadata)
            local_time = self.schedule_var.get().strip()
            scheduled_utc = local_schedule_to_utc(local_time) if local_time else ""
            privacy = self.privacy_var.get()
            if scheduled_utc:
                privacy = "private"
            preview_path = write_publication_preview(self.project, metadata, local_time)
        except Exception as exc:
            messagebox.showerror("Publication details need correction", str(exc), parent=self.window)
            return
        targets = "\n".join(f"• {x['title']}" for x in channels)
        schedule_text = local_time or f"Not scheduled — {privacy}"
        prompt = (
            f"Upload {self.video_path.name} to {len(channels)} channel(s)?\n\n"
            f"{targets}\n\nTitle: {metadata['title']}\n"
            f"Release: {schedule_text}\n\n"
            "Each selected channel receives a separate video upload. Continue?"
        )
        if not messagebox.askyesno("Confirm multi-channel upload", prompt, parent=self.window):
            return
        if not scheduled_utc and privacy == "public":
            if not messagebox.askyesno(
                "Public release confirmation",
                "This will upload and publish the video publicly as soon as YouTube finishes processing. Continue?",
                parent=self.window,
            ):
                return

        self.busy = True
        self.publish_button.configure(state="disabled")
        self.status_var.set("Uploading to selected channels — keep this window open until the upload results are saved.")
        queue_rows = load_publish_queue(self.project)
        def worker() -> None:
            new_rows: list[dict[str, Any]] = []
            for channel in channels:
                row = {
                    "channel_id": channel["channel_id"], "channel_title": channel["title"],
                    "title": metadata["title"], "publish_at_utc": scheduled_utc,
                    "privacy_status": privacy, "status": "uploading",
                    "video_id": "", "video_url": "", "error": "",
                }
                queue_rows.append(row)
                try:
                    save_publish_queue(self.project, queue_rows)
                    result = upload_video_to_channel(
                        channel["channel_id"], self.data_dir, self.video_path, metadata,
                        publish_at_utc=scheduled_utc, privacy_status=privacy,
                        thumbnail_path=self.project / "THUMBNAIL.jpg",
                        progress=lambda pct, name=channel["title"]: self.window.after(
                            0, lambda: self.status_var.set(f"Uploading to {name}: {pct:.0%}")
                        ),
                    )
                    row.update(result)
                    row["status"] = "scheduled" if scheduled_utc else "uploaded"
                except Exception as exc:
                    row["status"] = "failed"
                    row["error"] = str(exc)[:1000]
                save_publish_queue(self.project, queue_rows)
                new_rows.append(dict(row))
                self.window.after(0, lambda r=dict(row): self._upload_result(r))
            self.window.after(0, lambda rows=new_rows: self._publish_finished(rows))

        import threading
        threading.Thread(target=worker, daemon=True).start()

    def _upload_result(self, row: dict[str, Any]) -> None:
        if row.get("status") == "failed":
            self.status_var.set(f"Upload failed for {row.get('channel_title')}: {row.get('error')}")
        else:
            note = f" — {row['warning']}" if row.get("warning") else ""
            self.status_var.set(f"{row.get('channel_title')}: {row.get('status')} — {row.get('video_url')}{note}")

    def _publish_finished(self, rows: list[dict[str, Any]]) -> None:
        self.busy = False
        self.publish_button.configure(state="normal")
        success = sum(1 for x in rows if x.get("status") in {"uploaded", "scheduled"})
        failed = len(rows) - success
        summary = f"Finished: {success} successful, {failed} failed. Details saved in YOUTUBE_PUBLISH_QUEUE.json."
        self.status_var.set(summary)
        self.on_log(summary)
        links = [x.get("video_url") for x in rows if x.get("video_url")]
        if links:
            messagebox.showinfo("YouTube publication results", "\n".join(links), parent=self.window)
