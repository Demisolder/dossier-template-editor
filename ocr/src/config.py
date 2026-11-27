from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


NO_TEXT_PLACEHOLDER = "[Текст не распознан]"


@dataclass(frozen=True)
class AppConfig:
    input_dir: Path
    output_dir: Path
    report_dir: Path
    project_root: Path
    dpi: int = 300
    lang: str = "rus+eng"
    tesseract_path: Path | None = None
    poppler_path: Path | None = None
    psm: int = 6
    oem: int = 3
    preprocess: bool = False
    recursive: bool = False
    extract_fields: bool = False
    clean_output: bool = False

    @property
    def tesseract_config(self) -> str:
        return f"--oem {self.oem} --psm {self.psm}"

    @property
    def poppler_path_arg(self) -> str | None:
        return str(self.poppler_path) if self.poppler_path else None


@dataclass
class OcrResult:
    file_name: str
    file_path: str
    file_size_mb: float
    pages: int
    duration_seconds: float
    avg_seconds_per_page: float
    output_docx: str
    output_txt: str
    status: str
    error: str = ""
    output_ocr_json: str = ""
    output_extracted_json: str = ""
    extraction_result: dict | None = None

    def as_csv_row(self) -> dict[str, str]:
        return {
            "file_name": self.file_name,
            "file_path": self.file_path,
            "file_size_mb": f"{self.file_size_mb:.3f}",
            "pages": str(self.pages),
            "duration_seconds": f"{self.duration_seconds:.2f}",
            "avg_seconds_per_page": f"{self.avg_seconds_per_page:.2f}",
            "output_docx": self.output_docx,
            "output_txt": self.output_txt,
            "status": self.status,
            "error": self.error,
        }
