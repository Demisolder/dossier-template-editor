from __future__ import annotations

import logging
import re
from functools import lru_cache

from .extraction_models import PersonCandidate
from ..text_normalizer import normalize_dashes, normalize_ocr_text, normalize_spaces


LOGGER = logging.getLogger(__name__)

SOURCE_BASE_SCORES = {
    "debtor_colon_uppercase": 0,
    "debtor_label_exact": 0,
    "applicant_label_multiline_uppercase": 0,
    "applicant_debtor_with_citizen_line": 0,
    "applicant_label_exact": 0,
    "applicant_debtor_multiline": 0,
    "from_colon_exact": 0,
    "from_statement": 0,
    "ya_pattern": 0,
    "ner_fallback": 40,
}

CUT_STOP_WORDS = [
    "дата рождения",
    "место рождения",
    "паспорт",
    "выдан",
    "код подразделения",
    "снилс",
    "адрес",
    "заявление",
    "кредитор",
    "кредиторы",
    "телефон",
    "e-mail",
    "email",
    "инн",
    "документ удостоверяющий личность",
]

FIO_REJECT_WORDS = [
    "работает",
    "филиале",
    "филивле",
    "получает",
    "заработную плату",
    "являлся",
    "является",
    "имеет",
    "задолженность",
    "обязательств",
    "трудоустроен",
    "получателем",
    "предлагает",
    "обращается",
    "соответствии",
    "требованиями",
    "настоящим",
    "заявлением",
    "заявления",
    "заявление",
    "паспорт",
    "выдан",
    "адрес",
    "телефон",
    "email",
    "e-mail",
    "кредитор",
    "кредиторы",
    "договор",
    "организация",
    "инн",
    "снилс",
    "российской федерации",
]

ORG_REJECT_WORDS = [
    "ооо",
    "ooo",
    "ао",
    "пао",
    "мфк",
    "мкк",
    "пко",
    "банк",
    "руб",
    "рублей",
    "договор",
    "суд",
]

NAME_WORD_PATTERN = r"(?:[А-ЯЁ][а-яё]+|[А-ЯЁ]{2,})(?:-(?:[А-ЯЁ][а-яё]+|[А-ЯЁ]{2,}))*"
NAME_TOKEN_RE = re.compile(rf"\b{NAME_WORD_PATTERN}\b")
DEBTOR_COLON_RE = re.compile(r"\bДолжник\s*:", re.IGNORECASE)
DEBTOR_WORD_RE = re.compile(r"\bДолжник\b", re.IGNORECASE)
DATE_RE = re.compile(r"[,;]?\s*\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b")
IDENTITY_SIGNAL_RE = re.compile(
    r"\b(?:дата\s+рождения|года\s+рождения|г\.?\s*р\.?|инн|снилс|паспорт)\b",
    re.IGNORECASE,
)

PERSON_OCR_REPLACEMENTS = {
    "Вярсацова": "Варсапова",
    "Екатерява": "Екатерина",
    "Сергеевня": "Сергеевна",
}

LABEL_PATTERNS = {
    "debtor_label_exact": [
        (re.compile(r"^\s*Должник\s*[:;]\s*(?P<tail>.*)$", re.IGNORECASE), True),
        (re.compile(r"^\s*Должник\s+(?P<tail>.+)$", re.IGNORECASE), False),
    ],
    "applicant_label_exact": [
        (re.compile(r"^\s*Заявитель\s*[:;]\s*(?P<tail>.*)$", re.IGNORECASE), True),
        (
            re.compile(
                r"^\s*Заявитель\s+(?!\(\s*Должник\s*\)|/\s*Должник|Должник\b)(?P<tail>.+)$",
                re.IGNORECASE,
            ),
            False,
        ),
    ],
    "applicant_debtor_multiline": [
        (
            re.compile(
                r"^\s*Заявитель\s*(?:\(\s*Должник\s*\)|/\s*Должник|\s+Должник)\s*[:;]?\s*(?P<tail>.*)$",
                re.IGNORECASE,
            ),
            True,
        ),
    ],
    "from_colon_exact": [
        (re.compile(r"^\s*(?:От|Or|0т|Ог)\s*[:;]\s*(?P<tail>.*)$", re.IGNORECASE), True),
        (re.compile(r"^\s*От\s+(?P<tail>.+)$", re.IGNORECASE), False),
    ],
}


