# Functional Design Plan: U3 Planner, Router and Memory

**Stage**: CONSTRUCTION - Functional Design
**Unit**: U3 (owner PLAN), plus the U0 Foundation pieces it needs, because U0 has not been built
**Requested scope**: README "Planned techniques" 1 (multi-agent design), 2 (intent identification) and 3 (tool calling)
**Stories**: US-01, US-02, US-05, US-07, US-09, MS-02, and the routing parts of US-12, US-13, US-15 and US-16

## Plan

- [x] Read the unit definition, story map, component methods, services and dependency rules
- [x] Check the remote for teammates' code (only `main` exists, with no application code)
- [x] Collect answers to the questions below
- [x] Generate `business-logic-model.md` (routing, clarification, agent loop, planner stages, handoff)
- [x] Generate `business-rules.md` (validation, allowlists, budget, ownership, refinement)
- [x] Generate `domain-entities.md` (route decision, agent context, session state, tool errors), with a Testable Properties section
- [x] Present the design for approval

## Questions

## Question 1
README section 3 lists seven tools. Four belong to teammates' units: the solver and prerequisite tools to U2 (Arjun), and materials search, deadlines and export to U4 (Sai). No teammate code is on the remote. How much should this work implement?

A) All seven tools, working. This includes the solver and checker, materials search, deadline extraction and `.ics` export. It may overlap with unpushed teammate work.

B) Router, agent loop, both agents and `search_courses` working. The other six tools get real input and output contracts and a seam that teammates plug into, with fakes in tests.

C) Option B, plus working `check_prereqs`, `check_requirements` and `solve_schedule`. The three materials tools stay as contracts for Sai.

X) Other (please describe after [Answer]: tag below)

[Answer]: B (user selected "My unit, plus contracts")

## Question 2
The execution plan has up to four approval gates per unit, and this work spans several units. How should the gates run?

A) Combine them: one design and code plan for this whole slice, approved once before code, then one review of the finished code. This changes the execution plan and will be logged as such.

B) Keep every gate: U0 first (functional design, NFR requirements, NFR design, code plan, code), then U3.

X) Other (please describe after [Answer]: tag below)

[Answer]: A (user selected "Combine the gates (Recommended)")

## Question 3
`ask_course_info` goes to the materials agent, whose tools only see uploaded PDFs. A catalog question such as "What are the prerequisites for CS 4780?" would get "not found in your materials". What should happen?

A) Follow the README as written: the materials agent answers from uploads only, and says when it cannot find the answer.

B) Let the router mark catalog questions, and send them to the planner with read-only tools (`search_courses`, `check_prereqs`). The six intents stay the same. This is a small design change.

X) Other (please describe after [Answer]: tag below)

[Answer]: B (user selected "Send those to the planner (Recommended)")
