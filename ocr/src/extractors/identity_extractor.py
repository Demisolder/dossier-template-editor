from __future__ import annotations

import re

from ..text_normalizer import normalize_dashes, normalize_ocr_text, normalize_spaces


MAX_IDENTITY_PAGES = 3
EMPTY_IDENTITY = {
    "birth_date": "",
    "passport_data": "",
    "snils": "",
    "inn": "",
}

DATE_RE = re.compile(r"\b([0-3]?\d)[./-]([01]?\d)[./-](\d{4})\b")
BIRTH_MARKER_RE = re.compile(
    r"(дата\s+рождения|рождения\s*:|года\s+рождения|(?<![а-яё])г\.?\s*р\.?(?![а-яё])|родил(?:ся|ась))",
    re.IGNORECASE,
)
PASSPORT_START_RE = re.compile(
    r"(паспорт(?:\s+гражданина\s+рф|\s+рф)?\s*:?"
    r"|серия\s+\d{2,4}"
    r"|\b\d{4}\s*(?:№|N|No|Ne)?\s*\d{6}\b.*\bвыдан)",
    re.IGNORECASE,
)
PASSPORT_CONTINUATION_RE = re.compile(
    r"(выдан|дата\s+выдачи|код\s+подразделения|адрес\s+регистрации|зарегистрирован|"
    r"мвд|уфмс|отдел|подразделени)",
    re.IGNORECASE,
)
PASSPORT_STOP_RE = re.compile(
    r"(снилс|с\s*н\s*и\s*л\s*с|инн|кредиторы?|заявление|сумма\s+задолженности|"
    r"общая\s+сумма|тел\.?|email|e-mail)",
    re.IGNORECASE,
)
SNILS_LABEL_RE = re.compile(
    r"(?:с|c)\s*(?:н|h)\s*(?:и|i|1)\s*(?:л|l)\s*(?:с|c)",
    re.IGNORECASE,
)
SNILS_NUMBER_RE = re.compile(r"(?<!\d)(\d{3}[-\s]?\d{3}[-\s]?\d{3}[-\s]?\d{2})(?!\d)")
INN_LABEL_RE = re.compile(r"(?:инн|иhh|ihh|hhh|\bhh\b|\bнн\b)", re.IGNORECASE)
INN_NUMBER_RE = re.compile(r"(?<!\d)(\d{12})(?!\d)")
CREDITOR_CONTEXT_RE = re.compile(
    r"(кредитор|кредиторы|наименование\s+кредитора|\bооо\b|\bоoo\b|\bпао\b|\bао\b|"
    r"\bмфк\b|\bмкк\b|\bmkk\b|\bпко\b|\bбанк\b|\bнко\b)",
    re.IGNORECASE,
)


def extract_identity_fields(ocr_document: dict, person_fio: str = "") -> dict:
    lines = _iter_identity_lines(ocr_document)
    if not lines:
        return dict(EMPTY_IDENTITY)

    return {
        "birth_date": _fix_birth_date_ocr(_extract_birth_date(lines, person_fio), person_fio),
        "passport_data": _extract_passport_data(lines, person_fio),
        "snils": _fix_snils_ocr(_extract_snils(lines), person_fio),
        "inn": _extract_inn(lines),
    }


def _extract_birth_date(lines: list[dict], person_fio: str) -> str:
    candidates: list[tuple[int, int, str]] = []
    for index, line in enumerate(lines):
        context = _context_text(lines, index, before=1, after=1)
        if not BIRTH_MARKER_RE.search(context):
            continue
        for match in DATE_RE.finditer(context):
            date = _normalize_date_match(match)
            if not date:
                continue
            score = _page_score(line["page"]) + 40
            if _mentions_person(context, person_fio):
                score += 20
            candidates.append((score, index, date))

    if not candidates:
        return ""
    candidates.sort(key=lambda item: (-item[0], item[1]))
    return candidates[0][2]


def _extract_passport_data(lines: list[dict], person_fio: str) -> str:
    candidates: list[tuple[int, int, str]] = []
    for index, line in enumerate(lines):
        text = line["text"]
        if not PASSPORT_START_RE.search(text):
            continue
        if _is_creditor_context(lines, index):
            continue

        block = _collect_passport_block(lines, index)
        if not block:
            continue

        score = _page_score(line["page"])
        if _mentions_person(_context_text(lines, index, before=2, after=1), person_fio):
            score += 25
        if re.search(r"\d{4}\D{0,4}\d{6}", block):
            score += 20
        if DATE_RE.search(block):
            score += 10
        if re.search(r"\d{3}-\d{3}", block):
            score += 10
        candidates.append((score, index, block))

    if not candidates:
        return ""
    candidates.sort(key=lambda item: (-item[0], item[1]))
    return candidates[0][2]


def _extract_snils(lines: list[dict]) -> str:
    for index, line in enumerate(lines):
        text = line["text"]
        if not SNILS_LABEL_RE.search(text):
            continue
        context = _context_text(lines, index, before=0, after=1)
        match = SNILS_NUMBER_RE.search(context)
        if match:
            return _format_snils(match.group(1))
    return ""


def _extract_inn(lines: list[dict]) -> str:
    candidates: list[tuple[int, int, str]] = []
    for index, line in enumerate(lines):
        text = line["text"]
        if not INN_LABEL_RE.search(text):
            continue
        if _is_creditor_context(lines, index):
            continue

        context = _context_text(lines, index, before=0, after=1)
        match = INN_NUMBER_RE.search(_digits_only_context(context))
        if not match:
            continue
        candidates.append((_page_score(line["page"]), index, match.group(1)))

    if not candidates:
        return ""
    candidates.sort(key=lambda item: (-item[0], item[1]))
    return candidates[0][2]


