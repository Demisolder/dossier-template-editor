from typing import List, Dict, Any
from pathlib import Path

import fitz
from generator_templates.ocr.ocr_unified import UnifiedOCR, OCRPage
from mvp.text_scaners.read_text import TextReader


class ReadDocument:
    def __init__(self):
        self.text_reader = TextReader()
        self.ocr = UnifiedOCR()

    def try_read_doc(self, path: Path) -> Dict[str, Any]:
        """
        Читает документ и возвращает единый словарь с найденными данными.
        """
        result = {
            "файл": path.name,
            "путь": str(path),
            "банк": None,
            "номер_договора": None,
            "телефон": [],
            "email": [],
        }

        count_pages = self.__get_count_pages(str(path))

        for num_page in range(1, count_pages + 1):
            page = self.ocr.extract_page(str(path), num_page)

            if not page or not page.text:
                continue

            # Банк
            bank = self.text_reader.search_bank(page.text)
            if bank and not result["банк"]:
                result["банк"] = bank

            # Номер договора
            contract = self.text_reader.search_contract(page.text)
            if contract and not result["номер_договора"]:
                result["номер_договора"] = contract

            # Телефоны
            phones = self.text_reader.search_phone(page.text)
            for phone in phones:
                if phone not in result["телефон"]:
                    result["телефон"].append(phone)

            # Email
            emails = self.text_reader.search_email(page.text)
            for email in emails:
                if email not in result["email"]:
                    result["email"].append(email)


        return result

    def __get_count_pages(self, path: str) -> int:
        with fitz.open(path) as doc:
            return len(doc)