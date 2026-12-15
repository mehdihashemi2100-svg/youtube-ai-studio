"""Lightweight shared exceptions that do not import rendering or machine-learning libraries."""


class AnimationCancelledError(InterruptedError):
    """Raised when the user cancels a 2D render."""
