from __future__ import annotations

import re
import string

from rapidfuzz import fuzz

from ..text_normalizer import normalize_ocr_text, normalize_spaces


TITLE = "ЗАЯВЛЕНИЕ"
TITLE_MIN_SCORE = 80
SUBJECT_MAX_LENGTH = 260
SUBJECT_MAX_LINES = 4
SUBJECT_PREFIXES = (
    "о ",
    "об ",
    "обо ",
    "о списании",
    "о признании",
    "об оспаривании",
    "об отзыве",
    "о предоставлении",
    "гражданина ",
    "гражданки ",
    "физического лица ",
    "должника ",
    "заявителя ",
    "заемщика ",
    "заёмщика ",
    "потребителя ",
)
HEADING_CONTINUATION_PREFIXES = SUBJECT_PREFIXES + (
    "процедуры ",
    "имени ",
)
HEADING_CONTINUATION_CONTAINS = (
    "(банкротом)",
    "и введении",
    "процедуры реализации",
    "действующим от его",
    "имени и (или)",
)
BODY_START_CONTAINS = (
    "паспорт",
    "дата рождения",
    "место рождения",
    "снилс",
    "инн",
    "адрес",
    "размер денежных обязательств",
    "федерального закона",
    "закона о банкротстве",
    "между должником",
    "между мной",
    "обращается с настоящим заявлением",
)
OCR_SUBJECT_FIXES = {
    "банротстве": "банкротстве",
    "базкротом": "банкротом",
    "бакротом": "банкротом",
    "баикротом": "банкротом",
    "несостоятелъным": "несостоятельным",
    "несостоятелыным": "несостоятельным",
}
OCR_SUBJECT_CONTEXTUAL_FIXES = {
    "безакцентное": "безакцептное",
    "снисание": "списание",
}
SUBJECT_ABBREVIATIONS = {
    "СВО",
    "ПД",
    "АСП",
    "РФ",
    "ООО",
    "ПКО",
    "НБКИ",
    "ОКБ",
}
STOP_MARKERS = (
    "приложение",
    "приложения",
    "дата",
    "подпись",
    "заявитель",
    "представитель",
    "с уважением",
    "приложено",
    "копия",
    "перечень приложений",
)
LATIN_TO_CYRILLIC = str.maketrans(
    {
        "A": "А",
        "B": "В",
        "C": "С",
        "E": "Е",
        "H": "Н",
        "K": "К",
        "M": "М",
        "O": "О",
        "P": "Р",
        "T": "Т",
        "X": "Х",
        "Y": "У",
        "a": "А",
        "c": "С",
        "e": "Е",
        "o": "О",
        "p": "Р",
        "x": "Х",
        "y": "У",
    }
)


def extract_statement(ocr_document: dict) -> dict:
    lines = _iter_lines(ocr_document)
    title_match = _find_title_match(lines)
    if title_match is None:
        return {
            "title": "",
            "subject": "",
            "statement_text": "",
            "page_start": None,
            "page_end": None,
            "confidence": "low",
            "source": "not_found",
        }

    title_index = title_match["index"]
    subject, body_start_index = _extract_subject(lines, title_index)
    if not subject:
        fallback = _find_next_title_with_subject(lines, title_index + 1)
        if fallback:
            title_match = fallback["title_match"]
            title_index = title_match["index"]
            subject = fallback["subject"]
            body_start_index = fallback["body_start_index"]
    statement_lines, page_end = _collect_statement_body(lines, body_start_index)
    statement_text = _collapse_blank_lines(statement_lines)
    page_start = lines[title_index]["page"]

    confidence = "high" if statement_text and subject else "medium" if statement_text else "low"
    return {
        "title": TITLE,
        "subject": subject,
        "statement_text": statement_text,
        "page_start": page_start,
        "page_end": page_end or page_start,
        "confidence": confidence,
        "source_text_preview": statement_text[:300],
    }


def _find_title_match(lines: list[dict], start_index: int = 0) -> dict | None:
    for index in range(start_index, len(lines)):
        line = lines[index]
        if line["is_blank"]:
            continue
        match = _match_title_line(line["text"])
        if match:
            return {"index": index, "title_end": match["title_end"]}
    return None


def _find_next_title_with_subject(lines: list[dict], start_index: int) -> dict | None:
    index = start_index
    while index < len(lines):
        title_match = _find_title_match(lines, index)
        if title_match is None:
            return None

        subject, body_start_index = _extract_subject(lines, title_match["index"])
        if subject and _subject_starts_with_statement(subject):
            return {
                "title_match": title_match,
                "subject": subject,
                "body_start_index": body_start_index,
            }
        index = title_match["index"] + 1
    return None


