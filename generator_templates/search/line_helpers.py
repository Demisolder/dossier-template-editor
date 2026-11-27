# search/line_helpers.py
"""Позиционные помощники для работы с текстом.

Все функции — чистые: принимают text и pos, возвращают int.
Никакого состояния, никаких паттернов, никакого OCR.
"""


def get_line_start(text: str, pos: int) -> int:
    """Позиция начала строки, в которой лежит pos."""
    if pos <= 0:
        return 0
    nl = text.rfind('\n', 0, pos)
    return nl + 1 if nl != -1 else 0


def get_line_end(text: str, pos: int) -> int:
    """Позиция \n в конце строки, в которой лежит pos (или len(text))."""
    nl = text.find('\n', pos)
    return nl if nl != -1 else len(text)


def get_paragraph_end(text: str, pos: int) -> int:
    """Конец абзаца, содержащего pos. Абзац = строки до первой пустой."""
    search_pos = pos
    max_iter = 1000
    iter_count = 0
    while iter_count < max_iter:
        iter_count += 1
        nl = text.find('\n', search_pos)
        if nl == -1:
            return len(text)
        next_nl = text.find('\n', nl + 1)
        if next_nl == -1:
            return len(text)
        between = text[nl + 1:next_nl].strip()
        if not between:
            return nl
        search_pos = nl + 1
    return len(text)