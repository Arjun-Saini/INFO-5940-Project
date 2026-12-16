# Direct Edits of 2026-12-15: Change Plan and Questions

**Raised by**: Saifei (planner, router and memory owner). **Written**: 2026-12-16. **Deadline**: 2026-12-16
**Status**: approved by Saifei 2026-12-16 ("Approve & Continue"), with a change request to DEC-46 (Question 10). Answers 4 to 9 are Saifei's choice of the recommended options. The team still confirms all answers in the pull request review (Question 9). Documents updated in steps 1 to 9 on 2026-12-16. Code changes wait for the code plan in step 10 and its approval.

## What happened

On 2026-12-15, Saifei and Claude changed the application code directly, outside AI-DLC. No design update, plan or approval gate came first, and `audit.md` has no record of it. Three commits are already on `main`, pushed without a pull request:

- `c52a05c` "update the UI design, add new layout, theme"
- `e43de91` "add/remove for deadlines;more ui design"
- `9da5887` "U5 tier2, traces" (2026-12-16T03:40Z): the trace viewer, the README rewrite, and the first version of this plan with its `audit.md` entries

The team rule for direct edits applies: tell the agent, then update the design documents and the record so they match the code. Saifei chose to **document after the fact** (Question 1 below). The code stays; the documents catch up, and any code a decision changes goes through a code plan.

Checks run on the edited code: 903 tests pass and 47 are skipped, `ruff check` and `ruff format --check` are clean, and mypy shows only the existing missing `sentence_transformers` stubs. Not run: the full app against Postgres with pgvector, the live model tests, the final evaluation cases.

## The changes, as proposed decisions

