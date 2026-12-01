# search/field_extractors.py
"""Извлечение типизированных полей из текстового блока.

Каждая extract_* — чистая функция (text) -> str | None.
Natasha инициализируется лениво при первом вызове extract_fio.
apply_text_type — единственная точка входа «применить text_type к строке».
"""
import re
import threading
import logging
from dateutil.parser import parse as parse_date
import pymorphy3
from natasha import (
    Segmenter, MorphVocab, NewsEmbedding,
    NewsMorphTagger, NewsSyntaxParser, NewsNERTagger,
    PER, NamesExtractor, Doc,
)

# ─── Ленивая инициализация Natasha ───
_segmenter = None
_morph_vocab = None
_emb = None
_morph_tagger = None
_syntax_parser = None
_ner_tagger = None
_names_extractor = None
_natasha_ready = False
_natasha_failed = False
_natasha_lock = threading.Lock()


def _init_natasha():
    global _segmenter, _morph_vocab, _emb
    global _morph_tagger, _syntax_parser, _ner_tagger, _names_extractor
    global _natasha_ready, _natasha_failed
    if _natasha_ready or _natasha_failed:
        return
    with _natasha_lock:
        if _natasha_ready or _natasha_failed:
            return
        try:
            _segmenter = Segmenter()
            _morph_vocab = MorphVocab()
            _emb = NewsEmbedding()
            _morph_tagger = NewsMorphTagger(_emb)
            _syntax_parser = NewsSyntaxParser(_emb)
            _ner_tagger = NewsNERTagger(_emb)
            _names_extractor = NamesExtractor(_morph_vocab)
            _natasha_ready = True
            logging.info("Natasha модели загружены.")
        except Exception as e:
            logging.error(f"Ошибка инициализации Natasha: {e}")
            _natasha_failed = True


# ─── Простые регулярочные извлекатели ───

def extract_inn(text: str) -> str | None:
    if not text:
        return None
    m = re.search(r'\b(\d{10}|\d{12})\b', text)
    return m.group(1) if m else None


def extract_passport(text: str) -> str | None:
    if not text:
        return None
    m = re.search(r'\b(\d{4})[\s\-]?(\d{6})\b', text)
    return f"{m.group(1)} {m.group(2)}" if m else None


def extract_postal_code(text: str) -> str | None:
    if not text:
        return None
    m = re.search(r'\b(\d{6})\b', text)
    return m.group(1) if m else None


def extract_phone(text: str) -> str | None:
    if not text:
        return None
    pattern = re.compile(
        r'(\+7|8)?[\s\-\(]*(\d{3})[\s\-\)]*(\d{3})[\s\-]*(\d{2})[\s\-]*(\d{2})')
    m = pattern.search(text)
    if not m:
        return None
    country = '+7'
    return f"{country}{m.group(2)}{m.group(3)}{m.group(4)}{m.group(5)}"


