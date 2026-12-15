"""search_courses (T-1), the planner's course search, and the list of courses for the UI."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.config import get_settings
from app.db import courses_repo, derived_repo
from app.models.agent import AgentContext, ToolFailure, ToolInput
from app.models.courses import Course, CourseCatalog, CourseChoice, Day

MAX_RESULTS = 10
MAX_DESCRIPTION = 280
MAX_SECTIONS = 8


class SearchCoursesInput(ToolInput):
    query: str = Field(
        min_length=1, max_length=200, description="Topic, title words or a course code."
    )
    level: Literal[1000, 2000, 3000, 4000, 5000, 6000, 7000] | None = Field(
        None, description="Only this course level, for example 4000."
    )
    days: list[Day] = Field(
        default_factory=list,
        max_length=7,
        description="Only courses with a section that meets on no other days.",
    )
    credits: float | None = Field(None, ge=0, le=30, description="Only courses worth this many.")


class CourseResult(BaseModel):
    """A course, trimmed to fit a small model's context."""

    course_id: str
    title: str
    description: str
    credits: str
    prerequisites: str
    tags: list[str]
    uncertain_tags: list[str]
    sections: list[str]


class SearchCoursesOutput(BaseModel):
    courses: list[CourseResult] = Field(max_length=MAX_RESULTS)
    total_matches: int


def _prerequisites(course: Course) -> str:
    if course.prereq_text is None:
        return "not provided by the catalog"
    return course.prereq_text.strip() or "none listed"


def summarize(course: Course) -> CourseResult:
    low, high = course.credits_min, course.credits_max
    return CourseResult(
        course_id=course.course_id,
        title=course.title,
        description=course.description[:MAX_DESCRIPTION],
        credits=f"{low:g}" if low == high else f"{low:g}-{high:g}",
        prerequisites=_prerequisites(course)[:MAX_DESCRIPTION],
        tags=[t.tag for t in course.topic_tags if not t.uncertain],
        uncertain_tags=[t.tag for t in course.topic_tags if t.uncertain],
        sections=[s.describe() for s in course.sections[:MAX_SECTIONS]],
    )


def _meets_only_on(course: Course, days: list[Day]) -> bool:
    return any(
        section.meetings and all(set(m.days) <= set(days) for m in section.meetings)
        for section in course.sections
    )


def search_courses(args: SearchCoursesInput, ctx: AgentContext) -> SearchCoursesOutput:
    courses = courses_repo.search(args.query, level=args.level, credits=args.credits)
    if args.days:
        courses = [c for c in courses if _meets_only_on(c, args.days)]
    if not courses:
        raise ToolFailure("no_match", "No courses match. Try fewer filters or different words.")
    return SearchCoursesOutput(
        courses=[summarize(c) for c in courses[:MAX_RESULTS]], total_matches=len(courses)
    )


def completed_course_choices() -> CourseCatalog:
    """Every ingested course, and every course that a prerequisite rule mentions (FR-PLN-07)."""
    titles: dict[str, str | None] = {c.course_id: c.title for c in courses_repo.all_courses()}
    for record in derived_repo.get_prereqs(list(titles)).values():
        for course_id in record.rule.courses() if record.rule else ():
            titles.setdefault(course_id, None)
    return CourseCatalog(
        term=get_settings().course_term,
        courses=[CourseChoice(course_id=c, title=titles[c]) for c in sorted(titles)],
    )
