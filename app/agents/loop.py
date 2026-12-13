"""The agent loop both agents share (README section 1).

The model asks for a tool, the loop checks and runs it, and the model sees the result, until the
model answers or the call budget runs out.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from app import llm
from app.config import get_settings
from app.models.agent import AgentContext, ToolError, ToolFailure, ToolInput
from app.tracing import Trace, get_logger

MAX_CALLS = 8
MAX_NUDGES = 2
MAX_RESULT_CHARS = 12_000

_WRAP_UP = (
    "You have used all your tool calls. Answer now from the results above. Say plainly what you "
    "could not work out."
)
_CORRECTABLE = {"invalid_args", "unknown_tool"}
_NO_ANSWER = "I ran out of steps before I could finish. Try asking for one thing at a time."


def tool_schema(model: type[BaseModel]) -> dict[str, Any]:
    """The JSON schema the model sees. Raises if a field is not flat.

    The ollama library keeps only type, items, description and enum, so a nested or union field
    would reach the model with no type at all. Failing here is easier to debug.
    """
    schema = model.model_json_schema()
    properties = {}
    for name, prop in schema.get("properties", {}).items():
        variants = [v for v in prop.get("anyOf", [prop]) if v.get("type") != "null"]
        spec = variants[0] if len(variants) == 1 else {}
        items = spec.get("items", {})
        if spec.get("type") in (None, "object") or (
            spec["type"] == "array" and "type" not in items
        ):
            raise TypeError(f"{model.__name__}.{name} is not flat, so the model could not read it.")
        kept = {key: spec[key] for key in ("type", "enum") if key in spec}
        if items:
            kept["items"] = {key: items[key] for key in ("type", "enum") if key in items}
        if description := prop.get("description"):
            kept["description"] = description
        properties[name] = kept
    return {
        "type": "object",
        "properties": properties,
        "required": schema.get("required", []),
    }


@dataclass(frozen=True)
class ToolSpec:
    """One allowlisted tool."""

    name: str
    description: str
    input_model: type[ToolInput]
    output_model: type[BaseModel] | tuple[type[BaseModel], ...]
    fn: Callable[[Any, AgentContext], BaseModel]
    # What the model reads. Defaults to the whole output as JSON.
    render: Callable[[Any], str] = field(default=lambda output: output.model_dump_json())
    # IDs and counts worth tracing. Never document text (FR-TRC-03).
    trace_attrs: Callable[[Any], dict[str, Any]] = field(default=lambda output: {})
    # True if the output quotes documents or catalog text, which may contain instructions.
    untrusted: bool = False

    def for_model(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": tool_schema(self.input_model),
            },
        }


@dataclass(frozen=True)
class ToolRecord:
    """A tool call the model made, and how it ended."""

    name: str
    output: BaseModel | None = None
    error: ToolError | None = None


@dataclass(frozen=True)
class LoopResult:
    text: str
    records: list[ToolRecord]
    messages: list[dict[str, Any]]
    stopped: Literal["answer", "budget"]

    def outputs[T: BaseModel](self, kind: type[T]) -> list[T]:
        return [r.output for r in self.records if isinstance(r.output, kind)]

    @property
    def last_error(self) -> ToolError | None:
        return next((r.error for r in reversed(self.records) if r.error), None)


@dataclass(frozen=True)
class AgentSpec[R]:
    name: str
    system_prompt: str
    tools: dict[str, ToolSpec]
    finalizer: Callable[[LoopResult], R]
    model_setting: Literal["agent_model", "router_model"] = "agent_model"
    max_calls: int = MAX_CALLS
    # If True, an answer that no tool backs up is sent back, up to MAX_NUDGES times.
    needs_tool: bool = False


def _run_tool(
    spec: AgentSpec[Any], call: llm.ToolCall, context: AgentContext, trace: Trace
) -> ToolRecord:
    """Check the allowlist, validate the arguments, run the tool. Never raises."""
    with trace.span(call.name, kind="tool", arguments=call.arguments) as span:
        try:
            tool = spec.tools.get(call.name)
            if tool is None:
                raise ToolFailure(
                    "unknown_tool", f"No such tool. Your tools are: {', '.join(spec.tools)}."
                )
            # Small models often send null or "" for an optional argument they mean to leave out.
            given = {k: v for k, v in call.arguments.items() if v is not None and v != ""}
            try:
                args = tool.input_model.model_validate(given)
            except ValidationError as exc:
                problems = "; ".join(
                    f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}"
                    for e in exc.errors()[:5]
                )
                if any(e["type"] == "extra_forbidden" for e in exc.errors()):
                    problems += f". The arguments are: {', '.join(tool.input_model.model_fields)}"
                raise ToolFailure("invalid_args", problems) from exc
            output = tool.fn(args, context)
            if not isinstance(output, tool.output_model):
                raise TypeError(f"{tool.name} returned {type(output).__name__}")
            span.set(**tool.trace_attrs(output))
            return ToolRecord(call.name, output=output)
        except ToolFailure as failure:
            span.error = failure.error.kind
            if failure.rejected:
                span.set(rejected=failure.rejected)
            return ToolRecord(call.name, error=failure.error)
        except Exception as exc:
            span.error = type(exc).__name__
            get_logger("agents").error(
                "tool %s failed: %s", call.name, span.error, extra={"trace_id": trace.trace_id}
            )
            return ToolRecord(call.name, error=ToolError(kind="failed", message="The tool failed."))


def quote_untrusted(text: str) -> str:
    """Mark text as data. Escaped, so it cannot close its own delimiter (MS-01)."""
    escaped = text.replace("<", "\\u003c")
    return f"<untrusted_data>\n{escaped}\n</untrusted_data>"


def _gave_up(records: list[ToolRecord]) -> bool:
    """No tool has worked, and the model could still call one properly."""
    if any(record.output for record in records):
        return False
    last = records[-1].error if records else None
    return last is None or last.kind in _CORRECTABLE


def _nudge(spec: AgentSpec[Any], records: list[ToolRecord]) -> str:
    if records:
        return "That tool call was not accepted. Fix the problem and call the tool again now."
    return f"Call one of your tools before you answer: {', '.join(spec.tools)}."


def _content(spec: AgentSpec[Any], record: ToolRecord) -> str:
    """A tool result as the model reads it."""
    if record.error:
        return json.dumps({"error": record.error.model_dump()})
    tool = spec.tools[record.name]
    text = tool.render(record.output)
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + " [cut off]"
    return quote_untrusted(text) if tool.untrusted else text


def run_agent[R](
    spec: AgentSpec[R], messages: list[dict[str, Any]], *, context: AgentContext, trace: Trace
) -> R:
    model: str = getattr(get_settings(), spec.model_setting)
    history: list[dict[str, Any]] = [{"role": "system", "content": spec.system_prompt}, *messages]
    schemas = [tool.for_model() for tool in spec.tools.values()]
    records: list[ToolRecord] = []
    nudges = 0
    stopped: Literal["answer", "budget"]

    with trace.span(spec.name) as span:
        while True:
            reply = llm.chat(model, history, tools=schemas, trace=trace)
            if not reply.tool_calls:
                if spec.needs_tool and nudges < MAX_NUDGES and _gave_up(records):
                    nudges += 1
                    history += [
                        {"role": "assistant", "content": reply.content},
                        {"role": "user", "content": _nudge(spec, records)},
                    ]
                    continue
                text, stopped = reply.content.strip(), "answer"
                break
            history.append(
                {
                    "role": "assistant",
                    "content": reply.content,
                    "tool_calls": [
                        {"function": {"name": c.name, "arguments": c.arguments}}
                        for c in reply.tool_calls
                    ],
                }
            )
            for call in reply.tool_calls:
                # Rejected calls count too, so a confused model cannot loop forever (MS-02).
                if len(records) < spec.max_calls:
                    record = _run_tool(spec, call, context, trace)
                    records.append(record)
                else:
                    error = ToolError(kind="budget", message="Not run: no tool calls left.")
                    record = ToolRecord(call.name, error=error)
                history.append(
                    {"role": "tool", "tool_name": call.name, "content": _content(spec, record)}
                )
            if len(records) >= spec.max_calls:
                history.append({"role": "user", "content": _WRAP_UP})
                reply = llm.chat(model, history, trace=trace)
                text, stopped = reply.content.strip() or _NO_ANSWER, "budget"
                break
        history.append({"role": "assistant", "content": text})
        span.set(tool_calls=len(records), stopped=stopped)
        return spec.finalizer(LoopResult(text, records, history, stopped))
