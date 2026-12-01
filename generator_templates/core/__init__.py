# core/__init__.py
"""Доменные модели: банки, типы документов, паттерны поиска, досье."""
from .bank_template import BankTemplate, TemplateLibrary
from .document_type import DocumentTypeTemplate, DocumentTypeLibrary
from .dossier import Dossier

__all__ = [
    "BankTemplate", "TemplateLibrary",
    "DocumentTypeTemplate", "DocumentTypeLibrary",
    "Dossier",
]