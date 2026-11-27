from __future__ import annotations

import re
import unicodedata


DASH_CHARS = {
    "\u2010",
    "\u2011",
    "\u2012",
    "\u2013",
    "\u2014",
    "\u2015",
    "\u2212",
}


def normalize_spaces(text: str) -> str:
    """Collapse horizontal whitespace while preserving line breaks."""
    normalized = text.replace("\u00a0", " ").replace("\t", " ")
    lines = [re.sub(r"[ ]{2,}", " ", line).strip() for line in normalized.splitlines()]
    return "\n".join(lines)


def normalize_dashes(text: str) -> str:
    result = text
    for dash in DASH_CHARS:
        result = result.replace(dash, "-")
    return result


def normalize_ocr_text(text: str) -> str:
    without_controls = _remove_control_chars(text)
    normalized = normalize_dashes(without_controls)
    return normalize_spaces(normalized)


def is_probably_blank(line: str) -> bool:
    cleaned = normalize_ocr_text(line)
    return not cleaned or not re.search(r"[A-Za-zА-Яа-яЁё0-9]", cleaned)


def _remove_control_chars(text: str) -> str:
    chars: list[str] = []
    for char in text:
        if char in {"\n", "\r", "\t"}:
            chars.append(char)
            continue
        category = unicodedata.category(char)
        if category.startswith("C"):
            chars.append(" ")
        else:
            chars.append(char)
    return "".join(chars)
