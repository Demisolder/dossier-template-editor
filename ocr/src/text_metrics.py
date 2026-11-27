from __future__ import annotations

import re


WORD_PATTERN = re.compile(r"[0-9A-Za-zА-Яа-яЁё]+")


def count_words(text: str) -> int:
    """Return a stable technical word count for OCR text."""
    if not text:
        return 0
    return len(WORD_PATTERN.findall(text))
