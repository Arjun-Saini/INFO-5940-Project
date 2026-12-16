# Course Edits: Clarification Questions

**Plan**: `construction/plans/course-edits-design-plan.md` (approved 2026-12-16)
**Written**: 2026-12-16, while the design documents were being updated

Writing the business rules showed one gap that the approved answers don't settle.

## Gap 1: a later solve after an edit

After you edit your kept schedule, you can still change it in the chat ("swap out the 8am"), or click "Find schedules". Both run the solver on your request. Your request doesn't know about your edits, so:

- the solver might drop a course you added;
- the checker rejects any schedule that holds a course the solver isn't allowed to choose, such as one with unmet prerequisites.

The rule for this is BR-35 in the U3 business rules, and it waits for this answer.

### Clarification Question 1
How should a later solve treat your edits?

A) Your edits become part of your request. An added course counts as a course you named (pinned), and a removed one as excluded, as the pin and exclude buttons already do (BR-12). A later solve keeps them where the rules allow. If you added a course despite a warning, such as unmet prerequisites, the solver can't keep it, and the reply says why, as for any request that can't be met (FR-ELG-09) (recommended)

B) A later solve uses your request as it was. New schedules don't include your edits, and your edited schedule stays kept until you keep another one

X) Other (please describe after [Answer]: tag below)

[Answer]: A (Saifei, 2026-12-16, answered in chat)
