"""Fail-closed project-mode policy: documentary is the default, animation is standalone."""
from __future__ import annotations

DOCUMENTARY_FOOTAGE = "documentary_footage"
FULL_2D_ANIMATION = "full_2d_animation"
DEFAULT_PROJECT_MODE = DOCUMENTARY_FOOTAGE
PROJECT_MODE_LABELS = {
    DOCUMENTARY_FOOTAGE: "Documentary — real footage only",
    FULL_2D_ANIMATION: "Full 2D animated Short — separate project",
}


def normalize_project_mode(value: str | None) -> str:
    """Unknown, missing, or legacy values always resolve to footage-only."""
    candidate = str(value or "").strip().lower()
    if candidate == FULL_2D_ANIMATION:
        return FULL_2D_ANIMATION
    return DOCUMENTARY_FOOTAGE


def uses_real_footage(mode: str | None) -> bool:
    return normalize_project_mode(mode) == DOCUMENTARY_FOOTAGE


def allows_generated_animation_insert(mode: str | None) -> bool:
    """Generated animation is never inserted into the documentary timeline."""
    return False


def is_standalone_animation_project(mode: str | None) -> bool:
    return normalize_project_mode(mode) == FULL_2D_ANIMATION


def validate_project_duration(mode: str | None, duration_minutes: int) -> None:
    """2D project mode is explicitly scoped to Shorts (1–3 minutes)."""
    duration = int(duration_minutes)
    if not 1 <= duration <= 30:
        raise ValueError("Project duration must be between 1 and 30 minutes.")
    if is_standalone_animation_project(mode) and duration > 3:
        raise ValueError("Full 2D animation mode is limited to 1–3 minute Shorts. Use documentary mode for longer videos.")


def validate_project_duration_seconds(mode: str | None, duration_seconds: int) -> None:
    """Validate the user-facing duration field, which is always expressed in seconds."""
    seconds = int(duration_seconds)
    if not 60 <= seconds <= 1800:
        raise ValueError("Project duration must be between 60 and 1800 seconds.")
    if is_standalone_animation_project(mode) and seconds > 180:
        raise ValueError("Full 2D animation mode is limited to 60–180 seconds. Use documentary mode for longer videos.")
