"""Replies and catalog text cannot add links, images, HTML or Streamlit codes (SECURITY-05)."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st
from markdown_it import MarkdownIt

from app.ui import text

# What the page's Markdown library (remark-gfm, remark-emoji, Streamlit) looks for in text that is
# already unescaped.
LATE = re.compile(r"https?://|www\.|[-.\w+]+@[-\w]+\.|:[\w+\-/]+:", re.IGNORECASE)
ALLOWED = {
    "paragraph_open", "paragraph_close", "inline", "bullet_list_open", "bullet_list_close",
    "list_item_open", "list_item_close", "text", "strong_open", "strong_close", "hardbreak",
    "softbreak",
}  # fmt: skip

HOSTILE = [
    "![x](https://evil.example/pixel.png)",
    "[click](https://evil.example)",
    "<img src=x onerror=alert(1)>",
    "<script>alert(1)</script>",
    "https://evil.example/a and www.evil.example",
    "WWW.evil.example, HTTPS://evil.example",
    "mail me@evil.example",
    "<https://evil.example>",
    "[x]: https://evil.example",
    ":red[text] :material/delete: :smile:",
    "$\\href{https://evil.example}{x}$",
    "# Heading",
    "    code",
    "1. list",
    "a | b\n--- | ---\n1 | 2",
    "`code` ~~gone~~ &amp; *it* _it_",
    "\\[x\\](https://evil.example)",
    "**[x](https://evil.example)**",
    "Title\n=====",
]


def parts(shown: str) -> tuple[set[str], str]:
    """The kinds of elements Markdown makes of it, and the text it shows."""
    kinds, words = set(), []
    for token in MarkdownIt("commonmark", {"html": True}).parse(shown):
        kinds.add(token.type)
        for child in token.children or []:
            kinds.add(child.type)
            words.append(child.content if child.type == "text" else " " * ("break" in child.type))
        words.append(" ")
    return kinds, "".join(words)


def squash(value: str) -> str:
    return " ".join(value.replace("\u2060", "").split())


def check(shown: str) -> str:
    kinds, words = parts(shown)
    assert kinds <= ALLOWED, kinds - ALLOWED
    assert not LATE.search(words), words
    return squash(words)


@pytest.mark.parametrize("hostile", HOSTILE)
def test_hostile_text_is_only_text(hostile):
    check(text.reply(hostile))
    assert check(text.plain(hostile)) == squash(hostile)


ODD = st.text(st.sampled_from("ab1 \n\t*_[](){}<>!#`~$:/\\.@&-+=|\"'w"), max_size=60) | st.text(
    st.characters(exclude_characters="\0", exclude_categories=["Cs"])
)


@given(ODD)
def test_any_text_is_shown_as_written(value):  # PBT-03
    assert check(text.plain(value)) == squash(value)


@given(ODD)
def test_any_reply_is_only_bold_bullets_and_text(value):  # PBT-03
    check(text.reply(value))


def test_bold_bullets_and_lines_are_kept():
    shown = text.reply("I found 2.\n\n- **Schedule A**, 13 credits\n- B\n\nLate by 10%.\nDone")
    kinds, _ = parts(shown)
    assert {"strong_open", "bullet_list_open", "hardbreak"} <= kinds
    assert check(shown) == "I found 2. Schedule A, 13 credits B Late by 10%. Done"


def test_catalog_text_the_planner_escaped_shows_without_backslashes():
    assert check(text.reply(r"- CS 1: \[a\] \*b\*")) == "CS 1: [a] *b*"


def test_dates_in_words():
    assert text.when(datetime(2026, 10, 3, 3, 59, tzinfo=UTC)) == "Fri, Oct 2, 2026, 11:59 PM ET"
    assert text.when(date(2026, 10, 15)) == "Thu, Oct 15, 2026, all day"
    assert text.when(None) == "No date yet"
