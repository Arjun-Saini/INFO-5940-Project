"""uv run python -m eval.run [--suite NAME ...] [--final] [--limit N]

Runs the evaluation suites and writes eval/reports/<time>.md and .json (EV-1, FR-EVAL-01 to 03).
Needs Ollama with the two models. Does not need Postgres (eval/harness/stores.py).

A suite is a module in eval/suites/ with `run(config) -> SuiteResult`. Its cases are in
eval/cases/dev/<suite>/ (development examples) and eval/cases/final/<suite>/ (frozen, --final).
"""

from __future__ import annotations

import argparse
import importlib
import pkgutil
import sys

from app.errors import LLMUnavailableError
from eval import suites
from eval.harness.core import EvalConfig, SuiteResult, write_report
from eval.harness.stores import prepare_environment


def available() -> list[str]:
    return sorted(m.name for m in pkgutil.iter_modules(suites.__path__))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m eval.run", description=__doc__)
    parser.add_argument("--suite", action="append", choices=available(), help="repeatable")
    parser.add_argument("--final", action="store_true", help="the frozen final cases")
    parser.add_argument("--limit", type=int, help="first N cases per suite, for a quick check")
    args = parser.parse_args(argv)
    prepare_environment()
    config = EvalConfig(final=args.final, limit=args.limit)
    results: list[SuiteResult] = []
    for name in args.suite or available():
        print(f"Running {name} ({config.split})...", flush=True)
        try:
            results.append(importlib.import_module(f"eval.suites.{name}").run(config))
        except LLMUnavailableError as exc:
            print(f"Stopped: {exc}")
            return 1
        for measure, value in results[-1].metrics().items():
            print(f"  {measure}: {value}")
    path = write_report(results, config)
    print(f"\nReport: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
