# editor_state.py


from generator_templates.core.bank_template import BankTemplate, TemplateLibrary
from generator_templates.core.document_type import DocumentTypeTemplate, DocumentTypeLibrary
from generator_templates.core.dossier import Dossier
from generator_templates.ocr.ocr_unified import UnifiedOCR
from generator_templates.ocr.pdf_document import PDFDocument
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image

BANK_DIR = "templates"
DOC_DIR = "doc_types"


class EditorState:
    """Общее состояние всех вкладок редактора."""

    def __init__(self):
        self.bank_library = TemplateLibrary(BANK_DIR)
        self.doc_library = DocumentTypeLibrary(DOC_DIR)

        self.current_bank: BankTemplate = BankTemplate()
        self.current_doc: DocumentTypeTemplate | None = None
        self.current_var: str | None = None
        self.current_idx: int | None = None

        self.dossiers: list[Dossier] = []
        self.current_dossier: Dossier | None = None
        self.current_file: str | None = None

        self.text_cache: dict[str, str] = {}
        self.pages_cache: dict[str, list] = {}
        self.img_cache: dict[str, "Image.Image"] = {}
        self.report_cache: dict[str, str] = {}
        self.expected_values: dict[tuple, str] = {}
        self._page_cache: dict[tuple[str, int], "OCRPage | None"] = {}
        self.last_doc_start_pages: dict = {}

        self.ocr = UnifiedOCR(
            dpi=300, use_easyocr=True, preprocess=True,
            remove_grid=False, cache_dir=".ocr_cache",
        )

        self.current_pattern_owner: tuple[str, str | None, int] | None = None
        # (var_name, doc_type_name|None, pattern_idx)
        # doc_type_name=None → банковская переменная

    # ---------- helpers ----------
    def get_doc_types_for_bank(self) -> list[DocumentTypeTemplate]:
        """Возвращает объекты DocumentTypeTemplate для текущего банка."""
        result = []
        for name in self.current_bank.doc_type_names:
            dt = self.doc_library.get_by_name(name)
            if dt:
                result.append(dt)
        return result

    def get_all_variables(self) -> list[tuple]:
        """Список (var_name, doc_type_name|None, pattern_idx) для всех переменных."""
        items = []
        # банковские
        for var in self.current_bank.variables:
            for i in range(len(self.current_bank.variables[var])):
                items.append((var, None, i))
        # по документам
        for dt in self.get_doc_types_for_bank():
            for var in dt.variables:
                for i in range(len(dt.variables[var])):
                    items.append((var, dt.name, i))
        return items

    def resolve_pattern(self, var: str, doc_type_name: str | None,
                        idx: int):
        """Возвращает SearchPattern по тройке (var, doc_type_name, idx)."""
        if doc_type_name:
            dt = self.doc_library.get_by_name(doc_type_name)
            if not dt:
                return None
            pats = dt.variables.get(var, [])
        else:
            pats = self.current_bank.variables.get(var, [])
        if 0 <= idx < len(pats):
            return pats[idx]
        return None

    # ---------- caches ----------
    def get_pages_for_file(self, path: str) -> list:
        if path in self.pages_cache:
            return self.pages_cache[path]
        pages = self.ocr.extract(path)
        self.pages_cache[path] = pages
        self.text_cache[path] = "\n".join(p.text for p in pages)
        return pages

    def invalidate_ocr_cache(self):
        self.ocr.invalidate_cache()
        self.text_cache.clear()
        self.pages_cache.clear()
        self._page_cache.clear()
        self.img_cache.clear()
        self.report_cache.clear()

    def get_page(self, path: str, page_num: int):
        key = (path, int(page_num))
        if key in self._page_cache:
            return self._page_cache[key]
        page = self.ocr.extract_page(path, key[1])
        self._page_cache[key] = page
        return page

    def get_page_count(self, path: str) -> int:
        return self.ocr._page_count(path)

    def clear_page_cache_for(self, path: str):
        """Очищает все кэши для конкретного файла."""
        for k in [k for k in self._page_cache if k[0] == path]:
            del self._page_cache[k]
        self.text_cache.pop(path, None)
        self.pages_cache.pop(path, None)
        for k in list(self.img_cache.keys()):
            if path in k:
                del self.img_cache[k]

    def _detect_doc_types_by_pages(self, pages, bank, declared):
        result, doc_start_pages = [], {}
        for name in bank.doc_type_names:
            dt = self.doc_library.get_by_name(name)
            if not dt or not dt.anchor_variable:
                continue
            anchor = (dt.variables.get(dt.anchor_variable) or [None])[0]
            if not anchor or not anchor.start_phrase:
                continue
            needle = anchor.start_phrase.lower()
            for page in pages:
                if needle in page.text.lower():
                    result.append(dt)
                    doc_start_pages[dt.name] = page.page_num
                    break
        return result, doc_start_pages  # ← без fallback

    def parse_dossier(self, path: str, forced_bank=None):


        pages = []
        found = {}
        detected_bank = forced_bank
        detected_types = None
        doc_start_pages = {}
        needed = {}
        scanned = 0

        try:
            total = self.get_page_count(path)
        except Exception:
            return found, None, [], 0, 0

        if forced_bank:
            declared = [self.doc_library.get_by_name(n) for n in forced_bank.doc_type_names]
            detected_types = [dt for dt in declared if dt]
            for var, pats in forced_bank.variables.items():
                for i, p in enumerate(pats):
                    needed[(var, None, i)] = p
            for dt in detected_types:
                for var, pats in dt.variables.items():
                    for i, p in enumerate(pats):
                        needed[(var, dt.name, i)] = p

        for page_num in range(1, total + 1):
            page = self.get_page(path, page_num)
            if page is None:
                continue
            pages.append(page)
            scanned = page_num

            # 1. Определение банка
            if detected_bank is None:
                text = "\n".join(p.text for p in pages)
                detected_bank = self.bank_library.detect_bank(text)
                if not detected_bank:
                    continue

            # 2. Определение типов (вызывается на каждой новой странице, пока не найдены все)
            if detected_types is None or len(detected_types) < len(detected_bank.doc_type_names):
                declared = [self.doc_library.get_by_name(n) for n in detected_bank.doc_type_names]
                declared = [dt for dt in declared if dt]

                new_types, new_pages = self._detect_doc_types_by_pages(pages, detected_bank, declared)
                doc_start_pages.update(new_pages)
                detected_types = new_types

                # Добавляем паттерны для новых найденных типов
                for dt in detected_types:
                    for var, pats in dt.variables.items():
                        for i, p in enumerate(pats):
                            if (var, dt.name, i) not in needed:
                                needed[(var, dt.name, i)] = p

            # 3. Поиск переменных
            if needed and len(found) < len(needed):
                doc = PDFDocument.from_ocr_pages(pages)
                for key in list(needed):
                    if key in found:
                        continue
                    # Передаем doc_start_pages для правильного смещения!
                    r = doc.search_with_location(needed[key], detected_types, doc_start_pages)
                    if r:
                        found[key] = (page_num, r)

            # 4. Умный ранний выход
            # Выходим, только если все документы, которые мы ЖДАЛИ, найдены,
            # и все их переменные извлечены.
            if detected_bank is not None and needed and len(found) == len(needed):
                # Проверяем, что мы просканировали хотя бы до конца последнего найденного документа
                max_doc_page = max(doc_start_pages.values()) if doc_start_pages else 0
                if scanned >= max_doc_page:
                    break

        self.last_doc_start_pages = dict(doc_start_pages)
        return found, detected_bank, detected_types, scanned, total

