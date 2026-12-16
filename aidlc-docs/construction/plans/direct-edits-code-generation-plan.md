# Direct Edits: Code Generation Plan

**Raised by**: Saifei. **Written**: 2026-12-16. **Deadline**: 2026-12-16
**Design**: `construction/plans/direct-edits-2026-12-15-change-plan.md` (approved 2026-12-16), DEC-42 and DEC-46, FR-ACC-01, FR-TRC-02, NFR-SEC-08, and the U4 business rules BR-54 to BR-57
**Status**: approved by Saifei 2026-12-16 ("Use A"), with a change request for a bigger sidebar (change plan Question 11:A), added as step 3a. Code generated 2026-12-16. Code review approved by Saifei 2026-12-16.
**Branch**: `docs/direct-edits` from `main` (`9da5887`), as in change plan Question 9. Create it in GitHub Desktop, because git can't remove its lock files from this session. Not created yet at code generation: the changes are uncommitted on `main` in Saifei's working copy, and GitHub Desktop can take them to the new branch.

## What this plan fixes

The code on `main` differs from the approved design in three places:

1. **Students see the trace viewer.** Every student has the Traces icon in the rail and can open `/traces`. DEC-46 says developers only: the page appears only with `DEVELOPER_MODE=true`, and the server refuses it otherwise.
2. **The sign-up form doesn't say not to use a NetID**, which FR-ACC-01 requires (NFR-SEC-16).
3. **No property tests for the new models and the week-ahead rules.** PBT-02 (round-trips) and PBT-03 (invariants) are blocking. The models are `Account`, `WeekItem`, `WeekLoad`, `TraceSpan`, `TraceSummary`, `TraceDetail`, `TraceStats` and the changed `CandidateEvent`.

## Question

## Question 1
With developer mode off, what does someone who types `/traces` see?

A) The page is not registered, so Streamlit says the page was not found and opens the Plan page. The service refuses as well, so nothing is shown even if the page were reached. This matches US-21 as updated (recommended)

B) A page that says "This page is for developers. Set DEVELOPER_MODE=true in .env to see it." This tells students the page exists

[Answer]: A (Saifei, 2026-12-16)

## Steps

- [x] 1. **Setting.** In `app/config.py`, `developer_mode: bool = False` replaces `trace_viewer_all_sessions`. In `.env.example`, `DEVELOPER_MODE=false` replaces `TRACE_VIEWER_ALL_SESSIONS`, with a comment saying it is for the team, never for students.
- [x] 2. **Service (NFR-SEC-08, checked on the server).** `developer_mode()` replaces `can_see_all_traces()`. `list_traces(session_id, *, page_loads=False)` drops `all_sessions`. In developer mode it reads every session (`traces_repo.recent(None, limit)`). Otherwise it raises `UserFacingError("This page isn't available.")` and reads nothing. `trace_stats` is unchanged.
- [x] 3. **UI.** The rail lists Traces only in developer mode (`app/ui/sidebar.py`). `app/ui/chat.py` registers the Traces page only in developer mode. `traces_page` checks `service.developer_mode()` again before showing anything. The "all sessions" toggle in `app/ui/traces.py` goes, because developer mode always shows all.
- [x] 3a. **Wider sidebar (DEC-40, Question 11:A).** In `app/ui/theme.css`: the sidebar about 220 px wide; page links, the Completed, Syllabi and account buttons as rows with the icon left of the name (icon 20 px, name 14 px); the logo with "CoursePilot" beside it (`theme.sidebar_brand`); the theme buttons in one row under "THEME", pinned at the foot and as wide as the sidebar. The sign-in screen's sidebar matches. Checked in all three themes and with the window 1024 px wide.
- [x] 4. **Sign-up form.** One caption under the username field in `app/ui/account.py`: "Pick any name. Don't use your NetID." It is also shown in the guest's "keep my work" form.
- [x] 5. **Example tests.**
  - With developer mode off: no Traces icon, `/traces` doesn't open the trace viewer, and `list_traces` refuses and reads nothing.
  - With it on: the icon is there, and the page lists traces from two different sessions.
  - Both sign-up forms show the NetID line.
  - Tests that used `trace_viewer_all_sessions` or the toggle are updated.
