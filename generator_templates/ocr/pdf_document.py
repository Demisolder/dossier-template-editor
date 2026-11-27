# ocr/pdf_document.py — тонкий класс-держатель текста и OCR-страниц.
"""PDFDocument хранит только:
  • self.text       — общий текст (страницы через PAGE_SEP);
  • self._ocr_pages — список OCRPage (для подсветки и регионов);
  • self._page_offsets — диапазоны страниц в self.text.

Все алгоритмы поиска живут в generator_templates.search.*,
Natasha инициализируется лениво в search.field_extractors.
"""
import fitz
import re
import logging

from generator_templates.ocr import UnifiedOCR

_OCR = UnifiedOCR(
    dpi=300,
    use_easyocr=True,
    preprocess=True,
    remove_grid=False,
    cache_dir=".ocr_cache",
)


class PDFDocument:
    PAGE_SEP = "\n\f\n"

    def __init__(self, file_path):
        self.file_path = file_path
        self.text = self._load_text()
        self.ocr_results = []
        self.extractor = None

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

        # 2) OCR через единый пайплайн (кэш общий с редактором шаблонов)
        try:
            return self._preprocess_text(_OCR.extract_text(self.file_path))
        except Exception as e:
            logging.error(f"OCR: {e}")
            return f"Ошибка при обработке файла: {e}"

    def _preprocess_text(self, text):
        lines = text.splitlines()
        cleaned_lines = [re.sub(r'\s+', ' ', line).strip() for line in lines]
        return '\n'.join(cleaned_lines)

    # ─── публичный API: обёртки над search/* ───
    def search_with_location(self, pattern, doc_types=None, doc_start_pages=None,
                             parent_raw=None, parent_location=None):
        from generator_templates.search.dispatcher import search_with_location
        return search_with_location(self, pattern, doc_types, doc_start_pages,
                                    parent_raw=parent_raw, parent_location=parent_location,)

    def search_text_with_params(self, pattern):
        r = self.search_with_location(pattern)
        return r['value'] if r else None

    def find_text_between_words(self, *args, **kwargs):
        from generator_templates.search.text_search import find_text_between_words
        return find_text_between_words(self.text, *args, **kwargs)

    def _apply_text_type(self, t, tt):
        from generator_templates.search.field_extractors import apply_text_type
        return apply_text_type(t, tt)

    # ─── конструкторы ───
    @classmethod
    def from_text(cls, text: str) -> "PDFDocument":
        """Готовый текст без файла (для редактора шаблонов)."""
        obj = cls.__new__(cls)
        obj.file_path = "<preloaded>"
        obj.text = obj._preprocess_text(text)
        obj.ocr_results = []
        obj.extractor = None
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
        return obj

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

    def extract_data_with_patterns(self, search_patterns):
        extracted_data = []
        for pattern in search_patterns:
            try:
                found_text = self.search_text_with_params(pattern)
                extracted_data.append(found_text or "")
            except Exception as e:
                logging.error(f"Ошибка парсинга: {e}")
                extracted_data.append(f"Ошибка парсинга: {e}")
        return extracted_data