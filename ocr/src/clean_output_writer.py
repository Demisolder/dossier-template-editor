from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

from docx import Document

from .config import OcrResult
from .utils import ensure_dir, sanitize_text, single_line


CLEAN_CSV_COLUMNS = [
    "file_name",
    "person_fio",
    "statement_title",
    "statement_subject",
    "birth_date",
    "passport_data",
    "snils",
    "inn",
    "word_count",
    "status",
]

REQUIRED_SUCCESS_FIELDS = ("person_fio", "statement_subject", "birth_date")


def write_clean_csv_report(output_dir: Path, results: list[OcrResult]) -> Path:
    ensure_dir(output_dir)
    csv_path = output_dir / "result.csv"

    with csv_path.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CLEAN_CSV_COLUMNS)
        writer.writeheader()
        for result in results:
            writer.writerow(build_clean_csv_row(result))

    return csv_path


def write_clean_docx(output_dir: Path, results: list[OcrResult]) -> Path:
    ensure_dir(output_dir)
    docx_path = output_dir / "result.docx"

    document = Document()
    document.add_heading("Результаты распознавания документов", level=0)

    if not results:
        document.add_paragraph("Документы не обработаны.")
    for index, result in enumerate(results):
        row = build_clean_csv_row(result)
        document.add_paragraph(f"Имя файла: {_docx_value(row['file_name'])}")
        document.add_paragraph(f"ФИО: {_docx_value(row['person_fio'])}")
        document.add_paragraph(f"Заявление: {_docx_value(row['statement_title'])}")
        document.add_paragraph(f"Тема заявления: {_docx_value(row['statement_subject'])}")
        document.add_paragraph(f"Дата рождения: {_docx_value(row['birth_date'])}")
        document.add_paragraph(f"Паспорт: {_docx_value(row['passport_data'])}")
        document.add_paragraph(f"СНИЛС: {_docx_value(row['snils'])}")
        document.add_paragraph(f"ИНН: {_docx_value(row['inn'])}")
        document.add_paragraph(f"Количество слов: {_docx_value(row['word_count'])}")
        document.add_paragraph(f"Статус: {_docx_value(row['status'])}")
        if index < len(results) - 1:
            document.add_paragraph("-" * 40)

    document.save(docx_path)
    return docx_path


def write_clean_json_report(output_dir: Path, results: list[OcrResult], input_dir: Path) -> Path:
    ensure_dir(output_dir)
    json_path = output_dir / "result.json"
    rows = [build_clean_csv_row(result) for result in results]

    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "input_dir": str(input_dir),
        "output_clean_dir": str(output_dir),
        "documents_total": len(results),
        "success_count": sum(1 for row in rows if row["status"] == "success"),
        "partial_count": sum(1 for row in rows if row["status"] == "partial"),
        "error_count": sum(1 for row in rows if row["status"] == "error"),
        "documents": [
            build_clean_json_document(result, row)
            for result, row in zip(results, rows, strict=True)
        ],
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8-sig")
    return json_path


def build_clean_csv_row(result: OcrResult) -> dict[str, str]:
    extracted = result.extraction_result or {}
    person = extracted.get("person") or {}
    statement = extracted.get("statement") or {}
    identity = extracted.get("identity") or {}
    person_fio = person.get("person_fio", "")
    statement_title = statement.get("title", "")
    statement_subject = statement.get("subject", "")
    birth_date = identity.get("birth_date", "")
    status, _error = compute_clean_status(
        person_fio=person_fio,
        statement_subject=statement_subject,
        birth_date=birth_date,
        technical_error=get_clean_technical_error(result),
    )

    return {
        "file_name": result.file_name,
        "person_fio": person_fio,
        "statement_title": statement_title,
        "statement_subject": statement_subject,
        "birth_date": birth_date,
        "passport_data": identity.get("passport_data", ""),
        "snils": identity.get("snils", ""),
        "inn": identity.get("inn", ""),
        "word_count": str(get_result_word_count(result)),
        "status": status,
    }


def build_clean_json_document(result: OcrResult, row: dict[str, str] | None = None) -> dict:
    row = row or build_clean_csv_row(result)
    if row["status"] == "error":
        return {
            "file_name": result.file_name,
            "status": "error",
            "error": get_clean_technical_error(result),
        }

    document = {
        "file_name": row["file_name"],
        "person_fio": row["person_fio"],
        "statement_title": row["statement_title"],
        "statement_subject": row["statement_subject"],
        "birth_date": row["birth_date"],
        "passport_data": row["passport_data"],
        "snils": row["snils"],
        "inn": row["inn"],
        "word_count": get_result_word_count(result),
        "status": row["status"],
    }
    if row["status"] == "partial":
        document["missing_fields"] = get_clean_missing_fields(
            person_fio=row["person_fio"],
            statement_subject=row["statement_subject"],
            birth_date=row["birth_date"],
        )
    return document


def compute_clean_status(
    person_fio: str,
    statement_subject: str,
    birth_date: str,
    technical_error: str = "",
) -> tuple[str, str]:
    if technical_error:
        return "error", technical_error

    missing = get_clean_missing_fields(
        person_fio=person_fio,
        statement_subject=statement_subject,
        birth_date=birth_date,
    )
    if missing:
        return "partial", ";".join(f"missing_{field}" for field in missing)

    return "success", ""


def get_clean_missing_fields(
    person_fio: str,
    statement_subject: str,
    birth_date: str,
) -> list[str]:
    missing: list[str] = []
    if not person_fio.strip():
        missing.append("person_fio")
    if not statement_subject.strip():
        missing.append("statement_subject")
    if not birth_date.strip():
        missing.append("birth_date")
    return missing


def get_clean_status(result: OcrResult) -> str:
    row = build_clean_csv_row(result)
    return row["status"]


def get_clean_error(result: OcrResult) -> str:
    extracted = result.extraction_result or {}
    identity = extracted.get("identity") or {}
    person = extracted.get("person") or {}
    statement = extracted.get("statement") or {}
    _status, error = compute_clean_status(
        person_fio=person.get("person_fio", ""),
        statement_subject=statement.get("subject", ""),
        birth_date=identity.get("birth_date", ""),
        technical_error=get_clean_technical_error(result),
    )
    return single_line(error)


def get_clean_technical_error(result: OcrResult) -> str:
    if result.status != "success":
        return result.error or result.status
    extracted = result.extraction_result or {}
    if extracted.get("status") == "error":
        return extracted.get("error", "")
    return ""


def get_result_word_count(result: OcrResult) -> int:
    extracted = result.extraction_result or {}
    value = extracted.get("word_count", 0)
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _docx_value(value: str) -> str:
    return sanitize_text(value or "")
