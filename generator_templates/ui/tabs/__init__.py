# ui/tabs/__init__.py
"""Вкладки редактора. Каждая — отдельный BaseTab."""
from .base import BaseTab
from .bank_tab import BankTab
from .documents_tab import DocumentsTab
from .variables_tab import VariablesTab
from .test_tab import TestTab
from .batch_tab import BatchTab

__all__ = ["BaseTab", "BankTab", "DocumentsTab", "VariablesTab", "TestTab", "BatchTab"]