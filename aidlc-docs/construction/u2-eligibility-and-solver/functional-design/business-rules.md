# U2 Business Rules

## Eligibility

| ID | Rule | Source |
|---|---|---|
| ELG-01 | `met` comes only from a **none** status or a trusted rule | NFR-COR-02 |
| ELG-02 | Uncertain and missing always give `needs_confirmation` | FR-ING-08 |
| ELG-03 | A reported equivalent can give only `needs_confirmation`, and only where the rule allows an equivalent | DEC-07 |
| ELG-04 | A course with no listed prerequisites whose cross-listed twin has prerequisite text gives `needs_confirmation`, never `met`. It shows the twin's text | DEC-37 |
| ELG-05 | Completing a cross-listed twin of a required course gives `needs_confirmation`, never `met` and never `unmet` | DEC-39 |
| ELG-06 | Adding completed courses never turns `met` into something else | NFR-TEST-05(c) |

Two courses are cross-listed if either one lists the other.

ELG-04 sees only twins in the ingested catalog. CS 1710, CS 2850 and CS 7290 have twins in other subjects whose text is not known, so they still give `met`. The README says so.

## Hard rules, enforced by the solver and again by the checker

| ID | Rule | Source |
|---|---|---|
| SCH-01 | No two sections overlap. They overlap if they share a day, their times cross and their dates cross. An unknown date counts as crossing. One class may start when another ends | FR-ELG-03 |
| SCH-02 | Each course has exactly one section of every component in one enrollment group | FR-ELG-03 |
| SCH-03 | Total credits are within the range. A variable-credit course counts as its minimum | FR-ELG-03 |
| SCH-04 | Every section meets the limits on days and times. A section with no set time always does | FR-ELG-03 |
| SCH-05 | No `unmet` course and no excluded course | FR-ELG-03 |
| SCH-06 | Every named or pinned course is there | DEC-23 |
| SCH-07 | Each topic set has exactly its number of courses from the selected ones. One course counts for one set. A selected course the student did not name must count. A named one may count or be extra, so "CS 3780 and 2 ML electives" can mean either | FR-PLN-03 |
| SCH-08 | No two courses are cross-listed or forbidden overlaps of each other | DEC-30, DEC-35 |
| SCH-09 | No completed course, and no twin or forbidden overlap of one, unless the student named it. Selecting it in a topic set is not naming it | DEC-30, DEC-35 |
| SCH-10 | Every other course is solver-chosen, comes from the fill pool, and is needed to reach the minimum credits or the credit target | DEC-22, DEC-27 |
| SCH-11 | Solver-chosen courses are labeled as such, and no others are | DEC-22 |
| SCH-12 | When a section is swapped, that section is gone and its course is still there. That course is exempt from SCH-10, because the student asked to keep it | FR-REF-01 |

**Fill pool**: levels 1000 to 4999, with a lecture. That leaves out independent study, internships, project-only and seminar courses. In FA26 it has 26 courses.

**Requirement categories** are deferred (DEC-28). If a request has them anyway, the result is an "unavailable" error, never a schedule that ignores them.

**Limits outside the range**: the credit target is used only if it is inside the credit range. Otherwise the nearest end of the range is used.

## Preferences and display

| ID | Rule | Source |
|---|---|---|
| RNK-01 | Preferences change the order, never what is possible | FR-ELG-06 |
| RNK-02 | Each `needs_confirmation` course is listed with its rule, source text and reason. The rule of an uncertain record starts with "unverified: ", because it can be wrong | FR-ELG-05 |
| RNK-03 | Each course with an enrollment note carries it as written | DEC-34 |
| RNK-04 | `preferences_met` lists only preferences the student gave and the schedule meets | FR-PLN-06 |

## Topic sets

| ID | Rule | Source |
|---|---|---|
| TOP-01 | A topic course starts selected only if its tag is trusted **and** its level is 1000 to 4000. Others are listed, unselected, and the student can select them | DEC-38. Built in U3 |

## Security Baseline compliance

| Rule | Status |
|---|---|
| 05, 11 | Compliant by design. Course codes are already checked against the catalog, inputs are typed and bounded, and the checker is a second, separate control |
| 10 | `ortools` is the only new package, from PyPI and pinned in `uv.lock` |
| 15 | Compliant by design. An unknown status never gives `met`, and an unchecked schedule is never shown |
| 01, 03, 04, 09, 13 | No change from U0 |
| 02, 06, 07, 08, 12, 14 | N/A (C4:A) |

No blocking findings.