def _is_title_line(line: str) -> bool:
    return bool(_match_title_line(line))


def _match_title_line(line: str) -> dict | None:
    stripped = normalize_spaces(line).strip()
    if not stripped:
        return None

    for match in re.finditer(r"[A-Za-zА-Яа-яЁё]+", stripped):
        if match.start() > 20:
            break
        canonical_word = _canonical_title(match.group(0))
        if len(canonical_word) < 7 or len(canonical_word) > 11:
            continue
        if fuzz.ratio(canonical_word, TITLE) >= TITLE_MIN_SCORE:
            return {"title_start": match.start(), "title_end": match.end()}

    canonical = _canonical_title(stripped)
    if len(canonical) < 7 or len(canonical) > 11:
        return None
    if fuzz.ratio(canonical, TITLE) >= TITLE_MIN_SCORE:
        return {"title_start": 0, "title_end": len(stripped)}
    return None


def _canonical_title(text: str) -> str:
    translated = text.translate(LATIN_TO_CYRILLIC).upper()
    punctuation = string.punctuation + "«»„“”.,:;!?()[]{}-—–_"
    without_punctuation = "".join(char for char in translated if char not in punctuation and not char.isspace())
    return without_punctuation


def _extract_subject(lines: list[dict], title_index: int) -> tuple[str, int]:
    title_text = normalize_spaces(lines[title_index]["text"])
    title_match = _match_title_line(title_text)
    if not title_match:
        body_index = _first_nonblank_index(lines, title_index + 1)
        return "", body_index if body_index is not None else len(lines)

    inline_tail = _clean_subject_piece(title_text[title_match["title_end"] :])
    inline_tail_is_subject = bool(inline_tail) and _is_heading_continuation_line(inline_tail)
    inline_tail_is_body = bool(inline_tail) and _looks_like_body_start(inline_tail)

    subject_lines: list[str] = []
    if inline_tail_is_subject:
        subject_lines.append(inline_tail)

    if inline_tail_is_subject and not _inline_subject_can_collect_following(inline_tail):
        following_lines, next_index = [], title_index + 1
    else:
        following_lines, next_index = _collect_heading_continuation_lines(
            lines=lines,
            start_index=title_index + 1,
            already_has_subject=bool(subject_lines),
        )
    subject_lines.extend(following_lines)

    if not subject_lines or inline_tail_is_body:
        body_index = _first_nonblank_index(lines, title_index + 1)
        return "", body_index if body_index is not None else len(lines)

    include_title = _should_include_title_in_subject(
        title_text=title_text,
        inline_tail=inline_tail if inline_tail_is_subject else "",
        following_lines=following_lines,
    )
    raw_subject = (
        _slice_title_line_from_match(title_text, title_match) + " " + " ".join(following_lines)
        if include_title
        else " ".join(subject_lines)
    )

    body_index = _first_nonblank_index(lines, next_index)
    return _normalize_subject(raw_subject), body_index if body_index is not None else len(lines)


def _collect_heading_continuation_lines(
    lines: list[dict],
    start_index: int,
    already_has_subject: bool,
) -> tuple[list[str], int]:
    result: list[str] = []
    index = start_index

    while index < len(lines) and _heading_block_line_count(already_has_subject, result) < SUBJECT_MAX_LINES:
        line = lines[index]
        if line["is_blank"]:
            if result:
                index += 1
                break
            index += 1
            continue

        text = normalize_spaces(line["text"])
        if _is_subject_separator(text):
            if result or already_has_subject:
                index += 1
                break
            index += 1
            continue
        if _looks_like_body_start(text) or _is_stop_marker(text):
            break

        if not result and not already_has_subject:
            if not _is_subject_start(text):
                break
            result.append(text)
            index += 1
            continue

        if not _is_heading_continuation_line(text, allow_loose=True):
            break

        next_subject = normalize_spaces(" ".join([*result, text]))
        if len(next_subject) > SUBJECT_MAX_LENGTH:
            break
        result.append(text)
        index += 1

    return result, index


def _heading_block_line_count(already_has_subject: bool, following_lines: list[str]) -> int:
    return 1 + len(following_lines)


def _clean_subject_piece(text: str) -> str:
    return normalize_spaces(text).strip(" \t\r\n:;-—–")


def _slice_title_line_from_match(title_text: str, title_match: dict) -> str:
    title_start = title_match.get("title_start", max(0, title_match["title_end"] - len(TITLE)))
    return title_text[title_start:].strip()


