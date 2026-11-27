from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from src.clean_output_writer import write_clean_csv_report, write_clean_docx, write_clean_json_report
from src.config import AppConfig, OcrResult
from src.extraction_report_writer import write_extraction_csv_report
from src.report_writer import write_csv_report, write_markdown_report
from src.utils import (
    DependencyCheckError,
    UserInputError,
    build_output_paths,
    configure_logging,
    ensure_dir,
    find_pdf_files,
    get_file_size_mb,
    normalize_optional_path,
    normalize_path,
    print_final_summary,
    print_clean_final_summary,
    single_line,
    validate_input_dir,
    validate_runtime_dependencies,
)


PROJECT_ROOT = Path(__file__).resolve().parent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Локальный тестовый стенд OCR для русских PDF-сканов через Tesseract.",
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Путь к папке с PDF-файлами.",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Путь к папке результата. Если не указан, используется папка output рядом с run_ocr.py.",
    )
    parser.add_argument(
        "--dpi",
        type=int,
        default=300,
        help="DPI для конвертации страниц PDF в изображения. По умолчанию: 300.",
    )
    parser.add_argument(
        "--lang",
        default="rus+eng",
        help="Языки OCR для Tesseract. По умолчанию: rus+eng.",
    )
    parser.add_argument(
        "--tesseract",
        default=None,
        help="Ручной путь к tesseract.exe, если Tesseract не добавлен в PATH.",
    )
    parser.add_argument(
        "--poppler",
        default=None,
        help="Ручной путь к папке poppler/bin, если Poppler не добавлен в PATH.",
    )
    parser.add_argument(
        "--psm",
        type=int,
        default=6,
        help="Page Segmentation Mode для Tesseract. По умолчанию: 6.",
    )
    parser.add_argument(
        "--oem",
        type=int,
        default=3,
        help="OCR Engine Mode для Tesseract. По умолчанию: 3.",
    )
    parser.add_argument(
        "--preprocess",
        action="store_true",
        help="Включить простую предобработку изображения: grayscale + autocontrast.",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="Искать PDF во вложенных папках.",
    )
    parser.add_argument(
        "--extract-fields",
        action="store_true",
        help="После OCR извлечь главное ФИО и текст заявления в JSON/CSV.",
    )
    parser.add_argument(
        "--clean-output",
        action="store_true",
        help="Основной рабочий режим: создать clean result.csv/result.docx/result.json и полные OCR Word-файлы в output без debug JSON.",
    )
    return parser.parse_args()


def build_config(args: argparse.Namespace) -> AppConfig:
    if args.dpi <= 0:
        raise UserInputError("Параметр --dpi должен быть положительным числом.")
    if not args.lang.strip():
        raise UserInputError("Параметр --lang не должен быть пустым.")
    if args.oem not in {0, 1, 2, 3}:
        raise UserInputError("Параметр --oem должен быть одним из значений: 0, 1, 2, 3.")
    if args.psm < 0 or args.psm > 13:
        raise UserInputError("Параметр --psm должен быть в диапазоне от 0 до 13.")

    output_dir = normalize_path(args.output) if args.output else PROJECT_ROOT / "output"

    return AppConfig(
        input_dir=normalize_path(args.input),
        output_dir=output_dir,
        report_dir=PROJECT_ROOT / "Report_md",
        project_root=PROJECT_ROOT,
        dpi=args.dpi,
        lang=args.lang,
        tesseract_path=normalize_optional_path(args.tesseract),
        poppler_path=normalize_optional_path(args.poppler),
        psm=args.psm,
        oem=args.oem,
        preprocess=args.preprocess,
        recursive=args.recursive,
        extract_fields=args.extract_fields or args.clean_output,
        clean_output=args.clean_output,
    )


def build_dependency_error_results(
    pdf_files: list[Path],
    config: AppConfig,
    error: str,
) -> list[OcrResult]:
    results: list[OcrResult] = []
    used_names: set[str] = set()
    for pdf_path in pdf_files:
        output_docx, output_txt = build_output_paths(pdf_path, config.output_dir, used_names)
        results.append(
            OcrResult(
                file_name=pdf_path.name,
                file_path=str(pdf_path),
                file_size_mb=get_file_size_mb(pdf_path),
                pages=0,
                duration_seconds=0.0,
                avg_seconds_per_page=0.0,
                output_docx=str(output_docx),
                output_txt=str(output_txt),
                status="error",
                error=single_line(error),
            )
        )
    return results