def extract_person(ocr_document: dict) -> dict:
    lines = _iter_lines(ocr_document)
    candidates: list[PersonCandidate] = []

    candidates.extend(_extract_debtor_colon_uppercase(lines))
    candidates.extend(_extract_applicant_label_multiline_uppercase(lines))
    candidates.extend(_extract_applicant_debtor_with_citizen_line(lines))
    candidates.extend(_extract_label_candidates(lines, "debtor_label_exact"))
    candidates.extend(_extract_label_candidates(lines, "applicant_label_exact"))
    candidates.extend(_extract_label_candidates(lines, "applicant_debtor_multiline"))
    candidates.extend(_extract_label_candidates(lines, "from_colon_exact"))
    candidates.extend(_extract_from_statement_candidates(ocr_document))
    candidates.extend(_extract_ya_pattern_candidates(ocr_document))
    candidates.extend(_extract_natasha_candidates(ocr_document))

    valid_candidates = [candidate for candidate in candidates if _looks_like_person(candidate.text)]
    valid_candidates.sort(key=lambda item: item.score, reverse=True)

    if not valid_candidates:
        return {
            "person_fio": "",
            "source": "not_found",
            "confidence": "low",
            "score": 0,
            "all_candidates": [],
        }

    best = valid_candidates[0]
    return {
        "person_fio": best.text,
        "source": best.source,
        "page": best.page,
        "confidence": _confidence(best.score),
        "score": best.score,
        "source_text": best.source_text or best.context,
        "all_candidates": [candidate.as_dict() for candidate in valid_candidates],
    }


def _extract_label_candidates(lines: list[dict], source: str) -> list[PersonCandidate]:
    candidates: list[PersonCandidate] = []

    for index, line in enumerate(lines):
        if source in {"debtor_label_exact", "applicant_label_exact", "applicant_debtor_multiline", "from_colon_exact"} and line["page"] not in {1, 2}:
            continue

        match = _match_label_line(line["text"], source)
        if not match:
            continue
        if (
            source == "from_colon_exact"
            and _is_ocr_from_label(line["text"])
            and not _has_creditor_context(lines, index)
        ):
            continue

        tail, has_colon = match
        collected = [tail] if tail else []
        context_lines = [line["text"]]
        open_previous_name_note = _has_open_previous_name_note(" ".join(collected))
        lookahead_limit = _label_lookahead_limit(source, bool(tail), open_previous_name_note)

        if (has_colon or open_previous_name_note) and lookahead_limit:
            for next_line in _next_nonblank_lines(lines, index + 1, limit=lookahead_limit):
                next_text = next_line["text"]
                context_lines.append(next_text)
                if not collected and _is_label_name_skip_line(next_text):
                    continue
                if _has_cut_stop_words(next_text):
                    break
                if not collected:
                    candidate_piece = clean_person_fio(next_text)
                    if not candidate_piece or not _looks_like_person(candidate_piece):
                        continue
                    collected.append(next_text)
                    continue
                if not _line_can_extend_name(next_text, collected):
                    break
                collected.append(next_text)

        candidate_text = clean_person_fio(" ".join(collected))
        if candidate_text:
            context = normalize_spaces(" ".join(context_lines))
            candidates.append(
                _build_candidate(
                    text=candidate_text,
                    source=source,
                    page=line["page"],
                    context=context,
                    source_text=context,
                )
            )

    return candidates


def _extract_debtor_colon_uppercase(lines: list[dict]) -> list[PersonCandidate]:
    candidates: list[PersonCandidate] = []
    pattern = re.compile(r"^\s*Должник\s*[:;]\s*(?P<tail>.+)$", re.IGNORECASE)

    for index, line in enumerate(lines):
        if line["page"] not in {1, 2}:
            continue
        match = pattern.match(line["text"])
        if not match:
            continue

        candidate_text = clean_person_fio(match.group("tail"))
        if not candidate_text or not _looks_like_person(candidate_text):
            continue
        if not _is_uppercase_person_text(candidate_text):
            continue

        context = _label_context_with_following(lines, index, follow_limit=2)
        candidates.append(
            _build_candidate(
                text=candidate_text,
                source="debtor_colon_uppercase",
                page=line["page"],
                context=context,
                source_text=context,
            )
        )
    return candidates


