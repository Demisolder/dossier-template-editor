from __future__ import annotations

import json
from pathlib import Path

from .text_normalizer import is_probably_blank, normalize_ocr_text
from .word_writer import PageText


def build_ocr_document(file_name: str, page_texts: list[PageText]) -> dict:
    pages: list[dict] = []
    for page_number, text in page_texts:
        raw_lines = text.splitlines()
        pages.append(
            {
                "page": page_number,
                "text": text,
                "normalized_text": normalize_ocr_text(text),
                "lines": [
                    {
                        "line_no": line_index,
                        "text": line,
                        "normalized_text": normalize_ocr_text(line),
                        "is_blank": is_probably_blank(line),
                    }
                    for line_index, line in enumerate(raw_lines, start=1)
                ],
            }
        )
    return {"file_name": file_name, "pages": pages}


def write_ocr_json(output_path: Path, ocr_document: dict) -> None:
    output_path.write_text(
        json.dumps(ocr_document, ensure_ascii=False, indent=2),
        encoding="utf-8-sig",
    )


def write_extracted_json(output_path: Path, extracted_document: dict) -> None:
    output_path.write_text(
        json.dumps(extracted_document, ensure_ascii=False, indent=2),
        encoding="utf-8-sig",
    )
