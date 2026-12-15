# Code Generation Plan: U5 UI and Evaluation, Tier 1

**Owner**: Elise (UX). **Deadline**: December 16, 2026
**Branch**: `u5/ui`, from `main` (68d1866, with U4 merged)
**Design**: no design stage (unit plan). The design inputs are `components.md` (UI-1, UI-2), `component-methods.md` section 2, the UI checklists in `stories.md`, and "For U5" in the U4 code summary
**Answers**: Elise, 2026-12-15: "All A", Questions 1 to 6 (audit.md)
**Approval**: Elise, 2026-12-15: "Approve plan", for this plan and D1 to D9 (audit.md)
**Status**: gate 2 passed. Gate 3 is the code review after the last step
**This plan is the single source of truth for U5 Tier 1 code generation.**

## Unit context

| | |
|---|---|
| Stories | The UI for US-01, 02, 03, 04, 09, 11, 12, 14, 15 and MS-03. U5 is not the primary owner of any Tier 1 story |
| Pages | `app/ui/chat.py` (replaces the placeholder) and `app/ui/deadlines.py` |
| Depends on | U0 to U4, all on `main`. Pages import only `app/service.py` and `app/models` (rule R1) |
| Tables owned | None |
| Safety rules | No raw HTML. Model, catalog and document text is never rendered as Markdown that can load images or add links (SECURITY-05) |
| Done when | Demo steps 1 to 13 work through the UI against the real units |

**Not in this plan (Tier 2):** the trace viewer, the evaluation runner additions, and requirement categories (deferred, DEC-28). U5 Tier 1 therefore has no evaluation work.

**Small Tier 2 items included because they cost almost nothing:** a spinner while a request runs (FR-UI-02; opening a deadline review takes 9 to 18 s), and the configured term (part of FR-UI-04).

## What is missing today

Comparing the UI checklists with `app/service.py` showed two gaps. The UI cannot read the database itself (R1).

| # | Needed by | Gap |
|---|---|---|
| 1 | US-01, demo step 1 | No service action lists the courses for the completed-courses list: every ingested course, plus courses that only appear in prerequisite rules, such as MATH 1920 |
| 2 | US-04 | A schedule carries prerequisite details only for courses to confirm. The story asks for the status, rule, source text and reason of **every** course. The data also does not say outright whether a rule is uncertain, which the "derived automatically, not verified" label needs. Course titles are missing too |

## Questions

Please fill in the letter after each `[Answer]:` tag.

## Question 1
How should the two gaps be closed?

A) U5 adds two read-only actions to `app/service.py`: one that lists the courses and the term, and one that returns the title and prerequisite details of given courses. No existing action or model changes. Arjun, Saifei and Sai are asked to look at them in the pull request, as the contract change rule requires (Recommended)

B) Ask Arjun and Saifei to add them, and build the rest of the UI meanwhile. Demo step 1 then waits for them, one day before the deadline

C) Add only the course list. Schedules show prerequisite details only for courses to confirm, so part of US-04 stays open, and `stories.md` would need a team decision

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
How should the chat page be laid out? In every option, the sidebar holds completed courses, "My courses" and the syllabus upload, and Deadline review is its own page.

A) One wide column: the conversation, then the current plan (interpretation panel and schedules) below it, just above the message box. The schedules get the full width (Recommended)

B) Two columns: the conversation on the left, the current plan on the right. Both stay visible, but the schedules get about half the width

C) Two tabs, "Chat" and "Plan". This is the cleanest, but the student has to switch tabs after each planning message

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
How should schedules A, B and C be compared?

A) Three cards side by side, each with courses, credits, preferences met, items to confirm and "Keep this schedule". Below them is one full-width weekly calendar with an A/B/C switch (Recommended: the calendar stays readable on a laptop)

B) Three cards side by side, each with its own small weekly calendar. All three weeks are visible at once, but course names and times are cramped

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
US-12 asks for clickable citation markers. Replies are shown as plain text for safety, so a marker inside a sentence cannot be a link. What should the student click?

A) A row of buttons under the answer, labeled [C1], [C2] and so on to match the markers in the text. Each opens a panel with the document, section, page and text (Recommended)

B) One "Sources" section under the answer that expands to list every cited passage. This is simpler, but the markers themselves are not clickable

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5
This Mac has Docker and both models, but not `uv`, so the tests, `ruff` and `mypy` cannot run yet. How should U5 be checked?

A) Install `uv` with Homebrew and download the project's locked packages into `.venv`. Run the database tests in a temporary Postgres container. For the click-through of the demo, rebuild and restart the app container that is running now on port 8501, keeping its database (Recommended)

B) Install nothing on the Mac. Run the tests in a temporary container, which downloads the same packages there and is slower to repeat. Rebuild the app container as in A

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
When is the code committed and pushed?

