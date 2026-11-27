# core/global_variables.py
"""Свободные (глобальные) переменные — не привязаны ни к банку, ни к типу документа.

Хранятся в одном JSON-файле (globals/global_variables.json) и ищутся
в любом досье, даже если банк по маркерам не определился.
"""
import json
import os

from generator_templates.core.search_pattern import SearchPattern

# Сентинел для ключа (var, doc_type_name, idx) — «ни банк, ни документ»
GLOBAL_DOC_TYPE = "__global__"


class GlobalVariableLibrary:
    """Библиотека свободных переменных: {var_name: [SearchPattern, ...]}."""

    def __init__(self, folder: str = "globals"):
        self.folder = folder
        self.variables: dict[str, list[SearchPattern]] = {}
        self.load()

    @property
    def path(self) -> str:
        return os.path.join(self.folder, "global_variables.json")

    def load(self):
        self.variables = {}
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, encoding='utf-8') as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return
        for name, pats in (data.get('variables') or {}).items():
            self.variables[name] = [
                SearchPattern.from_dict(p) for p in (pats or [])
            ]

    def save(self):
        os.makedirs(self.folder, exist_ok=True)
        data = {
            'variables': {
                name: [p.to_dict() for p in pats]
                for name, pats in self.variables.items()
            }
        }
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
