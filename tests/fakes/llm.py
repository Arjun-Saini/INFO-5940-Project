"""A scripted model. Queue replies, then assert on what it was asked."""

from __future__ import annotations

from typing import Any

import pytest

from app import llm
from app.llm import LLMResult, ToolCall


def call(name: str, **arguments: Any) -> LLMResult:
    return calls((name, arguments))


def calls(*requests: tuple[str, dict[str, Any]]) -> LLMResult:
    return LLMResult(tool_calls=[ToolCall(name=n, arguments=a) for n, a in requests])


def say(text: str) -> LLMResult:
    return LLMResult(content=text)


class FakeLLM:
    def __init__(self) -> None:
        self.replies: list[Any] = []  # for chat, in order
        self.structured: list[Any] = []  # for chat_structured: field values, or an exception
        self.seen: list[dict[str, Any]] = []

    def chat(self, model, messages, tools=None, *, think=False, trace):
        names = [t["function"]["name"] for t in tools or []]
        self.seen.append({"model": model, "messages": list(messages), "tools": names})
        assert self.replies, f"unexpected model call: {messages[-1]}"
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def chat_structured(self, model, messages, schema, *, think=False, trace):
        self.seen.append({"model": model, "messages": list(messages), "schema": schema.__name__})
        assert self.structured, f"unexpected structured call: {schema.__name__}"
        reply = self.structured.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return schema.model_validate(reply)

    def route(self, intent: str, *, scope="none", courses=(), confidence=0.9, question="") -> None:
        self.structured.append(
            {
                "intent": intent,
                "scope": scope,
                "course_ids": list(courses),
                "confidence": confidence,
                "clarifying_question": question,
            }
        )

    def draft(self, **fields: Any) -> None:
        blank = {
            "no_class_days": [], "preferred_free_days": [], "no_class_before": "",
            "no_class_after": "", "credit_min": 0, "credit_max": 0, "lighter_workload": False,
            "topics": [], "include_courses": [], "exclude_courses": [],
        }  # fmt: skip
        self.structured.append(blank | fields)

    def install(self, patch: pytest.MonkeyPatch) -> None:
        patch.setattr(llm, "chat", self.chat)
        patch.setattr(llm, "chat_structured", self.chat_structured)
