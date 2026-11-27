# ocr/__init__.py
"""Распознавание: единый OCR-конвейер и оркестратор PDFDocument."""
from .ocr_unified import UnifiedOCR, OCRPage, OCRLine
from .pdf_document import PDFDocument

__all__ = ["UnifiedOCR", "OCRPage", "OCRLine", "PDFDocument"]