| ID | Change | Code | Documents that must change |
|---|---|---|---|
| DEC-40 | **UI redesign.** Icon rail on the left (Plan, Deadlines, Traces, Completed, Syllabi, account, themes pinned at the bottom), the plan beside an assistant column, a calendar with tabs per schedule, a four-step start guide, CSS in `app/ui/theme.css`, Streamlit fixed to its light base | `app/ui/*`, `.streamlit/config.toml` | U5 code summary, `stories.md` (US-01 to US-03, US-09, US-11, US-14 describe the old screens), FR-UI-01 |
| DEC-41 | **Three themes**: Apple studio, Warm bento, Academic dark. The choice lives in the session and the `?theme=` link | `app/ui/theme.py` | New FR-UI-05, U5 code summary |
| DEC-42 | **Accounts.** Sign up and sign in with a username and password, or continue as a guest. A guest can keep their work by making an account. Each account owns one session ID, so a student's courses, schedules, syllabi and chat come back after signing in. Passwords are hashed with scrypt and a random salt. Five failed sign-ins lock the username for 60 seconds. Log out clears everything except the theme | `app/accounts.py`, `app/db/accounts_repo.py`, migration `0501_accounts.sql`, `app/models/accounts.py`, `app/ui/account.py`, `app/service.py` | §8 Out of Scope (lists "user accounts and multi-user support"), new FR-ACC, new story, NFR-PRIV-02, NFR-SEC-16, §5.3 and §9 Security Baseline (SECURITY-08 and SECURITY-12), `aidlc-state.md` extension table, application design (new service methods), U0 data model |
| DEC-43 | **Week-ahead alerts.** Every page checks the dated deadlines of the active schedule's courses in the coming 7 days, confirmed or not, except removed ones. Each one gets a kind from its name (project patterns are checked before exam patterns). Exams and projects weigh 3, everything else 1. A week is heavy at weight 6 or more, two or more exams, or two or more big items. The alert suggests an order with start-by days (exam 4 days ahead, project 5, homework 2, quiz and other 1), and shows once per visit | `app/models/workload.py`, `app/tools/workload.py`, `app/ui/week.py`, `service.week_ahead` | New FR-DL-09, new story, U4 business rules |
| DEC-44 | **Exact source passage.** The review row shows the lines of the passage that hold the date wording, with the match in bold, and the whole passage in an expander | `app/ui/text.py`, `app/ui/deadlines.py` | FR-DL-04 wording, U4 business logic model |
| DEC-45 | **Student-added deadlines, removal and restore.** A student can add a deadline (course, name, date, optional time and note), remove any deadline with a reason, and restore it (a syllabus deadline goes back to review, the student's own to confirmed). Removal is a soft delete with status `removed` and an audit record. Student-added deadlines are confirmed at once, have no source passage, and never take part in conflicts. Export describes them as "Added in CoursePilot by you." plus the note | `app/models/events.py`, migration `0402_student_deadlines.sql`, `app/db/events_repo.py`, `app/tools/review.py`, `app/tools/deadlines.py`, `app/tools/export.py`, `app/ui/deadlines.py`, `service.py` | FR-DL-01 (status list), FR-DL-04, FR-DL-06 (export says every event has a source), FR-DL-07, new FR-DL-08, US-14 and US-15, U4 domain entities and business rules |
| DEC-46 | **Trace viewer and stats, for developers only.** A Traces page lists recent requests with their spans, and shows the number of requests and errors, median and p95 latency, tokens per request, tool errors and requests by intent. **Revised 2026-12-16 (Question 10):** students never see it. `DEVELOPER_MODE=false` in `.env` is the default. Only when it is `true` does the Traces icon appear in the rail and `/traces` open, and then it shows every session on the computer. Otherwise the server refuses the page and `service.list_traces` and `service.trace_stats` answer nothing (SECURITY-08, function-level check on the server). `DEVELOPER_MODE` replaces `TRACE_VIEWER_ALL_SESSIONS`. As built on 2026-12-15, before the revision: every student saw the page, scoped to their own session | `app/ui/traces.py`, `app/tools/traces.py`, `app/models/traces.py`, `app/db/traces_repo.py`, `app/config.py`, `.env.example`, `app/ui/sidebar.py`, `app/ui/chat.py`, `app/service.py` | FR-TRC-02 and US-21 (now built), FR-UI-01, §8 Out of Scope (lists "the metrics dashboard (p50/p95 latency…)"), `u5-tier2-code-generation-plan.md` Questions 1 and 4. **Code change needed** (step 10) |
| DEC-47 | **Demo syllabi.** Six made-up PDFs for five courses, from `scripts/make_demo_syllabi.py`, with a conflict, relative weeks, a TBD item and a table. Owned by the team, so NFR-PRIV-03 holds | `tests/fixtures/materials/demo/`, `scripts/make_demo_syllabi.py`, `tests/materials/test_demo_syllabi.py` | U4 code summary, the demo script in `stories.md` |
| DEC-48 | **README rewritten** to describe only what is built. Query rewriting, the workload signal, `check_requirements`, `TODAY_OVERRIDE` and six of the eight evaluation suites moved to Future work | `README.md` | README is an input document. `requirements.md` and `stories.md` still mark these MUST |
| DEC-49 | **Sidebar always visible.** CSS overrides Streamlit's remembered "collapsed" state, and the sign-in screen shows the rail | `app/ui/theme.css`, `app/ui/sidebar.py` | U5 code summary |

Two tests were rewritten to match the new code. The team should look at them in review:

- `tests/ui/test_calendar.py` now tests the HTML week grid in place of the chart.
- The fold test in `test_chat_page.py` now checks only the panel.

## Conflicts with the requirements found

Standing rule 1: these changes affect `requirements.md` and `stories.md`.

1. **§8 Out of Scope** lists user accounts and multi-user support (DEC-42) and the metrics dashboard (DEC-46).
2. **§9 Security Baseline** marks SECURITY-08 and SECURITY-12 N/A because there are no accounts. That is no longer true.
3. **NFR-SEC-16** says the app collects no NetIDs. A student can choose their NetID as a username.
4. **NFR-PRIV-02** scopes data to the session. An account keeps it across sessions.
5. **FR-DL-06** says every exported event carries its source. Student-added deadlines have none.
6. **FR-DL-01** lists four statuses. There is now a fifth, `removed`.
7. The README no longer promises the features in DEC-48, but the requirements still mark them MUST.
8. `aidlc-state.md` is out of date. It says pull request 2 is not merged, and `main` now contains the code.

## Questions

## Question 1
How should the direct edits be brought back into AI-DLC?

A) Document after the fact. Keep the code, approve this plan, update the documents, and record it in `audit.md` as direct edits recorded afterwards

B) Revert the code to the last approved version and rebuild each feature through design and code plans

C) Keep some, revert others

[Answer]: A (Saifei, 2026-12-16. Team to confirm)

## Question 2
Accounts make SECURITY-08 and SECURITY-12 apply. What do we record?

A) Adapted for local use. SECURITY-08: every read and write is scoped by the account's session ID, and there are no admin roles. SECURITY-12, as built: at least 8 characters, scrypt, a lockout after 5 failures, no credentials in code. Waived: the check against breached-password lists (no list offline), MFA (no admin accounts), and server-side session expiry and cookie flags (Streamlit's session ends with the browser tab, and the app is bound to `localhost`)

B) Remove accounts. Both rules stay N/A

C) Meet SECURITY-12 fully through a code plan

[Answer]: A (Saifei, 2026-12-16. Team to confirm)

## Question 3
The trace viewer overlaps Elise's open U5 Tier 2 plan.

A) Record it here as DEC-46. Elise's Questions 1 and 4 are answered by it: the trace viewer is built, and it appears only when a setting turns it on (her option 4B, see Question 10)

B) Put it to Elise in her plan

[Answer]: A (Saifei, 2026-12-16. Elise to confirm)

## Question 4
How do accounts and the trace stats change §8 Out of Scope?

A) Move "user accounts" into scope as FR-ACC-01 to FR-ACC-04, still local only, with no multi-user server. The trace stats count as part of the FR-TRC-02 viewer, so the "metrics dashboard" line changes to say they appear there (recommended)