A) One commit per finished step, pushed to `u5/ui` once its tests pass. The pull request waits for the code review (Recommended: the same as U4, and teammates can follow along)

B) Nothing is committed until the code review is approved

C) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Design decisions

U5 has no design stage, so the decisions that the code depends on are listed here and approved with the plan.

| # | Decision | Why |
|---|---|---|
| D1 | Two new read-only service actions. `list_courses(session_id)` returns the term and every ingested course with its title, plus the courses that only prerequisite rules mention, by code alone. `course_details(session_id, course_ids)` returns each course's title, prerequisite status, rule, source text, reason, and whether the rule is uncertain | Question 1. Existing actions and models stay as they are |
| D2 | `app/service.py` re-exports `UserFacingError` | Pages must catch it, but may import only the service and the models (R1) |
| D3 | Replies go through one small renderer that keeps bold text and bullets and escapes everything else: links, images, HTML, math and Streamlit's own color and icon codes | Planner replies contain `**bold**`, which shows as stray asterisks in plain text. Model and syllabus text must still not add links or load images (SECURITY-05) |
| D4 | Schedule cards compare section IDs with the kept schedule to decide which one is marked active, not the letter | After a change, the new schedule A can differ from the A that the student kept |
| D5 | A page reads the saved session when it opens and after each action, and keeps the result in between | Streamlit reruns the page on every click, and each read would add a trace and a database write |
| D6 | The weekly calendar is a chart drawn by Streamlit's built-in Vega-Lite support, with the meeting times also listed as text in the cards. Sections without a set time are listed below it | No raw HTML and no new dependency. The text list also works for screen readers |
| D7 | "Find schedules" sends the edited panel. Pin and exclude on a solver-chosen course run at once. Editing the panel does not change schedules that are already shown until "Find schedules" is clicked, and the page says so | FR-PLN-02, DEC-22. Avoids showing limits that the schedules below do not follow |
| D8 | Deadline edits are read as New York time. Leaving the time empty makes the deadline all-day. Every edit, confirmation or pick reloads the whole review | The U4 contract: other rows can change too |
| D9 | Every button and field has a fixed `key` | Streamlit does not allow `data-testid` attributes. Keys give tests and browser automation stable names |

## Steps

- [x] **Step 1. Tools and baseline.** Install `uv` with Homebrew, run `uv sync`, start the temporary Postgres container, and run the existing tests, `ruff` and `mypy` before any change. Commit the documents from planning
- [x] **Step 2. Service actions (US-01, US-04).** D1 and D2: models in `app/models/courses.py` and `planning.py`, lookups in `app/tools/`, actions in `app/service.py`. Add the two actions to `component-methods.md` first. Tests: CS 2110 and MATH 1920 are in the list although MATH is not ingested; met, unmet, uncertain, missing and cross-listed courses; an unknown course is refused; the same on real Postgres
- [x] **Step 3. Safe text (SECURITY-05, MS-01).** D3: new `app/ui/text.py`. Tests: bold and bullets survive; links, bare web addresses, images, HTML, math and color codes do not; a property test with random text (PBT-03)
- [x] **Step 4. Page frame, sidebar and chat (US-01, US-12).** Replace `app/ui/chat.py`: navigation between the two pages, the term, the completed-courses list (searchable by code and title), free-text equivalents labeled "unverified", "My courses", the conversation with a spinner, error messages, and the calendar download when a reply contains a file
- [x] **Step 5. Interpretation panel (US-02).** New `app/ui/panel.py`: each limit marked hard or soft, editable and removable; the credit range with its "default" label; topic courses with confidence and justification, uncertain ones labeled; unmatched topics; "Find schedules"
- [x] **Step 6. Schedules (US-03, US-04, US-09).** New `app/ui/schedules.py`: three cards side by side with courses, credits, preferences met, items to confirm, enrollment notes as written and solver-chosen labels with pin and exclude; prerequisite details for every course, with the "derived automatically, not verified" label; "Keep this schedule" and the active mark; the full-width calendar with its A/B/C switch
- [x] **Step 7. Upload and citations (US-11, US-12, MS-03).** Upload in the sidebar for a course in the kept schedule, with the list of uploaded documents, the "already uploaded" message and the rejection messages. Citation buttons under answers, each opening the document, section, page and text. "Could not verify from your materials" on unverified answers
- [x] **Step 8. Deadline review page (US-14, US-15).** New `app/ui/deadlines.py`: document picker, rows with wording, date, status and source passage, highlighted rows that need attention, edit, confirm, pick between conflicting sources, the week-one date per course, and the `.ics` download
- [x] **Step 9. Page tests.** New `tests/ui/`, using Streamlit's own test tool with the existing fakes: every item of the UI checklists, each action's error message, a schedule that is kept after a change (D4), an infeasible request, and hostile text in titles, syllabus passages and replies. Written together with steps 4 to 8 and completed here
- [x] **Step 10. Verify.** All offline and database tests, `ruff`, `mypy`, coverage of at least 80% on the U5 code, and deliberate bugs to check that the tests catch them. Then rebuild the app container and click through demo steps 1 to 13 in a browser with the real models, at laptop width and in light and dark mode. Failures and timings are reported as they are
- [ ] **Step 11. Documents.** `construction/u5-ui-and-evaluation/code/summary.md`, the README, `aidlc-state.md`, `audit.md` and the final requirements impact check. Then the code review (gate 3) and the pull request, which asks Arjun, Saifei and Sai to look at D1

