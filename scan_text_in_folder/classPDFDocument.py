# -*- coding: utf-8 -*-
import threading
import fitz
import re
import pymorphy3
from dateutil.parser import parse as parse_date
import logging
from PIL import Image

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
    _init_lock = threading.Lock()

    @classmethod
    def _init_natasha(cls):
        """Ленивая инициализация моделей Natasha (актуальный API)."""
        if cls._natasha_initialized:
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
            cls._natasha_initialized = False

    def __init__(self, file_path):
        self.file_path = file_path
        self.text = self._load_text()
        self.ocr_results = []
        self.extractor = None
        # Инициализируем Natasha при создании первого документа
        PDFDocument._init_natasha()

    def _load_text(self):
        try:
            with fitz.open(self.file_path) as doc:
                text = ""
                for page in doc.pages():
                    page_text = page.get_text()
                    if page_text.strip():
                        text += page_text + "\n"

                if text.strip():
                    return self._preprocess_text(text)
        except Exception as e:
            logging.warning(f"Не удалось извлечь текстовый слой: {e}")

        try:
            from OCR_processor_v5 import LayoutPreservingOCR, StructuredTextExtractor

            ocr = LayoutPreservingOCR(dpi=300)

            if self.file_path.lower().endswith('.pdf'):
                from OCR_processor_v5 import PDFBatchProcessor
                processor = PDFBatchProcessor(ocr)
                self.ocr_results = processor.process_pdf(self.file_path)
            else:
                img = Image.open(self.file_path)
                self.ocr_results = ocr.process_scan(img, split_pages=True)

            self.extractor = StructuredTextExtractor(self.ocr_results)

            full_text = '\n'.join(r['full_text'] for r in self.ocr_results)
            return self._preprocess_text(full_text)

        except ImportError:
            logging.error("OCR_processor_v5 не найден.")
            return f"Ошибка: OCR модуль не доступен"
        except Exception as e:
            logging.error(f"Ошибка OCR: {e}")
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

    def extract_fio(self, text_block):
        """
        Извлекает ФИО **только** в виде трёх полных слов (Фамилия Имя Отчество).
        Если полное ФИО не найдено – возвращает None.
        """
        if not text_block:
            return None

        # --- Шаг 1: Natasha (основной и самый точный) ---
        if PDFDocument._natasha_initialized:
            try:
                natasha_result = self._extract_fio_natasha(text_block)
                if natasha_result:
                    # Дополнительная проверка, что слов ровно 3 и все они есть
                    parts = natasha_result.split()
                    if len(parts) == 3 and all(
                        self._is_name_part(p) for p in parts
                    ):
                        return natasha_result
            except Exception as e:
                logging.warning(f"Natasha не справилась с ФИО: {e}")

        # --- Шаг 2: Резервный regex с обязательной проверкой через pymorphy3 ---
        # Ищем три слова с заглавной буквы (только кириллица, возможен дефис)
        pattern_full = re.compile(
            r'\b([А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?)\s+'
            r'([А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?)\s+'
            r'([А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?)\b'
        )
        for match in pattern_full.finditer(text_block):
            candidate = f"{match.group(1)} {match.group(2)} {match.group(3)}"
            parts = candidate.split()
            # Проверяем, что каждое слово морфологически является именем/фамилией/отчеством
            if len(parts) == 3 and all(self._is_name_part(p) for p in parts):
                # Нормализуем падежи через pymorphy3
                normalized = [self._normalize_to_nominative(p) for p in parts]
                return ' '.join(normalized)

        # Если ничего не подошло
        return None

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
            r'((?:г|с|п|д|к|мкр|ул|пр|пр-т|пер|наб|б-р|ш|туп|лин|алл|пл|наб|д|к|кв|оф|эт|под|строен|корп|сооруж|вл|зем|уч)\.?[\s\.,]*[^,;]+[,;]?[\s]*){2,}',
            re.IGNORECASE
        )
        match = address_pattern.search(text_block)
        if match:
            return match.group(0).strip(' ,;')

        return None

    def search_text_with_params(self, search_pattern):
        found_text = self.find_text_between_words(
            search_pattern.start_phrase,
            search_pattern.end_phrase,
            search_pattern.include_start,
            search_pattern.include_end,
            search_pattern.ignore_case,
            search_pattern.exclude_end_patterns,
            search_pattern.use_exclude_end,
            exclude_start_patterns=search_pattern.exclude_start_patterns,
            use_exclude_start=search_pattern.use_exclude_start,
            line_mode=getattr(search_pattern, 'line_mode', 'Между фразами')
        )
        if not found_text:
            return None

        text_type = search_pattern.text_type

        if text_type == "Всё":
            return found_text

        elif text_type == "Только цифры и знаки":
            return re.sub(r'[^\d.,-]', '', found_text)

        elif text_type == "Только буквы и знаки":
            return re.sub(r'[^a-zA-Zа-яёЁА-Я\s-]', '', found_text)

        elif text_type == "Дата":
            try:
                parsed = parse_date(found_text, dayfirst=True, fuzzy=True)
                return parsed.strftime('%d.%m.%Y')
            except ValueError:
                logging.warning(f"Не удалось распарсить дату: {found_text}")
                return "Неверный формат даты"

        elif text_type == "ФИО":
            return self.extract_fio(found_text)

        elif text_type == "Адрес":
            return self.extract_address(found_text)

        elif text_type == "ИНН":
            return self.extract_inn(found_text)

        elif text_type == "Паспорт":
            return self.extract_passport(found_text)

        elif text_type == "Почтовый индекс":
            return self.extract_postal_code(found_text)

        elif text_type == "Телефон":
            return self.extract_phone(found_text)

        elif text_type == "Email":
            return self.extract_email(found_text)

        else:
            return found_text

    def search_in_extracted_text(self, extracted_text, search_pattern):
        if not extracted_text:
            return None
        original_text = self.text
        self.text = extracted_text
        result = self.search_text_with_params(search_pattern)
        self.text = original_text
        return result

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