def _extract_applicant_label_multiline_uppercase(lines: list[dict]) -> list[PersonCandidate]:
    candidates: list[PersonCandidate] = []
    pattern = re.compile(r"^\s*Заявитель\s*[:;]\s*$", re.IGNORECASE)

    for index, line in enumerate(lines):
        if line["page"] not in {1, 2}:
            continue
        if not pattern.match(line["text"]):
            continue

        for candidate_index, next_line in _next_nonblank_line_items(lines, index + 1, limit=4):
            next_text = next_line["text"]
            if _has_cut_stop_words(next_text):
                break
            if _is_label_name_skip_line(next_text):
                continue

            candidate_text = clean_person_fio(next_text)
            if not candidate_text or not _looks_like_person(candidate_text):
                continue
            if not (
                _is_uppercase_person_text(candidate_text)
                or _has_identity_signal_near_after(lines, candidate_index)
            ):
                continue

            context = _label_context_with_following(lines, index, follow_limit=4)
            candidates.append(
                _build_candidate(
                    text=candidate_text,
                    source="applicant_label_multiline_uppercase",
                    page=line["page"],
                    context=context,
                    source_text=context,
                )
            )
            break
    return candidates


def _extract_applicant_debtor_with_citizen_line(lines: list[dict]) -> list[PersonCandidate]:
    candidates: list[PersonCandidate] = []
    pattern = re.compile(
        r"^\s*Заявитель\s*(?:\(\s*Должник\s*\)|/\s*Должник|\s+Должник)\s*[:;]?\s*(?P<tail>.*)$",
        re.IGNORECASE,
    )

    for index, line in enumerate(lines):
        if line["page"] not in {1, 2}:
            continue
        match = pattern.match(line["text"])
        if not match:
            continue

        next_items = _next_nonblank_line_items(lines, index + 1, limit=4)
        tail = match.group("tail").strip()
        if tail:
            if not _is_citizen_rf_line(tail):
                continue
            candidate_items = next_items
        else:
            if not next_items or not _is_citizen_rf_line(next_items[0][1]["text"]):
                continue
            candidate_items = next_items[1:]

        for candidate_index, next_line in candidate_items:
            next_text = next_line["text"]
            if _has_cut_stop_words(next_text):
                break
            if _is_label_name_skip_line(next_text):
                continue

            candidate_text = clean_person_fio(next_text)
            if not candidate_text or not _looks_like_person(candidate_text):
                continue
            if not (
                _has_identity_signal_near_after(lines, candidate_index)
                or _name_token_count(candidate_text) >= 2
            ):
                continue

            context = _label_context_with_following(lines, index, follow_limit=5)
            candidates.append(
                _build_candidate(
                    text=candidate_text,
                    source="applicant_debtor_with_citizen_line",
                    page=line["page"],
                    context=context,
                    source_text=context,
                )
            )
            break
    return candidates


def _label_lookahead_limit(source: str, has_tail: bool, open_previous_name_note: bool) -> int:
    if open_previous_name_note:
        return 2
    if has_tail and source in {"debtor_label_exact", "applicant_debtor_multiline"}:
        return 2
    if has_tail:
        return 0
    if source == "applicant_debtor_multiline":
        return 12
    if source in {"debtor_label_exact", "applicant_label_exact", "from_colon_exact"}:
        return 2
    return 1


def _extract_from_statement_candidates(ocr_document: dict) -> list[PersonCandidate]:
    candidates: list[PersonCandidate] = []
    pattern = re.compile(
        r"\bот\s+(.{5,160}?)\s+с\s+заявлен(?:ием|и[ея]|не|ме)",
        re.IGNORECASE | re.DOTALL,
    )

    for page in ocr_document.get("pages", []):
        text = page.get("text", "")
        normalized = normalize_spaces(text)
        for match in pattern.finditer(normalized):
            candidate_text = clean_person_fio(match.group(1))
            if candidate_text:
                candidates.append(
                    _build_candidate(
                        text=candidate_text,
                        source="from_statement",
                        page=int(page.get("page") or 0),
                        context=_context_window(normalized, match.start(), match.end()),
                        source_text=match.group(0),
                    )
                )
    return candidates


