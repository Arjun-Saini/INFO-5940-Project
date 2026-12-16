"""Writes made-up syllabi for trying CoursePilot by hand: uploads, questions, Deadline review,
conflicts, the week-ahead alert and exact source passages.

    uv run python scripts/make_demo_syllabi.py

None of them is a real Cornell syllabus, and every page says so (NFR-PRIV-03). The courses and
lecture times match the FA26 catalog, so the files can be uploaded for the courses of a kept
schedule. Dates assume Week 1 starts Monday, August 24, 2026, as the catalog's sections do.
Several deadlines fall in the week of December 14, so a heavy finals week shows up then.
tests/fixtures/materials/demo/README.md lists what each file should produce.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pymupdf

OUT = Path(__file__).parents[1] / "tests" / "fixtures" / "materials" / "demo"
BANNER = "Sample syllabus for the CoursePilot demo. Not a real course document."
WEEK_ONE = date(2026, 8, 24)
TOP, BOTTOM, LEFT, RIGHT = 90.0, 740.0, 72.0, 540.0

Section = tuple[str, list[str]]
Row = tuple[str, str, str, str]


def check(day: str, month: int, number: int) -> str:
    """The date as written, after checking its weekday, so no syllabus has a wrong date."""
    value = date(2026, month, number)
    assert f"{value:%A}".startswith(day), f"{value} is not a {day}"
    return f"{value:%A}, {value:%B} {value.day}"


def week(n: int, weekday: int) -> date:
    return WEEK_ONE + timedelta(weeks=n - 1, days=weekday)


# --- CS 3780: absolute dates, and a finals week with a project and an exam --------------------

CS3780: list[Section] = [
    ("CS 3780: Introduction to Machine Learning", [
        "Fall 2026, 4 credits. Lectures are on Tuesdays and Thursdays, 1:25 PM to 2:40 PM.",
        "Instructor: Prof. A. Example. Course page and Gradescope links are on Canvas.",
    ]),
    ("Grading", [
        "Six homework assignments count for 35% of the grade, the prelim for 20%, the final "
        "project for 20%, the final exam for 20% and participation for 5%.",
    ]),
    ("Late Policy", [
        "Homework may be submitted up to 48 hours late with a 10% penalty per day. You have 4 "
        "slip days for the semester; a slip day moves a homework deadline by 24 hours.",
        "Slip days cannot be used for the final project report, and late reports are not "
        "accepted.",
    ]),
    ("Final Project", [
        "Teams of two to three students. Proposals are due with Homework 4. The report is at most "
        "8 pages. See the separate project handout for the rubric.",
    ]),
    ("Schedule", [
        f"Homework 1 (linear regression): due {check('Fri', 9, 11)} at 11:59 PM",
        f"Homework 2 (classification): due {check('Fri', 9, 25)} at 11:59 PM",
        f"Homework 3 (kernels and SVMs): due {check('Fri', 10, 9)} at 11:59 PM",
        f"Prelim: {check('Thu', 10, 15)}, in class, 1:25 PM",
        f"Homework 4 (trees and boosting) and project proposal: due {check('Fri', 10, 30)} "
        "at 11:59 PM",
        f"Homework 5 (neural networks): due {check('Fri', 11, 13)} at 11:59 PM",
        f"Homework 6 (unsupervised learning): due {check('Fri', 12, 4)} at 11:59 PM",
        f"Final project report: due {check('Wed', 12, 16)} at 11:59 PM",
        f"Final exam: {check('Thu', 12, 17)}, 2:00 PM, location announced on Canvas",
    ]),
    ("Academic Integrity", [
        "Discuss ideas freely, but write your own code and answers, and name everyone you "
        "worked with.",
    ]),
]  # fmt: skip

# Gives the report another date than the syllabus, so Deadline review shows a conflict.
CS3780_HANDOUT: list[Section] = [
    ("CS 3780 Final Project Handout", [
        "This handout replaces the project section of the syllabus.",
    ]),
    ("What to Hand In", [
        "A report of at most 8 pages, your code, and a one-paragraph statement of who did what.",
        f"The final project report is due {check('Thu', 12, 17)} at 5:00 PM on Gradescope.",
    ]),
    ("Rubric", [
        "Problem statement 15%, method 30%, experiments 35%, writing 20%.",
    ]),
]  # fmt: skip

# --- CS 4787: dates relative to Week 1, and a TBD ---------------------------------------------

CS4787: list[Section] = [
    ("CS 4787: Principles of Large-Scale Machine Learning Systems", [
        "Fall 2026, 4 credits. Lectures are on Mondays and Wednesdays, 7:30 PM to 8:45 PM.",
    ]),
    ("Grading", [
        "Four programming assignments 40%, midterm 25%, final project 30%, participation 5%.",
    ]),
    ("Late Policy", [
        "Programming assignments lose 20% per day late, up to three days. There are no slip "
        "days. Extensions for illness need a note from Cornell Health.",
    ]),
    ("Schedule", [
        "Weeks are counted from the first week of classes. All work is due at 11:59 PM unless "
        "stated otherwise.",
        "Programming Assignment 1 (SGD at scale): due Wednesday of Week 4",
        "Programming Assignment 2 (minibatching and momentum): due Wednesday of Week 7",
        "Midterm: Monday of Week 9, in class",
        "Programming Assignment 3 (parallelism): due Wednesday of Week 11",
        "Project proposal: due Friday of Week 12",
        "Programming Assignment 4 (low precision): due Wednesday of Week 14",
        "Final project presentation: TBD, announced in lecture",
        "Final project report: due Friday of Week 17",
    ]),
]  # fmt: skip

# --- CS 4820: a schedule table, as many real syllabi have -------------------------------------

CS4820_INTRO: list[Section] = [
    ("CS 4820: Introduction to Analysis of Algorithms", [
        "Fall 2026, 4 credits. Lectures are on Mondays, Wednesdays and Fridays, 9:05 AM to "
        "9:55 AM.",
    ]),
    ("Grading", [
        "Ten problem sets 30%, two prelims 20% each, final exam 30%. The lowest problem set "
        "score is dropped.",
    ]),
    ("Late Policy", [
        "Problem sets are due Thursdays at 11:59 PM on Gradescope. Late problem sets are not "
        "accepted; the dropped score covers emergencies.",
    ]),
    ("Exams", [
        "Both prelims are in the evening, 7:30 PM to 9:00 PM. The final exam is cumulative.",
    ]),
]  # fmt: skip

CS4820_TABLE: list[Row] = [
    ("1", "Mon Aug 24", "Stable matching", ""),
    ("2", "Mon Aug 31", "Greedy algorithms", "PS1 due Thu Sep 3"),
    ("3", "Mon Sep 7", "Minimum spanning trees", "PS2 due Thu Sep 10"),
    ("4", "Mon Sep 14", "Divide and conquer", "PS3 due Thu Sep 17"),
    ("5", "Mon Sep 21", "Dynamic programming I", "PS4 due Thu Sep 24"),
    ("6", "Mon Sep 28", "Dynamic programming II", ""),
    ("7", "Mon Oct 5", "Review", "Prelim 1 Thu Oct 8, 7:30 PM"),
    ("8", "Mon Oct 12", "Network flow", "PS5 due Thu Oct 15"),
    ("9", "Mon Oct 19", "Applications of flow", "PS6 due Thu Oct 22"),
    ("10", "Mon Oct 26", "NP and reductions", "PS7 due Thu Oct 29"),
    ("11", "Mon Nov 2", "NP-completeness", "PS8 due Thu Nov 5"),
    ("12", "Mon Nov 9", "More reductions", ""),
    ("13", "Mon Nov 16", "Review", "Prelim 2 Thu Nov 19, 7:30 PM"),
    ("14", "Mon Nov 23", "Approximation (Thanksgiving)", ""),
    ("15", "Mon Nov 30", "Randomized algorithms", "PS9 due Thu Dec 3"),
    ("16", "Mon Dec 7", "Computability", "PS10 due Thu Dec 10"),
    ("17", "Mon Dec 14", "Finals week", "Final exam Fri Dec 18, 9:00 AM"),
]

# --- CS 4744: quizzes and a paper; one deadline today, one at the end of the week -------------

CS4744: list[Section] = [
    ("CS 4744: Computational Linguistics I", [
        "Fall 2026, 4 credits. Lectures are on Tuesdays and Thursdays, 11:40 AM to 12:55 PM.",
    ]),
    ("Grading", [
        "Ten in-class quizzes 20% (lowest two dropped), three problem sets 30%, final paper 40%, "
        "participation 10%.",
    ]),
    ("Late Policy", [
        "Problem sets may be one day late for half credit. The final paper may not be late. "
        "Quizzes cannot be made up.",
    ]),
    ("Schedule", [
        f"Problem set 1 (finite-state methods): due {check('Fri', 9, 18)} at 5:00 PM",
        f"Problem set 2 (parsing): due {check('Fri', 10, 23)} at 5:00 PM",
        f"Paper proposal: due {check('Tue', 11, 10)} at the start of lecture",
        f"Problem set 3 (semantics): due {check('Fri', 11, 20)} at 5:00 PM",
        f"Paper draft for peer review: due {check('Fri', 12, 4)} at 11:59 PM",
        f"Quiz 10: {check('Tue', 12, 15)}, in class",
        f"Final paper: due {check('Mon', 12, 21)} at 11:59 PM",
        "Quizzes 1 to 9 are given in class without notice.",
    ]),
]  # fmt: skip

# --- CS 3110: an ordinary course, with its exam today -----------------------------------------

CS3110: list[Section] = [
    ("CS 3110: Functional Programming and Data Structures", [
        "Fall 2026, 4 credits. Lectures are on Mondays, Wednesdays and Fridays, 1:25 PM to "
        "2:15 PM, with a recitation on Mondays.",
    ]),
    ("Grading", [
        "Six assignments (A1 to A6) 50%, prelim 20%, final exam 25%, recitation attendance 5%.",
    ]),
    ("Late Policy", [
        "Each assignment may be up to 72 hours late with no penalty, using your late budget of "
        "7 days. After that, late work earns no credit.",
    ]),
    ("Schedule", [
        f"A1 (OCaml basics): due {check('Wed', 9, 9)} at 11:59 PM",
        f"A2 (lists and pattern matching): due {check('Wed', 9, 23)} at 11:59 PM",
        f"A3 (higher-order programming): due {check('Wed', 10, 7)} at 11:59 PM",
        f"Prelim: {check('Tue', 10, 20)}, 7:30 PM",
        f"A4 (modules and data abstraction): due {check('Wed', 11, 4)} at 11:59 PM",
        f"A5 (mutable data and hashing): due {check('Wed', 11, 18)} at 11:59 PM",
        f"A6 (interpreter project): due {check('Wed', 12, 9)} at 11:59 PM",
        f"Final exam: {check('Tue', 12, 15)}, 2:00 PM",
    ]),
]  # fmt: skip


class Writer:
    """Pages of headings and paragraphs, started as they fill up."""

    def __init__(self, title: str) -> None:
        self.doc = pymupdf.open()
        self.title = title
        self.page: pymupdf.Page | None = None
        self.y = BOTTOM

    def _room(self, needed: float) -> pymupdf.Page:
        if self.page is None or self.y + needed > BOTTOM:
            self.page = self.doc.new_page(width=612, height=792)
            self.page.insert_text((LEFT, 40), BANNER, fontname="helv", fontsize=9)
            self.y = TOP
        return self.page

    def heading(self, text: str) -> None:
        page = self._room(60)
        page.insert_text((LEFT, self.y), text, fontname="hebo", fontsize=15)
        self.y += 12

    def paragraph(self, text: str) -> None:
        page = self._room(40)
        box = pymupdf.Rect(LEFT, self.y, RIGHT, self.y + 100)
        left = page.insert_textbox(box, text, fontname="helv", fontsize=11)
        assert left >= 0, "the paragraph does not fit"
        self.y += 100 - left + 8

    def sections(self, sections: list[Section]) -> None:
        for heading, paragraphs in sections:
            self.heading(heading)
            for paragraph in paragraphs:
                self.paragraph(paragraph)
            self.y += 18

    def table(self, header: Row, rows: list[Row]) -> None:
        columns = (LEFT, LEFT + 40, LEFT + 125, LEFT + 300)
        for number, row in enumerate([header, *rows]):
            page = self._room(18)
            font = "hebo" if number == 0 else "helv"
            for x, cell in zip(columns, row, strict=True):
                page.insert_text((x, self.y), cell, fontname=font, fontsize=10)
            self.y += 16

    def save(self, name: str) -> None:
        count = len(self.doc)
        for number, page in enumerate(self.doc, 1):
            page.insert_text((290, 765), f"Page {number} of {count}", fontname="helv", fontsize=9)
        self.doc.set_metadata({"title": self.title})
        (OUT / name).write_bytes(self.doc.tobytes(garbage=4, deflate=True, no_new_id=True))
        self.doc.close()


def write(name: str, title: str, sections: list[Section]) -> None:
    writer = Writer(title)
    writer.sections(sections)
    writer.save(name)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    assert week(4, 2) == date(2026, 9, 16) and week(17, 4) == date(2026, 12, 18)
    write("cs3780-fall26-syllabus.pdf", "CS 3780 syllabus (demo)", CS3780)
    write("cs3780-final-project-handout.pdf", "CS 3780 project handout (demo)", CS3780_HANDOUT)
    write("cs4787-fall26-syllabus.pdf", "CS 4787 syllabus (demo)", CS4787)
    write("cs4744-fall26-syllabus.pdf", "CS 4744 syllabus (demo)", CS4744)
    write("cs3110-fall26-syllabus.pdf", "CS 3110 syllabus (demo)", CS3110)
    writer = Writer("CS 4820 syllabus (demo)")
    writer.sections(CS4820_INTRO)
    writer.heading("Schedule")
    writer.paragraph("Problem sets are due on Gradescope at 11:59 PM on the day shown.")
    writer.table(("Week", "Date", "Topic", "Due / exam"), CS4820_TABLE)
    writer.save("cs4820-fall26-syllabus.pdf")


if __name__ == "__main__":
    main()
