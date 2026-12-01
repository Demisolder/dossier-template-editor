# scanning/path_parser.py
"""Парсинг пути: банк + contract_id. Общая точка для UI и CLI."""
import re
from dataclasses import dataclass
from typing import Optional
from generator_templates.core.bank_template import BankTemplate, TemplateLibrary


PREFIX_FIO_RE = re.compile(r'^[\s\-]*ФИО[\s\-]*', re.IGNORECASE)
OCR_DIGIT_MAP = str.maketrans({
    'О':'0','O':'0','о':'0','o':'0','I':'1','l':'1','З':'3','з':'3',
})


def clean_name(name: str) -> str:
    """Убрать «ФИО», тире и пробелы В НАЧАЛЕ. Остальное не трогаем.

    ФИО-00145-15-00063-08   → 00145-15-00063-08
    ФИО- 31-00673           → 31-00673
    00145-15-00063-08       → без изменений
    АА34247324              → без изменений
    """
    return PREFIX_FIO_RE.sub('', name).strip()


def _apply_rule_to_contract(tpl: BankTemplate, segments: list[str]):
    """Прогоняет contract_rules по порядку, первое совпадение — финал."""
    filename = segments[-1]
    folders = segments[:-1]
    cleaned_folders = [clean_name(f) for f in folders]
    cleaned_filename = clean_name(filename)

    for rule in tpl.contract_rules:
        rx = re.compile(rule["pattern"])
        grp = rule.get("group", 1)
        if rule.get("source") == "folder":
            for idx in range(len(folders) - 1, -1, -1):
                for variant in (folders[idx], cleaned_folders[idx]):
                    m = rx.search(variant)
                    if m:
                        try:
                            val = m.group(grp)
                        except IndexError:
                            val = m.group(0)  # Если группы нет, берем всё совпадение
                        return val, rule, idx
        else:  # source == "filename"
            for variant in (filename, cleaned_filename):
                m = rx.search(variant)
                if m:
                    try:
                        val = m.group(grp)
                    except IndexError:
                        val = m.group(0)  # Если группы нет, берем всё совпадение
                    return val, rule, len(segments) - 1
    return None, None, None


@dataclass
class PathParseResult:
    bank_template: Optional[BankTemplate]
    bank_name: Optional[str]
    matched_alias: Optional[str]
    alias_seg_count: int
    contract_id: Optional[str]
    matched_rule: Optional[dict]
    contract_seg_idx: Optional[int]
    error: Optional[str]      # 'bank_unknown' | 'contract_unknown' | None


def _koala_bank(segments: list[str], lib: TemplateLibrary):
    """Коала/<вторая папка> — все вторые папки под Коала считаются банками."""
    if len(segments) < 2:
        return None
    if segments[0].lower() != 'коала':
        return None
    second = segments[1]
    for tpl in lib.templates:
        for alias in tpl.path_aliases:
            if alias.lower() in (f"коала/{second.lower()}", second.lower()):
                return tpl, f"Коала/{second}", 2
    return None


def parse_path(segments: list[str], lib: TemplateLibrary) -> PathParseResult:
    # 1) спец-случай Коала
    koala = _koala_bank(segments, lib)
    if koala:
        tpl, alias, seg_count = koala
        contract, rule, seg_idx = _apply_rule_to_contract(tpl, segments)
        return PathParseResult(
            bank_template=tpl, bank_name=tpl.bank_name,
            matched_alias=alias, alias_seg_count=seg_count,
            contract_id=contract, matched_rule=rule,
            contract_seg_idx=seg_idx,
            error=None if contract else 'contract_unknown',
        )

    # 2) обычный матч алиасов
    tpl, n = lib.detect_bank_from_path(segments)
    if tpl is None:
        return PathParseResult(None, None, None, 0, None, None, None, 'bank_unknown')

    contract, rule, seg_idx = _apply_rule_to_contract(tpl, segments)
    return PathParseResult(
        bank_template=tpl, bank_name=tpl.bank_name,
        matched_alias=tpl.path_aliases[0] if tpl.path_aliases else None,
        alias_seg_count=n,
        contract_id=contract, matched_rule=rule,
        contract_seg_idx=seg_idx,
        error=None if contract else 'contract_unknown',
    )


def contract_in_text(contract: str, text: str) -> bool:
    """Есть ли номер договора в тексте (с нормализацией типичных OCR-ошибок)."""
    if not contract or not text:
        return False
    needle = re.sub(r'[^\w]', '', contract).lower()
    hay = re.sub(r'[^\w]', '', text).translate(OCR_DIGIT_MAP).lower()
    return needle in hay