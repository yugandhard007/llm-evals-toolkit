"""Load test cases from JSONL or YAML."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from .schema import Case


def load_cases(path: str | Path) -> list[Case]:
    path = Path(path)
    if path.suffix == ".jsonl":
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    elif path.suffix in {".yaml", ".yml"}:
        rows = yaml.safe_load(path.read_text())
    elif path.suffix == ".json":
        rows = json.loads(path.read_text())
    else:
        raise ValueError(f"Unsupported dataset format: {path.suffix}")

    cases = [Case.from_dict(r) for r in rows]
    ids = [c.id for c in cases]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"Duplicate case ids in {path}: {sorted(dupes)}")
    return cases


def filter_by_tag(cases: list[Case], tag: str) -> list[Case]:
    return [c for c in cases if tag in c.tags]
