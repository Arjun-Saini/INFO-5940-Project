"""The sidebar stays in place only in wide windows and collapses in narrow ones (DEC-49)."""

from __future__ import annotations

import re
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "app" / "ui"
KEEP_IN_PLACE = "transform: none !important"
HIDE_COLLAPSE = '[data-testid="stSidebarCollapseButton"]'
EXPAND = '[data-testid="stToolbar"] { display: flex !important; }'


def _css() -> str:
    return re.sub(r"/\*.*?\*/", "", (UI / "theme.css").read_text(), flags=re.S)


def _media(css: str, query: str) -> tuple[str, str]:
    """The body of the first `@media query { ... }` block, and the CSS without it."""
    start = css.index(f"@media ({query})")
    i = css.index("{", start) + 1
    depth = 1
    while depth:
        depth += {"{": 1, "}": -1}.get(css[i], 0)
        i += 1
    return css[css.index("{", start) + 1 : i - 1], css[:start] + css[i:]


def test_sidebar_kept_in_place_only_in_wide_windows() -> None:
    wide, rest = _media(_css(), "min-width: 768px")
    assert KEEP_IN_PLACE in wide
    assert HIDE_COLLAPSE in wide
    assert KEEP_IN_PLACE not in rest
    assert HIDE_COLLAPSE not in rest


def test_narrow_windows_show_the_expand_button() -> None:
    narrow, _ = _media(_css(), "max-width: 767.98px")
    assert EXPAND in narrow
    assert '[data-testid="stHeader"] { height: auto !important; }' in narrow


def test_sidebar_starts_collapsed_in_narrow_windows() -> None:
    assert 'initial_sidebar_state="auto"' in (UI / "chat.py").read_text()
