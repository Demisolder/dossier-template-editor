from __future__ import annotations

import importlib
import logging
import shutil
from pathlib import Path

from .config import AppConfig


class UserInputError(RuntimeError):
    """Raised when CLI input cannot be used."""


class DependencyCheckError(RuntimeError):
    """Raised when Python or system OCR dependencies are unavailable."""


def configure_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%H:%M:%S",
    )


def normalize_path(value: str) -> Path:
    return Path(value).expanduser().resolve()


def normalize_optional_path(value: str | None) -> Path | None:
    if not value:
        return None
    return normalize_path(value)


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def validate_input_dir(input_dir: Path) -> None:
    if not input_dir.exists():
        raise UserInputError(f"Input-папка не найдена: {input_dir}")
    if not input_dir.is_dir():
        raise UserInputError(f"Путь --input должен указывать на папку: {input_dir}")


def find_pdf_files(input_dir: Path, recursive: bool) -> list[Path]:
    candidates = input_dir.rglob("*") if recursive else input_dir.iterdir()
    return sorted(
        [path for path in candidates if path.is_file() and path.suffix.lower() == ".pdf"],
        key=lambda item: str(item).lower(),
    )


def get_file_size_mb(path: Path) -> float:
    return path.stat().st_size / (1024 * 1024)


def build_output_paths(pdf_path: Path, output_dir: Path, used_names: set[str]) -> tuple[Path, Path]:
    base_name = pdf_path.stem
    candidate = base_name
    counter = 2

    while candidate.lower() in used_names:
        candidate = f"{base_name}_{counter}"
        counter += 1

    used_names.add(candidate.lower())
    return output_dir / f"{candidate}.docx", output_dir / f"{candidate}.txt"


def split_tesseract_lang(lang: str) -> list[str]:
    return [part.strip() for part in lang.split("+") if part.strip()]


def validate_python_packages(include_extraction: bool = False) -> None:
    required_modules = {
        "pytesseract": "pytesseract",
        "pdf2image": "pdf2image",
        "PIL": "Pillow",
        "docx": "python-docx",
    }
    if include_extraction:
        required_modules.update(
            {
                "natasha": "natasha",
                "rapidfuzz": "rapidfuzz",
            }
        )
    missing: list[str] = []

    for module_name, package_name in required_modules.items():
        try:
            importlib.import_module(module_name)
        except ImportError:
            missing.append(package_name)

    if missing:
        joined = ", ".join(missing)
        raise DependencyCheckError(
            "Не установлены Python-зависимости: "
            f"{joined}.\n"
            "Установите их из папки проекта командой:\n"
            "  pip install -r requirements.txt"
        )


def configure_tesseract(tesseract_path: Path | None) -> None:
    if not tesseract_path:
        return
    if not tesseract_path.is_file():
        raise DependencyCheckError(
            "Переданный путь к Tesseract не найден или не является файлом:\n"
            f"  {tesseract_path}\n"
            "Укажите путь к tesseract.exe через --tesseract."
        )

    import pytesseract

    pytesseract.pytesseract.tesseract_cmd = str(tesseract_path)


def validate_tesseract(lang: str) -> None:
    import pytesseract

    try:
        version = pytesseract.get_tesseract_version()
    except pytesseract.TesseractNotFoundError as exc:
        raise DependencyCheckError(
            "Tesseract OCR не найден.\n"
            "Установите Tesseract OCR для Windows и добавьте tesseract.exe в PATH "
            "или передайте путь вручную:\n"
            '  python run_ocr.py --input "C:\\OCR_TEST\\input" '
            '--tesseract "C:\\Program Files\\Tesseract-OCR\\tesseract.exe"'
        ) from exc
    except Exception as exc:
        raise DependencyCheckError(f"Не удалось запустить Tesseract OCR: {exc}") from exc

    try:
        available_languages = set(pytesseract.get_languages(config=""))
    except Exception as exc:
        raise DependencyCheckError(
            "Tesseract найден, но список языков получить не удалось.\n"
            "Проверьте установку Tesseract и выполните:\n"
            "  tesseract --list-langs"
        ) from exc

    required_languages = set(split_tesseract_lang(lang))
    missing_languages = sorted(required_languages - available_languages)
    if missing_languages:
        raise DependencyCheckError(
            "В Tesseract не найдены языковые пакеты: "
            f"{', '.join(missing_languages)}.\n"
            "Для режима rus+eng обязательно должны быть доступны rus и eng.\n"
            "Проверьте языки командой:\n"
            "  tesseract --list-langs\n"
            "Если rus отсутствует, установите rus.traineddata в папку tessdata."
        )

    logging.info("Tesseract доступен: %s", version)
    logging.info("Языки Tesseract доступны: %s", ", ".join(sorted(required_languages)))


