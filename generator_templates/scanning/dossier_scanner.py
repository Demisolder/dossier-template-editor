# dossier_scanner.py
import os
from pathlib import Path
from typing import List
from generator_templates.core import Dossier
from generator_templates.core.bank_template import TemplateLibrary
from generator_templates.scanning.path_parser import parse_path

SUPPORTED_DOC_EXT = {'.pdf', '.tif', '.tiff', '.png', '.jpg', '.jpeg'}


def collect_supported_files(folder: str, recursive: bool = True) -> List[str]:
    """Оставляем как было — только расширения."""
    result = []
    if recursive:
        for dirpath, _, filenames in os.walk(folder):
            for f in filenames:
                if os.path.splitext(f)[1].lower() in SUPPORTED_DOC_EXT:
                    result.append(os.path.join(dirpath, f))
    else:
        for f in os.listdir(folder):
            full = os.path.join(folder, f)
            if os.path.isfile(full) and os.path.splitext(full)[1].lower() in SUPPORTED_DOC_EXT:
                result.append(full)
    return result


def scan_root(root_path: str, lib: TemplateLibrary) -> tuple[list[Dossier], list[dict]]:
    """Новая сигнатура: (dossiers, errors). Требует TemplateLibrary."""
    if not os.path.isdir(root_path):
        return [], []

    groups: dict[tuple, Dossier] = {}
    errors: list[dict] = []

    for path in collect_supported_files(root_path):
        rel = Path(path).relative_to(root_path)
        segments = list(rel.parts)
        res = parse_path(segments, lib)

        if res.error == 'bank_unknown':
            errors.append({"file": str(rel), "reason": "bank_unknown"})
            continue
        if res.error == 'contract_unknown':
            errors.append({"file": str(rel), "reason": "contract_unknown",
                           "bank": res.bank_name})
            continue

        key = (res.bank_name, res.contract_id)
        if key not in groups:
            groups[key] = Dossier(
                contract_id=res.contract_id,
                bank_name=res.bank_name,
                root_path=str(rel.parent) if rel.parent else "",
            )
            groups[key].bank_template = res.bank_template
        groups[key].files.append(path)

    return list(groups.values()), errors