def _should_include_title_in_subject(
    title_text: str,
    inline_tail: str,
    following_lines: list[str],
) -> bool:
    normalized_tail = normalize_ocr_text(inline_tail).casefold()
    if inline_tail:
        if not following_lines:
            return False
        return normalized_tail.startswith(
            (
                "физического лица",
                "гражданина",
                "гражданки",
                "должника",
                "о признании",
            )
        )

    if len(following_lines) < 2:
        return False

    first_line = normalize_ocr_text(following_lines[0]).casefold()
    second_line = normalize_ocr_text(following_lines[1]).casefold()
    return (
        first_line.startswith("должника")
        or first_line.startswith("физического лица")
        or first_line.startswith("гражданина")
        or first_line.startswith("гражданки")
    ) and _is_heading_continuation_line(second_line)


def _inline_subject_can_collect_following(inline_tail: str) -> bool:
    normalized_tail = normalize_ocr_text(inline_tail).casefold()
    return normalized_tail.startswith(
        (
            "физического лица",
            "гражданина",
            "гражданки",
            "должника",
            "о признании",
        )
    )


def _collect_statement_body(lines: list[dict], start_index: int) -> tuple[list[str], int | None]:
    if start_index >= len(lines):
        return [], None

    start_page = lines[start_index]["page"]
    max_page = start_page + 1
    result: list[str] = []
    page_end: int | None = None

    for line in lines[start_index:]:
        page = line["page"]
        if page > max_page:
            break
        text = normalize_spaces(line["text"])
        if not line["is_blank"] and _is_stop_marker(text):
            break
        result.append("" if line["is_blank"] else text)
        page_end = page

    return result, page_end


def _iter_lines(ocr_document: dict) -> list[dict]:
    result: list[dict] = []
    for page in ocr_document.get("pages", []):
        page_number = int(page.get("page") or 0)
        for line in page.get("lines", []):
            text = line.get("text", "")
            result.append(
                {
                    "page": page_number,
                    "line_no": int(line.get("line_no") or 0),
                    "text": text,
                    "normalized_text": line.get("normalized_text") or normalize_ocr_text(text),
                    "is_blank": bool(line.get("is_blank")),
                }
            )
    return result


def _is_subject_start(text: str) -> bool:
    normalized = normalize_ocr_text(text).casefold()
    return _starts_with_any_prefix(normalized, SUBJECT_PREFIXES)


def _is_heading_continuation_line(text: str, allow_loose: bool = False) -> bool:
    if _looks_like_body_start(text) or _is_stop_marker(text) or _is_subject_separator(text):
        return False

    normalized = normalize_ocr_text(text).casefold().strip(" :;,.—–-")
    if not normalized:
        return False
    if _starts_with_any_prefix(normalized, HEADING_CONTINUATION_PREFIXES):
        return True
    if any(marker in normalized for marker in HEADING_CONTINUATION_CONTAINS):
        return True

    return allow_loose and _looks_like_safe_heading_extension(normalized)


def _starts_with_any_prefix(normalized: str, prefixes: tuple[str, ...]) -> bool:
    return any(normalized == prefix.rstrip() or normalized.startswith(prefix) for prefix in prefixes)


def _looks_like_safe_heading_extension(normalized: str) -> bool:
    return bool(
        re.search(r"[а-яё]", normalized)
        and not normalized.startswith(
            (
                "настоящим",
                "прошу",
                "сообщаю",
                "уведомляю",
                "подтверждаю",
                "приложение",
                "копия",
            )
        )
    )


def _looks_like_body_start(text: str) -> bool:
    normalized = normalize_ocr_text(text).casefold()
    return bool(
        re.match(r"^\d{1,2}[.\-/]\d{1,2}[.\-/]\d{2,4}\b", normalized)
        or re.match(r"^«?\d{1,2}»?\s+[а-яё]+", normalized)
        or normalized.startswith("гражданин российской федерации")
        or normalized.startswith("гражданка российской федерации")
        or normalized.startswith("гражданин рф")
        or normalized.startswith("гражданка рф")
        or normalized.startswith("я,")
        or normalized.startswith("по состоянию")
        or normalized.startswith("в соответствии")
        or normalized.startswith("настоящим")
        or normalized.startswith("прошу")
        or normalized.startswith("у меня")
        or any(marker in normalized for marker in BODY_START_CONTAINS)
    )


def _is_stop_marker(text: str) -> bool:
    normalized = normalize_ocr_text(text).casefold().strip(" :.-")
    return any(normalized.startswith(marker) for marker in STOP_MARKERS)


def _first_nonblank_index(lines: list[dict], start_index: int) -> int | None:
    for index in range(start_index, len(lines)):
        if not lines[index]["is_blank"]:
            return index
    return None


def _extract_inline_subject(title_line: str) -> str:
    match = _match_title_line(title_line)
    if not match:
        return ""
    tail = normalize_spaces(title_line).strip()[match["title_end"] :]
    return _normalize_subject(tail)


