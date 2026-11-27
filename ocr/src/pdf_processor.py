from __future__ import annotations

import logging
import time
from pathlib import Path

import pytesseract
from pdf2image import convert_from_path, pdfinfo_from_path
from pdf2image.exceptions import PDFInfoNotInstalledError, PDFPageCountError, PDFSyntaxError

from .clean_output_writer import build_clean_csv_row
from .config import AppConfig, NO_TEXT_PLACEHOLDER, OcrResult
from .ocr_engine import OcrEngine
from .structured_ocr import build_ocr_document, write_extracted_json, write_ocr_json
from .text_metrics import count_words
from .utils import build_output_paths, get_file_size_mb, single_line
from .word_writer import PageText, write_docx, write_plain_text


LOGGER = logging.getLogger(__name__)


def process_pdfs(pdf_files: list[Path], config: AppConfig) -> list[OcrResult]:
    engine = OcrEngine(config)
    results: list[OcrResult] = []
    used_names: set[str] = set()

    for index, pdf_path in enumerate(pdf_files, start=1):
        if config.clean_output:
            print(f"Processing: {pdf_path.name}", flush=True)
        else:
            LOGGER.info("[%s/%s] Обработка PDF: %s", index, len(pdf_files), pdf_path)
        result = process_pdf(pdf_path, config, engine, used_names)
        results.append(result)

        if config.clean_output:
            clean_row = build_clean_csv_row(result)
            print(f"Person: {clean_row['person_fio']}", flush=True)
            print(f"Statement: {clean_row['statement_title']} / {clean_row['statement_subject']}", flush=True)
            print(f"Birth date: {clean_row['birth_date']}", flush=True)
            print(f"Words: {clean_row['word_count']}", flush=True)
            print(f"Status: {clean_row['status']}", flush=True)
            continue

        if result.status == "success":
            LOGGER.info(
                "Готово: %s | страниц: %s | время: %.2f sec",
                pdf_path.name,
                result.pages,
                result.duration_seconds,
            )
        else:
            LOGGER.error("Ошибка PDF %s: %s", pdf_path.name, result.error)

    return results


def process_pdf(
    pdf_path: Path,
    config: AppConfig,
    engine: OcrEngine,
    used_names: set[str],
) -> OcrResult:
    start_time = time.perf_counter()
    file_size_mb = get_file_size_mb(pdf_path)
    output_base_dir = config.project_root / "output" if config.clean_output else config.output_dir
    output_docx, output_txt = build_output_paths(pdf_path, output_base_dir, used_names)
    output_ocr_json = output_docx.with_suffix(".ocr.json")
    output_extracted_json = output_docx.with_suffix(".extracted.json")
    pages = 0

    try:
        pages = get_pdf_page_count(pdf_path, config)
        LOGGER.info("Файл %s: размер %.3f MB, страниц: %s", pdf_path.name, file_size_mb, pages)

        page_texts: list[PageText] = []
        for page_number in range(1, pages + 1):
            LOGGER.info("OCR %s | страница %s/%s", pdf_path.name, page_number, pages)
            page_text = recognize_pdf_page(pdf_path, page_number, config, engine)
            page_texts.append((page_number, page_text or NO_TEXT_PLACEHOLDER))

        duration_seconds = time.perf_counter() - start_time
        full_text = "\n".join(
            text if text != NO_TEXT_PLACEHOLDER else ""
            for _page_number, text in page_texts
        )
        word_count = count_words(full_text)
        write_docx(
            output_path=output_docx,
            pdf_path=pdf_path,
            page_texts=page_texts,
            file_size_mb=file_size_mb,
            duration_seconds=duration_seconds,
            config=config,
            word_count=word_count,
        )
        if not config.clean_output:
            write_plain_text(
                output_path=output_txt,
                pdf_path=pdf_path,
                page_texts=page_texts,
                file_size_mb=file_size_mb,
                duration_seconds=duration_seconds,
                config=config,
                word_count=word_count,
            )
        extraction_result: dict | None = None
        if config.extract_fields:
            extraction_result = run_field_extraction(
                pdf_path=pdf_path,
                page_texts=page_texts,
                output_ocr_json=output_ocr_json,
                output_extracted_json=output_extracted_json,
                write_debug_json=not config.clean_output,
                word_count=word_count,
            )

        return OcrResult(
            file_name=pdf_path.name,
            file_path=str(pdf_path),
            file_size_mb=file_size_mb,
            pages=pages,
            duration_seconds=duration_seconds,
            avg_seconds_per_page=duration_seconds / pages if pages else 0.0,
            output_docx=str(output_docx),
            output_txt=str(output_txt) if not config.clean_output else "",
            status="success",
            error="",
            output_ocr_json=str(output_ocr_json) if config.extract_fields and not config.clean_output else "",
            output_extracted_json=str(output_extracted_json) if config.extract_fields and not config.clean_output else "",
            extraction_result=extraction_result,
        )
    except Exception as exc:
        duration_seconds = time.perf_counter() - start_time
        return OcrResult(
            file_name=pdf_path.name,
            file_path=str(pdf_path),
            file_size_mb=file_size_mb,
            pages=pages,
            duration_seconds=duration_seconds,
            avg_seconds_per_page=duration_seconds / pages if pages else 0.0,
            output_docx=str(output_docx) if (not config.clean_output or output_docx.exists()) else "",
            output_txt=str(output_txt) if not config.clean_output else "",
            status="error",
            error=single_line(explain_processing_error(exc)),
            output_ocr_json=str(output_ocr_json) if config.extract_fields and not config.clean_output else "",
            output_extracted_json=str(output_extracted_json) if config.extract_fields and not config.clean_output else "",
        )