def extract_email(text: str) -> str | None:
    if not text:
        return None
    m = re.search(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+', text)
    return m.group(0) if m else None


def extract_address(text: str) -> str | None:
    if not text:
        return None
    pattern = re.compile(
        r'((?:г|с|п|д|к|мкр|ул|пр|пр-т|пер|наб|б-р|ш|туп|лин|алл|пл|кв|оф|эт|под|строен|корп|сооруж|вл|зем|уч)\.?[\s\.,]*[^,;]+[,;]?[\s]*){2,}',
        re.IGNORECASE,
    )
    m = pattern.search(text)
    return m.group(0).strip(' ,;') if m else None


# ─── ФИО (Natasha + fallback) ───

def _normalize_to_nominative(word: str) -> str:
    if not word:
        return word
    parses = pymorphy3.MorphAnalyzer().parse(word)
    if not parses:
        return word
    best = parses[0]
    tag = best.tag
    if 'Name' in tag or 'Surn' in tag or 'Patr' in tag:
        return best.normal_form.capitalize()
    if 'NOUN' in tag and 'gent' in tag:
        for p in parses:
            if 'nomn' in p.tag:
                return p.word.capitalize()
    return best.normal_form.capitalize()


def _extract_fio_natasha(text_block: str) -> str | None:
    _init_natasha()
    if not _natasha_ready:
        return None
    doc = Doc(text_block)
    doc.segment(_segmenter)
    doc.tag_ner(_ner_tagger)
    doc.tag_morph(_morph_tagger)
    doc.parse_syntax(_syntax_parser)
    for span in doc.spans:
        if span.type != PER:
            continue
        try:
            span.normalize(_morph_vocab)
            span.extract_fact(_names_extractor)
        except Exception:
            pass
        fact = getattr(span, 'fact', None)
        if not fact:
            continue
        d = fact.as_dict if hasattr(fact, 'as_dict') else {}
        last, first, middle = d.get('last'), d.get('first'), d.get('middle')
        if last and first and middle:
            return ' '.join(
                _normalize_to_nominative(x) for x in (last, first, middle))
    return None


def extract_fio(text_block: str) -> str | None:
    """ФИО: Natasha → «Фамилия И.О.» → «Фамилия Имя Отчество» → «И.О. Фамилия» → инициалы."""
    if not text_block:
        return None
    try:
        nat = _extract_fio_natasha(text_block)
        if nat:
            return nat
    except Exception as e:
        logging.warning(f"Natasha ФИО: {e}")
    m = re.search(r'([А-ЯЁ][а-яё]+)\s+([А-ЯЁ])\.\s*([А-ЯЁ])\.',
                  text_block, re.IGNORECASE)
    if m:
        return f"{m.group(1)} {m.group(2)}.{m.group(3)}."
    m = re.search(r'\b([А-ЯЁ][а-яё]+)\s+([А-ЯЁ][а-яё]+)\s+([А-ЯЁ][а-яё]+)\b',
                  text_block)
    if m:
        return f"{m.group(1)} {m.group(2)} {m.group(3)}"
    m = re.search(r'([А-ЯЁ])\.\s*([А-ЯЁ]?)\.?\s*([А-ЯЁ][а-яё]+)', text_block)
    if m:
        last, fi, mi = m.group(3), m.group(1), m.group(2) or ""
        return f"{last} {fi}.{mi}." if mi else f"{last} {fi}."
    m = re.search(r'\b([А-ЯЁ])\.\s*([А-ЯЁ])\.\b', text_block)
    if m:
        return f"{m.group(1)}.{m.group(2)}."
    return None


# ─── Центральный переключатель по text_type ───

def apply_text_type(found_text: str, text_type: str) -> str | None:
    """Единственная точка «применить text_type к найденной строке»."""
    if not found_text:
        return None
    if text_type == "Всё":
        return found_text
    if text_type == "Только цифры и знаки":
        return re.sub(r'[^\d.,-]', '', found_text)
    if text_type == "Только буквы и знаки":
        return re.sub(r'[^a-zA-Zа-яёЁА-Я\s-]', '', found_text)
    if text_type == "Дата":
        try:
            parsed = parse_date(found_text, dayfirst=True, fuzzy=True)
            return parsed.strftime('%d.%m.%Y')
        except ValueError:
            logging.warning(f"Не удалось распарсить дату: {found_text}")
            return "Неверный формат даты"
    if text_type == "ФИО":
        return extract_fio(found_text)
    if text_type == "Адрес":
        return extract_address(found_text)
    if text_type == "ИНН":
        return extract_inn(found_text)
    if text_type == "Паспорт":
        return extract_passport(found_text)
    if text_type == "Почтовый индекс":
        return extract_postal_code(found_text)
    if text_type == "Телефон":
        return extract_phone(found_text)
    if text_type == "Email":
        return extract_email(found_text)
    return found_text

def extract_all_phones(text: str) -> list[str]:
    """ВСЕ уникальные телефоны (не только первый)."""
    if not text:
        return []
    pattern = re.compile(
        r'(?:\+7|8)?[\s\-\(]*(\d{3})[\s\-\)]*(\d{3})[\s\-]*(\d{2})[\s\-]*(\d{2})')
    seen, result = set(), []
    for m in pattern.finditer(text):
        phone = f"+7{m.group(1)}{m.group(2)}{m.group(3)}{m.group(4)}"
        if phone not in seen:
            seen.add(phone)
            result.append(phone)
    return result


def extract_all_emails(text: str) -> list[str]:
    if not text:
        return []
    seen, result = set(), []
    for m in re.finditer(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+', text):
        e = m.group(0)
        if e not in seen:
            seen.add(e)
            result.append(e)
    return result