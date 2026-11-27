# scanning/__init__.py
"""Обход папок: поиск досье и поддерживаемых файлов."""
from .dossier_scanner import scan_root, collect_supported_files, is_dossier_folder_name

__all__ = ["scan_root", "collect_supported_files", "is_dossier_folder_name"]