def run_field_extraction(
    pdf_path: Path,
    page_texts: list[PageText],
    output_ocr_json: Path,
    output_extracted_json: Path,
    write_debug_json: bool = True,
    word_count: int = 0,
) -> dict:
    ocr_document = build_ocr_document(pdf_path.name, page_texts)
    if write_debug_json:
        write_ocr_json(output_ocr_json, ocr_document)

    try:
        from .extractors import extract_identity_fields, extract_person, extract_statement

        person = extract_person(ocr_document)
        statement = extract_statement(ocr_document)
        identity = extract_identity_fields(ocr_document, person_fio=person.get("person_fio", ""))
        extracted_document = {
            "file_name": pdf_path.name,
            "person": person,
            "statement": statement,
            "identity": identity,
            "word_count": word_count,
            "status": "success",
            "error": "",
        }
    except Exception as exc:
        extracted_document = {
            "file_name": pdf_path.name,
            "person": {
                "person_fio": "",
                "source": "not_found",
                "confidence": "low",
                "score": 0,
                "all_candidates": [],
            },
            "statement": {
                "title": "",
                "subject": "",
                "statement_text": "",
                "page_start": None,
                "page_end": None,
                "confidence": "low",
                "source": "not_found",
            },
            "identity": {
                "birth_date": "",
                "passport_data": "",
                "snils": "",
                "inn": "",
            },
            "word_count": word_count,
            "status": "error",
            "error": single_line(str(exc) or exc.__class__.__name__),
        }

    if write_debug_json:
        write_extracted_json(output_extracted_json, extracted_document)
    person = extracted_document["person"]
    statement = extracted_document["statement"]
    LOGGER.info(
        "Извлечение %s | ФИО: %s | source: %s | score/confidence: %s/%s",
        pdf_path.name,
        person.get("person_fio") or "не найдено",
        person.get("source"),
        person.get("score"),
        person.get("confidence"),
    )
    LOGGER.info(
        "Заявление %s | найдено: %s | длина текста: %s | JSON: %s",
        pdf_path.name,
        "да" if statement.get("statement_text") else "нет",
        len(statement.get("statement_text") or ""),
        output_extracted_json,
    )
    return extracted_document


def get_pdf_page_count(pdf_path: Path, config: AppConfig) -> int:
    info = pdfinfo_from_path(
        str(pdf_path),
        poppler_path=config.poppler_path_arg,
    )
    pages = int(info.get("Pages", 0))
    if pages <= 0:
        raise RuntimeError("Poppler не вернул количество страниц PDF.")
    return pages


def recognize_pdf_page(
    pdf_path: Path,
    page_number: int,
    config: AppConfig,
    engine: OcrEngine,
) -> str:
    images = convert_from_path(
        str(pdf_path),
        dpi=config.dpi,
        first_page=page_number,
        last_page=page_number,
        fmt="png",
        poppler_path=config.poppler_path_arg,
        thread_count=1,
    )
    if not images:
        return NO_TEXT_PLACEHOLDER

    image = images[0]
    try:
        return engine.recognize(image)
    finally:
        image.close()


def explain_processing_error(exc: Exception) -> str:
    raw_message = str(exc).strip() or exc.__class__.__name__

    if isinstance(exc, PDFInfoNotInstalledError):
        return (
            "Poppler/pdfinfo не найден. Установите Poppler для Windows и добавьте bin в PATH "
            "или передайте путь через --poppler."
        )
    if isinstance(exc, PDFPageCountError) or "Unable to get page count" in raw_message:
        return (
            "Не удалось определить количество страниц PDF. Проверьте, что Poppler доступен, "
            "путь --poppler указывает на папку bin, а PDF не повреждён. "
            f"Исходная ошибка: {raw_message}"
        )
    if isinstance(exc, PDFSyntaxError):
        return f"PDF повреждён или имеет неподдерживаемую структуру: {raw_message}"
    if isinstance(exc, pytesseract.TesseractNotFoundError):
        return (
            "Tesseract не найден. Установите Tesseract OCR или передайте путь к tesseract.exe "
            "через --tesseract."
        )
    if isinstance(exc, pytesseract.TesseractError):
        return f"Ошибка Tesseract OCR: {raw_message}"

    return raw_message
