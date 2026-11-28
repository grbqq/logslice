"""Çıktı yazıcıları: JSONL, CSV, NDJSON."""

from __future__ import annotations

import csv
import json
import sys
from typing import Any, Dict, Iterable, List, Optional


class JSONLWriter:
    def __init__(self, path: Optional[str] = None) -> None:
        self.fh = open(path, "w", encoding="utf-8") if path else sys.stdout
        self._own = path is not None
        self.count = 0

    def write(self, row: Dict[str, Any]) -> None:
        self.fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        self.count += 1

    def close(self) -> None:
        if self._own:
            self.fh.close()


class CSVWriter:
    def __init__(self, path: Optional[str], columns: List[str]) -> None:
        self.fh = open(path, "w", encoding="utf-8", newline="") if path else sys.stdout
        self._own = path is not None
        self.writer = csv.DictWriter(self.fh, fieldnames=columns, extrasaction="ignore")
        self.writer.writeheader()
        self.count = 0

    def write(self, row: Dict[str, Any]) -> None:
        clean = {}
        for k, v in row.items():
            if isinstance(v, (dict, list)):
                clean[k] = json.dumps(v, ensure_ascii=False)
            else:
                clean[k] = v
        self.writer.writerow(clean)
        self.count += 1

    def close(self) -> None:
        if self._own:
            self.fh.close()
