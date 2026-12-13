"""Shared harness: cases, results, timing and the report (EV-1, FR-EVAL-01 to 03 and 05).

First version built with U3's suites (U3 Tier 2, 2026-12-13); U5 extends it with the judge model
and the coverage report. Evaluation data lives only in eval/; nothing in app/ imports it.
"""

from __future__ import annotations

import json
import os
import statistics
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import get_settings

ROOT = Path(__file__).parents[1]
CASES = ROOT / "cases"
REPORTS = ROOT / "reports"


@dataclass
class EvalConfig:
    final: bool = False
    limit: int | None = None

    @property
    def split(self) -> str:
        return "final" if self.final else "dev"


def load_cases(suite: str, config: EvalConfig) -> list[dict[str, Any]]:
    """Every case in eval/cases/<split>/<suite>/*.json, in file order."""
    folder = CASES / config.split / suite
    cases: list[dict[str, Any]] = []
    for path in sorted(folder.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for case in data["cases"]:
            case.setdefault("reviewed", data.get("reviewed", True))
            case.setdefault("id", f"{path.stem}-{len(cases) + 1}")
            cases.append(case)
    return cases[: config.limit] if config.limit else cases


@dataclass
class SuiteResult:
    suite: str
    counts: dict[str, int] = field(default_factory=dict)  # numerator name -> count
    totals: dict[str, int] = field(default_factory=dict)  # numerator name -> denominator
    extra: dict[str, Any] = field(default_factory=dict)
    failures: list[dict[str, Any]] = field(default_factory=list)
    latencies_ms: list[int] = field(default_factory=list)
    tokens: int = 0
    cases: int = 0
    unreviewed: int = 0

    def count(self, name: str, hit: bool | int, total: int = 1) -> None:
        """Add hits out of total; hit is a bool for one case or a number of hits."""
        self.counts[name] = self.counts.get(name, 0) + int(hit)
        self.totals[name] = self.totals.get(name, 0) + total

    def fail(self, case: dict[str, Any], **details: Any) -> None:
        self.failures.append({"id": case.get("id"), **details})

    def metrics(self) -> dict[str, str]:
        """Raw counts next to percentages (FR-EVAL-02)."""
        out = {}
        for name, hits in self.counts.items():
            total = self.totals[name]
            pct = f"{100 * hits / total:.1f}%" if total else "n/a"
            out[name] = f"{hits}/{total} ({pct})"
        return out

    def latency(self) -> dict[str, float | None]:
        values = sorted(self.latencies_ms)
        if not values:
            return {"median_ms": None, "p95_ms": None}
        p95 = values[min(len(values) - 1, int(round(0.95 * (len(values) - 1))))]
        return {"median_ms": statistics.median(values), "p95_ms": p95}


@contextmanager
def timed(result: SuiteResult) -> Iterator[Callable[[int], None]]:
    """Times a block; call the yielded function with the tokens it used."""
    started = time.perf_counter()
    used = [0]
    yield lambda tokens: used.__setitem__(0, used[0] + tokens)
    result.latencies_ms.append(int((time.perf_counter() - started) * 1000))
    result.tokens += used[0]


def tokens_in(trace_data: dict[str, Any]) -> int:
    """Prompt and completion tokens of every model call in a saved trace."""
    return sum(
        span["attrs"].get("prompt_tokens", 0) + span["attrs"].get("completion_tokens", 0)
        for span in trace_data.get("spans", [])
        if span.get("kind") == "model"
    )


def configuration(config: EvalConfig) -> dict[str, Any]:
    """What the report records so a run can be reproduced (FR-EVAL-03)."""
    s = get_settings()
    return {
        "split": config.split,
        "agent_model": s.agent_model,
        "router_model": s.router_model,
        "num_ctx": s.ollama_num_ctx,
        "today_override": os.environ.get("TODAY_OVERRIDE") or None,  # read by U4 once it exists
        "rewrite_enabled": s.rewrite_enabled,
        "router_confidence_threshold": s.router_confidence_threshold,
        "solver_time_limit_s": s.solver_time_limit_s,
        "term": s.course_term,
        "estimated_cost_usd": 0.0,
    }


def write_report(results: list[SuiteResult], config: EvalConfig, folder: Path = REPORTS) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    settings = configuration(config)
    data = {
        "created_at": stamp,
        "configuration": settings,
        "suites": [
            {
                "suite": r.suite,
                "cases": r.cases,
                "unreviewed_cases": r.unreviewed,
                "metrics": r.metrics(),
                "extra": r.extra,
                "latency": r.latency(),
                "tokens": r.tokens,
                "failures": r.failures[:50],
            }
            for r in results
        ],
    }
    (folder / f"{stamp}.json").write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")
    lines = [f"# Evaluation report {stamp}", "", "| Setting | Value |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in settings.items()]
    for r in results:
        lat = r.latency()
        lines += [
            "",
            f"## {r.suite}",
            "",
            f"Cases: {r.cases} ({r.unreviewed} not yet reviewed by the team). "
            f"Median latency: {lat['median_ms']} ms; 95th percentile: {lat['p95_ms']} ms. "
            f"Tokens: {r.tokens}.",
            "",
            "| Measure | Result |",
            "|---|---|",
        ]
        lines += [f"| {name} | {value} |" for name, value in r.metrics().items()]
        for key, value in r.extra.items():
            lines += ["", f"**{key}**", "", "```", json.dumps(value, indent=1, default=str), "```"]
        if r.failures:
            lines += ["", f"Failures (first {min(10, len(r.failures))}):", ""]
            lines += [f"- `{json.dumps(f, default=str)[:300]}`" for f in r.failures[:10]]
    path = folder / f"{stamp}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
