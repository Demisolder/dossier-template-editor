from __future__ import annotations

from pathlib import Path

from docx import Document

from .config import AppConfig
from .utils import ensure_dir, sanitize_text


PageText = tuple[int, str]


def write_docx(
    output_path: Path,
    pdf_path: Path,
    page_texts: list[PageText],
    file_size_mb: float,
    duration_seconds: float,
    config: AppConfig,
    word_count: int | None = None,
) -> None:
    ensure_dir(output_path.parent)

    document = Document()
    document.add_heading(pdf_path.name, level=0)
    _add_metadata_table(
        document=document,
        pdf_path=pdf_path,
        file_size_mb=file_size_mb,
        pages=len(page_texts),
        duration_seconds=duration_seconds,
        config=config,
        word_count=word_count,
    )

    for index, (page_number, text) in enumerate(page_texts):
        document.add_heading(f"Страница {page_number}", level=1)
        _add_text_block(document, text)
        if index < len(page_texts) - 1:
            document.add_page_break()

    document.save(output_path)


def write_plain_text(
    output_path: Path,
    pdf_path: Path,
    page_texts: list[PageText],
    file_size_mb: float,
    duration_seconds: float,
    config: AppConfig,
    word_count: int | None = None,
) -> None:
    ensure_dir(output_path.parent)

    lines = [
        pdf_path.name,
        "",
        "Метаданные",
        f"Исходный файл: {pdf_path}",
        f"Размер файла, MB: {file_size_mb:.3f}",
        f"Количество страниц: {len(page_texts)}",
        f"Время обработки, sec: {duration_seconds:.2f}",
    ]
    if word_count is not None:
        lines.append(f"Количество слов: {word_count}")
    lines.extend(
        [
            f"Язык OCR: {config.lang}",
            f"DPI: {config.dpi}",
            f"OEM: {config.oem}",
            f"PSM: {config.psm}",
            f"Предобработка: {'да' if config.preprocess else 'нет'}",
            "",
        ]
    )

    for page_number, text in page_texts:
        lines.extend(
            [
                f"Страница {page_number}",
                sanitize_text(text),
                "",
            ]
        )

    output_path.write_text("\n".join(lines), encoding="utf-8-sig")


def _add_metadata_table(
    document: Document,
    pdf_path: Path,
    file_size_mb: float,
    pages: int,
    duration_seconds: float,
    config: AppConfig,
    word_count: int | None = None,
) -> None:
    metadata = [
        ("Исходный файл", str(pdf_path)),
        ("Количество страниц", str(pages)),
        ("Размер файла", f"{file_size_mb:.3f} MB"),
        ("Время обработки", f"{duration_seconds:.2f} sec"),
    ]
    if word_count is not None:
        metadata.append(("Количество слов", str(word_count)))
    metadata.extend(
        [
            ("Язык OCR", config.lang),
            ("DPI", str(config.dpi)),
            ("OEM", str(config.oem)),
            ("PSM", str(config.psm)),
            ("Предобработка", "да" if config.preprocess else "нет"),
        ]
    )

    table = document.add_table(rows=0, cols=2)
    for label, value in metadata:
        row = table.add_row().cells
        row[0].text = label
        row[1].text = value

    document.add_paragraph()


def _add_text_block(document: Document, text: str) -> None:
    cleaned_text = sanitize_text(text).strip()
    if not cleaned_text:
        document.add_paragraph("[Текст не распознан]")
        return

    for line in cleaned_text.splitlines():
        document.add_paragraph(line if line.strip() else " ")
