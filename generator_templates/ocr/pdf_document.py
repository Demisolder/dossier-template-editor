# -*- coding: utf-8 -*-
import threading
import fitz
import re
import pymorphy3
from dateutil.parser import parse as parse_date
import logging
from generator_templates.ocr.ocr_unified import UnifiedOCR

_OCR = UnifiedOCR(
    dpi=300,
    use_easyocr=True,
    preprocess=True,
    remove_grid=False,
    cache_dir=".ocr_cache",
)
from natasha import (
    Segmenter, MorphVocab,
    NewsEmbedding, NewsMorphTagger, NewsSyntaxParser, NewsNERTagger,
    PER, NamesExtractor, Doc
)

logging.basicConfig(level=logging.INFO)


class PDFDocument:
    # === КЛАССОВЫЕ АТРИБУТЫ NATASHA (инициализируются один раз) ===
    _segmenter = None
    _morph_vocab = None
    _emb = None
    _morph_tagger = None
    _syntax_parser = None
    _ner_tagger = None
    _names_extractor = None
    _natasha_initialized = False
    _natasha_failed = False
    _init_lock = threading.Lock()

    PAGE_SEP = "\n\f\n"

    @classmethod
    def _init_natasha(cls):
        """Ленивая инициализация моделей Natasha (актуальный API)."""
        if cls._natasha_initialized or cls._natasha_failed:
            return
        try:
            cls._segmenter = Segmenter()
            cls._morph_vocab = MorphVocab()
            cls._emb = NewsEmbedding()
            cls._morph_tagger = NewsMorphTagger(cls._emb)
            cls._syntax_parser = NewsSyntaxParser(cls._emb)
            cls._ner_tagger = NewsNERTagger(cls._emb)
            # NamesExtractor теперь принимает morph_vocab, не emb!
            cls._names_extractor = NamesExtractor(cls._morph_vocab)
            cls._natasha_initialized = True
            logging.info("Natasha модели загружены успешно.")
        except Exception as e:
            logging.error(f"Ошибка инициализации Natasha: {e}")
            cls._natasha_failed = True

    def __init__(self, file_path):
        self.file_path = file_path
        self.text = self._load_text()
        self.ocr_results = []
        self.extractor = None
        # Инициализируем Natasha при создании первого документа
        PDFDocument._init_natasha()

    def _load_text(self):
        # 1) Быстрый путь: текстовый слой PDF через fitz
        try:
            with fitz.open(self.file_path) as doc:
                text = ""
                for page in doc.pages():
                    t = page.get_text()
                    if t.strip():
                        text += t + "\n"
            if text.strip():
                return self._preprocess_text(text)
        except Exception as e:
            logging.warning(f"Text layer: {e}")

        # 2) OCR через единый пайплайн (кэш общий с редактором шаблонов!)
        try:
            return self._preprocess_text(_OCR.extract_text(self.file_path))
        except Exception as e:
            logging.error(f"OCR: {e}")
            return f"Ошибка при обработке файла: {e}"

    def _preprocess_text(self, text):
        lines = text.splitlines()
        cleaned_lines = [re.sub(r'\s+', ' ', line).strip() for line in lines]
        return '\n'.join(cleaned_lines)

    def _get_line_start(self, text, pos):
        if pos <= 0:
            return 0
        nl = text.rfind('\n', 0, pos)
        return nl + 1 if nl != -1 else 0

    def _get_line_end(self, text, pos):
        nl = text.find('\n', pos)
        return nl if nl != -1 else len(text)

    def _get_paragraph_end(self, text, pos):
        """Находит конец абзаца, начиная с позиции pos."""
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

    def _normalize_to_nominative(self, word: str) -> str:
        """Приводит слово к именительному падежу с помощью pymorphy3."""
        if not word:
            return word
        parses = pymorphy3.MorphAnalyzer().parse(word)
        if not parses:
            return word
        best = parses[0]
        # Если это фамилия, имя или отчество, пытаемся получить именительный падеж
        tag = best.tag
        if 'Name' in tag or 'Surn' in tag or 'Patr' in tag:
            # Нормальная форма уже в именительном, но проверим
            normal = best.normal_form
            # Для фамилий на -а, -я мужского рода иногда нормальная форма даёт основу
            # (например, "Аметова" -> "аметов") – этого достаточно.
            return normal.capitalize()
        # Для обычных существительных в косвенном падеже тоже пытаемся склонять
        if 'NOUN' in tag and 'gent' in tag:  # родительный падеж
            # Поищем форму в именительном
            for p in parses:
                if 'nomn' in p.tag:
                    return p.word.capitalize()
        return best.normal_form.capitalize()

    # def extract_fio(self, text_block):
    #     """
    #     Извлекает ФИО **только** в виде трёх полных слов (Фамилия Имя Отчество).
    #     Если полное ФИО не найдено – возвращает None.
    #     """
    #     if not text_block:
    #         return None
    #
    #     # --- Шаг 1: Natasha (основной и самый точный) ---
    #     if PDFDocument._natasha_initialized:
    #         try:
    #             natasha_result = self._extract_fio_natasha(text_block)
    #             if natasha_result:
    #                 # Дополнительная проверка, что слов ровно 3 и все они есть
    #                 parts = natasha_result.split()
    #                 if len(parts) == 3 and all(
    #                     self._is_name_part(p) for p in parts
    #                 ):
    #                     return natasha_result
    #         except Exception as e:
    #             logging.warning(f"Natasha не справилась с ФИО: {e}")
    #
    #     # --- Шаг 2: Резервный regex с обязательной проверкой через pymorphy3 ---
    #     # Ищем три слова с заглавной буквы (только кириллица, возможен дефис)
    #     pattern_full = re.compile(
    #         r'\b([А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?)\s+'
    #         r'([А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?)\s+'
    #         r'([А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?)\b'
    #     )
    #     for match in pattern_full.finditer(text_block):
    #         candidate = f"{match.group(1)} {match.group(2)} {match.group(3)}"
    #         parts = candidate.split()
    #         # Проверяем, что каждое слово морфологически является именем/фамилией/отчеством
    #         if len(parts) == 3 and all(self._is_name_part(p) for p in parts):
    #             # Нормализуем падежи через pymorphy3
    #             normalized = [self._normalize_to_nominative(p) for p in parts]
    #             return ' '.join(normalized)
    #
    #     # Если ничего не подошло
    #     return None

    def _is_name_part(self, word: str) -> bool:
        """Проверяет, может ли слово быть частью ФИО (Surn, Name, Patr)."""
        if not word:
            return False
        parses = pymorphy3.MorphAnalyzer().parse(word)
        if not parses:
            return False
        # Берём самый вероятный разбор
        tag = parses[0].tag
        # Граммемы: 'Name' (имя), 'Surn' (фамилия), 'Patr' (отчество)
        return any(gram in tag for gram in ('Name', 'Surn', 'Patr'))

    def find_text_between_words(self, start_phrase, end_phrase, include_start, include_end,
                                ignore_case, exclude_end_patterns, use_exclude_end,
                                exclude_start_patterns=None, use_exclude_start=False,
                                line_mode="Между фразами"):
        if exclude_start_patterns is None:
            exclude_start_patterns = []

        original_text = self.text

        if ignore_case:
            search_text = original_text.lower()
            start_phrase_lower = start_phrase.lower()
            end_phrase_lower = end_phrase.lower()
            exclude_end_patterns_lower = [p.lower() for p in exclude_end_patterns]
            exclude_start_patterns_lower = [p.lower() for p in exclude_start_patterns]
        else:
            search_text = original_text
            start_phrase_lower = start_phrase
            end_phrase_lower = end_phrase
            exclude_end_patterns_lower = exclude_end_patterns
            exclude_start_patterns_lower = exclude_start_patterns

        start_index = search_text.find(start_phrase_lower)
        if start_index == -1:
            return None

        if not include_start:
            start_index += len(start_phrase_lower)

        if line_mode == "До конца абзаца":
            end_pos = self._get_paragraph_end(original_text, start_index)
            found_text = original_text[start_index:end_pos].strip()
            if use_exclude_end and exclude_end_patterns_lower:
                text_check = found_text.lower() if ignore_case else found_text
                if any(pat and text_check.endswith(pat) for pat in exclude_end_patterns_lower):
                    return None
            return found_text

        if line_mode == "До конца строки":
            end_pos = self._get_line_end(original_text, start_index)
            found_text = original_text[start_index:end_pos].strip()
            if use_exclude_end and exclude_end_patterns_lower:
                text_check = found_text.lower() if ignore_case else found_text
                if any(pat and text_check.endswith(pat) for pat in exclude_end_patterns_lower):
                    return None
            return found_text

        if line_mode == "Вся текущая строка":
            line_start = self._get_line_start(original_text, start_index)
            line_end = self._get_line_end(original_text, start_index)
            found_text = original_text[line_start:line_end].strip()
            if use_exclude_start and exclude_start_patterns_lower:
                text_check = found_text.lower() if ignore_case else found_text
                if any(pat and text_check.startswith(pat) for pat in exclude_start_patterns_lower):
                    return None
            if use_exclude_end and exclude_end_patterns_lower:
                text_check = found_text.lower() if ignore_case else found_text
                if any(pat and text_check.endswith(pat) for pat in exclude_end_patterns_lower):
                    return None
            return found_text

        if line_mode == "Следующая строка":
            if end_phrase and end_phrase != "[END_OF_TEXT]":
                end_index = search_text.find(end_phrase_lower, start_index)
                if end_index == -1:
                    return None
                anchor_pos = end_index + len(end_phrase_lower) if include_end else end_index
            else:
                anchor_pos = start_index
            next_line_start = self._get_line_end(original_text, anchor_pos) + 1
            if next_line_start >= len(original_text):
                return None
            next_line_end = self._get_line_end(original_text, next_line_start)
            found_text = original_text[next_line_start:next_line_end].strip()
            if use_exclude_end and exclude_end_patterns_lower:
                text_check = found_text.lower() if ignore_case else found_text
                if any(pat and text_check.endswith(pat) for pat in exclude_end_patterns_lower):
                    return None
            return found_text

        if not end_phrase or end_phrase == "[END_OF_TEXT]":
            found_text = original_text[start_index:].strip()
            if use_exclude_end and exclude_end_patterns_lower:
                text_check = found_text.lower() if ignore_case else found_text
                if any(pat and text_check.endswith(pat) for pat in exclude_end_patterns_lower):
                    return None
            return found_text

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
            if use_exclude_start and exclude_start_patterns_lower:
                text_check = found_text.lower() if ignore_case else found_text
                if any(pat and text_check.startswith(pat) for pat in exclude_start_patterns_lower):
                    continue
            if use_exclude_end and exclude_end_patterns_lower:
                text_check = found_text.lower() if ignore_case else found_text
                if any(pat and text_check.endswith(pat) for pat in exclude_end_patterns_lower):
                    continue
            return found_text
        return None

    def extract_inn(self, text_block):
        if not text_block:
            return None
        match = re.search(r'\b(\d{10}|\d{12})\b', text_block)
        return match.group(1) if match else None

    def extract_passport(self, text_block):
        if not text_block:
            return None
        match = re.search(r'\b(\d{4})[\s\-]?(\d{6})\b', text_block)
        return f"{match.group(1)} {match.group(2)}" if match else None

    def extract_postal_code(self, text_block):
        if not text_block:
            return None
        match = re.search(r'\b(\d{6})\b', text_block)
        return match.group(1) if match else None

    def extract_phone(self, text_block):
        if not text_block:
            return None
        pattern = re.compile(r'(\+7|8)?[\s\-\(]*(\d{3})[\s\-\)]*(\d{3})[\s\-]*(\d{2})[\s\-]*(\d{2})')
        match = pattern.search(text_block)
        if match:
            if match.group(1) == '8':
                country = '+7'
            elif match.group(1) == '+7':
                country = '+7'
            else:
                country = '+7'
            code = match.group(2)
            part1 = match.group(3)
            part2 = match.group(4)
            part3 = match.group(5)
            return f"{country}{code}{part1}{part2}{part3}"
        return None

    def extract_email(self, text_block):
        if not text_block:
            return None
        match = re.search(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+', text_block)
        return match.group(0) if match else None

    # =============================================================================
    # === НОВЫЙ МЕТОД: extract_fio с Natasha (исправленный API) + fallback ===
    # =============================================================================
    def extract_fio(self, text_block):
        """
        Извлекает ФИО из текстового блока.

        Алгоритм:
        1. Пробуем Natasha (NER + морфология + синтаксис + нормализация)
           — лучшая точность, нормализация падежей, фильтрация шума
        2. Fallback: регулярные выражения для стандартных форматов
        3. Fallback: паттерн "И.О. Фамилия" (инициалы перед фамилией)
        """
        if not text_block:
            return None

        # --- ШАГ 1: Natasha (исправленный API) ---
        if PDFDocument._natasha_initialized:
            try:
                natasha_result = self._extract_fio_natasha(text_block)
                if natasha_result:
                    return natasha_result
            except Exception as e:
                logging.warning(f"Natasha не справилась с ФИО: {e}")

        # --- ШАГ 2: Fallback регулярками ---
        # Стандартный формат: Фамилия И.О.
        pattern1 = re.compile(
            r'([А-ЯЁ][а-яё]+)\s+([А-ЯЁ])\.\s*([А-ЯЁ])\.',
            re.IGNORECASE
        )
        match = pattern1.search(text_block)
        if match:
            return f"{match.group(1)} {match.group(2)}.{match.group(3)}."

        # Стандартный формат: Фамилия Имя Отчество
        pattern2 = re.compile(
            r'\b([А-ЯЁ][а-яё]+)\s+([А-ЯЁ][а-яё]+)\s+([А-ЯЁ][а-яё]+)\b'
        )
        match = pattern2.search(text_block)
        if match:
            return f"{match.group(1)} {match.group(2)} {match.group(3)}"

        # --- ШАГ 3: Нестандартный формат "И.О. Фамилия" или "И. Фамилия" ---
        pattern3 = re.compile(
            r'([А-ЯЁ])\.\s*([А-ЯЁ]?)\.?\s*([А-ЯЁ][а-яё]+)'
        )
        match = pattern3.search(text_block)
        if match:
            last_name = match.group(3)
            first_initial = match.group(1)
            middle_initial = match.group(2) if match.group(2) else ""
            if middle_initial:
                return f"{last_name} {first_initial}.{middle_initial}."
            else:
                return f"{last_name} {first_initial}."

        # --- ШАГ 4: Только инициалы (М.С.) ---
        pattern4 = re.compile(r'\b([А-ЯЁ])\.\s*([А-ЯЁ])\.\b')
        match = pattern4.search(text_block)
        if match:
            return f"{match.group(1)}.{match.group(2)}."

        return None

    def _extract_fio_natasha(self, text_block):
        """
        Внутренний метод: пытается извлечь полное ФИО с помощью Natasha.
        Возвращает нормализованную строку из трёх компонентов или None.
        """
        doc = Doc(text_block)
        doc.segment(PDFDocument._segmenter)
        doc.tag_ner(PDFDocument._ner_tagger)
        doc.tag_morph(PDFDocument._morph_tagger)
        doc.parse_syntax(PDFDocument._syntax_parser)

        for span in doc.spans:
            if span.type != PER:
                continue
            # Нормализация
            try:
                span.normalize(PDFDocument._morph_vocab)
            except Exception:
                pass
            # Извлечение фактов (фамилия, имя, отчество)
            try:
                span.extract_fact(PDFDocument._names_extractor)
            except Exception:
                pass

            fact = getattr(span, 'fact', None)
            if not fact:
                continue

            fact_dict = fact.as_dict if hasattr(fact, 'as_dict') else {}
            last = fact_dict.get('last')
            first = fact_dict.get('first')
            middle = fact_dict.get('middle')

            # Требуем наличия всех трёх компонентов
            if last and first and middle:
                # Нормализуем через pymorphy3 для устранения остатков косвенных падежей
                parts = [
                    self._normalize_to_nominative(last),
                    self._normalize_to_nominative(first),
                    self._normalize_to_nominative(middle)
                ]
                return ' '.join(parts)

        return None

    def extract_address(self, text_block):
        if not text_block:
            return None

        address_pattern = re.compile(
            r'((?:г|с|п|д|к|мкр|ул|пр|пр-т|пер|наб|б-р|ш|туп|лин|алл|пл|кв|оф|эт|под|строен|корп|сооруж|вл|зем|уч)\.?[\s\.,]*[^,;]+[,;]?[\s]*){2,}',
            re.IGNORECASE
        )
        match = address_pattern.search(text_block)
        if match:
            return match.group(0).strip(' ,;')

        return None

    def search_text_with_params(self, search_pattern):
        """Backward-compatible обёртка — только значение."""
        result = self.search_with_location(search_pattern)
        return result['value'] if result else None

    def search_with_location(self, search_pattern, doc_types: list = None,
                             doc_start_pages: dict = None):
        scope = getattr(search_pattern, 'scope', 'whole')
        # Backward-compat: если заданы regions, но scope=whole — трактуем как region
        if scope == 'whole' and getattr(search_pattern, 'regions', None):
            scope = 'region'

        if scope == 'region':
            if not getattr(search_pattern, 'regions', None):
                return None
            if getattr(self, '_ocr_pages', None):
                result = self._search_in_regions(
                    search_pattern, doc_types, doc_start_pages)
                if result:
                    return result
                if getattr(search_pattern, 'use_region_only', True):
                    return None

            # документ + области
        if scope == 'document_region' and doc_types:
            if not getattr(search_pattern, 'regions', None):
                # ищем внутри сегмента документа без областей
                return self._search_in_document(search_pattern, doc_types)
            return self._search_in_document_regions(search_pattern, doc_types, doc_start_pages)

        if scope == 'document' and doc_types:
            result = self._search_in_document(search_pattern, doc_types)
            if result:
                return result
            # fallback на полный текст? По умолчанию — нет, чтобы не путать
            return None

        # scope == 'whole' или fallback
        found_text = self.find_text_between_words(
            search_pattern.start_phrase, search_pattern.end_phrase,
            search_pattern.include_start, search_pattern.include_end,
            search_pattern.ignore_case,
            search_pattern.exclude_end_patterns, search_pattern.use_exclude_end,
            exclude_start_patterns=search_pattern.exclude_start_patterns,
            use_exclude_start=search_pattern.use_exclude_start,
            line_mode=getattr(search_pattern, 'line_mode', 'Между фразами'),
        )
        if not found_text:
            return None
        value = self._apply_text_type(found_text, search_pattern.text_type)
        if not value:
            return None
        loc = self._locate_full_text(value) or self._locate_full_text(found_text)
        if loc:
            return {'value': value, 'page': loc[0], 'bbox': loc[1], 'source': 'whole'}
        return {'value': value, 'page': None, 'bbox': None, 'source': 'whole'}

    def _bbox_from_filtered(self, lines, needle, page_w, page_h):
        """bbox нормализованный (0–1) от строк, содержащих needle. Или None."""
        if not lines:
            return None
        needle_norm = ' '.join(needle.split()).lower()
        if not needle_norm:
            return None
        matched = []
        for l in lines:
            line_norm = ' '.join(l.text.split()).lower()
            if needle_norm in line_norm or line_norm in needle_norm:
                matched.append(l)
            elif len(needle_norm) > 10 and needle_norm[:10] in line_norm:
                matched.append(l)
        if not matched:
            matched = lines
        px0 = min(l.x for l in matched)
        px1 = max(l.x + (getattr(l, 'w', 0) or l.h * 4) for l in matched)
        py0 = min(l.y - l.h / 2 for l in matched)
        py1 = max(l.y + l.h / 2 for l in matched)
        return (
            max(0.0, px0 / page_w), max(0.0, py0 / page_h),
            min(1.0, px1 / page_w), min(1.0, py1 / page_h),
        )

    def _locate_full_text(self, found_text):
        """Ищет фрагмент в OCRLine по всем страницам. Возвращает (page, bbox_norm)."""
        if not hasattr(self, '_ocr_pages') or not self._ocr_pages:
            return None
        needle = ' '.join(found_text.split()).lower()
        if not needle:
            return None
        variants = [needle]
        first_line = needle.split('\n')[0].strip()
        if first_line and first_line != needle:
            variants.append(first_line)
        if len(needle) > 20:
            variants.append(needle[:20])

        for page in self._ocr_pages:
            pw = page.width or 1.0
            ph = page.height or 1.0
            for line in page.lines:
                line_norm = ' '.join(line.text.split()).lower()
                for v in variants:
                    if v in line_norm:
                        x1 = line.x + (getattr(line, 'w', 0) or line.h * 4)
                        return (page.page_num, (
                            max(0.0, line.x / pw),
                            max(0.0, (line.y - line.h / 2) / ph),
                            min(1.0, x1 / pw),
                            min(1.0, (line.y + line.h / 2) / ph),
                        ))
        return None

    def _apply_text_type(self, found_text, text_type):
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
            return self.extract_fio(found_text)
        if text_type == "Адрес":
            return self.extract_address(found_text)
        if text_type == "ИНН":
            return self.extract_inn(found_text)
        if text_type == "Паспорт":
            return self.extract_passport(found_text)
        if text_type == "Почтовый индекс":
            return self.extract_postal_code(found_text)
        if text_type == "Телефон":
            return self.extract_phone(found_text)
        if text_type == "Email":
            return self.extract_email(found_text)
        return found_text

    def search_in_extracted_text(self, extracted_text, search_pattern):
        if not extracted_text:
            return None
        original_text = self.text
        self.text = extracted_text
        result = self.search_text_with_params(search_pattern)
        self.text = original_text
        return result

    def _lines_in_region(self, page, px0, py0, px1, py1):
        """Строки OCR, центр которых лежит внутри региона (жёстко, без раздувания)."""
        out = []
        for l in page.lines:
            if not (l.text and l.text.strip()):
                continue
            w = getattr(l, 'w', 0) or max(l.h * 4, 1.0)
            cx = l.x + w * 0.5
            cy = l.y
            # центр строки обязан быть внутри бокса; крошечный допуск только на OCR-шум
            if (px0 - 2) <= cx <= (px1 + 2) and (py0 - 2) <= cy <= (py1 + 2):
                out.append(l)
        return out

    def _extract_from_region_text(self, pattern, filtered_lines, region_text,
                                  px0=0.0, py0=0.0, px1=1.0, py1=1.0):
        use_phrases = getattr(pattern, 'use_phrases_in_region', False)

        if not use_phrases or (not pattern.start_phrase and not pattern.end_phrase):
            if not filtered_lines:
                return ""
            rcx, rcy = (px0 + px1) / 2, (py0 + py1) / 2

            def dist(l):
                w = getattr(l, 'w', 0) or max(l.h * 4, 1.0)
                return abs((l.x + w * 0.5) - rcx) + abs(l.y - rcy)

            if pattern.text_type != "Всё":
                # по каждой строке отдельно + ближайшая к центру
                best, best_d = None, float('inf')
                for l in filtered_lines:
                    v = self._apply_text_type(l.text, pattern.text_type)
                    if v:
                        d = dist(l)
                        if d < best_d:
                            best, best_d = v, d
                return best or ""
            return (min(filtered_lines, key=dist).text or "").strip()

        # fallback — текущая логика (фразы внутри региона)
        old = self.text
        self.text = region_text
        try:
            return self.find_text_between_words(
                pattern.start_phrase, pattern.end_phrase,
                pattern.include_start, pattern.include_end, pattern.ignore_case,
                pattern.exclude_end_patterns or [], pattern.use_exclude_end,
                exclude_start_patterns=pattern.exclude_start_patterns or [],
                use_exclude_start=pattern.use_exclude_start,
                line_mode=getattr(pattern, 'line_mode', 'Между фразами'))
        finally:
            self.text = old

    def _search_in_regions(self, pattern, doc_types=None, doc_start_pages=None):
        pages = getattr(self, '_ocr_pages', None)
        if not pages:
            return None

        doc_start = 1
        if doc_start_pages and pattern.doc_type_name:
            doc_start = doc_start_pages.get(pattern.doc_type_name, 1)
        elif doc_start_pages:
            doc_start = next(iter(doc_start_pages.values()), 1)

        for region in sorted(pattern.regions or [],
                             key=lambda r: -getattr(r, 'weight', 100)):
            rel_page = int(getattr(region, 'page', 1))
            target_page = doc_start + (rel_page - 1)  # ← сдвиг
            if not (1 <= target_page <= len(pages)):
                continue

            page = pages[target_page - 1]
            pw = page.width or 1.0
            ph = page.height or 1.0
            px0 = getattr(region, 'x0', 0.0) * pw
            py0 = getattr(region, 'y0', 0.0) * ph
            px1 = getattr(region, 'x1', 1.0) * pw
            py1 = getattr(region, 'y1', 1.0) * ph

            filtered = [
                l for l in page.lines
                if (l.x <= px1 + 5
                    and l.x + (getattr(l, 'w', 0) or l.h * 4) >= px0 - 5
                    and l.y - l.h / 2 <= py1 + 5
                    and l.y + l.h / 2 >= py0 - 5)
            ]
            if not filtered:
                continue
            region_text = "\n".join(l.text for l in filtered)
            found_text = self._extract_from_region_text(
                pattern, filtered, region_text, px0, py0, px1, py1)
            # if not filtered:
            #     continue
            # region_text = "\n".join(l.text for l in filtered)
            # found_text = self._extract_from_region_text(pattern, filtered, region_text)

            if found_text:
                value = self._apply_text_type(found_text, pattern.text_type)
                if value:
                    bbox_norm = self._bbox_from_filtered(filtered, found_text, pw, ph)
                    return {
                        'value': value,
                        'page': target_page,  # было int(getattr(region, 'page', 1))
                        'bbox': bbox_norm,
                        'source': 'region',
                        'region_weight': int(getattr(region, 'weight', 100)),
                    }
        return None

    def find_document_segments(self, doc_types: list) -> dict:
        """Возвращает {doc_type_name: [(start_idx, end_idx), ...]} —
        границы сегментов в тексте с учётом page_span_mode документа."""
        if not doc_types or not self.text:
            return {}

        text_lower = self.text.lower()
        page_offsets = getattr(self, '_page_offsets', None)

        # 1) все маркеры всех типов с позициями
        boundaries = []  # [(pos, doc_type_name, doc_type_obj)]
        for dt in doc_types:
            pats = dt.variables.get(dt.anchor_variable, [])
            if not pats or not pats[0].start_phrase:
                continue
            ml = pats[0].start_phrase.lower()
            pos = text_lower.find(ml)
            while pos >= 0:
                boundaries.append((pos, dt.name, dt))
                pos = text_lower.find(ml, pos + 1)

        boundaries.sort(key=lambda x: x[0])

        # 2) для каждого маркера — вычисляем конец сегмента
        segments: dict = {}
        for i, (start_pos, name, dt) in enumerate(boundaries):
            end = self._compute_segment_end(start_pos, dt, boundaries, i, page_offsets)
            segments.setdefault(name, []).append((start_pos, end))
        return segments

    def _search_in_document(self, pattern, doc_types: list):
        """Ищет pattern только в сегментах документа pattern.doc_type_name."""
        segments = self.find_document_segments(doc_types)
        ranges = segments.get(pattern.doc_type_name, [])
        if not ranges:
            return None
        for (start, end) in ranges:
            segment_text = self.text[start:end]
            old_text = self.text
            self.text = segment_text
            try:
                found = self.find_text_between_words(
                    pattern.start_phrase, pattern.end_phrase,
                    pattern.include_start, pattern.include_end,
                    pattern.ignore_case,
                    pattern.exclude_end_patterns or [],
                    pattern.use_exclude_end,
                    exclude_start_patterns=pattern.exclude_start_patterns or [],
                    use_exclude_start=pattern.use_exclude_start,
                    line_mode=getattr(pattern, 'line_mode', 'Между фразами'),
                )
            finally:
                self.text = old_text
            if found:
                value = self._apply_text_type(found, pattern.text_type)
                if value:
                    # Попробуем локализовать через OCR строки в этом сегменте
                    loc = self._locate_full_text(value) if hasattr(self, '_ocr_pages') else None
                    return {
                        'value': value,
                        'page': loc[0] if loc else None,
                        'bbox': loc[1] if loc else None,
                        'source': 'document',
                    }
        return None

    def _search_in_document_regions(self, pattern, doc_types: list, doc_start_pages: dict = None):
        """Ищет pattern в областях, страницы которых сдвинуты относительно начала документа."""
        segments = self.find_document_segments(doc_types)
        ranges = segments.get(pattern.doc_type_name, [])
        if not ranges:
            return None
        #
        # scope = getattr(search_pattern, 'scope', 'whole')
        #
        # if scope == 'document_region' and doc_types:
        #     if not getattr(search_pattern, 'regions', None):
        #         return None  # было: _search_in_document без областей
        #     return self._search_in_document_regions(...)

        pages = getattr(self, '_ocr_pages', None)
        page_offsets = getattr(self, '_page_offsets', [])
        if not pages or not page_offsets:
            return None

        # Определяем опорную страницу (где нарисованы регионы)
        # marker_page_ref = 1
        # for dt in doc_types or []:
        #     if dt.name == pattern.doc_type_name and dt.marker_regions:
        #         marker_page_ref = int(getattr(dt.marker_regions[0], 'page', 1))
        #         break

        # Определяем реальную стартовую страницу документа
        doc_start_page = 1
        if doc_start_pages and pattern.doc_type_name in doc_start_pages:
            doc_start_page = doc_start_pages[pattern.doc_type_name]
        else:
            # Fallback: берем первую страницу из найденных сегментов
            def page_of(pos):
                for k, (p_start, p_end) in enumerate(page_offsets):
                    if p_start <= pos <= p_end:
                        return k + 1
                return 1

            doc_start_page = page_of(ranges[0][0])

        sorted_regions = sorted(
            pattern.regions or [],
            key=lambda r: -getattr(r, 'weight', 100),
        )

        for region in sorted_regions:
            rel_page = int(getattr(region, 'page', 1))

            target_page = doc_start_page + (rel_page - 1)  # Всегда сдвигаем от реального начала
            if not (1 <= target_page <= len(pages)):
                continue

            page = pages[target_page - 1]
            pw = page.width or 1.0
            ph = page.height or 1.0

            px0 = getattr(region, 'x0', 0.0) * pw
            py0 = getattr(region, 'y0', 0.0) * ph
            px1 = getattr(region, 'x1', 1.0) * pw
            py1 = getattr(region, 'y1', 1.0) * ph

            # ✅ проверка ПЕРЕСЕЧЕНИЯ, а не вхождения точки
            filtered = [
                l for l in page.lines
                if (l.x <= px1 + 5
                    and l.x + (getattr(l, 'w', 0) or l.h * 4) >= px0 - 5
                    and l.y - l.h / 2 <= py1 + 5
                    and l.y + l.h / 2 >= py0 - 5)
            ]

            if not filtered:
                continue
            region_text = "\n".join(l.text for l in filtered)
            found_text = self._extract_from_region_text(
                pattern, filtered, region_text, px0, py0, px1, py1)

            if found_text:
                value = self._apply_text_type(found_text, pattern.text_type)
                if value:
                    bbox_norm = self._bbox_from_filtered(filtered, found_text, pw, ph)
                    return {
                        'value': value,
                        'page': target_page,
                        'bbox': bbox_norm,
                        'source': 'document_region',
                        'region_weight': int(getattr(region, 'weight', 100)),
                    }
        return None

    def extract_data_with_patterns(self, search_patterns):
        extracted_data = []
        for pattern in search_patterns:
            try:
                found_text = self.search_text_with_params(pattern)
                extracted_data.append(found_text or "")
            except Exception as e:
                logging.error(f"Ошибка парсинга: {str(e)}")
                extracted_data.append(f"Ошибка парсинга: {str(e)}")
        return extracted_data

    @classmethod
    def from_text(cls, text: str) -> "PDFDocument":
        """Создаёт экземпляр с готовым текстом (без файла). Нужно для редактора шаблонов."""
        obj = cls.__new__(cls)
        obj.file_path = "<preloaded>"
        obj.text = obj._preprocess_text(text)
        obj.ocr_results = []
        obj.extractor = None
        PDFDocument._init_natasha()
        return obj

    @classmethod
    def from_ocr_pages(cls, pages):
        obj = cls.__new__(cls)
        obj.file_path = "<preloaded>"
        obj.ocr_results = list(pages)
        obj._ocr_pages = list(pages)
        obj.extractor = None
        texts = [obj._preprocess_text(p.text) for p in obj._ocr_pages]
        obj.text = cls.PAGE_SEP.join(texts)
        obj._page_offsets, pos = [], 0
        for t in texts:
            obj._page_offsets.append((pos, pos + len(t)))
            pos += len(t) + len(cls.PAGE_SEP)
        PDFDocument._init_natasha()
        return obj

    def _compute_segment_end(self, start_pos, doc_type, boundaries, idx, page_offsets):
        """Конец сегмента документа, начиная с start_pos.
        Учитывает page_span_mode и «обрезается» следующим маркером любого типа."""
        mode = getattr(doc_type, 'page_span_mode', 'until_next')
        count = getattr(doc_type, 'page_span_count', 1) or 1

        # ближайший следующий маркер любого типа
        next_boundary_pos = None
        for j in range(idx + 1, len(boundaries)):
            if boundaries[j][0] > start_pos:
                next_boundary_pos = boundaries[j][0]
                break
        default_end = (next_boundary_pos
                       if next_boundary_pos is not None else len(self.text))

        if mode == 'until_next' or not page_offsets:
            return default_end

        # находим страницу, где начинается маркер
        page_idx = None
        for k, (p_start, p_end) in enumerate(page_offsets):
            if p_start <= start_pos <= p_end:
                page_idx = k
                break
        if page_idx is None:
            return default_end

        if mode == 'end_of_page':
            hard_end = page_offsets[page_idx][1]
        elif mode == 'page_count':
            target_page = min(page_idx + count - 1, len(page_offsets) - 1)
            hard_end = page_offsets[target_page][1]
        else:
            hard_end = default_end

        # обрезаем следующим маркером, если он встретился раньше
        return min(hard_end, default_end)

    def append_page(self, page):
        """Дешевле, чем пересоздавать документ через from_ocr_pages."""
        if not hasattr(self, '_ocr_pages'):
            self._ocr_pages = []
            self._page_offsets = []
            self.text = ""
        self._ocr_pages.append(page)
        t = self._preprocess_text(page.text)
        if self._page_offsets:
            prev_end = self._page_offsets[-1][1]
            start = prev_end + len(self.PAGE_SEP)
            self.text = self.text + self.PAGE_SEP + t
        else:
            start = 0
            self.text = t
        self._page_offsets.append((start, start + len(t)))

