# Demo syllabi

Made-up syllabi for trying CoursePilot by hand. None is a real Cornell syllabus, and every page
says so. The courses and lecture times match the FA26 catalog. Week 1 starts Monday, August 24,
2026. To make them again, run:

```bash
uv run python scripts/make_demo_syllabi.py
```

## Getting them into the app

1. In the chat, ask for a plan that includes these courses. For example: *I want CS 3780, CS 4820
   and CS 3110, plus one more ML elective.* You can also add them under **Include** in "How I read
   your request".
2. Choose **Keep Schedule** on a schedule that has the courses.
3. Open **Syllabi** in the left bar, choose the course, and upload its file. You can only upload a
   syllabus for a course in the kept schedule.
4. Open **Deadlines** and choose **Find deadlines** for each document.

## What each file tests

| File | Course | What it tests |
|---|---|---|
| `cs3780-fall26-syllabus.pdf` | CS 3780 | Full dates written out, a late policy with slip days, and a finals week: project report Wed Dec 16, 11:59 PM and final exam Thu Dec 17, 2:00 PM |
| `cs3780-final-project-handout.pdf` | CS 3780 | A **conflict**: it gives the project report Thu Dec 17, 5:00 PM. Upload it after the syllabus; Deadline review should ask which date is right |
| `cs4787-fall26-syllabus.pdf` | CS 4787 | Dates **relative to Week 1** ("Wednesday of Week 4" is Sep 16). "Final project presentation: TBD" should show **No date yet**. The report is due Friday of Week 17 (Dec 18) |
| `cs4820-fall26-syllabus.pdf` | CS 4820 | A **schedule table**, which the PDF turns into one cell per line. Good for checking the exact source passage. Prelims are Oct 8 and Nov 19, and the final exam is Fri Dec 18, 9:00 AM |
| `cs4744-fall26-syllabus.pdf` | CS 4744 | Quizzes and a paper. Quiz 10 is Tue Dec 15 and the final paper is due Mon Dec 21. Also: "Quizzes 1 to 9 are given in class without notice" has no date and shouldn't become a deadline |
| `cs3110-fall26-syllabus.pdf` | CS 3110 | An ordinary course. Its final exam is Tue Dec 15, 2:00 PM |

## Questions to try in the chat

- *What's the late policy for CS 3780?* (48 hours, 10% a day, 4 slip days, none for the project)
- *Can I use a slip day on the CS 3780 project?* (no)
- *When is the CS 4787 midterm?* (Monday of Week 9, so Oct 19)
- *When is the CS 4820 final?* (Fri Dec 18, 9:00 AM)
- *What's due this week in my courses?*

## The week-ahead alert

With the deadlines confirmed, the week of December 14 to 21 is heavy. Depending on which courses
are kept, it has up to:

- final exams for CS 3110 (Dec 15), CS 3780 (Dec 17) and CS 4820 (Dec 18)
- CS 4744 Quiz 10 (Dec 15)
- project reports for CS 3780 (Dec 16) and CS 4787 (Dec 18)
- the CS 4744 final paper (Dec 21)

So both pages should show **Heavy week ahead** with a suggested order. The alert looks at the
seven days starting today, so it shows this only during that week.
