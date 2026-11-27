
from typing import List

class Dossier:
    def __init__(self, dossier_id: str, path: str):
        self.dossier_id = dossier_id
        self.path = path
        self.files: List[str] = []
        self.detected_bank: str | None = None

    def __repr__(self):
        return f"Dossier({self.dossier_id}, {len(self.files)} files)"