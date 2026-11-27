from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from .clean_output_writer import CLEAN_CSV_COLUMNS, build_clean_csv_row, get_clean_error
from .config import AppConfig, OcrResult
from .utils import ensure_dir


CSV_COLUMNS = [
    "file_name",
    "file_path",
    "file_size_mb",
    "pages",
    "duration_seconds",
    "avg_seconds_per_page",
    "output_docx",
    "output_txt",
    "status",
    "error",
]

CONTROL_STATEMENT_FILES = [
    "[Untitled]_2026042716190373.pdf",
    "[Untitled]_2026042716192701.pdf",
    "[Untitled]_2026042716213585.pdf",
]


def write_csv_report(output_dir: Path, results: list[OcrResult]) -> Path:
    ensure_dir(output_dir)
    csv_path = output_dir / "ocr_results.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for result in results:
            writer.writerow(result.as_csv_row())
    return csv_path


def write_markdown_report(
    config: AppConfig,
    results: list[OcrResult],
    csv_path: Path,
    run_note: str,
    extraction_csv_path: Path | None = None,
) -> Path:
    ensure_dir(config.report_dir)
    if config.clean_output:
        return write_clean_markdown_report(config, results, csv_path, run_note)

    report_path = config.report_dir / "OCR_TEST_REPORT.md"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    success_count = sum(1 for item in results if item.status == "success")
    error_count = len(results) - success_count
    extraction_section = build_extraction_section(config.extract_fields, extraction_csv_path, results)
    report = f"""# OCR TEST REPORT

Дата формирования: {now}

## Текущий запуск

{run_note}

- Найдено/учтено PDF: {len(results)}
- Успешно обработано технически: {success_count}
- С технической ошибкой: {error_count}
- CSV: `{csv_path}`

## Итоговая таблица

{build_results_table(results)}

{extraction_section}
"""
    report_path.write_text(report, encoding="utf-8-sig")
    return report_path


def write_clean_markdown_report(
    config: AppConfig,
    results: list[OcrResult],
    csv_path: Path,
    run_note: str,
) -> Path:
    report_path = config.report_dir / "OCR_TEST_REPORT.md"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    word_path = config.output_dir / "result.docx"
    json_path = config.output_dir / "result.json"
    full_text_dir = config.project_root / "output"

    rows = [build_clean_csv_row(result) for result in results]
    total = len(rows)
    success_count = sum(1 for row in rows if row["status"] == "success")
    partial_count = sum(1 for row in rows if row["status"] == "partial")
    error_count = sum(1 for row in rows if row["status"] == "error")
    success_percent = (success_count / total * 100) if total else 0.0
    full_text_count = sum(
        1
        for result in results
        if result.output_docx
        and Path(result.output_docx).suffix.lower() == ".docx"
        and Path(result.output_docx).parent.resolve() == full_text_dir.resolve()
        and Path(result.output_docx).exists()
    )

    report = f"""# OCR TEST REPORT

Дата формирования: {now}

## Что изменено

- Добавлен clean JSON: `{json_path}`.
- При `--clean-output` дополнительно создаются полные Word-документы OCR в `{full_text_dir}`.
- В clean CSV/Word добавлен `word_count`.
- `status=success` теперь ставится только когда найдены `person_fio`, `statement_subject` и `birth_date`.
- `statement_title`, `passport_data`, `snils`, `inn` не являются обязательными для success.
- Колонка `error` удалена из clean CSV, строка `Проблемы` удалена из clean Word.
- Debug-файлы `.ocr.json` и `.extracted.json` в clean-output не создаются.
- ФИО извлекается из `Заявитель:`, `Заявитель (Должник):`, `Должник:` при uppercase и многострочных блоках.
- Служебная строка `Гражданин Российской Федерации` между меткой и ФИО пропускается.

## Файлы clean-output

- CSV: `{csv_path}`
- Word summary: `{word_path}`
- JSON: `{json_path}`
- Full-text Word directory: `{full_text_dir}`

`result.csv` содержит строго такие колонки:

```text
{",".join(CLEAN_CSV_COLUMNS)}
```

## Текущий запуск

{run_note}

- Всего PDF обработано: {total}
- Success: {success_count}
- Partial: {partial_count}
- Error: {error_count}
- Success rate: {success_percent:.1f}%
- Full-text Word-файлов создано в `output`: {full_text_count}

## Итоговая таблица clean-output

{build_clean_results_table(results)}

## Контрольные файлы statement_subject

{build_control_statement_table(results)}

## Технические ошибки

{build_clean_error_section(results)}
"""
    report_path.write_text(report, encoding="utf-8-sig")
    return report_path


