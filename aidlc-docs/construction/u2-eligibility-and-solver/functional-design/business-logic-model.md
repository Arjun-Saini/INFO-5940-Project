# U2 Business Logic Model

Tier 1. Requirement categories are deferred (DEC-28). Workload and full conflict analysis are Tier 2. No model is used anywhere in this unit.

## 1. Checking prerequisites

Input: a course, its prerequisite record, the student's completed courses and reported equivalents, and the course's cross-listed twins.

| Record status | Result | Reason shown |
|---|---|---|
| none, and no twin in the catalog has prerequisite text | `met` | "no prerequisites listed" |
| none, but a twin has prerequisite text | `needs_confirmation` | "CS 5820 lists no prerequisites, but it is cross-listed with CS 4820, which does". The rule and source text are the twin's |
| trusted | Evaluate the rule | Each part, for example "unverified equivalent to CS 2110; MATH 1920 completed" |
| uncertain | `needs_confirmation` | The failed checks |
| missing | `needs_confirmation` | "prerequisite data not provided by the catalog" |

**Evaluating a trusted rule**, as in technical-environment.md section 6.2:

| Part | `met` | `needs_confirmation` | `unmet` |
|---|---|---|---|
| `course` | Completed | A cross-listed twin of it was completed (DEC-39) | Otherwise |
| `course_or_equiv` | Completed | The student reported an equivalent, or completed a twin | Otherwise |
| `and` | All parts are | No part is `unmet`, and at least one needs confirmation | Any part is |
| `or` | Any part is | None is `met`, and at least one needs confirmation | All parts are |

A reported equivalent is free text. It counts for every course code it mentions, and it can never give `met`.

`check_prereqs` does this for one course. The planning service does it for every candidate with two database reads.

## 2. Solving (`solve_with_checks`)

1. Load the catalog and every course's prerequisite result.
2. Keep the **candidates**: named courses, selected topic courses and the fill pool, minus those the rules in `business-rules.md` rule out.
3. Look for a single fact that makes the request impossible (section 5). If there is one, return it.
4. Solve for up to 3 schedules (sections 3 and 4).
5. Run the separate checker on each. Drop and log any that fail.
6. Add the conditions, enrollment notes, preferences met and solver-chosen labels.

| Outcome | Result |
|---|---|
| At least one schedule passed the checker | `schedules`, 1 to 3 of them, labeled A, B and C |
| The solver proved there is none | `infeasible`, with the causes from step 3 if any |
| Time ran out with nothing found | `timeout` |
| Time ran out after finding some | `schedules`, with those found |
| The solver found some, but the checker rejected all | An error that says so. This would be a bug, so it is never reported as "no schedule exists" |

## 3. The solver

It chooses courses, and for each course one enrollment group and one section of every component in that group. Every hard rule in `business-rules.md` is a constraint. Sections of one course that are the same kind and have the same times and dates count as one choice, so two schedules never look identical.

Among valid schedules, it prefers the lowest total of these, where each line outweighs everything below it:

| Order | Cost |
|---|---|
| 1 | When changing an existing schedule: each current course dropped, then each current section changed |
| 2 | Each course that needs confirmation |
| 3 | Each preferred free day that has class, and each credit away from the credit target |
| 4 | Each course added by the solver |
| 5 | Lower-level added courses |

Among equal schedules, the first by course code and then by section is chosen, so the same request gives the same answer on every machine.

**Up to three schedules (DEC-08).** After each solution, the solver must find a different set of courses. If fewer than 3 sets exist, it looks for different sections of the sets it has. All schedules are then ordered by cost. The time limit covers all of this together.

## 4. Changing a schedule

This applies when the request contains changes and the student has a working schedule. A request to swap a section that is not in it is refused.

- **Swapping a section**: that section is not allowed, and its course must stay. If no other section fits, the result is `infeasible` and says so.
- **Any other change**: the current courses and sections are kept where possible (order 1 above).
- Alternatives B and C are offered only if they keep as much of the current schedule as A does.

## 5. Why there is no schedule

Each of these is proved by one fact. The wording uses real course codes.

| Cause | Example |
|---|---|
| A named or swapped course is `unmet` | "You haven't met the prerequisites for CS 4789." |
| A named course has no section combination within the limits | "Every way to take CS 4820 breaks a limit on days or times." |
| Two named courses are cross-listed or forbidden overlaps | "CS 4820 and CS 5820 can't be taken together." |
| Too few eligible courses in a topic set | "Only 1 of the selected ml courses is possible, and you asked for 2." |
| The named courses exceed the maximum credits | "The courses you named add up to 20 credits, over your maximum of 18." |
| A swapped section has no alternative | "CS 3780 has no other section that fits." |

If a named course has no workable sections even without limits, the cause says that instead: "The catalog has no workable set of sections for CS 4820."

If none applies, the conflict list is empty, and the planner already says that the limits cannot be met together. No cause is guessed.

## 6. The separate checker

It receives a finished schedule and the original request, catalog courses and prerequisite results. It shares no code with the solver (R4) and returns every rule the schedule breaks. It checks what a schedule contains, never how it was found.
