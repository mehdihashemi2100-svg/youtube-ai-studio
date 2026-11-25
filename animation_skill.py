"""Load the bundled HyperFrames faceless-explainer skill adapter safely."""
from __future__ import annotations

import sys
from pathlib import Path


def find_skill_dir(resource_root: str | Path | None = None) -> Path | None:
    # When the caller supplies a frozen/resource root, search only that root.
    # This makes missing PyInstaller data fail closed instead of accidentally
    # loading developer files from a different directory.
    if resource_root is not None:
        candidates = [Path(resource_root)]
    else:
        candidates = []
        frozen_root = getattr(sys, "_MEIPASS", None)
        if frozen_root:
            candidates.append(Path(frozen_root))
        candidates.append(Path(__file__).resolve().parent)
    seen: set[Path] = set()
    for root in candidates:
        root = root.resolve()
        if root in seen:
            continue
        seen.add(root)
        directory = root / "skills" / "hyperframes_faceless_explainer"
        if (directory / "SKILL.md").is_file() and (directory / "PROMPT_DIRECTIVE.txt").is_file():
            return directory
    return None


def load_faceless_explainer_skill(resource_root: str | Path | None = None, max_chars: int = 9000) -> str:
    """Read the complete local skill for audits and developer tools."""
    directory = find_skill_dir(resource_root)
    if directory is None:
        raise FileNotFoundError("The bundled HyperFrames faceless-explainer skill is missing.")
    content = (directory / "SKILL.md").read_text(encoding="utf-8").strip()
    if len(content) < 1200:
        raise ValueError("The bundled HyperFrames faceless-explainer skill appears incomplete.")
    return content[:max_chars]


def load_faceless_explainer_prompt(resource_root: str | Path | None = None, max_chars: int = 3600) -> str:
    """Load the compact directive injected only into explicit full-2D prompts."""
    directory = find_skill_dir(resource_root)
    if directory is None:
        raise FileNotFoundError("The bundled HyperFrames faceless-explainer skill is missing.")
    # Validate the full skill as well as its compact runtime prompt.
    load_faceless_explainer_skill(resource_root)
    prompt = (directory / "PROMPT_DIRECTIVE.txt").read_text(encoding="utf-8").strip()
    if len(prompt) < 700:
        raise ValueError("The bundled 2D animation prompt directive appears incomplete.")
    return prompt[:max_chars]