def _extract_ya_pattern_candidates(ocr_document: dict) -> list[PersonCandidate]:
    candidates: list[PersonCandidate] = []
    pattern = re.compile(r"\bЯ\s*,\s*(.{5,120}?)\s*,", re.IGNORECASE | re.DOTALL)

    for page in ocr_document.get("pages", []):
        text = normalize_spaces(page.get("text", ""))
        for match in pattern.finditer(text):
            candidate_text = clean_person_fio(match.group(1))
            if candidate_text:
                candidates.append(
                    _build_candidate(
                        text=candidate_text,
                        source="ya_pattern",
                        page=int(page.get("page") or 0),
                        context=_context_window(text, match.start(), match.end()),
                        source_text=match.group(0),
                    )
                )
    return candidates


def _extract_natasha_candidates(ocr_document: dict) -> list[PersonCandidate]:
    try:
        segmenter, morph_vocab, ner_tagger, names_extractor = _get_natasha_components()
    except Exception as exc:
        LOGGER.debug("Natasha NER is unavailable: %s", exc)
        return []

    from natasha import Doc

    candidates: list[PersonCandidate] = []
    for page in ocr_document.get("pages", []):
        text = normalize_spaces(page.get("text", ""))
        if not text:
            continue

        doc = Doc(text)
        doc.segment(segmenter)
        doc.tag_ner(ner_tagger)
        for span in doc.spans:
            if span.type != "PER":
                continue
            span.normalize(morph_vocab)
            normal = getattr(span, "normal", "") or span.text
            # NamesExtractor is useful for personal-name morphology, but OCR text
            # is noisy, so failure here must not discard a NER candidate.
            try:
                list(names_extractor(span.text))
            except Exception:
                pass

            candidate_text = clean_person_fio(span.text)
            if not candidate_text:
                continue
            context_before = text[max(0, span.start - 80) : span.start]
            context_after = text[span.stop : span.stop + 80]
            candidates.append(
                _build_candidate(
                    text=candidate_text,
                    source="ner_fallback",
                    page=int(page.get("page") or 0),
                    context=_context_window(text, span.start, span.stop),
                    source_text=span.text,
                    normal=normal,
                    start=span.start,
                    stop=span.stop,
                    context_before=context_before,
                    context_after=context_after,
                )
            )
    return candidates


@lru_cache(maxsize=1)
def _get_natasha_components():
    from natasha import (
        MorphVocab,
        NamesExtractor,
        NewsEmbedding,
        NewsNERTagger,
        Segmenter,
    )

    segmenter = Segmenter()
    morph_vocab = MorphVocab()
    embedding = NewsEmbedding()
    ner_tagger = NewsNERTagger(embedding)
    names_extractor = NamesExtractor(morph_vocab)
    return segmenter, morph_vocab, ner_tagger, names_extractor


def _build_candidate(
    text: str,
    source: str,
    page: int,
    context: str,
    source_text: str = "",
    normal: str = "",
    start: int | None = None,
    stop: int | None = None,
    context_before: str = "",
    context_after: str = "",
) -> PersonCandidate:
    score = SOURCE_BASE_SCORES[source]

    if source in {"debtor_colon_uppercase", "debtor_label_exact"}:
        score += 230 if page == 1 else 160
    elif source == "applicant_label_multiline_uppercase":
        score += 225 if page == 1 else 140
    elif source == "applicant_debtor_with_citizen_line":
        score += 220 if page == 1 else 140
    elif source == "applicant_label_exact":
        score += 210 if page == 1 else 140
    elif source == "applicant_debtor_multiline":
        score += 205 if page == 1 else 140
    elif source == "from_colon_exact":
        score += 200 if page == 1 else 140
    elif source == "from_statement":
        score += 170
    elif source == "ya_pattern":
        score += 150

    full_context = " ".join([source_text, context_before, context, context_after])
    if source == "ner_fallback" and _near_debtor_colon(full_context):
        score += 50
    if _name_token_count(text) == 3:
        score += 20
    if _has_ordinary_debtor_sentence(full_context):
        score -= 100
    if _candidate_too_long(text):
        score -= 100
    if _contains_reject_words(text):
        score -= 80

    return PersonCandidate(
        text=text,
        source=source,
        score=score,
        page=page,
        context=context,
        source_text=source_text,
        normal=normal,
        start=start,
        stop=stop,
        context_before=context_before,
        context_after=context_after,
    )