def main() -> int:
    args = parse_args()
    configure_logging(level=logging.WARNING if args.clean_output else logging.INFO)

    try:
        config = build_config(args)
        ensure_dir(config.output_dir)
        ensure_dir(config.report_dir)
        validate_input_dir(config.input_dir)
        pdf_files = find_pdf_files(config.input_dir, config.recursive)
    except UserInputError as exc:
        logging.error(str(exc))
        return 1

    logging.info("Найдено PDF: %s", len(pdf_files))

    if not pdf_files:
        if config.clean_output:
            csv_path = write_clean_csv_report(config.output_dir, [])
            docx_path = write_clean_docx(config.output_dir, [])
            json_path = write_clean_json_report(config.output_dir, [], config.input_dir)
            report_path = write_markdown_report(
                config=config,
                results=[],
                csv_path=csv_path,
                run_note="Clean-output OCR-запуск не выполнялся: в input-папке PDF-файлы не найдены.",
            )
            print_clean_final_summary(docx_path, csv_path, report_path, json_path=json_path)
            logging.error("В папке %s PDF-файлы не найдены.", config.input_dir)
            return 1

        csv_path = write_csv_report(config.output_dir, [])
        extraction_csv_path = (
            write_extraction_csv_report(config.output_dir, []) if config.extract_fields else None
        )
        report_path = write_markdown_report(
            config=config,
            results=[],
            csv_path=csv_path,
            extraction_csv_path=extraction_csv_path,
            run_note="Тестовый OCR-запуск не выполнялся: в input-папке PDF-файлы не найдены.",
        )
        print_final_summary(
            total=0,
            success=0,
            errors=0,
            output_dir=config.output_dir,
            csv_path=csv_path,
            report_path=report_path,
            extraction_csv_path=extraction_csv_path,
        )
        logging.error("В папке %s PDF-файлы не найдены.", config.input_dir)
        return 1

    try:
        validate_runtime_dependencies(config)
    except DependencyCheckError as exc:
        logging.error(str(exc))
        results = build_dependency_error_results(pdf_files, config, str(exc))
        if config.clean_output:
            csv_path = write_clean_csv_report(config.output_dir, results)
            docx_path = write_clean_docx(config.output_dir, results)
            json_path = write_clean_json_report(config.output_dir, results, config.input_dir)
            report_path = write_markdown_report(
                config=config,
                results=results,
                csv_path=csv_path,
                run_note="Clean-output OCR-запуск не выполнялся: не пройдены проверки окружения.",
            )
            print_clean_final_summary(docx_path, csv_path, report_path, json_path=json_path)
            return 2

        csv_path = write_csv_report(config.output_dir, results)
        extraction_csv_path = (
            write_extraction_csv_report(config.output_dir, results) if config.extract_fields else None
        )
        report_path = write_markdown_report(
            config=config,
            results=results,
            csv_path=csv_path,
            extraction_csv_path=extraction_csv_path,
            run_note="Тестовый OCR-запуск не выполнялся: не пройдены проверки окружения.",
        )
        print_final_summary(
            total=len(pdf_files),
            success=0,
            errors=len(pdf_files),
            output_dir=config.output_dir,
            csv_path=csv_path,
            report_path=report_path,
            extraction_csv_path=extraction_csv_path,
        )
        return 2

    from src.pdf_processor import process_pdfs

    results = process_pdfs(pdf_files, config)
    if config.clean_output:
        csv_path = write_clean_csv_report(config.output_dir, results)
        docx_path = write_clean_docx(config.output_dir, results)
        json_path = write_clean_json_report(config.output_dir, results, config.input_dir)
        report_path = write_markdown_report(
            config=config,
            results=results,
            csv_path=csv_path,
            run_note="Clean-output OCR-запуск выполнялся через CLI.",
        )
        print_clean_final_summary(docx_path, csv_path, report_path, json_path=json_path)
        return 0

    csv_path = write_csv_report(config.output_dir, results)
    extraction_csv_path = (
        write_extraction_csv_report(config.output_dir, results) if config.extract_fields else None
    )
    report_path = write_markdown_report(
        config=config,
        results=results,
        csv_path=csv_path,
        extraction_csv_path=extraction_csv_path,
        run_note="Тестовый OCR-запуск выполнялся через CLI.",
    )

    success_count = sum(1 for item in results if item.status == "success")
    error_count = len(results) - success_count
    print_final_summary(
        total=len(results),
        success=success_count,
        errors=error_count,
        output_dir=config.output_dir,
        csv_path=csv_path,
        report_path=report_path,
        extraction_csv_path=extraction_csv_path,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