def _normalize_subject(text: str) -> str:
    subject = normalize_spaces(text.replace("\r", "\n")).replace("\n", " ")
    subject = re.sub(r"\s+", " ", subject).strip(" \t\r\n:;-—–")
    subject = subject.strip()
    if not subject:
        return ""

    subject = _apply_subject_ocr_fixes(subject)
    subject = _normalize_subject_case(subject)
    subject = re.sub(r"\s+", " ", subject).strip(" \t\r\n:;-—–")
    if subject.endswith("."):
        subject = subject[:-1].rstrip()
    if len(subject) > SUBJECT_MAX_LENGTH:
        subject = _truncate_subject(subject)
    return subject


def _is_uppercase_subject(text: str) -> bool:
    letters = [char for char in text if char.isalpha()]
    return bool(letters) and all(not char.islower() for char in letters)


def _apply_subject_ocr_fixes(text: str) -> str:
    result = text
    for wrong, fixed in OCR_SUBJECT_FIXES.items():
        result = re.sub(wrong, fixed, result, flags=re.IGNORECASE)
    if _subject_starts_with_statement(result):
        result = re.sub(r"©(?=\s+кредитором)", "с", result, flags=re.IGNORECASE)
        result = re.sub(r"\bot\b", "от", result, flags=re.IGNORECASE)
        result = re.sub(r"\bero\b", "его", result, flags=re.IGNORECASE)
        result = re.sub(r"(?<![A-Za-zА-Яа-яЁё])Ha(?=\s+[А-Яа-яЁё])", "на", result)
        for wrong, fixed in OCR_SUBJECT_CONTEXTUAL_FIXES.items():
            result = re.sub(wrong, fixed, result, flags=re.IGNORECASE)
    result = _cut_subject_explanatory_tail(result)
    return result


def _cut_subject_explanatory_tail(text: str) -> str:
    return re.sub(r"\s+средств\s+\(отмене\b.*$", "", text, flags=re.IGNORECASE).rstrip()


def _normalize_subject_case(text: str) -> str:
    if _is_uppercase_subject(text) or _has_uppercase_heading_words(text):
        text = _lower_uppercase_words_preserving_abbreviations(text)
    if _subject_starts_with_statement(text):
        text = re.sub(r"^заявление\b", "Заявление", text, flags=re.IGNORECASE)
    return text


def _has_uppercase_heading_words(text: str) -> bool:
    words = re.findall(r"[A-Za-zА-Яа-яЁё]+", text)
    uppercase_words = [
        word
        for word in words
        if word.upper() == word and word.upper() not in SUBJECT_ABBREVIATIONS
    ]
    return bool(uppercase_words)


def _lower_uppercase_words_preserving_abbreviations(text: str) -> str:
    def replace(match: re.Match) -> str:
        word = match.group(0)
        upper_word = word.upper()
        if upper_word in SUBJECT_ABBREVIATIONS:
            return upper_word
        if upper_word == word:
            return word.lower()
        return word

    return re.sub(r"[A-Za-zА-Яа-яЁё]+", replace, text)


def _subject_starts_with_statement(text: str) -> bool:
    return normalize_ocr_text(text).casefold().startswith("заявление")


def _truncate_subject(subject: str) -> str:
    window = subject[:SUBJECT_MAX_LENGTH].rstrip()
    candidates: list[int] = []
    for pattern in (r"\)", r"\.", r"\bдолжника\b"):
        candidates.extend(match.end() for match in re.finditer(pattern, window, flags=re.IGNORECASE))
    if candidates:
        boundary = max(candidates)
        if boundary >= SUBJECT_MAX_LENGTH // 2:
            return window[:boundary].rstrip(" ,;:-—–.")

    if len(subject) > SUBJECT_MAX_LENGTH and not subject[SUBJECT_MAX_LENGTH].isspace():
        word_boundary = window.rfind(" ")
        if word_boundary >= SUBJECT_MAX_LENGTH // 2:
            window = window[:word_boundary]
    return window.rstrip(" ,;:-—–.")


def _is_subject_separator(text: str) -> bool:
    stripped = normalize_ocr_text(text).strip()
    return bool(stripped and not re.search(r"[A-Za-zА-Яа-яЁё0-9]", stripped))


def _collapse_blank_lines(lines: list[str]) -> str:
    result: list[str] = []
    previous_blank = False
    for line in lines:
        text = line.strip()
        if not text:
            if not previous_blank and result:
                result.append("")
            previous_blank = True
            continue
        result.append(text)
        previous_blank = False
    while result and result[-1] == "":
        result.pop()
    return "\n".join(result).strip()