B) Keep both out of scope and remove the code

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Saifei, 2026-12-16. Team to confirm)

## Question 5
NFR-SEC-16 says the app collects no NetIDs.

A) Add one line to the sign-up form: "Pick any name. Don't use your NetID." Small code change through a code plan. NFR-SEC-16 stays as it is (recommended)

B) Change NFR-SEC-16 to say a username is chosen by the student and may be anything

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Saifei, 2026-12-16. Team to confirm)

## Question 6
What is the source of a student-added deadline in the `.ics` file?

A) Amend FR-DL-06: a student-added event says "Added in CoursePilot by you." plus the student's note, as built (recommended)

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Saifei, 2026-12-16. Team to confirm)

## Question 7
The README now lists query rewriting (US-13), the workload signal (US-19), `check_requirements` (US-06), `TODAY_OVERRIDE` (FR-DL-03) and six evaluation suites with FR-EVAL-04 as Future work.

A) Mark them deferred in `requirements.md` and `stories.md`, as the state file already plans under "Decide on Tier 2" (recommended)

B) Leave the requirements as they are, and put them back in the README as planned

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Saifei, 2026-12-16. Team to confirm)

## Question 8
Are the alert rules in DEC-43 (weights, thresholds, start-by days) right?

A) Yes. Record them in the U4 business rules as built (recommended)

X) Other: give the changes after the [Answer]: tag below. They then go through a code plan

[Answer]: A (Saifei, 2026-12-16. Team to confirm)

## Question 9
How are the remaining changes delivered? All the code is on `main` since `9da5887`. Still to come: the document updates and the code plan's fixes.

A) A new branch from `main`, `docs/direct-edits`, with the document updates and the code plan's fixes, in one pull request that a second teammate reviews (recommended)

B) Commit to `main` directly

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Saifei, 2026-12-16. Team to confirm)

## Question 10 (change request at approval, 2026-12-16)
"you use traces on the sidebar, but the user shouldn't be able to see it, only the developer should see it". How does the app tell a developer from a student?

A) Developer mode in `.env`: `DEVELOPER_MODE=false` by default. Only when it is `true` do the Traces icon and `/traces` appear, and the page shows every session. Otherwise the server refuses the page. It replaces `TRACE_VIEWER_ALL_SESSIONS` (recommended)

B) Developer accounts listed in `.env` (`DEVELOPER_USERNAMES`)

C) A separate developer app on its own port

[Answer]: A (Saifei, 2026-12-16)

## Question 11 (change request at the code plan gate, 2026-12-16)
"can you make the sidebar bigger". Which layout?

A) Wide, about 220 px: each item is one row with its icon and then its name, the logo has "CoursePilot" beside it, and the three themes sit in one row at the foot under "THEME" (recommended)

B) The same narrow layout, scaled up to about 120 px

C) The wide layout with a button that folds it to the narrow rail

[Answer]: A (Saifei, 2026-12-16)

## Steps after approval

Each step is checked off when done. Code changes only where an answer above needs them, through a code plan.

- [x] 1. `requirements.md`: add DEC-40 to DEC-49 to §2. Add FR-ACC-01 to 04, FR-DL-08 (adding and removing), FR-DL-09 (alerts), FR-UI-05, NFR-SEC-08 and NFR-SEC-12, and `DEVELOPER_MODE`. Amend FR-DL-01, 04 and 06, §8, §5.3, §9 and NFR-PRIV-02. Mark the deferred items (Question 7)
- [x] 2. `stories.md`: new stories US-23 (sign in and keep my work), US-24 (add, remove or restore a deadline) and US-25 (warn me about a heavy week). Update US-14, US-15 and US-21, the coverage table, the persona map and the demo script
- [x] 3. Application design (`components.md`, `component-methods.md`, `services.md`): the accounts, workload and traces components and the new service methods
- [x] 4. U4 `functional-design/` (domain entities, business rules, business logic model): `origin`, `note`, `removed`, the alert rules, the exact passage
- [x] 5. U0 data model notes: migrations `0402` and `0501`
- [x] 6. U4 and U5 code summaries: the new files, the tests, the verification above, and the limits not checked
- [x] 7. `u5-tier2-code-generation-plan.md`: note that Questions 1 and 4 are answered by DEC-46
- [x] 8. `aidlc-state.md`: the Security Baseline table, current stage, the stale pull request 2 note, and the remaining work
- [x] 9. `audit.md`: approval of this plan, and every document change after it
- [x] 10. Code plan written for the code the answers need (Question 5A and Question 10A): `construction/plans/direct-edits-code-generation-plan.md`, waiting for its own approval
- [x] 11. Standing rule 1 check on every document changed in steps 1 to 8. Done 2026-12-16: the documents agree with each other; the code differs in the three places the code plan fixes

Approval prompt: **Request Changes** / **Approve & Continue**. **Approved** by Saifei, 2026-12-16T03:44:00Z, with Question 10
