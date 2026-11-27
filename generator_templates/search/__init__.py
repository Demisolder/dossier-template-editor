# search/__init__.py
"""Поиск по шаблонам: текст, извлечение полей, регионы, границы документов."""
from .dispatcher import search_with_location
from .text_search import find_text_between_words
from .region_search import search_in_regions, search_in_document_regions
from .document_segments import find_document_segments
from .field_extractors import apply_text_type

__all__ = [
    "search_with_location", "find_text_between_words",
    "search_in_regions", "search_in_document_regions",
    "find_document_segments", "apply_text_type",
]