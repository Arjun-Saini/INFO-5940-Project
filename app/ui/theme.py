"""The look: three themes the student can switch between, and the CSS that applies them.

Every color comes from a CSS variable, so a theme is only a set of values. Fonts are ones that
macOS already has, so the app makes no request to an outside font service.
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Literal

import streamlit as st

ThemeName = Literal["Apple Studio", "Warm Bento", "Academic Dark"]
NAMES: tuple[ThemeName, ...] = ("Apple Studio", "Warm Bento", "Academic Dark")
ICONS = {
    "Apple Studio": ":material/desktop_mac:",
    "Warm Bento": ":material/grid_view:",
    "Academic Dark": ":material/dark_mode:",
}
SHORT = {"Apple Studio": "Studio", "Warm Bento": "Bento", "Academic Dark": "Dark"}
KEY = "cp-theme"

SANS = '-apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", "Segoe UI", sans-serif'
ROUNDED = '"Avenir Next", "Nunito", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif'
SERIF = '"New York", "Iowan Old Style", "Charter", Georgia, serif'

# Status and course-block colors are part of each theme, so that text on them stays readable.
THEMES: dict[ThemeName, dict[str, str]] = {
    "Apple Studio": {
        "scheme": "light", "bg": "#F5F5F7", "surface": "#FFFFFF", "surface2": "#F4F4F5",
        "border": "#E3E3E8", "border-soft": "#EFEFF2", "border-strong": "#D2D2D7",
        "text": "#1D1D1F", "text2": "#6E6E73", "ink": "#18181B", "ink-text": "#FFFFFF",
        "rail": "#18181B", "rail-edge": "#18181B", "rail-active": "#2E2E33",
        "rail-text": "#A1A1AA", "rail-active-text": "#FFFFFF",
        "accent": "#B31B1B", "accent-hover": "#8F1515", "accent-text": "#B31B1B",
        "accent-soft": "#FBEDED", "accent-border": "#F1CFCF",
        "ok": "#E3F5E8", "ok-border": "#BFE5CB", "ok-text": "#146C2E",
        "warn": "#FFF4DE", "warn-border": "#F3D9A8", "warn-text": "#7A4A00",
        "danger": "#FDECEC", "danger-text": "#9F1C1C", "info": "#EAF2FD", "info-text": "#0C3B73",
        "stripe-a": "#F7F7F9", "stripe-b": "#EEEEF2", "block-mix": "18%",
        "radius": "14px", "font": SANS, "head-font": SANS, "shadow": "0 1px 2px rgba(0,0,0,.04)",
    },
    "Warm Bento": {
        "scheme": "light", "bg": "#F3ECE1", "surface": "#FFFCF7", "surface2": "#F5EEE3",
        "border": "#E6DCCB", "border-soft": "#EFE7DA", "border-strong": "#D6C8B2",
        "text": "#2A2118", "text2": "#6B5D4C", "ink": "#2A2118", "ink-text": "#FFFCF7",
        "rail": "#E9DFCF", "rail-edge": "#DDD0BC", "rail-active": "#FFFCF7",
        "rail-text": "#5E5142", "rail-active-text": "#2A2118",
        "accent": "#B31B1B", "accent-hover": "#8F1515", "accent-text": "#A11818",
        "accent-soft": "#F8E7E2", "accent-border": "#EBC8BF",
        "ok": "#E2F1E2", "ok-border": "#BFDDBF", "ok-text": "#24582A",
        "warn": "#FBEBC8", "warn-border": "#EBCF92", "warn-text": "#6E4300",
        "danger": "#F9E4DF", "danger-text": "#8E1E15", "info": "#E6EDF6", "info-text": "#1F3E66",
        "stripe-a": "#F5EEE3", "stripe-b": "#ECE2D3", "block-mix": "20%",
        "radius": "22px", "font": ROUNDED, "head-font": ROUNDED,
        "shadow": "0 6px 18px rgba(90,60,30,.07)",
    },
    "Academic Dark": {
        "scheme": "dark", "bg": "#111214", "surface": "#1B1C20", "surface2": "#24252A",
        "border": "#2E3036", "border-soft": "#26282D", "border-strong": "#3B3E45",
        "text": "#ECECEE", "text2": "#A4A4AE", "ink": "#ECECEE", "ink-text": "#141416",
        "rail": "#0A0A0C", "rail-edge": "#1F2024", "rail-active": "#24252A",
        "rail-text": "#9C9CA6", "rail-active-text": "#FFFFFF",
        "accent": "#C42B2B", "accent-hover": "#D63A3A", "accent-text": "#F49A9A",
        "accent-soft": "#3A1719", "accent-border": "#5E2629",
        "ok": "#142C1D", "ok-border": "#1F4A2E", "ok-text": "#86E0A6",
        "warn": "#33260D", "warn-border": "#5A4214", "warn-text": "#F2C978",
        "danger": "#3A1719", "danger-text": "#F6A5A5", "info": "#16263D", "info-text": "#B9D4FA",
        "stripe-a": "#1E1F23", "stripe-b": "#25262B", "block-mix": "30%",
        "radius": "12px", "font": SANS, "head-font": SERIF, "shadow": "none",
    },
}  # fmt: skip


def current() -> ThemeName:
    """The student's theme for this browser session. The address keeps it across reloads."""
    if KEY not in st.session_state:
        asked = st.query_params.get("theme", "")
        st.session_state[KEY] = next((n for n in NAMES if SHORT[n].lower() == asked), NAMES[0])
    chosen: ThemeName = st.session_state[KEY]
    return chosen


def choose(name: ThemeName) -> None:
    st.session_state[KEY] = name
    st.query_params["theme"] = SHORT[name].lower()


def is_dark() -> bool:
    return THEMES[current()]["scheme"] == "dark"


def apply() -> None:
    """Inject the CSS of the current theme. Static apart from the variable values."""
    tokens = THEMES[current()]
    variables = "".join(f"--cp-{name}:{value};" for name, value in tokens.items())
    st.html(f"<style>:root{{{variables}color-scheme:{tokens['scheme']};}}{CSS}</style>")


def sidebar_brand() -> None:
    st.html('<div class="cp-brand"><div class="cp-logo">CP</div><span>CoursePilot</span></div>')


def page_header(eyebrow: str, title: str, subtitle: str = "") -> None:
    sub = f'<p class="cp-sub">{html.escape(subtitle)}</p>' if subtitle else ""
    st.html(
        f'<div class="cp-head"><div class="cp-eyebrow">{html.escape(eyebrow)}</div>'
        f"<h1>{html.escape(title)}</h1>{sub}</div>"
    )


def empty_card(message: str) -> None:
    """A subtle dashed empty-state card. Plain text: no HTML is rendered from it."""
    with st.container(key=f"empty-{abs(hash(message)) % 10**8}"):
        st.caption(message)


CSS = (Path(__file__).parent / "theme.css").read_text(encoding="utf-8")
