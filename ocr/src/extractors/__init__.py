"""Field extractors for structured OCR documents."""

from .identity_extractor import extract_identity_fields
from .ner_person_extractor import clean_person_fio, extract_person
from .statement_extractor import extract_statement

__all__ = ["clean_person_fio", "extract_identity_fields", "extract_person", "extract_statement"]