- [x] 6. **Property tests** (`hypothesis`; generators in `tests/strategies.py`, shrinking on, seeds printed: PBT-07, PBT-08).
  - JSON round-trips: `Account`, `WeekItem`, `WeekLoad`, `TraceSpan`, `TraceSummary`, `TraceDetail`, `TraceStats`, and `CandidateEvent` with `origin`, `note` and no source (PBT-02).
  - `workload.assess` (PBT-03):
    - every item is due within the 7 days;
    - `start_by` is never before today or after the due date;
    - items follow the BR-56 order;
    - adding a deadline never lowers the weight or the level;
    - `kind_of` gives "project" for any name with a project word.
  - `traces.percentile` (PBT-03): the result is one of the values, and it never decreases as the percentile rises.
- [x] 7. **README.** Section 11 (observability) and the setup steps say the trace viewer needs `DEVELOPER_MODE=true`.
- [x] 8. **Checks.** Run the full test suite, `ruff check`, `ruff format --check` and `mypy`. Check in a browser with developer mode on and off.
- [x] 9. **Records.** Update the U5 code summary (verification, and remove the open items this plan fixes) and `component-methods.md` (remove "code plan pending"). Add the code generation and its review to `audit.md`. Update `aidlc-state.md`. Do the standing rule 1 check.

## Follow-up: sidebar in narrow windows (team, 2026-12-16)

Defect found 2026-12-16 in the running app: in a window narrower than about 770 px, Streamlit lays the sidebar over the page, and DEC-49's CSS kept it open, so it covered the content and blocked clicks. The team asked for the sidebar to collapse there (DEC-40, DEC-49 and FR-UI-01 updated first).

- [x] 10. **CSS.** In `app/ui/theme.css`, the rules that keep the sidebar in place and hide its header and collapse button apply only in `@media (min-width: 768px)` (Streamlit's breakpoint, `md`). Below that (`max-width: 767.98px`), Streamlit's header shows only the expand button (`stExpandSidebarButton`); the rest of the toolbar stays hidden.
- [x] 11. **Start state.** `initial_sidebar_state="auto"` in `app/ui/chat.py`: Streamlit then starts the sidebar collapsed in narrow windows and open in wide ones, where the CSS keeps it open anyway.
- [x] 12. **Test.** `tests/ui/test_sidebar_css.py` checks that the keep-in-place rules sit only inside the wide media query, that the narrow query shows the expand button, and that the page config uses `auto`.
- [x] 13. **Checks and records.** Full test suite and `ruff`; browser check at a narrow and a wide width if the app can be run; U5 code summary, `audit.md`, `aidlc-state.md`. Done 2026-12-16: 940 passed, 47 skipped; `ruff check` and `ruff format --check` clean. **Browser check not done** (Docker was not running); still to check at about 570 px and 1024 px.

## Decisions made during code generation

| ID | Decision | Why | Documents |
|---|---|---|---|
| G1 | Streamlit's own dialogs (for example "Page not found", which `/traces` now shows to students) get the theme's surface and text colors | In the dark theme the dialog was white with light text, so it couldn't be read | This plan. No requirements or design impact (FR-UI-05 already asks for readable text in every theme) |
| G2 | The account name in the sidebar is shortened after 18 characters, not 10 | The sidebar is wider (DEC-40) | This plan |
| G3 | With developer mode off, `traces_page` sends anyone who reaches it to the Plan page (`st.switch_page`) as the second check, besides the service's refusal | Question 1:A | This plan |

## Verification (2026-12-16, in a copy of the project with fakes)

- 912 tests passed, 47 skipped (the database tests, which need Postgres with pgvector). That is 9 more tests than before: 5 property tests, 3 for the page and 1 for the NetID line. In the service, 2 tests for developer mode replace the 2 for the old setting.
- `ruff check` is clean. `ruff format --check` flags only `technical-environment.md`, as before this plan. `mypy` is clean except the missing `sentence_transformers` stubs that were there before.
- Browser, 1440 by 900 and 1024 by 768:
  - all three themes;
  - the wide sidebar, including the Completed popover open;
  - the Traces page in developer mode;
  - `/traces` without developer mode on the sign-in screen, which shows "Page not found" and opens the Plan page, with no Traces item in the sidebar.
- Not checked: the full app against Postgres with pgvector and the real models.

## Requirements impact (standing rule 1)

None beyond the change plan. These steps carry out FR-ACC-01, FR-TRC-02 and NFR-SEC-08 as already approved. Question 1, option B, would need one line changed in US-21.

Approval prompt: **Request Changes** / **Approve & Continue**
