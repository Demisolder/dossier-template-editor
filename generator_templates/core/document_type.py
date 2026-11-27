# classDocumentType.py
import os
import re
import json
from typing import List, Dict, Optional
from  generator_templates.core.search_pattern import SearchPattern


class DocumentTypeTemplate:
    """Шаблон типа документа. Переиспользуется между банками."""

    def __init__(self, name: str = ""):
        self.name = name
        self.anchor_variable: str = ""  # ← вместо markers/marker_regions
        self.variables: Dict[str, List[SearchPattern]] = {}
        self.version = "1.0"
        # ─── как далеко тянется документ от своего маркера ───
        self.page_span_mode = "until_next"
        self.page_span_count = 1


    def to_dict(self) -> dict:
        d = {
            "name": self.name,
            "anchor_variable": self.anchor_variable,
            "version": self.version,
            "variable_order": list(self.variables.keys()),
            "variables": {var: [p.to_dict() for p in pats]
                          for var, pats in self.variables.items()},
            "page_span_mode": self.page_span_mode,
            "page_span_count": self.page_span_count,
        }
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "DocumentTypeTemplate":
        t = cls(name=data.get("name", ""))
        t.anchor_variable = data.get("anchor_variable", "")
        t.version = data.get("version", "1.0")
        vars_data = data.get("variables", {})
        order = data.get("variable_order", list(vars_data.keys()))
        for var in order:
            t.variables[var] = [SearchPattern.from_dict(pd)
                                for pd in vars_data.get(var, [])]
        t.page_span_mode = data.get("page_span_mode", "until_next")
        t.page_span_count = int(data.get("page_span_count", 1))
        return t

    def matches_text(self, text: str) -> tuple:
        if not text or not self.anchor_variable:
            return False, 0
        pats = self.variables.get(self.anchor_variable, [])
        if not pats or not pats[0].start_phrase:
            return False, 0
        ok = pats[0].start_phrase.lower() in text.lower()
        return ok, 1 if ok else 0

    @property
    def anchor_phrases(self) -> List[str]:
        """Фразы якорной переменной — по ним документ определяется в досье."""
        return [p.start_phrase for p in self.variables.get(self.anchor_variable, [])
                if p.start_phrase]

    def save(self, folder: str) -> str:
        os.makedirs(folder, exist_ok=True)
        safe = re.sub(r'[\\/:*?"<>|]', '_', self.name).strip() or "doc_type"
        path = os.path.join(folder, f"{safe}.json")
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)  # type: ignore[arg-type]
        return path


class DocumentTypeLibrary:
    """Коллекция типов документов. Живёт отдельно от банков."""

    def __init__(self, folder: str = "doc_types"):
        self.folder = folder
        self.templates: List[DocumentTypeTemplate] = []
        self.load_all()

    def load_all(self):
        self.templates = []
        if not os.path.isdir(self.folder):
            return
        for name in sorted(os.listdir(self.folder)):
            if not name.endswith(".json"):
                continue
            try:
                with open(os.path.join(self.folder, name), encoding='utf-8') as f:
                    self.templates.append(
                        DocumentTypeTemplate.from_dict(json.load(f)))
            except Exception as e:
                print(f"Не удалось загрузить тип документа {name}: {e}")

    def get_by_name(self, name: str) -> Optional[DocumentTypeTemplate]:
        for t in self.templates:
            if t.name == name:
                return t
        return None

    def upsert(self, tpl: DocumentTypeTemplate):
        for i, ex in enumerate(self.templates):
            if ex.name == tpl.name:
                self.templates[i] = tpl
                return
        self.templates.append(tpl)

    def save(self, tpl: DocumentTypeTemplate) -> str:
        self.upsert(tpl)
        return tpl.save(self.folder)