"""Record exactly what the real models reply, to find out why a tool was not called.

    uv run python -m tests.live.diagnose

Takes a few minutes. Writes live-report.txt in the project folder (git-ignored). It holds only
test data: the made-up catalog and the requests below.
"""

from __future__ import annotations

import json
import os
import platform
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

os.environ.setdefault("POSTGRES_PASSWORD", "not-used-here")
os.environ.setdefault("OLLAMA_HOST", "http://localhost:11434")

from app import llm, service  # noqa: E402
from app.agents.loop import AgentSpec  # noqa: E402
from app.agents.planner import CATALOG_SPEC, REFINE_SPEC  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.tracing import get_logger  # noqa: E402
from tests.fakes import catalog, materials, session  # noqa: E402
from tests.fakes.planning import FakeSolver  # noqa: E402
from tests.fakes.session import SESSION  # noqa: E402
from tests.fakes.storage import Storage  # noqa: E402

REPORT = Path(__file__).parents[2] / "live-report.txt"
PREREQS = "What are the prerequisites for CS 4780?"
SWAP = "swap out the 8am"
DEMO = "I need 2 ML electives and no Friday classes, and I also want to take CS 4820."


class Report:
    def __init__(self) -> None:
        self.file = REPORT.open("w", encoding="utf-8")

    def write(self, text: str = "") -> None:
        self.file.write(text + "\n")
        self.file.flush()

    def title(self, text: str) -> None:
        print(text)
        self.write(f"\n{'=' * 78}\n{text}\n{'=' * 78}")


def describe_reply(response: Any) -> str:
    message = response.message
    return json.dumps(
        {
            "tool_calls": [
                {"name": c.function.name, "arguments": dict(c.function.arguments)}
                for c in message.tool_calls or []
            ],
            "content": message.content,
            "thinking": (message.thinking or "")[:1500],
            "done_reason": response.done_reason,
            "prompt_tokens": response.prompt_eval_count,
            "reply_tokens": response.eval_count,
        },
        indent=2,
        ensure_ascii=False,
    )


def record_every_call(report: Report, patch: pytest.MonkeyPatch) -> Any:
    """Log each request and reply, without changing either."""
    client = llm._client()
    real: Callable[..., Any] = client.chat

    def chat(**request: Any) -> Any:
        started = time.perf_counter()
        last = request["messages"][-1]
        tools = [t["function"]["name"] for t in request.get("tools") or []]
        report.write(f"\n-> {request['model']}  think={request.get('think')}  tools={tools}")
        report.write(f"   last message ({last['role']}): {str(last.get('content'))[:1500]}")
        try:
            response = real(**request)
        except Exception as exc:
            report.write(f"<- ERROR {type(exc).__name__}: {exc}")
            raise
        report.write(f"<- {time.perf_counter() - started:.1f}s {describe_reply(response)}")
        return response

    patch.setattr(client, "chat", chat)
    return client


def versions(report: Report, client: Any) -> None:
    report.title("Versions")
    report.write(f"python {platform.python_version()}  {platform.platform()}")
    settings = get_settings()
    report.write(f"agent model {settings.agent_model}  router model {settings.router_model}")
    report.write(f"ollama template setting: {os.environ.get('OLLAMA_GO_TEMPLATE', '(unset)')}")
    for path in ("/api/version", "/api/tags"):
        try:
            report.write(f"{path}: {client._client.get(path).text[:3000]}")
        except Exception as exc:
            report.write(f"{path}: {type(exc).__name__}")
    try:
        shown = client.show(settings.agent_model)
        report.write(f"capabilities: {shown.capabilities}")
        report.write(f"template:\n{(shown.template or '')[:4000]}")
    except Exception as exc:
        report.write(f"show: {type(exc).__name__}")


def whole_request(report: Report, storage: Storage, name: str, text: str, kept: bool) -> None:
    report.title(f"Whole request: {name}")
    storage.states.clear()
    if kept:
        storage.states[SESSION] = session.kept().model_dump_json()
    response = service.handle_message(SESSION, text)
    report.write(f"\nREPLY: {response.reply}")
    if response.interpretation:
        report.write(f"INTERPRETATION: {response.interpretation.model_dump_json()}")
    for span in storage.traces[-1]["data"]["spans"]:
        report.write(f"  {span['kind']:5} {span['name']} {span['error'] or ''} {span['attrs']}")
    tools = [s for s in storage.traces[-1]["data"]["spans"] if s["kind"] == "tool"]
    worked = [s["name"] for s in tools if not s["error"]]
    failed = [f"{s['name']} ({s['error']})" for s in tools if s["error"]]
    print(f"   tools that worked: {worked or 'none'}; that failed: {failed or 'none'}")


def one_call(
    report: Report, client: Any, spec: AgentSpec[Any], text: str, name: str, **options: Any
) -> None:
    """A single first turn, varying one thing at a time."""
    report.title(f"Single call: {name}")
    prompt = options.pop("prompt", spec.system_prompt)
    only = options.pop("only", None)
    tools = [t.for_model() for t in spec.tools.values() if only is None or t.name == only]
    request = {
        "model": get_settings().agent_model,
        "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": text}],
        "tools": tools,
        "think": False,
        "options": {"num_ctx": get_settings().ollama_num_ctx, "temperature": 0},
    }
    try:
        reply = client.chat(**(request | options))
        print(f"   tool calls: {[c.function.name for c in reply.message.tool_calls or []]}")
    except Exception as exc:
        print(f"   error: {type(exc).__name__}")


SWAP_REQUEST = (
    "Request: swap out the 8am\nThe class they mean is CS 4780-001.\n\nCurrent schedule:\n"
    "Schedule A: 12 credits\n- CS 4780-001 LEC Tue/Thu 8:05 AM-9:20 AM\n"
    "- CS 4740-001 LEC Mon/Wed 1:25 PM-2:40 PM"
)


def main() -> int:
    get_logger("diagnose").parent.setLevel("CRITICAL")  # type: ignore[union-attr]
    report, storage = Report(), Storage()
    with pytest.MonkeyPatch.context() as patch:
        storage.install(patch)
        materials.install_empty(patch)
        catalog.install(patch)
        FakeSolver().install(patch)
        client = record_every_call(report, patch)
        versions(report, client)

        whole_request(report, storage, "prerequisites question", PREREQS, kept=False)
        whole_request(report, storage, "swap the 8am", SWAP, kept=True)
        whole_request(report, storage, "the demo plan", DEMO, kept=False)

        for spec, text, name in (
            (CATALOG_SPEC, f"{PREREQS}\n(About: CS 4780)", "catalog"),
            (REFINE_SPEC, SWAP_REQUEST, "refine"),
        ):
            names = ", ".join(spec.tools)
            exact = f"{spec.system_prompt}\nYour tools are exactly: {names}."
            main_tool = "search_courses" if name == "catalog" else "solve_schedule"
            one_call(report, client, spec, text, f"{name}, as the app sends it")
            one_call(report, client, spec, text, f"{name}, tool names spelled out", prompt=exact)
            one_call(report, client, spec, text, f"{name}, one tool only", only=main_tool)
            one_call(report, client, spec, text, f"{name}, thinking on", think=True)
    print(f"\nDone. Saved to {REPORT.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
