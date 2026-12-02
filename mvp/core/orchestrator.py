from pathlib import Path
from typing import List, Dict, Any

from mvp.doc_scaners.scan_path import PathScaner
from mvp.doc_scaners.read_doc import ReadDocument
from mvp.text_scaners.read_text import TextReader


class Orchestrator:
    def __init__(self):
        self.ps = PathScaner()      # Сканирует папку партнера
        self.rd = ReadDocument()    # Читает страницы документа

        self.tr = TextReader()      # Извлекает из документа искомую информацию

        self.partner_docs: dict[str, list[tuple[str, Path]]] = {}       # Хранит список документов партнера
        self.doc_text = None                                            # Хранит массив прочитанных страниц OCR

        self.results: List[Dict[str, Any]] = []     # ← все результаты по документам

    def run(self):
        self.get_docs()
        self.read_doc()
        return self.results

    def get_docs(self):
        self.partner_docs = self.ps.scan_library(Path('C:\\Users\\a_ulanov\\Desktop\\Досье\\втб'))

    def read_doc(self):
        for folder, files in self.partner_docs.items():
            for name, path in files:
                print(f"Обрабатываю: {folder} / {name}")

                data = self.doc_text = self.rd.try_read_doc(path)

                # Можно добавить название папки (банка/партнёра)
                data["папка"] = folder

                self.results.append(data)

            return self.results
