"""Pronunciation helper for YouTube AI Studio.

The glossary changes TTS input only. Original narration is retained for captions,
transcripts, and visible on-screen text. Unknown technical acronyms are flagged
for review; no automatic system can guarantee perfect pronunciation for every
new product/name.
"""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import Any

GLOSSARY_PATH = Path(__file__).resolve().parent / "pronunciation_dictionary.json"

def load_glossary(path: Path = GLOSSARY_PATH) -> dict[str, dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = data.get("entries", {})
        return entries if isinstance(entries, dict) else {}
    except Exception:
        return {}

def prepare_tts_text(text: str, glossary: dict[str, dict[str, Any]] | None = None) -> str:
    """Replace glossary terms case-insensitively, including common plural acronym forms."""
    entries = glossary if glossary is not None else load_glossary()
    result = str(text)
    # Longest keys first prevents shorter entries replacing part of a longer product name.
    for key in sorted(entries, key=len, reverse=True):
        entry = entries[key]
        spoken = str(entry.get("spoken", "")).strip()
        if not spoken:
            continue
        # Short all-caps keys (MR, AR, UI, IP, GB...) are case-sensitive: otherwise "Mr. Smith" becomes "M R. Smith".
        flags = 0 if (key.isupper() and len(key) <= 4) else re.IGNORECASE
        # Units may follow a digit ("16GB"); every other key must not touch letters/digits.
        before = r"(?<![A-Za-z])" if entry.get("type") == "unit" else r"(?<![A-Za-z0-9])"
        pattern = re.compile(before + re.escape(key) + r"(s?)(?![A-Za-z0-9])", flags)

        def replace(match: re.Match[str], spoken_form: str = spoken, meta: dict[str, Any] = entry) -> str:
            suffix = match.group(1)
            lead = " " if match.start() > 0 and match.string[match.start() - 1].isdigit() else ""
            if not suffix:
                return lead + spoken_form
            if meta.get("type") == "acronym":
                return lead + spoken_form + "'s"
            return lead + spoken_form + "s"
        result = pattern.sub(replace, result)
    return re.sub(r"\s+", " ", result).strip()


def find_unmapped_acronyms(text: str, glossary: dict[str, dict[str, Any]] | None = None) -> list[str]:
    entries = glossary if glossary is not None else load_glossary()
    known = {k.upper() for k in entries}
    # Ignore common non-technical English abbreviations and scene labels.
    common = {"I", "US", "UK", "EU", "AI"}
    found = []
    for token in re.findall(r"\b[A-Z][A-Z0-9]{1,7}\b", str(text)):
        normalized = token[:-1] if token.endswith("S") and token[:-1] in known else token
        if normalized not in known and normalized not in common and normalized not in found:
            found.append(normalized)
    return found

def write_pronunciation_review(text: str, out_path: Path) -> list[str]:
    unknown = find_unmapped_acronyms(text)
    lines = ["PRONUNCIATION REVIEW", "", "These capitalized terms were not found in the glossary.",
             "Add an entry to pronunciation_dictionary.json if the voice says one incorrectly.", ""]
    lines += unknown or ["No unknown all-caps acronyms detected."]
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return unknown
