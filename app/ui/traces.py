"""The trace viewer (FR-TRC-02) and the developer summary (README section 10).

Each request's spans say where it went wrong: `route_message` (routing), a search tool
(retrieval), or `validate_citations` and the model calls (the answer)."""

from __future__ import annotations

import streamlit as st

from app import service
from app.models.traces import TraceDetail, TraceStats
from app.ui import text, theme
from app.ui.session import Store

KIND = {"model": "Model", "tool": "Tool", "step": "Step"}
HINTS = (
    "**Wrong kind of answer?** Look at `route_message`: its intent and confidence.  \n"
    "**Wrong or missing source?** Look at the search tool: its queries and course filter.  \n"
    "**Right source, wrong answer?** Look at `validate_citations` and the model call after it."
)


def show(page: Store) -> None:
    theme.page_header(
        "For the team",
        "Traces",
        "Every request CoursePilot handled: where it was routed, which tools it called, how "
        "long each step took and what failed. Traces never hold syllabus text.",
    )
    scope, loads = st.columns([2, 1], vertical_alignment="bottom")
    with scope:
        everyone = False
        if service.can_see_all_traces():
            everyone = st.toggle("All sessions on this laptop", key="traces-all")
        else:
            st.caption("Showing this session's requests.")
    with loads:
        page_loads = st.toggle("Include page loads", key="traces-loads")
    try:
        shown = service.list_traces(page.session_id, all_sessions=everyone, page_loads=page_loads)
    except service.UserFacingError as exc:
        st.error(text.plain(str(exc)))
        return
    _stats(service.trace_stats(shown))
    if not shown:
        st.info("No requests yet. Ask something in the chat, then come back.")
        return
    chosen = _table(shown)
    with st.expander("How to read a trace", key="traces-hints"):
        st.markdown(HINTS)
    if chosen is not None:
        _detail(chosen)


def _stats(stats: TraceStats) -> None:
    def ms(value: int | None) -> str:
        return "–" if value is None else f"{value / 1000:.1f} s" if value >= 1000 else f"{value} ms"

    rate = stats.tool_error_rate
    with st.container(horizontal=True, key="traces-stats", gap="medium"):
        st.metric("Requests", stats.requests, border=True)
        st.metric("Median latency", ms(stats.median_ms), border=True)
        st.metric("95th percentile", ms(stats.p95_ms), border=True)
        tokens = stats.tokens_per_request
        st.metric("Tokens / request", "–" if tokens is None else f"{tokens:,.0f}", border=True)
        st.metric(
            "Tool error rate",
            "–" if rate is None else f"{rate:.0%}",
            help=f"{stats.tool_errors} of {stats.tool_calls} tool calls",
            border=True,
        )
        st.metric("Requests with errors", stats.errors, border=True)
    if stats.by_intent:
        st.caption(
            "By intent: " + ", ".join(f"{text.plain(k)} {v}" for k, v in stats.by_intent.items())
        )


def _table(shown: list[TraceDetail]) -> TraceDetail | None:
    rows = [
        {
            "When": t.started_at.astimezone(text.NEW_YORK).strftime("%b %d, %I:%M:%S %p"),
            "Action": t.action,
            "Intent": t.intent or "",
            "Agent": t.agent or "",
            "Latency (ms)": t.latency_ms,
            "Tokens": t.tokens,
            "Tools": t.tool_calls,
            "Error": "yes" if t.has_error else "",
        }
        for t in shown
    ]
    picked = st.dataframe(
        rows,
        key="traces-table",
        on_select="rerun",
        selection_mode="single-row",
        hide_index=True,
        width="stretch",
        height=min(38 + 35 * len(rows), 420),
    )
    st.caption("Choose a row to see its steps.")
    selected = picked.selection.rows if picked and picked.selection else []
    return shown[selected[0]] if selected else None


def _detail(trace: TraceDetail) -> None:
    with st.container(key="card-trace-detail"):
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.markdown(f"#### {text.plain(trace.action)}", width="content")
            if trace.has_error:
                st.badge("Error", color="red", icon=":material/error:")
            st.caption(f"Trace {text.plain(trace.trace_id)} · {trace.latency_ms} ms in all")
        if trace.error:
            st.error(f"Failed with {text.plain(trace.error)}.")
        longest = max([s.duration_ms for s in trace.spans] + [1])
        for number, span in enumerate(trace.spans, 1):
            width = max(2, round(100 * span.duration_ms / longest))
            label = f"{number}. {KIND[span.kind]}: {span.name} · {span.duration_ms} ms" + (
                f" · failed: {span.error}" if span.error else ""
            )
            with st.expander(label, key=f"trace-span-{trace.trace_id}-{number}"):
                st.html(f'<div class="cp-span-bar" style="width:{width}%"></div>')
                st.json(span.attrs or {}, expanded=True)
        if not trace.spans:
            st.caption("No steps were recorded for this request.")
