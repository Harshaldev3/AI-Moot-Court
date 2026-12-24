from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from app.config import settings
from app.models.case import LegalSource, MootCase


class CaseLoader:
    """Loads and caches curated Indian Law Moot Court cases from JSON files."""

    def __init__(self, cases_dir: Optional[Path] = None) -> None:
        self.cases_dir = cases_dir or settings.cases_dir
        self._cases: Dict[str, MootCase] = {}
        self.reload()

    def reload(self) -> None:
        self._cases.clear()
        if not self.cases_dir.exists():
            return
        for path in sorted(self.cases_dir.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            case = MootCase.model_validate(data)
            self._cases[case.case_id] = case

    def list_cases(self) -> List[MootCase]:
        return list(self._cases.values())

    def get_case(self, case_id: str) -> Optional[MootCase]:
        return self._cases.get(case_id)


def load_legal_corpus(corpus_path: Optional[Path] = None) -> List[LegalSource]:
    path = corpus_path or settings.legal_corpus_path
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [LegalSource.model_validate(item) for item in raw]


case_loader = CaseLoader()
