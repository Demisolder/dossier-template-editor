# classBankTemplate.py
import os
import re
import json
from typing import List, Dict, Tuple, Optional

from generator_templates.core.search_pattern import SearchPattern


class BankTemplate:
    """Один банк → набор маркеров + переменные с вариантами поиска."""

    def __init__(self, bank_name: str = ""):
        self.bank_name = bank_name
        self.bank_markers: List[str] = []
        self.variables: Dict[str, List[SearchPattern]] = {}
        self.version = "1.0"
        self.doc_type_names: List[str] = []

    def to_dict(self) -> dict:
        return {
            "bank_name": self.bank_name,
            "bank_markers": self.bank_markers,
            "version": self.version,
            "variable_order": list(self.variables.keys()),
            "variables": {
                var: [p.to_dict() for p in patterns]
                for var, patterns in self.variables.items()
            },
            "doc_type_names": self.doc_type_names,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BankTemplate":
        t = cls(bank_name=data.get("bank_name", ""))
        t.bank_markers = list(data.get("bank_markers", []))
        t.version = data.get("version", "1.0")
        vars_data = data.get("variables", {})
        order = data.get("variable_order", list(vars_data.keys()))
        for var in order:
            patterns_data = vars_data.get(var, [])
            t.variables[var] = [SearchPattern.from_dict(pd) for pd in patterns_data]
        t.doc_type_names = list(data.get("doc_type_names", []))
        return t

    def matches_text(self, text: str) -> Tuple[bool, int]:
        """Совпадает ли текст этому банку. Возвращает (ok, кол-во совпавших маркеров)."""
        if not text or not self.bank_markers:
            return False, 0
        text_lower = text.lower()
        score = sum(1 for m in self.bank_markers if m and m.lower() in text_lower)
        return score > 0, score

    def save(self, folder: str) -> str:
        os.makedirs(folder, exist_ok=True)
        safe = re.sub(r'[\\/:*?"<>|]', '_', self.bank_name).strip() or "template"
        path = os.path.join(folder, f"{safe}.json")
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)
        return path


class TemplateLibrary:
    """Коллекция шаблонов банков + автодетектор."""

    def __init__(self, folder: str = "templates"):
        self.folder = folder
        self.templates: List[BankTemplate] = []
        self.load_all()

    def load_all(self):
        self.templates = []
        if not os.path.isdir(self.folder):
            return
        for name in sorted(os.listdir(self.folder)):
            if not name.endswith(".json"):
                continue
            try:
                with open(os.path.join(self.folder, name), 'r', encoding='utf-8') as f:
                    self.templates.append(BankTemplate.from_dict(json.load(f)))
            except Exception as e:
                print(f"Не удалось загрузить шаблон {name}: {e}")

    def detect_bank(self, text: str) -> Optional[BankTemplate]:
        best, best_score = None, 0
        for tpl in self.templates:
            ok, score = tpl.matches_text(text)
            if ok and score > best_score:
                best, best_score = tpl, score
        return best

    def get_by_name(self, name: str) -> Optional[BankTemplate]:
        for tpl in self.templates:
            if tpl.bank_name == name:
                return tpl
        return None

    def upsert(self, tpl: BankTemplate):
        for i, existing in enumerate(self.templates):
            if existing.bank_name == tpl.bank_name:
                self.templates[i] = tpl
                return
        self.templates.append(tpl)

    def save(self, tpl: BankTemplate) -> str:
        self.upsert(tpl)
        return tpl.save(self.folder)