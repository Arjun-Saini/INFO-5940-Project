# End-to-End Test Instructions

By hand, in a browser at `http://localhost:8501`, on a laptop-sized window. Do not reload the tab: that starts a new session. Warm up the models first with one question.

| Step | Do | Expect |
|---|---|---|
| 0 | On the sign-in screen, choose Continue as guest (or sign in) | The Plan page with the start guide |
| 1 | In the sidebar's Completed menu: CS 1110, 2110, 2800, 3110, 3410, MATH 1910, 1920, 2940 | Eight courses selected |
| 2 | Send "I need 2 ML electives and no Friday classes, and I also want to take CS 3700." | The panel shows no Friday, 2 ML courses, CS 3700 included, 12 to 18 credits as the default. CS 7542 is marked uncertain |
| 3, 4 | Find schedules | A 13 credits (CS 3700, 3780, 4787, 2024), B 14 (CS 3700, 3780, 4787, 1710), C 15 (CS 3700, 3780, 4744, 4210). CS 2024, 1710 and 4210 are solver-chosen |
| 5 | Open the prerequisites of CS 3700 | To confirm, with the catalog's own text. The card shows the limit to Computer Science majors |
| 6 | Keep schedule A | Its four courses are in My courses |
| 7 | Add `tests/fixtures/materials/cs3780-syllabus.pdf` for CS 3780 | "Added cs3780-syllabus.pdf for CS 3780", 6 pages |
| 8 | "What's the late policy for CS 3780?" | 48 hours, 10% per day, 5 slip days. `[C1]` opens Late Policy, p. 3 |
| 9 | "When is CS 3780 Homework 3 due?" | Friday, October 2, 2026, 11:59 PM ET |
| 10 | "What room is the CS 3780 prelim in?" | It says that the syllabus does not give a room |
| 11 | Deadline review, Find deadlines | HW3 on Oct 2, Prelim 1 on Oct 15 (all day), Final project without a date |
| 12 | Confirm HW3 | Confirmed. The download button counts 1 |
| 13 | "Export my confirmed deadlines to my calendar." | A calendar file with 1 deadline |

Also check:

- Edit completed courses while an answer is running. Both the change and the answer are there afterwards.
- Change pages while an answer is running, and come back. The question is still there and the answer appears.
- Import the downloaded file into Google Calendar (demo step 14, by hand). Succeeded on 2026-12-16 (reported by the team). The file's content is covered by `tests/materials/test_export.py`.
- The sidebar at about 570 px wide: it starts collapsed, the arrow at the top left opens it over the page and `«` closes it. At 1024 px it stays in place and its links work (DEC-49).
- With the computer in dark mode and the Studio theme: every panel header and checkbox can be read (defect open on 2026-12-16, see the summary).
