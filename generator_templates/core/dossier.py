
from typing import List

class Dossier:
    def __init__(self, contract_id, bank_name, root_path):
        self.contract_id = contract_id
        self.bank_name = bank_name
        self.root_path = root_path
        self.files: List[str] = []
        self.bank_template = None
        self.warnings: List[str] = []  # «contract_not_in_text», «no_data» и т.п.
        self.confidence: str  # 'high' | 'medium' | 'low' | 'error'

    def __repr__(self):
        return f"Dossier({self.contract_id}, {len(self.files)} files)"