# classDossierScanner.py
import os
import re
from typing import List


SUPPORTED_DOC_EXT = {'.pdf', '.tif', '.tiff', '.png', '.jpg', '.jpeg'}
SKIP_EXT = {'.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.rtf', '.odt', '.txt'}
DOSSIER_NAME_RE = re.compile(r'(№|номер)\s*\d+', re.IGNORECASE)


class Dossier:
    def __init__(self, dossier_id: str, path: str):
        self.dossier_id = dossier_id
        self.path = path
        self.files: List[str] = []
        self.detected_bank: str | None = None

    def __repr__(self):
        return f"Dossier({self.dossier_id}, {len(self.files)} files)"


def is_dossier_folder_name(name: str) -> bool:
    """Похоже ли имя папки на досье (ФИО №договора / №договора)."""
    return bool(DOSSIER_NAME_RE.search(name))


def collect_supported_files(folder: str, recursive: bool = True) -> List[str]:
    """PDF/TIFF/PNG/JPEG, без Word/Excel."""
    result = []
    if recursive:
        for dirpath, _, filenames in os.walk(folder):
            for f in filenames:
                if os.path.splitext(f)[1].lower() in SUPPORTED_DOC_EXT:
                    result.append(os.path.join(dirpath, f))
    else:
        for f in os.listdir(folder):
            full = os.path.join(folder, f)
            if os.path.isfile(full) and os.path.splitext(f)[1].lower() in SUPPORTED_DOC_EXT:
                result.append(full)
    return result


def scan_root(root_path: str) -> List[Dossier]:
    """
    Возвращает список досье из папки:
      - подпапка с "№"/"номер" в названии → одно досье
      - одиночный файл → одно досье
      - подпапка без "№" → рекурсивно ищем досье внутри
    Word/Excel игнорируются.
    """
    result: List[Dossier] = []
    if not os.path.isdir(root_path):
        return result

    # Сама папка — досье?
    if is_dossier_folder_name(os.path.basename(root_path.rstrip(os.sep))):
        d = Dossier(os.path.basename(root_path.rstrip(os.sep)), root_path)
        d.files = collect_supported_files(root_path)
        if d.files:
            result.append(d)
        return result

    for name in sorted(os.listdir(root_path)):
        full = os.path.join(root_path, name)
        if os.path.isfile(full):
            if os.path.splitext(name)[1].lower() in SUPPORTED_DOC_EXT:
                d = Dossier(os.path.splitext(name)[0], full)
                d.files = [full]
                result.append(d)
            continue

        if is_dossier_folder_name(name):
            d = Dossier(name, full)
            d.files = collect_supported_files(full)
            if d.files:
                result.append(d)
        else:
            # это папка банка / контейнер — рекурсивно ищем досье
            result.extend(scan_root(full))

    return result