# Build and Test Summary

2026-12-16, `main` at `388f0db` (U0 to U5 Tier 1, U3 Tier 2, the direct edits, the course edits and the sidebar fix), on an Apple Silicon MacBook with Docker Desktop, Ollama 0.40.22, `qwen3:8b` and `llama3.2:3b`. This replaces the run of 2026-12-15 on `u5/ui`.

## Build

| Check | Result |
|---|---|
| App image, **built from nothing** (`docker compose build --no-cache --pull`, no earlier image, no database volume, a new `.env` with a random password) | Success, 2.54 GB |
| Start and health check | `ok`. All six migrations applied (`0001` to `0501`). 76 courses and 454 sections loaded; prerequisites 31 none, 17 trusted, 28 uncertain; Week 1 from 2026-08-24 |
| Ports (`docker compose ps`) | App on `127.0.0.1:8501` only. The database publishes no port |
| `ruff check`, `mypy app` | Clean |
| `ruff format --check` | 1 file flagged, as before (`technical-environment.md` code blocks). No Python file |

## Tests

| Kind | Result |
|---|---|
| Unit tests (offline) | 940 passed, 47 skipped (the database tests), 95% coverage of `app/` |
| Unit and database tests (`TEST_DATABASE_URL`, throwaway pgvector 0.8.1 server) | **First run: 986 passed, 1 failed.** `test_later_migrations_apply_to_a_database_that_already_has_data` still expected the migrations to stop at `0401_materials`; `0402_student_deadlines` and `0501_accounts` (direct edits) applied correctly, but the test's list was never updated, because the direct edits were checked without a database. Fixed the expected list in `tests/foundation/test_database.py`. **Second run: 987 of 987 passed** |
| Live tests with the real models (`pytest -m live`) | **47 of 47 passed**, in 9 min |
| Dependencies (`pip-audit` 2.10.1, locked requirements) | No known vulnerabilities |
| Secrets (`gitleaks` 8.30.1, whole history, 60 commits) | No leaks found. `.env` is not tracked |
| Evaluation (`eval.run`) | Not run again. Last report: `eval/reports/20261215T211405Z.md` (routing 10 of 10, session memory 9 of 9) |
| Load and stress tests, contract tests | Not applicable: one local user, one application |

## End to end in the browser (Chrome, guest, laptop width 1512 px)

| Step | Result |
|---|---|
| 1. Eight completed courses | Pass. All eight added in the sidebar's Completed menu |
| 2. Planning request | Pass. `plan_schedule`. No Friday; CS 3700 included; 12 to 18 credits labeled default; 2 from the ML set. Checked: CS 3780, 4744, 4787, 4789. Unchecked for level: CS 5306, 5470, 5777, 5780, 5789, 6158, 6758, 6786. Unchecked as uncertain: CS 7542 |
| 3, 4. Find schedules | Pass. A 13 credits (CS 2024, 3700, 3780, 4787), B 14 (CS 1710, 3700, 3780, 4787), C 15 (CS 3700, 3780, 4210, 4744); CS 2024, 1710 and 4210 solver-chosen. Friday kept free |
| 5. CS 3700 condition | Pass. "Prerequisites to confirm", the catalog text, the rule, "wording not expressible: 'permission of instructor'", and "Enrollment limited to: Computer Science majors." |
| 6. Keep schedule A | Pass. "A · 13 cr · kept"; the Syllabi menu lists CS 2024, 3700, 3780, 4787. The course edit controls appear on the kept schedule |
| 7. Upload `cs3780-syllabus.pdf` for CS 3780 | Pass. "Added cs3780-syllabus.pdf for CS 3780", 6 pages |
| 8. Late policy | **Partial.** `ask_course_info`, cited [C1], which opens cs3780-syllabus.pdf, Late Policy, p. 3, with the right text. But the answer gave only the 5 slip days and left out "up to 48 hours late with a 10% penalty per day" |
| 9. HW3 due date | Pass. "Friday of Week 6 at 11:59 PM [C1]", which is Friday, October 2, 2026, 11:59 PM ET (`ask_deadline`) |
| 10. Prelim room | Pass. Says the passage gives no room, and does not guess. Wording differs from the script |
| 11. Deadline review | Pass. HW3 Oct 2 11:59 PM ET, Prelim 1 Oct 15 all day, Final project without a date (its Confirm is disabled); each with its wording and source (Schedule, p. 5) |
| 12. Confirm HW3 | Pass. Confirmed · 1, Need you · 2; one `event_audit` record; the button reads "Download 1 confirmed deadline (.ics)" |
| 13. Export request | Pass. `export_calendar`; "Your calendar file is ready, with 1 confirmed deadline." The file was not downloaded in this run |
| 14. Google Calendar import | Pass. **Done by hand by the team; succeeded** (reported 2026-12-16): the exported `.ics` file imported into Google Calendar. The `.ics` content is also covered by the automated round-trip tests in `tests/materials/test_export.py`, which read the generated file back with `icalendar` (a timed and an all-day deadline, only confirmed ones, and a property test that the file holds exactly the confirmed deadlines, NFR-TEST-05(e)) |

No request had an error (60 traced requests).

### Sidebar check (DEC-40, DEC-49)

The Chrome window could not be resized below the screen width, so the app was loaded in frames exactly 570 px and 1024 px wide (Streamlit's breakpoint and the CSS media queries use the frame's own width).

| Width | Result |
|---|---|
| 570 px | Pass. The sidebar starts collapsed (off screen), the page beneath can be clicked, and Streamlit's expand button shows. It opens over the page with its collapse button (`«`) and closes again |
| 1024 px | Pass. The sidebar stays in place (0 to 224 px) with no collapse or expand button; Continue as guest, then the Deadlines link, opens `/deadlines` |

## Defect found: Streamlit's dark mode leaks into the light themes

On this Mac the system appearance is dark. Streamlit's theme setting is "System" (`stActiveTheme` in the browser), and `.streamlit/config.toml` defines a `[theme.dark]` section, so Streamlit draws its own widgets in its dark theme under the Studio theme's CSS. Seen in Studio:

- The header of the open "How I read your request" panel is dark text on a near-black bar (`rgb(34, 33, 30)` from Streamlit's own style), so it cannot be read.
- Unchecked checkboxes are filled black, so they are hard to tell from checked ones.
- The uploaded file's chip in the Syllabi menu is dark with grey text.

Not fixed in this run. It goes against FR-UI-05 (readable text in every theme) for any student whose computer is in dark mode. The comment in `config.toml` ("Streamlit draws its widgets in light mode") holds only on computers in light mode.

## Time against NFR-PERF-01 (reported, not a gate)

| What | Target | Measured in this run |
|---|---|---|
| Routing | about 3 s | 3.5 to 4.1 s (5 messages) |
| Full answer in the app | about 30 s | 12.4 to 21.7 s (5 messages). Solver 0.3 s; syllabus upload 9.7 s; first deadline search 4.5 s |

**Routing is a little over its target every time. Full answers are within theirs.**

## Not done

- Downloading the `.ics` file from the browser (the content is covered by the tests above).
- The two "also check" items of `e2e-test-instructions.md` (editing completed courses and changing pages while an answer runs).
- The evaluation run, the frozen final cases, and the deferred suites (DEC-48).
- A screen reader, phones, other browsers, and the Bento and Academic Dark themes in this run.

## Overall

**Approved by the team 2026-12-16.**


- **Build**: success, from nothing
- **Tests**: pass (after one test expectation was fixed)
- **End to end**: steps 1 to 14 pass, step 8 partly (step 14 by hand, reported by the team)
- **Open defect**: dark-mode leak into the light themes (above)
