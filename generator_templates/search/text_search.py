# search/text_search.py
"""Поиск между фразами START/END с учётом line_mode.

Чистая функция: получает полный text, возвращает найденный кусок
(или None). Не трогает никакое состояние, не знает про OCR.
"""
from generator_templates.search.line_helpers import (
    get_line_start, get_line_end, get_paragraph_end,
)


def find_text_between_words(
    text: str,
    start_phrase: str,
    end_phrase: str,
    include_start: bool,
    include_end: bool,
    ignore_case: bool,
    exclude_end_patterns: list[str],
    use_exclude_end: bool,
    exclude_start_patterns: list[str] | None = None,
    use_exclude_start: bool = False,
    line_mode: str = "Между фразами",
) -> str | None:
    if exclude_start_patterns is None:
        exclude_start_patterns = []

    original_text = text
    if ignore_case:
        search_text = original_text.lower()
        sp = start_phrase.lower()
        end_phrase_lower = end_phrase.lower()
        exclude_end_patterns_lower = [p.lower() for p in exclude_end_patterns]
        ex_start = [p.lower() for p in exclude_start_patterns]
    else:
        search_text = original_text
        sp = start_phrase
        end_phrase_lower = end_phrase
        exclude_end_patterns_lower = exclude_end_patterns
        ex_start = exclude_start_patterns

    start_index = search_text.find(sp)
    if start_index == -1:
        return None
    if not include_start:
        start_index += len(sp)

    # ─── До конца абзаца ───
    if line_mode == "До конца абзаца":
        end_pos = get_paragraph_end(original_text, start_index)
        found_text = original_text[start_index:end_pos].strip()
        if use_exclude_end and exclude_end_patterns_lower:
            chk = found_text.lower() if ignore_case else found_text
            if any(p and chk.endswith(p) for p in exclude_end_patterns_lower):
                return None
        return found_text

    # ─── До конца строки ───
    if line_mode == "До конца строки":
        end_pos = get_line_end(original_text, start_index)
        found_text = original_text[start_index:end_pos].strip()
        if use_exclude_end and exclude_end_patterns_lower:
            chk = found_text.lower() if ignore_case else found_text
            if any(p and chk.endswith(p) for p in exclude_end_patterns_lower):
                return None
        return found_text

    # ─── Вся текущая строка ───
    if line_mode == "Вся текущая строка":
        line_start = get_line_start(original_text, start_index)
        line_end = get_line_end(original_text, start_index)
        found_text = original_text[line_start:line_end].strip()
        if use_exclude_start and ex_start:
            chk = found_text.lower() if ignore_case else found_text
            if any(p and chk.startswith(p) for p in ex_start):
                return None
        if use_exclude_end and exclude_end_patterns_lower:
            chk = found_text.lower() if ignore_case else found_text
            if any(p and chk.endswith(p) for p in exclude_end_patterns_lower):
                return None
        return found_text

    # ─── Следующая строка ───
    if line_mode == "Следующая строка":
        if end_phrase and end_phrase != "[END_OF_TEXT]":
            end_index = search_text.find(end_phrase_lower, start_index)
            if end_index == -1:
                return None
            anchor_pos = end_index + len(end_phrase_lower) if include_end else end_index
        else:
            anchor_pos = start_index
        next_line_start = get_line_end(original_text, anchor_pos) + 1
        if next_line_start >= len(original_text):
            return None
        next_line_end = get_line_end(original_text, next_line_start)
        found_text = original_text[next_line_start:next_line_end].strip()
        if use_exclude_end and exclude_end_patterns_lower:
            chk = found_text.lower() if ignore_case else found_text
            if any(p and chk.endswith(p) for p in exclude_end_patterns_lower):
                return None
        return found_text

    # ─── END отсутствует — до конца текста ───
    if not end_phrase or end_phrase == "[END_OF_TEXT]":
        found_text = original_text[start_index:].strip()
        if use_exclude_end and exclude_end_patterns_lower:
            chk = found_text.lower() if ignore_case else found_text
            if any(p and chk.endswith(p) for p in exclude_end_patterns_lower):
                return None
        return found_text

    # ─── «Между фразами»: перебираем все END после START ───
    end_positions = []
    current_pos = start_index
    while True:
        end_index = search_text.find(end_phrase_lower, current_pos)
        if end_index == -1:
            break
        end_pos = end_index + len(end_phrase_lower) if include_end else end_index
        end_positions.append(end_pos)
        current_pos = end_index + 1

    if not end_positions:
        return None

    for end_pos in end_positions:
        found_text = original_text[start_index:end_pos].strip()
        if use_exclude_start and ex_start:
            chk = found_text.lower() if ignore_case else found_text
            if any(p and chk.startswith(p) for p in ex_start):
                continue
        if use_exclude_end and exclude_end_patterns_lower:
            chk = found_text.lower() if ignore_case else found_text
            if any(p and chk.endswith(p) for p in exclude_end_patterns_lower):
                continue
        return found_text
    return None