def validate_poppler(poppler_path: Path | None) -> None:
    if poppler_path:
        if not poppler_path.is_dir():
            raise DependencyCheckError(
                "Переданный путь к Poppler не найден или не является папкой:\n"
                f"  {poppler_path}\n"
                "Укажите путь к папке bin, где лежат pdfinfo.exe и pdftoppm.exe."
            )
        pdfinfo_path = poppler_path / "pdfinfo.exe"
        pdftoppm_path = poppler_path / "pdftoppm.exe"
        if not pdfinfo_path.is_file() or not pdftoppm_path.is_file():
            raise DependencyCheckError(
                "В папке Poppler не найдены pdfinfo.exe и/или pdftoppm.exe:\n"
                f"  {poppler_path}\n"
                "Передайте путь именно к poppler\\Library\\bin или добавьте эту папку в PATH."
            )
        logging.info("Poppler доступен: %s", poppler_path)
        return

    pdfinfo = shutil.which("pdfinfo") or shutil.which("pdfinfo.exe")
    pdftoppm = shutil.which("pdftoppm") or shutil.which("pdftoppm.exe")
    if not pdfinfo or not pdftoppm:
        raise DependencyCheckError(
            "Poppler не найден: pdfinfo/pdftoppm недоступны в PATH.\n"
            "Установите Poppler для Windows и добавьте папку bin в PATH "
            "или передайте путь вручную:\n"
            '  python run_ocr.py --input "C:\\OCR_TEST\\input" '
            '--poppler "C:\\poppler\\Library\\bin"\n'
            "Если при обработке появляется ошибка Unable to get page count, "
            "обычно это означает проблему с Poppler или недоступный PDF."
        )
    logging.info("Poppler доступен через PATH.")


def validate_runtime_dependencies(config: AppConfig) -> None:
    validate_python_packages(include_extraction=config.extract_fields)
    configure_tesseract(config.tesseract_path)
    validate_tesseract(config.lang)
    validate_poppler(config.poppler_path)


def sanitize_text(text: str) -> str:
    valid_chars: list[str] = []
    for char in text:
        codepoint = ord(char)
        is_valid_xml_char = (
            codepoint in {0x09, 0x0A, 0x0D}
            or 0x20 <= codepoint <= 0xD7FF
            or 0xE000 <= codepoint <= 0xFFFD
            or 0x10000 <= codepoint <= 0x10FFFF
        )
        valid_chars.append(char if is_valid_xml_char else " ")
    return "".join(valid_chars)


def single_line(value: str) -> str:
    return " ".join(value.split())


def print_final_summary(
    total: int,
    success: int,
    errors: int,
    output_dir: Path,
    csv_path: Path,
    report_path: Path,
    extraction_csv_path: Path | None = None,
) -> None:
    print()
    print("Итог OCR-запуска")
    print(f"PDF найдено: {total}")
    print(f"Успешно обработано: {success}")
    print(f"С ошибкой: {errors}")
    print(f"Папка output: {output_dir}")
    print(f"CSV-отчёт: {csv_path}")
    if extraction_csv_path:
        print(f"CSV извлечённых полей: {extraction_csv_path}")
    print(f"Markdown-отчёт: {report_path}")


def print_clean_final_summary(
    word_path: Path,
    csv_path: Path,
    report_path: Path,
    json_path: Path | None = None,
) -> None:
    print(flush=True)
    print("Done.", flush=True)
    print(f"Word: {word_path}", flush=True)
    print(f"CSV: {csv_path}", flush=True)
    if json_path:
        print(f"JSON: {json_path}", flush=True)
    print(f"Report: {report_path}", flush=True)
