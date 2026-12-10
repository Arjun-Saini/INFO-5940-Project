"""The only module that talks to Ollama (dependency rule R2)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from functools import lru_cache
from typing import Any

import ollama
from pydantic import BaseModel, ValidationError

from app.config import get_settings
from app.errors import LLMUnavailableError, StructuredOutputError
from app.tracing import Trace

Message = Mapping[str, Any]


class ToolCall(BaseModel):
    name: str
    arguments: dict[str, Any]


class LLMResult(BaseModel):
    content: str = ""
    tool_calls: list[ToolCall] = []


@lru_cache
def _client() -> ollama.Client:
    settings = get_settings()
    return ollama.Client(host=settings.ollama_host, timeout=settings.model_timeout_s)


def _call(
    model: str,
    messages: Sequence[Message],
    *,
    think: bool,
    trace: Trace,
    tools: Sequence[Mapping[str, Any]] | None = None,
    schema: dict[str, Any] | None = None,
) -> ollama.ChatResponse:
    with trace.span(model, kind="model", think=think) as span:
        try:
            response = _client().chat(
                model=model,
                messages=messages,
                tools=tools,
                format=schema,
                think=think,
                options={"num_ctx": get_settings().ollama_num_ctx, "temperature": 0},
            )
        except ollama.ResponseError as exc:
            if exc.status_code == 404:
                raise LLMUnavailableError(
                    f"The model {model} isn't installed. Run: ollama pull {model}"
                ) from exc
            raise LLMUnavailableError("The local model returned an error. Try again.") from exc
        except Exception as exc:  # connection refused, timeout
            raise LLMUnavailableError(
                "The local model isn't responding. Check that Ollama is running, then try again."
            ) from exc
        span.set(
            prompt_tokens=response.prompt_eval_count or 0,
            completion_tokens=response.eval_count or 0,
        )
        return response


def chat(
    model: str,
    messages: Sequence[Message],
    tools: Sequence[Mapping[str, Any]] | None = None,
    *,
    think: bool = False,
    trace: Trace,
) -> LLMResult:
    """One model call. The caller validates any tool arguments."""
    message = _call(model, messages, think=think, trace=trace, tools=tools).message
    return LLMResult(
        content=message.content or "",
        tool_calls=[
            ToolCall(name=call.function.name, arguments=dict(call.function.arguments))
            for call in message.tool_calls or []
        ],
    )


def chat_structured[T: BaseModel](
    model: str, messages: Sequence[Message], schema: type[T], *, think: bool = False, trace: Trace
) -> T:
    """Ask for JSON matching `schema`. Retries once with the validation error (FR-AGT-05)."""
    attempt = list(messages)
    for is_last in (False, True):
        response = _call(
            model, attempt, think=think, trace=trace, schema=schema.model_json_schema()
        )
        content = response.message.content or ""
        try:
            return schema.model_validate_json(content)
        except ValidationError as exc:
            if is_last:
                raise StructuredOutputError(schema.__name__) from exc
            problems = "; ".join(
                f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:5]
            )
            attempt += [
                {"role": "assistant", "content": content},
                {
                    "role": "user",
                    "content": f"That was invalid ({problems}). Reply again with valid JSON only.",
                },
            ]
    raise AssertionError("unreachable")