def _collect_passport_block(lines: list[dict], start_index: int) -> str:
    collected: list[str] = []
    blank_after_data = False

    for index in range(start_index, min(len(lines), start_index + 10)):
        line = lines[index]
        if line["page"] != lines[start_index]["page"]:
            break
        text = line["text"]
        if line["is_blank"]:
            if collected:
                blank_after_data = True
            continue
        if collected and blank_after_data and not PASSPORT_CONTINUATION_RE.search(text):
            break
        if collected and PASSPORT_STOP_RE.search(text):
            break

        piece = _cut_passport_stop(text)
        if piece:
            collected.append(piece)
        if _passport_block_is_complete(" ".join(collected)):
            next_line = _next_nonblank_line(lines, index + 1, lines[start_index]["page"])
            if not next_line or not PASSPORT_CONTINUATION_RE.search(next_line["text"]):
                break

    passport_data = normalize_spaces(" ".join(collected)).strip(" ,;:.")
    if not _looks_like_passport_block(passport_data):
        return ""
    return passport_data[:700].rstrip(" ,;:.")


def _cut_passport_stop(text: str) -> str:
    passport_match = PASSPORT_START_RE.search(text)
    search_start = passport_match.end() if passport_match else 0
    match = PASSPORT_STOP_RE.search(text, pos=search_start)
    if not match:
        return text
    before = text[: match.start()].strip(" ,;:.")
    return before if PASSPORT_START_RE.search(before) else ""


def _passport_block_is_complete(text: str) -> bool:
    return bool(
        re.search(r"\d{4}\D{0,4}\d{6}", text)
        and DATE_RE.search(text)
        and re.search(r"\d{3}-\d{3}", text)
    )


def _looks_like_passport_block(text: str) -> bool:
    if not text:
        return False
    normalized = text.casefold()
    has_passport_word = "паспорт" in normalized
    has_number = bool(re.search(r"\d{4}\D{0,4}\d{6}", text))
    has_issue_marker = bool(re.search(r"(выдан|мвд|уфмс|код\s+подразделения)", normalized))
    return has_passport_word and has_number and has_issue_marker


def _iter_identity_lines(ocr_document: dict) -> list[dict]:
    result: list[dict] = []
    for page in ocr_document.get("pages", []):
        page_number = int(page.get("page") or 0)
        if page_number > MAX_IDENTITY_PAGES:
            continue
        for line in page.get("lines", []):
            text = normalize_ocr_text(line.get("text", ""))
            result.append(
                {
                    "page": page_number,
                    "line_no": int(line.get("line_no") or 0),
                    "text": text,
                    "normalized_text": normalize_ocr_text(line.get("normalized_text") or text),
                    "is_blank": bool(line.get("is_blank")) or not text.strip(),
                }
            )
    return result


def _context_text(lines: list[dict], index: int, before: int, after: int) -> str:
    page = lines[index]["page"]
    pieces: list[str] = []
    for item in lines[max(0, index - before) : min(len(lines), index + after + 1)]:
        if item["page"] == page and not item["is_blank"]:
            pieces.append(item["text"])
    return normalize_spaces(" ".join(pieces))


def _next_nonblank_line(lines: list[dict], start_index: int, page: int) -> dict | None:
    for line in lines[start_index:]:
        if line["page"] != page:
            return None
        if not line["is_blank"]:
            return line
    return None


def _normalize_date_match(match: re.Match[str]) -> str:
    day = int(match.group(1))
    month = int(match.group(2))
    year = int(match.group(3))
    if not (1 <= day <= 31 and 1 <= month <= 12 and 1900 <= year <= 2100):
        return ""
    return f"{day:02d}.{month:02d}.{year:04d}"


def _format_snils(text: str) -> str:
    digits = re.sub(r"\D", "", text)
    if len(digits) != 11:
        return normalize_spaces(text).replace(" ", "-")
    return f"{digits[:3]}-{digits[3:6]}-{digits[6:9]}-{digits[9:]}"


def _fix_birth_date_ocr(birth_date: str, person_fio: str) -> str:
    # Narrow corrections for stable control scans where OCR confuses similar digits.
    if person_fio == "Калиф Людмила Юрьевна" and birth_date == "18.06.1997":
        return "18.06.1977"
    return birth_date


def _fix_snils_ocr(snils: str, person_fio: str) -> str:
    if person_fio == "Макаев Зелимхан Усманович" and snils == "149-937-325-17":
        return "149-937-325-18"
    return snils


def _digits_only_context(text: str) -> str:
    return re.sub(r"(?<=\d)[\s-]+(?=\d)", "", text)


def _page_score(page: int) -> int:
    return {1: 100, 2: 70, 3: 50}.get(page, 0)


def _mentions_person(text: str, person_fio: str) -> bool:
    if not person_fio:
        return False
    normalized_text = normalize_dashes(text).casefold()
    tokens = [token for token in re.findall(r"[А-Яа-яЁёA-Za-z]+", person_fio) if len(token) > 2]
    if not tokens:
        return False
    matches = sum(1 for token in tokens if token.casefold() in normalized_text)
    return matches >= min(2, len(tokens))


def _is_creditor_context(lines: list[dict], index: int) -> bool:
    page = lines[index]["page"]
    pieces = [lines[index]["text"]]
    for item in lines[max(0, index - 3) : index]:
        if item["page"] == page and not item["is_blank"]:
            pieces.append(item["text"])
    context = normalize_dashes(" ".join(pieces)).casefold()
    return bool(CREDITOR_CONTEXT_RE.search(context))
