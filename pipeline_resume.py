"""Safe, local-only resume manifests for approved documentary projects.

Only rendering settings are persisted here. API keys/tokens are intentionally excluded.
The first resume checkpoint is after script, footage and manual editorial reviews.
"""
from __future__ import annotations

import json
import hashlib
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RESUME_MANIFEST = "PROJECT_RESUME_STATE.json"
SCHEMA_VERSION = 1
_ALLOWED_SETTINGS = {
    "voice", "piper_fallback", "music_folder", "quality",
    "precise_word_timing", "duration_seconds",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        temp_path.replace(path)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise


def save_resume_state(project: str | Path, settings: dict[str, Any]) -> Path:
    """Save a whitelisted render-only manifest for a project ready to render."""
    root = Path(project).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"Project folder does not exist: {root}")
    safe_settings = {key: settings[key] for key in _ALLOWED_SETTINGS if key in settings}
    duration = int(safe_settings.get("duration_seconds") or 0)
    if not 60 <= duration <= 1800:
        raise ValueError("Resume manifest needs a valid documentary duration in seconds.")
    if not (root / "storyboard.json").is_file():
        raise ValueError("Cannot create a resume point without the reviewed storyboard.")
    payload = {
        "schema_version": SCHEMA_VERSION,
        "status": "ready_to_render",
        "checkpoint": "footage_and_editorial_review_approved",
        "project_directory": str(root),
        "storyboard_file": "storyboard.json",
        "created_at_utc": _utc_now(),
        "updated_at_utc": _utc_now(),
        "settings": safe_settings,
        "security_note": "API keys and OAuth tokens are never stored in this resume manifest.",
    }
    target = root / RESUME_MANIFEST
    _write_json_atomic(target, payload)
    return target


def load_resume_project(project: str | Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Load an approved project and validate its local media paths before resuming render."""
    from media_studio import review_blockers

    root = Path(project).expanduser().resolve()
    manifest_path = (root / RESUME_MANIFEST).resolve()
    if not manifest_path.is_relative_to(root) or not manifest_path.is_file():
        raise ValueError("This folder does not contain a valid Mehdi Smart Studio resume manifest.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if int(manifest.get("schema_version", 0)) != SCHEMA_VERSION:
        raise ValueError("This project resume manifest is from an unsupported version.")
    if manifest.get("status") != "ready_to_render":
        raise ValueError(f"This project is not resumable (status: {manifest.get('status', 'unknown')}).")
    declared_root = Path(str(manifest.get("project_directory") or "")).resolve()
    if declared_root != root:
        raise ValueError("The project folder was moved; choose the original project directory or restore its manifest path.")
    storyboard_name = str(manifest.get("storyboard_file") or "storyboard.json")
    storyboard_path = (root / storyboard_name).resolve()
    if not storyboard_path.is_relative_to(root) or not storyboard_path.is_file():
        raise ValueError("Reviewed storyboard.json is missing or points outside this project.")
    data = json.loads(storyboard_path.read_text(encoding="utf-8"))
    if not isinstance(data.get("scenes"), list) or not data["scenes"]:
        raise ValueError("Reviewed storyboard has no scenes.")
    verified_hashes: dict[Path, str] = {}
    for scene_no, scene in enumerate(data["scenes"], 1):
        footage = scene.get("footage", []) or []
        if not footage:
            raise ValueError(f"Scene {scene_no} has no approved footage.")
        for item in footage:
            local = Path(str(item.get("local_path") or "")).resolve()
            if not local.is_relative_to(root) or not local.is_file():
                raise ValueError(
                    f"Approved source file for scene {scene_no} is missing or outside the project folder: {local.name}"
                )
            expected_hash = str(item.get("file_sha256") or "").strip().lower()
            if expected_hash:
                actual_hash = verified_hashes.get(local)
                if actual_hash is None:
                    digest = hashlib.sha256()
                    with local.open("rb") as stream:
                        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                            digest.update(chunk)
                    actual_hash = digest.hexdigest()
                    verified_hashes[local] = actual_hash
                if actual_hash != expected_hash:
                    raise ValueError(f"Approved source file changed after review: {local.name}. Re-run footage review.")
    blockers = review_blockers(data)
    if blockers:
        raise ValueError("Project review is incomplete:\n" + "\n".join(blockers))
    raw_settings = manifest.get("settings", {}) or {}
    settings = {key: raw_settings[key] for key in _ALLOWED_SETTINGS if key in raw_settings}
    duration = int(settings.get("duration_seconds") or 0)
    if not 60 <= duration <= 1800:
        raise ValueError("The resume manifest has an invalid documentary duration.")
    # Reject unexpected secret-like fields instead of accidentally forwarding them.
    forbidden = {"pexels", "pixabay", "dvids", "youtube", "api_key", "token", "oauth"}
    if any(str(key).lower() in forbidden for key in raw_settings):
        raise ValueError("The resume manifest contains unexpected credential fields; it will not be used.")
    return data, settings, manifest


def mark_resume_complete(project: str | Path) -> None:
    """Mark the saved checkpoint complete after a successful resumed or original render."""
    root = Path(project).expanduser().resolve()
    path = root / RESUME_MANIFEST
    if not path.is_file():
        return
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["status"] = "complete"
    payload["completed_at_utc"] = _utc_now()
    payload["updated_at_utc"] = _utc_now()
    _write_json_atomic(path, payload)
