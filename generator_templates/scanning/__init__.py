# scanning/__init__.py
"""Обход папок: поиск досье и поддерживаемых файлов."""
from .dossier_scanner import scan_root, collect_supported_files

__all__ = ["scan_root", "collect_supported_files"]