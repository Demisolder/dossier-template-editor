# scanning/batch_runner.py
"""Общая логика прогона досье. Без tkinter — зовётся из UI и CLI."""
import logging
from generator_templates.core.global_variables import GLOBAL_DOC_TYPE


def build_row(state, dossier, forced_bank=None) -> dict | None:
    """Возвращает строку отчёта или None, если нет данных."""
    if not dossier.files:
        return None

    found, detected_bank, detected_types, _, _ = state.parse_dossier_group(
        dossier.files, forced_bank or dossier.bank_template,
    )

    # приоритет: путь (dossier.bank_name) → текст (detected_bank)
    bank_name = dossier.bank_name or (detected_bank.bank_name if detected_bank else "")
    confidence = "high"
    warnings = []

    if not bank_name:
        warnings.append("bank_unknown"); confidence = "error"
    if not dossier.contract_id:
        warnings.append("contract_unknown"); confidence = "error"

    # все телефоны / почты — из суммарного текста
    full_text = ""
    for f in dossier.files:
        full_text += state.text_cache.get(f, "") + "\n"

    from generator_templates.search.field_extractors import (
        extract_all_phones, extract_all_emails,
    )
    phones = extract_all_phones(full_text)
    emails = extract_all_emails(full_text)

    if not phones and not emails:
        warnings.append("no_data")
        return None   # ← не выводим в отчёт, но в errors пишем (см. ниже)

    return {
        "bank": bank_name,
        "contract_id": dossier.contract_id or "",
        "phones": "; ".join(phones),
        "emails": "; ".join(emails),
        "source_files": "\n".join(dossier.files),
        "confidence": confidence,
        "warnings": "; ".join(warnings),
    }


def run_dossiers(state, dossiers, forced_bank=None) -> tuple[list[dict], list[dict]]:
    rows, errors = [], []
    for d in dossiers:
        try:
            row = build_row(state, d, forced_bank)
            if row:
                rows.append(row)
            else:
                errors.append({"file": "; ".join(d.files),
                                "reason": "no_data",
                                "bank": d.bank_name or "",
                                "detail": d.contract_id or ""})
        except Exception as e:
            logging.exception("dossier failed: %s", d)
            errors.append({"file": "; ".join(d.files),
                            "reason": "exception",
                            "bank": d.bank_name or "",
                            "detail": str(e)})
        finally:
            # ОЧИСТКА ПАМЯТИ: удаляем страницы и текст этого досье из RAM
            for f in d.files:
                state.clear_page_cache_for(f)
    return rows, errors