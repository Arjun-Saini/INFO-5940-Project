# U5 Code Summary (Tier 1)

**Plan**: `construction/plans/u5-ui-and-evaluation-code-generation-plan.md`, with the decisions made on the way (G1 to G9)
**Branch**: `u5/ui`

## Where things are

| Part | Code | Stories |
|---|---|---|
| Entry and the two pages | `app/ui/chat.py` | |
| Completed courses, equivalents, My courses, upload | `app/ui/sidebar.py` | US-01, US-09, US-11 |
| Messages, citations, calendar download | `app/ui/conversation.py` | US-12, US-15 |
| "How I read your request" | `app/ui/panel.py` | US-02 |
| Schedule cards, prerequisites, pin and exclude, weekly calendar | `app/ui/schedules.py` | US-03, US-04, US-05, US-09 |
| Deadline review | `app/ui/deadlines.py` | US-14, US-15 |
| Text that is safe to show | `app/ui/text.py` | security |
| What one browser session keeps, errors, turn-taking | `app/ui/session.py` | |

New service actions (D1, **for Arjun, Saifei and Sai to review**): `list_courses` and `course_details` in `app/service.py`, with `app/models/courses.py`, `app/models/planning.py`, `app/tools/courses.py` and `app/tools/prereqs.py`. They only read.

Also changed: `.streamlit/config.toml` (theme color), `pyproject.toml` and `uv.lock` (G1), and `tests/foundation/test_startup.py`, where the test of the old placeholder page was removed. `tests/ui/test_chat_page.py` replaces it.

## Verification

2026-12-15, on Elise's Mac, with the app in its container and the real models:

| Check | Result |
|---|---|
| Offline and database tests | 886 passed |
| Coverage | 98.9% in all. U5 files 95% to 100%, except `chat.py` at 86%: Streamlit's test tool cannot switch pages |
| `ruff check`, `mypy` | Clean |
| `ruff format --check` | One file would change, `technical-environment.md`. It was like that before U5 and is not touched |
| Deliberate bugs | 14 planted, 11 caught. Tests were added for the other 3, and all 14 are caught now |
| Demo steps 1 to 13 in the browser, 1440 by 900 | Every result as in the demo script. Steps 1 to 9 in light mode. Steps 10 to 13 in dark mode, with a different kept schedule |
| Links, HTML, images, formulas and icon codes in a message | Shown as plain text: no link, image or formula on the page |
| Live model tests | 47 of 47 passed, in two runs. See `construction/build-and-test/build-and-test-summary.md` |
| Screen reader, phones, other browsers | **Not checked** |

**What the browser check found, all fixed:**

1. **A change could be lost.** If a student kept a schedule or edited completed courses while a question was being answered, the answer's save undid it. Now they take turns (G9). A test reproduces the loss without the fix.
2. The answer to a syllabus question appeared off screen, above the schedules (G5).
3. A question disappeared from the page after a page change, until its answer was ready (G8).
4. The "uncertain" and "not verified" labels were cut off (G6, G7).

**Time.**

| Action | Seconds |
|---|---|
| Planning message | 18 to 21 |
| Find schedules | under 1 for the solver |
| Upload the sample syllabus | 4 |
| Find its deadlines | 7 |
| Late policy | 37, twice |
| Homework 3 due date | 23 |
| Prelim room | 112 the first time, 20 the second |
| Export through chat | 16 |

Several are over the 30 s soft target of NFR-PERF-01. In the 112 s answer, one model call took 61 s. The cause is not known.

## Known limits

- Reloading the browser tab starts a new session. The conversation, kept schedule and documents are no longer shown.
- Pin and exclude discard changes in the panel that were not yet used with "Find schedules".
- Web and email addresses that are copied from a reply contain an invisible character, which keeps them from becoming links (G2).
- An action that is chosen during a slow answer waits until the answer is there.

## For the other owners

- **Service (all):** every action loads the whole session and saves all of it, without a lock. The UI now prevents overlaps, but another caller would have to as well.
- **Planner (Saifei):** "You haven't met the prerequisites for CS 3780" does not say what is missing. The infeasible reply has no cards, so the student cannot look it up there.
- **Course data (Arjun):** the recorded reason of an uncertain rule, such as "model score 0.10 is below 0.8", is technical. The UI shows it last, in small print.