Steps 4 to 8 each end with passing tests and one pushed commit (Question 6).

## Story coverage

| Story | Steps |
|---|---|
| US-01 Completed courses | 2, 4 |
| US-02 Review the interpretation | 5 |
| US-03 Compare schedules | 6 |
| US-04 Prerequisite status and source | 2, 6 |
| US-09 Keep a schedule | 4, 6 |
| US-11 Upload a syllabus | 7 |
| US-12 Cited answers | 3, 4, 7 |
| US-14 Review deadlines | 8 |
| US-15 Export `.ics` | 4, 8 |
| MS-03 Crafted PDFs (error display) | 7 |

## Rules during generation

- Each checkbox is marked as soon as its step is done.
- A design decision this plan does not cover is written into this plan and the affected design documents **before** more code is written, followed by the requirements impact check. If `requirements.md` or `stories.md` would change, the team is asked first (standing rules 1 and 2).
- U5 does not change how the planner, solver, router or materials agent behave. A bug found there is reported to its owner, and fixed here only if Elise agrees.

## Risks

| Risk | Plan |
|---|---|
| One day is left, and Build and Test follows | The steps follow the demo order, so the app is usable from the top at every commit. If time runs short, steps 1 to 8 and the demo click-through come first |
| Answers about documents took 27 to 53 s in U4's tests | A spinner shows that work is going on. The speed itself is not changed here |
| Streamlit's test tool cannot check layout, the calendar or uploads completely | Those are checked in the real browser in step 10 |
| Reloading the browser tab starts a new, empty session | Expected by US-09, which keeps sessions separate. Listed as a known limit so the presenter does not reload during the demo |

**Requirements impact check:** no change to `requirements.md` or `stories.md`. D1 gives US-01 and US-04 data they already ask for.

## Decisions made during generation

| # | Decision | Why | Requirements impact |
|---|---|---|---|
| G1 | `markdown-it-py` is added for tests only, and the app's minimum Streamlit version becomes 1.68, the version that was already locked. The lock file was rewritten by the `uv` version that the Dockerfile pins; no other package version changed | The safe text tests need a Markdown parser. The pages use Streamlit features newer than 1.40 | None |
| G2 | Web and email addresses and `:icon:` codes get an invisible character in addition to the escapes of D3 | Streamlit looks for them after it has removed the escapes, so a backslash does not stop them | None. A copied address contains that character |
| G3 | Each result is stored before the page is drawn again | Streamlit stops a running page when the student clicks something else, which could lose an answer that took a minute | None |
| G4 | Steps 4 to 7 are one commit, because the chat page imports all its parts | A half-built page would not run | None |
| G5 | The plan and the schedules fold away while a chat message is answered, and stay folded if the answer is not about the plan. A planning answer, "Find schedules", pin or exclude opens them again. The student can always open them by hand. The panel folds once its schedules are found | Seen in the browser: with the plan below the conversation (Question 2, option A), the answer to a syllabus question appeared off screen, above three schedule cards | None |
| G6 | Topic courses show the match and "uncertain" before the title. Lists have no "select all" entry. "Keep this schedule" is at the top of each card. The theme color is blue | Seen in the browser: long titles cut off the "uncertain" label, Enter selected every match, and the default red made ordinary choices look like errors | None: US-02 already asks for a visible label |
| G7 | Prerequisite details show the catalog's own text first, then the rule, the "not verified" label (text that wraps, not a badge) and the recorded reason in small print | Seen in the browser: the badge was cut off in a card, and the recorded reason ("model score 0.10 is below 0.8") is technical wording from the U1 import | None: the same information is shown |
| G8 | A question that is still being answered stays in the conversation with "Still working on this", also after the student opens another page and comes back, and the answer appears by itself. A second question sent meanwhile waits for the first | Seen in the browser: an answer took 112 s, and after a page change the question was missing until the answer was ready | None |
| G9 | Changes from one browser session take turns: an action chosen while a question is being answered waits for it, with a short notice. Reads do not wait | The service loads the session at the start of an action and saves all of it at the end, so a slow answer would undo a schedule kept or a course added meanwhile. The service is shared code, so the fix is in the UI's session store. Two tabs are two sessions, so they do not conflict | None. Reported to the service's owners as a known limit for other callers |
