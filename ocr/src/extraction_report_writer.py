from __future__ import annotations

import csv
from pathlib import Path

from .config import OcrResult
from .extractors.extraction_models import ExtractionCsvRow
from .utils import ensure_dir, single_line


EXTRACTION_CSV_COLUMNS = [
    "file_name",
    "person_fio",
    "person_source",
    "person_confidence",
    "person_score",
    "statement_found",
    "statement_subject",
    "statement_text_preview",
    "statement_confidence",
    "status",
    "error",
]


def write_extraction_csv_report(output_dir: Path, ocr_results: list[OcrResult]) -> Path:
    ensure_dir(output_dir)
    csv_path = output_dir / "extraction_results.csv"
    rows = [_build_row(result).as_csv_row() for result in ocr_results]

    with csv_path.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=EXTRACTION_CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return csv_path


def _build_row(result: OcrResult) -> ExtractionCsvRow:
    extracted = result.extraction_result or {}
    person = extracted.get("person") or {}
    statement = extracted.get("statement") or {}
    extraction_status = extracted.get("status") or ("skipped" if result.status == "success" else "error")
    extraction_error = extracted.get("error") or result.error
    statement_text = statement.get("statement_text") or ""

    return ExtractionCsvRow(
        file_name=result.file_name,
        person_fio=person.get("person_fio", ""),
        person_source=person.get("source", ""),
        person_confidence=person.get("confidence", ""),
        person_score=int(person.get("score") or 0),
        statement_found=bool(statement_text),
        statement_subject=statement.get("subject", ""),
        statement_text_preview=single_line(statement_text[:300]),
        statement_confidence=statement.get("confidence", ""),
        status=extraction_status,
        error=single_line(extraction_error),
    )