def clean_person_fio(text: str) -> str:
    cleaned = normalize_dashes(normalize_spaces(text.replace("\r", "\n"))).replace("\n", " ")
    cleaned = re.sub(
        r"^\s*(?:"
        r"Заявитель\s*(?:\(\s*Должник\s*\)|/\s*Должник|\s+Должник)"
        r"|\(\s*Должник\s*\)"
        r"|Должник"
        r"|Заявитель"
        r"|От"
        r"|Ф\.?\s*И\.?\s*О\.?"
        r"|ФИО"
        r")\s*:?\s*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"^[\s:;,\.-]+", "", cleaned)
    cleaned = _cut_at_stop_words(cleaned)
    cleaned = _cut_at_date(cleaned)
    cleaned = _fix_person_ocr_errors(cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,;:.")

    if not cleaned:
        return ""
    if _looks_like_sentence(cleaned):
        return ""
    if _candidate_too_long(cleaned):
        return ""
    return cleaned


def _match_label_line(text: str, source: str) -> tuple[str, bool] | None:
    for pattern, has_colon in LABEL_PATTERNS[source]:
        match = pattern.match(text)
        if not match:
            continue
        tail = match.group("tail").strip()
        if not has_colon and not _looks_like_inline_label_tail(tail):
            return None
        return tail, has_colon
    return None


def _is_ocr_from_label(text: str) -> bool:
    return bool(re.match(r"^\s*(?:Or|0т|Ог)\s*[:;]", text, re.IGNORECASE))


def _has_creditor_context(lines: list[dict], index: int, window: int = 18) -> bool:
    checked = 0
    page = lines[index]["page"]
    for line in reversed(lines[:index]):
        if line["page"] != page:
            break
        if line["is_blank"]:
            continue
        checked += 1
        normalized = normalize_dashes(line["text"]).casefold()
        if "кредитор" in normalized:
            return True
        if checked >= window:
            break
    return False


def _looks_like_inline_label_tail(tail: str) -> bool:
    if _starts_with_dash(tail):
        return False
    if _contains_reject_words(tail):
        return False
    candidate = clean_person_fio(tail)
    return bool(candidate and _name_token_count(candidate) >= 2)


def _fix_person_ocr_errors(text: str) -> str:
    fixed = text
    for wrong, right in PERSON_OCR_REPLACEMENTS.items():
        fixed = re.sub(rf"\b{wrong}\b", right, fixed, flags=re.IGNORECASE)
    return fixed


def _starts_with_dash(text: str) -> bool:
    return bool(re.match(r"^\s*[-–—]", normalize_dashes(text)))


def _iter_lines(ocr_document: dict) -> list[dict]:
    result: list[dict] = []
    for page in ocr_document.get("pages", []):
        page_number = int(page.get("page") or 0)
        for line in page.get("lines", []):
            result.append(
                {
                    "page": page_number,
                    "line_no": int(line.get("line_no") or 0),
                    "text": line.get("text", ""),
                    "normalized_text": line.get("normalized_text") or normalize_ocr_text(line.get("text", "")),
                    "is_blank": bool(line.get("is_blank")),
                }
            )
    return result


def _next_nonblank_lines(lines: list[dict], start_index: int, limit: int) -> list[dict]:
    result: list[dict] = []
    for line in lines[start_index:]:
        if line["is_blank"]:
            continue
        result.append(line)
        if len(result) >= limit:
            break
    return result


def _next_nonblank_line_items(lines: list[dict], start_index: int, limit: int) -> list[tuple[int, dict]]:
    result: list[tuple[int, dict]] = []
    for index, line in enumerate(lines[start_index:], start=start_index):
        if line["is_blank"]:
            continue
        result.append((index, line))
        if len(result) >= limit:
            break
    return result


def _line_can_extend_name(line: str, collected: list[str]) -> bool:
    if not line.strip():
        return False
    if _has_cut_stop_words(line) or _contains_reject_words(line):
        return False

    candidate_piece = clean_person_fio(line)
    if candidate_piece and _name_token_count(candidate_piece) >= 1:
        return True

    joined = " ".join(collected)
    return _has_open_previous_name_note(joined)


def _is_label_name_skip_line(line: str) -> bool:
    normalized = normalize_dashes(line).casefold().strip(" .,:;")
    if not normalized:
        return True
    if _is_citizen_rf_line(line):
        return True
    if normalized.startswith(("арбитражный суд", "ул.", "улица ")):
        return True
    candidate = clean_person_fio(line)
    if candidate and _looks_like_person(candidate):
        return False
    if re.search(r"\d", normalized):
        return True
    return False


def _cut_at_stop_words(text: str) -> str:
    normalized = normalize_dashes(text).casefold()
    cut_at = len(text)
    for stop_word in CUT_STOP_WORDS:
        index = normalized.find(stop_word)
        if index >= 0:
            cut_at = min(cut_at, index)
    return text[:cut_at]


def _cut_at_date(text: str) -> str:
    match = DATE_RE.search(text)
    if not match:
        return text
    return text[: match.start()]


def _looks_like_person(text: str) -> bool:
    if not text:
        return False
    if _looks_like_sentence(text):
        return False
    if _candidate_too_long(text):
        return False
    if re.search(r"\d", text):
        return False

    count = _name_token_count(text)
    if count < 2 or count > 5:
        return False
    return True


def _looks_like_sentence(text: str) -> bool:
    normalized = normalize_dashes(text).casefold()
    if _contains_reject_words(text):
        return True
    if any(word in normalized for word in ORG_REJECT_WORDS):
        return True
    if re.search(r"[\"'«»„“”]", text):
        return True
    if re.search(r"[.!?]", text):
        return True
    if len(text.split()) > 8 and "ранее" not in normalized:
        return True
    return False


def _candidate_too_long(text: str) -> bool:
    return len(text) > 100 and not _has_previous_name_note(text)


def _has_previous_name_note(text: str) -> bool:
    return bool(re.search(r"\(\s*ранее\s*[-–—]", text, re.IGNORECASE))


def _has_open_previous_name_note(text: str) -> bool:
    normalized = normalize_dashes(text).casefold()
    return "(ранее" in normalized and normalized.count("(") > normalized.count(")")


def _name_token_count(text: str) -> int:
    return len(NAME_TOKEN_RE.findall(text))


def _is_uppercase_person_text(text: str) -> bool:
    letters = re.findall(r"[А-Яа-яЁё]", text)
    return bool(letters) and not any(char.islower() for char in letters)


def _is_citizen_rf_line(text: str) -> bool:
    normalized = normalize_dashes(text).casefold().strip(" .,:;")
    return normalized in {
        "гражданин российской федерации",
        "гражданка российской федерации",
    }


def _has_identity_signal(text: str) -> bool:
    return bool(IDENTITY_SIGNAL_RE.search(normalize_dashes(text)))


def _has_identity_signal_near_after(lines: list[dict], index: int, limit: int = 2) -> bool:
    checked = 0
    page = lines[index]["page"]
    for line in lines[index + 1 :]:
        if line["page"] != page:
            break
        if line["is_blank"]:
            continue
        checked += 1
        if _has_identity_signal(line["text"]):
            return True
        if checked >= limit:
            break
    return False


def _label_context_with_following(lines: list[dict], index: int, follow_limit: int) -> str:
    context_lines = [lines[index]["text"]]
    context_lines.extend(line["text"] for _line_index, line in _next_nonblank_line_items(lines, index + 1, follow_limit))
    return normalize_spaces(" ".join(context_lines))


def _has_cut_stop_words(text: str) -> bool:
    normalized = normalize_dashes(text).casefold()
    return any(stop_word in normalized for stop_word in CUT_STOP_WORDS)


def _contains_reject_words(text: str) -> bool:
    normalized = normalize_dashes(text).casefold()
    return any(word in normalized for word in FIO_REJECT_WORDS)


def _near_debtor_colon(text: str) -> bool:
    return bool(DEBTOR_COLON_RE.search(text))


def _has_ordinary_debtor_sentence(text: str) -> bool:
    normalized = normalize_dashes(text).casefold()
    if "должник:" in normalized or "заявитель (должник)" in normalized:
        return False
    if not DEBTOR_WORD_RE.search(text):
        return False
    return any(word in normalized for word in FIO_REJECT_WORDS)


def _context_window(text: str, start: int, stop: int, width: int = 120) -> str:
    return normalize_spaces(text[max(0, start - width) : stop + width]).replace("\n", " ")


def _confidence(score: int) -> str:
    if score >= 170:
        return "high"
    if score >= 100:
        return "medium"
    return "low"
