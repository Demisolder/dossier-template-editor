from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass
class PersonCandidate:
    text: str
    source: str
    score: int
    page: int
    context: str
    source_text: str = ""
    normal: str = ""
    start: int | None = None
    stop: int | None = None
    context_before: str = ""
    context_after: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class ExtractionCsvRow:
    file_name: str
    person_fio: str
    person_source: str
    person_confidence: str
    person_score: int
    statement_found: bool
    statement_subject: str
    statement_text_preview: str
    statement_confidence: str
    status: str
    error: str = ""

    def as_csv_row(self) -> dict[str, str]:
        return {
            "file_name": self.file_name,
            "person_fio": self.person_fio,
            "person_source": self.person_source,
            "person_confidence": self.person_confidence,
            "person_score": str(self.person_score),
            "statement_found": "yes" if self.statement_found else "no",
            "statement_subject": self.statement_subject,
            "statement_text_preview": self.statement_text_preview,
            "statement_confidence": self.statement_confidence,
            "status": self.status,
            "error": self.error,
        }
