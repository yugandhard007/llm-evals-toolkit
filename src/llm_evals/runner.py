"""Run a target over a dataset and score every output."""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .schema import Case, CaseResult, Score
from .scorers.base import Scorer
from .targets import Target


@dataclass
class RunResult:
    name: str
    results: list[CaseResult]
    started_at: str = ""
    duration_s: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)  # model names, config, git sha...

    @property
    def scorer_names(self) -> list[str]:
        names: list[str] = []
        for r in self.results:
            for s in r.scores:
                if s.scorer not in names:
                    names.append(s.scorer)
        return names

    def passes(self, scorer: str) -> dict[str, bool]:
        out = {}
        for r in self.results:
            s = r.score(scorer)
            if s is not None:
                out[r.case.id] = s.passed
        return out

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "name": self.name,
            "started_at": self.started_at,
            "duration_s": self.duration_s,
            "meta": self.meta,
            "results": [r.to_dict() for r in self.results],
        }
        path.write_text(json.dumps(payload, indent=2))
        return path

    @classmethod
    def load(cls, path: str | Path) -> "RunResult":
        d = json.loads(Path(path).read_text())
        return cls(
            name=d["name"],
            results=[CaseResult.from_dict(r) for r in d["results"]],
            started_at=d.get("started_at", ""),
            duration_s=d.get("duration_s", 0.0),
            meta=d.get("meta", {}),
        )


def _score_safely(scorer: Scorer, case: Case, output) -> Score:
    try:
        return scorer(case, output)
    except Exception as exc:  # a broken scorer is reported, not hidden
        return Score(getattr(scorer, "name", "scorer"), 0.0, False, f"scorer error: {exc!r}")


def run_eval(
    name: str,
    cases: list[Case],
    target: Target,
    scorers: list[Scorer],
    workers: int = 4,
    meta: dict[str, Any] | None = None,
    progress: bool = False,
) -> RunResult:
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    t0 = time.perf_counter()

    def one(case: Case) -> CaseResult:
        output = target(case)
        result = CaseResult(case, output, [_score_safely(s, case, output) for s in scorers])
        if progress:
            mark = "." if all(s.passed for s in result.scores) else "F"
            print(mark, end="", flush=True)
        return result

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = list(pool.map(one, cases))  # map keeps dataset order
    if progress:
        print()
    return RunResult(name, results, started, time.perf_counter() - t0, meta or {})