def build_results_table(results: list[OcrResult]) -> str:
    if not results:
        return "Таблица результатов пуста."

    lines = [
        "| file_name | file_size_mb | pages | duration_seconds | avg_seconds_per_page | status | error |",
        "|---|---:|---:|---:|---:|---|---|",
    ]
    for result in results:
        lines.append(
            "| "
            f"{escape_markdown_cell(result.file_name)} | "
            f"{result.file_size_mb:.3f} | "
            f"{result.pages} | "
            f"{result.duration_seconds:.2f} | "
            f"{result.avg_seconds_per_page:.2f} | "
            f"{escape_markdown_cell(result.status)} | "
            f"{escape_markdown_cell(result.error)} |"
        )
    return "\n".join(lines)


def build_clean_results_table(results: list[OcrResult]) -> str:
    if not results:
        return "Clean-output таблица пуста."

    lines = [
        "| " + " | ".join(CLEAN_CSV_COLUMNS) + " |",
        "|---|---|---|---|---|---|---|---|---:|---|",
    ]
    for result in results:
        row = build_clean_csv_row(result)
        lines.append(
            "| "
            + " | ".join(escape_markdown_cell(row[column]) for column in CLEAN_CSV_COLUMNS)
            + " |"
        )
    return "\n".join(lines)


def build_control_statement_table(results: list[OcrResult]) -> str:
    rows_by_name = {result.file_name: build_clean_csv_row(result) for result in results}
    lines = [
        "| file_name | person_fio | statement_title | statement_subject | birth_date | status |",
        "|---|---|---|---|---|---|",
    ]
    for file_name in CONTROL_STATEMENT_FILES:
        row = rows_by_name.get(file_name)
        if not row:
            lines.append(f"| {escape_markdown_cell(file_name)} |  |  |  |  | not_processed |")
            continue
        lines.append(
            "| "
            f"{escape_markdown_cell(row['file_name'])} | "
            f"{escape_markdown_cell(row['person_fio'])} | "
            f"{escape_markdown_cell(row['statement_title'])} | "
            f"{escape_markdown_cell(row['statement_subject'])} | "
            f"{escape_markdown_cell(row['birth_date'])} | "
            f"{escape_markdown_cell(row['status'])} |"
        )
    return "\n".join(lines)


def build_clean_error_section(results: list[OcrResult]) -> str:
    lines: list[str] = []
    for result in results:
        row = build_clean_csv_row(result)
        if row["status"] != "error":
            continue
        lines.append(f"- `{result.file_name}`: {escape_markdown_cell(get_clean_error(result))}")
    return "\n".join(lines) if lines else "Технических ошибок записи/OCR не зафиксировано."


def build_extraction_section(
    extraction_enabled: bool,
    extraction_csv_path: Path | None,
    results: list[OcrResult],
) -> str:
    if not extraction_enabled:
        return "## Извлечение полей\n\nФлаг `--extract-fields` не использовался."

    lines = [
        "## Извлечение полей",
        "",
        f"CSV извлечённых полей: `{extraction_csv_path}`" if extraction_csv_path else "CSV извлечённых полей не создавался.",
        "",
        "| file_name | person_fio | statement_subject | birth_date | status | error |",
        "|---|---|---|---|---|---|",
    ]
    for result in results:
        extracted = result.extraction_result or {}
        person = extracted.get("person") or {}
        statement = extracted.get("statement") or {}
        identity = extracted.get("identity") or {}
        lines.append(
            "| "
            f"{escape_markdown_cell(result.file_name)} | "
            f"{escape_markdown_cell(person.get('person_fio', ''))} | "
            f"{escape_markdown_cell(statement.get('subject', ''))} | "
            f"{escape_markdown_cell(identity.get('birth_date', ''))} | "
            f"{escape_markdown_cell(extracted.get('status', result.status))} | "
            f"{escape_markdown_cell(extracted.get('error', result.error))} |"
        )
    return "\n".join(lines)


def escape_markdown_cell(value: object) -> str:
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")
