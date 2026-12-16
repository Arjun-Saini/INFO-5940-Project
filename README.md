# CoursePilot

*An AI agent that helps Cornell students plan their semester, then stay on top of it.*

A student can ask for “two ML electives and no Friday classes,” compare schedules on a weekly calendar, and say “swap out the 8am.” Once they keep a schedule, they can upload a syllabus for one of its courses and ask “When is Homework 3 due?” CoursePilot answers with a citation to the supporting passage, lists the syllabus deadlines for review, warns about a heavy week ahead, and exports the confirmed deadlines to a calendar file. Students can sign in to keep their work between visits, or continue as a guest.

## Setup on Mac

CoursePilot runs entirely on your laptop. The models run in Ollama, and the app and database run in Docker. You need a Mac with 16 GB of memory, about 15 GB of free disk space, and an internet connection for the first setup only.

**1. Install Docker Desktop and Ollama** (skip what you already have). Download them from [docker.com/products/docker-desktop](https://www.docker.com/products/docker-desktop/) and [ollama.com/download](https://ollama.com/download), then open both:

```bash
open -a Docker                          # wait until Docker says it is running
open -a Ollama                          # serves the models at localhost:11434
```

**2. Get the code and the models:**

```bash
git clone https://github.com/Arjun-Saini/INFO-5940-Project.git   # or, in a copy you already have: git pull origin main
cd INFO-5940-Project
ollama pull qwen3:8b                    # about 5 GB
ollama pull llama3.2:3b                 # about 2 GB
```

**3. Create your settings file with a random database password:**

```bash
cp .env.example .env
sed -i '' "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 16)/" .env
```

**4. Start the app:**

```bash
docker compose up --build -d            # the first build takes several minutes
docker compose logs -f app              # wait for "course data loaded", then press Ctrl+C
open http://localhost:8501
```

The FA26 course catalog is already in `data/`, so there is nothing to ingest. The app opens on a sign-in screen: create an account, or choose **Continue as guest**. Made-up syllabi for trying the course documents are in `tests/fixtures/materials/demo/` (see [its README](tests/fixtures/materials/demo/README.md)). An answer usually takes 20 to 40 seconds.

**Stopping and starting again.** `docker compose down` stops the app and keeps your data. Next time, open Docker and Ollama, then run `docker compose up -d` from the project folder. After pulling new code, add `--build`. Database changes in new code are applied automatically when the app starts.

**If something goes wrong.**
- *"Set your own POSTGRES_PASSWORD"*: step 3 was skipped. Run it, then start again.
- *"password authentication failed"*: the database was created earlier with a different password. Put the old password back in `.env`, or run `docker compose down -v` to delete the local database and start fresh. This erases saved accounts and sessions.
- *The app cannot reach the models*: check that Ollama is open and that `ollama list` shows both models.
- *Very slow answers*: close other large apps. The 8B model needs about 8 GB of free memory.

[Local hosting](#13-local-hosting) below has the details, and the commands for development and tests.

## Team

| Full name | NetID | Main area |
|---|---|---|
| Arjun Saini | ars437 | Course data and schedule solver |
| Saifei Liao | sl3773 | Planner agent, router, and memory |
| Sai Kanchan Javalkar | skj36 | Course materials RAG and deadlines |
| Elise Shannon Carpenter | esc229 | UI, tracing, and evaluation |

| Project detail | Value |
|---|---|
| Coding agent | Claude Code |
| Methodology | AI-Driven Development Lifecycle (AI-DLC) v1.0.1 |
| LLM provider | Ollama, running locally (agent: `qwen3:8b`; router and conversation summaries: `llama3.2:3b`) |
| Final deadline | December 16 |
| Status | Submitted version. Everything below describes what the code does. |

## Problem and why we are using an LLM

Cornell students make semester plans from information spread across Class Roster, degree checklists, and prerequisite descriptions. After choosing their courses, they face a similar problem across syllabi and assignment specs. A question as simple as “What’s due this week?” can require looking through several documents. CoursePilot focuses on Cornell undergraduate CS students and one term (Fall 2026 as a stand-in), with every course rule derived automatically from the catalog so the same pipeline can be re-run for any future term.

An LLM helps interpret requests such as “two ML electives, nothing too heavy,” resolve follow-up references such as “the 8am,” and find passages that express a policy in different words. The student can inspect how CoursePilot interpreted a request and change it. Python tools check meeting times, credits, and encoded prerequisites. For questions about uploaded materials, the agent cites the passage supporting its answer, or says that it could not verify the answer from the materials.

## LLM integration

CoursePilot uses a router and two specialist agents. Both run on free, open models served locally by Ollama, so the product needs no API key and no student data leaves the laptop. A small, fast model (`llama3.2:3b`) routes messages and summarizes long conversations. A larger model with native tool calling (`qwen3:8b`) interprets planning requests, selects tools, and composes answers. Model names are configuration, not code, so a teammate with less memory can switch to `qwen3:4b`. Because these models are small, every tool argument and structured output is validated with Pydantic, and all hard rules (conflicts, credits, prerequisites, citation validity) are enforced in Python rather than trusted to the model.

The **planner agent** turns goals into constraints, calls course search and eligibility tools, and asks a solver for candidate schedules. The **materials agent** searches uploaded documents, answers questions with citations, and finds deadlines for review. The two agents share structured session state. When a student keeps a schedule, its course IDs become available to the materials agent, so questions about “my courses” refer to the courses the student actually selected.

## Project scope

The local Streamlit app demonstrates three capabilities:

1. **Plan and refine a schedule.** For one term (Fall 2026) and the CS courses ingested automatically from Class Roster, return up to three schedules that satisfy the encoded hard constraints, shown side by side on a weekly calendar. Explain which preferences each schedule meets and flag eligibility conditions that still need confirmation.
2. **Ask questions about course materials.** Upload text-based syllabus PDFs, ask questions across turns, and open the source passage behind each factual answer.
3. **Review, edit and export deadlines.** Show the deadlines found in each syllabus with the exact lines they came from. Let the student confirm or correct them, add their own, remove dropped ones, and export the confirmed ones as an `.ics` file. Warn about heavy weeks and suggest an order to work in.

Around them, the app has accounts with a guest option, three visual themes, and a trace viewer for the team.

The four work areas share one agent-loop implementation, one database, and one evaluation runner. No part of the product is curated by hand: course data, prerequisite rules, and topic tags are derived automatically from the course catalog (see section 6). Switching to a new term means changing one configuration value and re-running ingestion. The UI shows the source text behind every derived rule, so students can see what each check is based on.

## Techniques

The values below, including retrieval depth, chunk size, routing threshold, and tool-call budget, are the settings in the code.

### 1. Multi-agent design

The router sends each request to a specialist with its own prompt and tool list. The planner has course search, prerequisite and scheduling tools. The materials agent has document, deadline and calendar tools. Both use the same loop: the model requests a tool, the app validates and executes the call, and the model receives the result. The loop ends with a final answer or after eight tool calls for that request. At the limit, the agent reports any verified partial result and explains what remains unresolved.

A topic switch triggers routing again. If a student follows a planning request with “What’s the late policy for CS 3780?”, the materials agent receives the selected courses and recent conversation. It answers without loading the planner’s solver output.

### 2. Intent identification

The router receives the new message, the last three turns, and relevant state such as the current course or kept schedule. The model returns a Pydantic-validated record with an intent label, extracted details, a confidence estimate, and an optional clarifying question.

Supported intents are `plan_schedule`, `refine_schedule`, `ask_course_info`, `ask_deadline`, `export_calendar`, and `out_of_scope`. For example, “Move my 8am lecture and keep Fridays free” produces `refine_schedule`, identifies the referenced lecture, and preserves the Friday constraint.

Clarification depends on both the model output and the session state. If two lectures match “my 8am,” or two assignments match “it,” the app asks which one the student means even if the intent itself is clear. A confidence below `0.6` also leads to a clarifying question.

### 3. Tool calling

Each tool is a Python function with Pydantic input and output models. The app validates model-generated arguments before execution. Tools return structured results that distinguish invalid arguments, missing information, and valid searches with no matches. This gives the agent a concrete next step, such as asking for a course ID or explaining that no schedule satisfies the current constraints.

| Tool | Main inputs | Result |
|---|---|---|
| `search_courses` | Query, optional level, day and credit filters | Matching courses with course IDs, descriptions, and available sections |
| `check_prereqs` | Course ID | `met`, `unmet`, or `needs_confirmation`, with the rule and reason, against the student’s completed courses |
| `solve_schedule` | The change the student asked for | Up to three distinct schedules with the preferences they meet and outstanding conditions, or an infeasible result with the conflicts found |
| `search_materials` | Search queries and course or document filters | Ranked passages with stable chunk IDs, document names, sections, and pages |
| `extract_deadlines` | Document ID | Candidate deadlines with original date text, interpreted date if available, and source passage |
| `export_ics` | None: the confirmed deadlines of the current session | An `.ics` file containing the confirmed deadlines |

### 4. Retrieval-augmented generation over course materials

**Ingestion.** PyMuPDF extracts text and page numbers from uploaded PDFs. Sections are identified using headings, formatting, and common syllabus labels such as “Grading” and “Late Policy.” Long sections are split into chunks of at most 500 tokens, heading included. Each chunk keeps its course, document, heading, page or page range, and stable ID. If heading detection fails, the page reference still gives the student a way to inspect the source. Uploads must be text-based PDFs of at most 20 MB and 100 pages; the PDF itself is not kept, only its text.

**Retrieval.** PostgreSQL full-text search finds exact terms such as `HW3` or `P2`. A local `bge-small-en-v1.5` embedding model and pgvector support semantic matches such as “handing something in late” and “late submission policy.” After applying course filters, the app retrieves up to 20 results from each method, merges the rankings with reciprocal rank fusion, and sends the top five passages to the agent. Course search does not use embeddings: it matches course codes, topic tags, and full text.

### 5. Grounded citations

The materials agent receives passages labeled with IDs such as `[C1]` and `[C2]`, and cites the passage each fact comes from. In the app, a student can open a citation to see the document, section, page, and extracted text.

Before an answer is shown, Python checks that every cited ID belongs to evidence retrieved for this request, and that every date, time or number in the answer appears in a passage cited in the same sentence, allowing for equivalent formats such as “December 5” and “Dec 5.” If the check fails, the agent retries once with the problems listed. If it still fails, the answer is labeled “Could not verify from your materials.”

### 6. Deterministic rules and schedule solving

**Automatic course ingestion.** CoursePilot needs no hand-curated course data, so it works for a new term by changing configuration and re-running ingestion. An ingestion script pulls the term and subjects set by `COURSE_TERM` and `SUBJECTS` from the Class Roster API through a data-source adapter (another institution's catalog would be a second adapter) and caches the export in `data/`, with instructor names and NetIDs removed and only Ithaca sections kept. The agent model then processes every course once, using only its name, description, and prerequisite text:

- **Prerequisite rules:** prerequisite prose becomes a rule tree (`and`, `or`, `course`, `course_or_equiv`) with a confidence score. For “CS 2110 or equivalent, and MATH 1920,” the rule preserves the equivalency branch. Corequisite text, which the catalog lists separately, is joined to the prerequisite text, and those courses always need confirmation.
- **Topic tags:** labels such as `ml`, `systems`, and `theory`, each with a confidence score and a one-line justification.

Every output is validated with Pydantic, stored with its source text, and cached by a hash of its input, so re-running ingestion gives the same result. Low-confidence or unparseable output is never treated as verified: an uncertain prerequisite evaluates to `needs_confirmation`, never `met`, and an uncertain tag is labeled as uncertain in the UI. A prerequisite rule is trusted only if every course code matches the source text and Python, reading the text without the model, finds the same and/or structure. Ambiguous wording such as “A or B and C” needs confirmation. So does a course that lists no prerequisites when its cross-listed twin does, and a rule met only by completing a cross-listed twin. The student can always see the source text behind a rule or tag.

**Course data and prerequisites.** PostgreSQL stores courses, enrollment components, meeting times, credits, and the derived rules and tags. A student who completed MATH 1920 and reports an unverified equivalent to CS 2110 receives `needs_confirmation`. The UI shows the condition alongside any affected schedule.

**Hard constraints and preferences.** OR-Tools CP-SAT selects compatible sections and enforces meeting-time conflicts, required component combinations, the student’s credit range, verified eligibility restrictions, and explicit exclusions. “I cannot attend on Fridays” excludes Friday sections. “I’d prefer Fridays free” ranks schedules with that property more highly. For “nothing too heavy,” the planner aims for the bottom of the credit range and shows that interpretation to the student. For “2 ML electives,” the planner lists the courses tagged `ml` in the interpretation panel, with levels 1000 to 4000 pre-selected; the student can add or remove courses, and the solver then enforces the constraint on that confirmed set. If the named courses do not reach the credit range, the solver adds eligible courses from levels 1000 to 4000 only, never independent study, internship, project-only, or seminar courses, and the student can pin or exclude each course it added. A schedule never contains two cross-listed versions of the same course, two courses the catalog lists as forbidden overlaps, or a completed course the student did not name. If the catalog limits who can enroll in a course, the schedule shows that note as written.

**Results.** The solver returns up to three distinct schedules when available. A separate checker validates every displayed schedule against the encoded hard constraints. If none is feasible, the planner explains the conflict it can establish, keeps the previous schedules, and says so.

**Editing the kept schedule.** Plans change after registration, so the student can add a course to the kept schedule or remove one on the Plan page, and switch a course's sections. The same separate checker runs on every edit:
- Two classes at the same time, or a course missing a required lecture or section, are refused, and nothing changes.
- Missing prerequisites, a cross-listed pair, or a course already completed are allowed, because an instructor can permit them. The schedule then shows a warning and is never labeled checked.
- The request's own limits, such as the credit range or no Friday classes, are listed as no longer met.

An edit becomes part of the request: an added course counts as one the student named, and a removed course is excluded. Later planning therefore keeps the edits. A removed course's syllabi and deadlines are hidden, not deleted, and they return if the course is added again.

### 7. Session memory and accounts

Postgres stores messages, structured state, and a running summary under a session ID. Structured state includes completed courses, hard constraints, preferences, candidate schedules, the kept schedule, and the current course or assignment. Once a conversation exceeds 20 turns, the router model summarizes older dialogue. Each specialist receives the summary, relevant state, and up to six recent turns.

A refinement changes only what the student requested. **“Swap out the 8am”** replaces the referenced section and preserves other choices where feasible. **“No classes before 9am”** adds a schedule-wide constraint.

**Accounts.** A student can create an account with a username and password, sign in, or continue as a guest. Each account owns one session, so signing in brings back the student’s completed courses, schedules, syllabi, deadlines, and recent conversation (as plain text; citations and buttons are not kept). A guest’s session is lost when the tab closes, and a guest can turn their current work into a new account. Accounts live only in the local database. Passwords are stored as salted scrypt hashes and compared in constant time; a wrong password and an unknown username get the same answer; and five failed attempts lock a username for a minute.

### 8. Deadline review, editing and calendar export

A student explicitly keeps one of the proposed schedules. That choice decides which courses can have syllabi and deadlines. Enrollment remains the student’s responsibility.

**Review.** For each uploaded syllabus, the Deadline review page lists the deadlines found: the assignment, the original wording, the interpreted date and time, a status, and the exact lines of the syllabus the date came from, with the date and the assignment name highlighted. The whole passage is one click away. A phrase such as “Friday of Week 6” is counted from the course’s first week, which the student can change. When two documents give different dates for the same assignment, both are shown until the student picks one. A `TBD` item has no date until the student enters one, and cannot be confirmed before that. Filters show all deadlines, the ones that still need the student, or the confirmed ones.

**Editing.** Instructors change deadlines, so the student can:
- **change a date**, for example after an extension;
- **add a deadline** that is not in any syllabus, with a course, a date, an optional time and an optional note. It is confirmed at once and never marked as conflicting with a syllabus date;
- **remove a deadline**, with an optional reason. A removed deadline leaves the review, the calendar file and the week ahead, and can be restored. Removing one side of a conflict settles it.

Every change is kept in an audit record of the deadline.

**Export.** The Python `icalendar` library generates the `.ics` file from confirmed deadlines only. Each event includes its source in the description, or the student’s note for a deadline they added. Date-only deadlines become all-day events.

### 9. Week-ahead workload alerts

Once a schedule is kept, the Plan and Deadlines pages show **Your next 7 days**: the deadlines of the kept courses due from today through the next six days. Python, not the model, classifies each deadline by its name as an exam (prelim, midterm, final), a project (project, milestone, report, paper), homework, a quiz, or other. “Final project” counts as a project. Exams and projects weigh 3, the others 1.

- A **heavy week** has a total weight of 6 or more, two exams, or two exams and projects. It is announced once per visit and shows a **suggested order**.
- An **exam week** has one exam without being heavy.

The order is by when to start each item, which leaves time for it: exams 4 days before, projects 5, homework 2, quizzes and others 1. So a Friday prelim comes before a Wednesday homework. Dates the student has not confirmed are marked, and deadlines without a date are counted separately.

### 10. Interface and themes

A sidebar on the left, with each item’s name beside its icon, holds the pages (Plan and Deadlines, plus Traces for the team), the student’s completed courses and syllabi, the account, and the theme. In a window narrower than 768 px the sidebar starts closed and opens from the arrow at the top left. The Plan page shows the interpretation panel, the three schedules as tabs with a weekly calendar and the course list, and the assistant conversation beside them. Before any plan, a start screen offers example requests and a four-step guide that marks what is done and what comes next.

There are three themes: **Apple Studio** (light), **Warm Bento** (cream, with rounded cards) and **Academic Dark**. The choice is kept in the page address, so it survives a reload. The app uses fonts that macOS already has, so it makes no request to an outside font service.

### 11. Observability

Each request receives a `trace_id`. The trace records its action, intent, selected agent, tool names and arguments, durations, errors, model names, token use, and total latency. Traces never hold document text.

The **Traces** page is for the team, never for students: it exists only when `DEVELOPER_MODE=true` is set in `.env`, and the service refuses trace requests otherwise. It lists the requests with their intent, agent, latency, tokens, tool calls and errors. Choosing a request shows each of its steps with its duration and recorded details, so the team can tell whether the router chose the wrong intent, the search targeted the wrong passage, or the answer misstated a correctly retrieved one. The page also summarizes:
- the median and 95th-percentile latency;
- tokens per request;
- the tool error rate;
- the number of requests with errors.

Page loads are hidden unless asked for. In developer mode the page shows every session on that computer, so it stays off (the default) whenever students use the app, because traces include what was typed in the chat.

### 12. Evaluation

`uv run python -m eval.run` runs versioned cases from `eval/cases/` and writes a Markdown and a JSON report to `eval/reports/`. Development examples (`eval/cases/dev/`) and frozen final cases (`eval/cases/final/`, run with `--final`) are kept separate. Reports record the model names, `num_ctx`, settings, latency (median and 95th percentile) and tokens, and give counts next to percentages. Hand-labeled data lives only in `eval/` and is never read by the product.

| Suite | Cases | Measures |
|---|---|---|
| Routing | 10 development, 50 final labeled messages, including follow-ups | Intent accuracy per intent, a confusion matrix, scope accuracy, and whether clarifying questions were asked when expected and not otherwise |
| Session memory | 2 development, 5 final scripted multi-turn conversations | The expected and actual state after each turn, including preserved constraints, completed courses, and the kept schedule’s courses |

On the development cases (report `eval/reports/20261215T211405Z.md`), routing got 10 of 10 intents right, and session memory matched the expected state at 9 of 9 steps. These cases are not yet reviewed by the team, as the report notes.

### 13. Local hosting

Ollama runs natively on each laptop (so it can use the GPU or Apple Silicon) and serves the models at `localhost:11434`. Docker Compose runs two services. `db` runs PostgreSQL with pgvector and a persistent volume. `app` runs Streamlit, the agents, the Python tools, and the local embedding model, and reaches Ollama on the host at `host.docker.internal:11434`. The embedding model is downloaded during the image build. An ingestion command runs once per term to pull the course catalog and derive rules and tags with the local model; on start, the app applies any new database migrations and loads those cached outputs, and can be restarted without duplicating records.

The local setup is:

```bash
# Install Ollama from https://ollama.com/download, then:
ollama pull qwen3:8b
ollama pull llama3.2:3b

cp .env.example .env          # then set your own POSTGRES_PASSWORD (letters and digits only)
docker compose up --build
```

The FA26 catalog is already in `data/`, so you do not need to run ingestion. To refresh it or load another term, run `uv run python -m app.ingest --term FA26 --subjects CS` (needs internet and Ollama, about 5 minutes the first time), commit `data/`, and restart the app. Never edit `data/` by hand.

If you created `.env` before December 13, set `SUBJECTS=CS`, copy the new `OLLAMA_HOST` from `.env.example` and delete the `DATABASE_URL` line. Docker Compose now builds it from the password. After pulling a change to `uv.lock`, run `uv sync` and start the app with `docker compose up --build`. The app image is 2.5 GB. Allow about 8 GB of free disk space for the first build, plus about 7 GB for the two models.

For development:

```bash
uv sync
uvx pre-commit@4.7.0 install          # scans every commit for secrets
uv run python -m app.embeddings       # downloads the embedding model once
uv run pytest                         # fast offline tests
uv run pytest -m live                 # needs Ollama
uv run ruff check . && uv run mypy app
uv run python -m eval.run             # the evaluation, needs Ollama

# Database tests, against a throwaway server (bash or zsh)
PW=$(openssl rand -hex 12)
docker run -d --rm --name coursepilot-test-db -e POSTGRES_PASSWORD=$PW \
  -p 127.0.0.1:55432:5432 pgvector/pgvector:0.8.1-pg16
TEST_DATABASE_URL=postgresql://postgres:$PW@127.0.0.1:55432/postgres uv run pytest
docker stop coursepilot-test-db

# Before a pull request: known vulnerabilities, and a software bill of materials
uv export --locked --no-dev --no-emit-project --format requirements.txt -o /tmp/requirements.txt
uvx pip-audit@2.10.1 -r /tmp/requirements.txt --disable-pip --require-hashes
uv export --locked --no-dev --format cyclonedx1.5 -o /tmp/sbom.json
```

**Using the app.**
1. Sign in, create an account, or continue as a guest.
2. Optionally, add the courses you have passed under **Completed** in the left bar.
3. Say what you want in the chat, for example "I need 2 ML electives and no Friday classes". Check "How I read your request", choose "Find schedules", compare the three schedules on the weekly calendar, and click **Keep Schedule**.
4. Open **Syllabi** in the left bar and upload a syllabus for one of the kept courses, then ask about it in the chat.
5. Open **Deadlines** to find, check and edit the syllabus deadlines. Only the confirmed ones go into the calendar file.

An answer usually takes 20 to 40 seconds and can take longer. A guest's work is lost when the tab is reloaded or closed; a signed-in student's work is kept.

**Trying the course documents.** `tests/fixtures/materials/demo/` has five made-up syllabi, for CS 3780, CS 4787, CS 4820, CS 4744 and CS 3110, plus a CS 3780 project handout that disagrees with its syllabus. Its README lists the deadlines each should produce and questions to ask. They are not real Cornell documents, and every page says so. `uv run python scripts/make_demo_syllabi.py` makes them again. The smaller `tests/fixtures/materials/cs3780-syllabus.pdf` is made by `scripts/make_sample_syllabus.py`.

**Known data limitation.** CoursePilot compares a course with its cross-listed twins only within the subjects it has ingested (`CS` for now). If a course lists no prerequisites and its twin is in another subject, the app cannot see the twin's prerequisites and reports none. In FA26 this affects CS 1710, CS 2850 and CS 7290. Check those twins in the Class Roster.

**Known planning limitations.**
- The Class Roster does not mark CS 2112 as overlapping CS 2110, although they cover similar topics. A student who completed CS 2110 can still be offered CS 2112, and can exclude it.
- A student early in the program can be offered an advanced course such as CS 4787 as `needs_confirmation`, because its prerequisite text is ambiguous and CoursePilot does not guess. Schedules with fewer such courses rank first. Check the condition shown with the course before enrolling.
- The model writes the answers to general course questions, such as "What is CS 4820 about?", so a detail can be wrong. Check it against the Class Roster. Python writes the schedule comparisons, the changes after a refinement, and the answers to "Can I take ...?".
- If one message names a course by code and another only by description, such as "replace CS 2850 with the NLP class", only the course with a code is changed. Give both codes, or ask for one change at a time.

**Known deadline limitation.** The week-ahead alert classifies deadlines by their names, so an unusual name such as “Checkpoint” counts as “other.” It covers only deadlines already found in an uploaded syllabus or added by the student.

**Known security limitations.** Streamlit cannot set custom HTTP security headers, so the app relies on being reachable only from your own machine. The database is not encrypted by the app, so turn on your laptop's disk encryption (FileVault or BitLocker). Accounts protect each student's work from other people using the same laptop, but anyone with access to the database can read it.

The app is available at `http://localhost:8501`. For the team’s Traces page, set `DEVELOPER_MODE=true` in `.env` and restart the app; leave it `false` when students use it. The `.env` file is excluded from version control. Internet is needed only for setup (installing Ollama, pulling models, building the image); the app itself runs offline. The 8B model needs roughly 8 GB of free memory.

## Timeline

| Dates | Milestone | Completion check |
|---|---|---|
| Nov 22–24 | AI-DLC Inception, user stories, scope, tool schemas, Docker skeleton | Agree on the term and subjects to ingest, the ingestion output formats, the shared-state format, and one demo conversation. Each owner has sample inputs and outputs. |
| Nov 25–Dec 1 | Build the ingestion pipeline and the first integrated workflow around the ingested courses and one syllabus. Plan around Thanksgiving availability. | From one Streamlit session, generate a schedule, keep it, upload a syllabus for a selected course, and open a citation from an answer. |
| Dec 2–7 | Ingest the full configured subjects, add refinements, deadline review and export, and evaluation cases | Complete a follow-up planning request and import a confirmed deadline into a calendar. |
| Dec 8–12 | Run the evaluation and fix the largest failures | Produce a report with case counts, quality metrics, token use and latency. |
| Dec 13–15 | Interface redesign, accounts, deadline editing, workload alerts, trace viewer, final documents, and demo rehearsal | A teammate can start the app from the documented setup and complete the demo without manual database edits. |
| Dec 16 | Submit | Final repository, README, AI-DLC artifacts, and evaluation report. |

## Collaboration plan

We meet online over Zoom one to three times a week. The main weekly meeting covers AI-DLC review gates, design decisions, and integration; during Inception, the teammate driving the coding agent shares their screen so the whole team answers questions and approves each stage together. Between meetings, we communicate in a group text chat to post progress, flag blockers, and schedule extra meetings.

All code and documents live in one GitHub repository, with tasks tracked in GitHub Projects. During Construction, each teammate owns the area in the Team table and contributes its evaluation examples. Each pull request receives one teammate review. The last changes of December 15 were committed straight to `main` instead, and the team reviewed those commits directly on December 16.

## Future work

Degree-requirement progress checks from the CS major checklist, a workload signal per course for “nothing too heavy,” query rewriting before retrieval, “What’s due this week?” answered in the chat from the confirmed deadlines, more evaluation suites (planning, prerequisite parsing, topic tagging, retrieval and cited Q&A, deadline extraction) with model-graded answers, rubric-based feedback on drafts, MCP servers for the course and materials tools, catalog adapters for other institutions, requirement documents for additional majors, Canvas integration, and direct Google Calendar sync.

## Repository layout

```text
README.md                    # This file
docker-compose.yml           # Streamlit app and PostgreSQL services
Dockerfile                   # The app image
.env.example                 # Settings, with comments
app/
  ui/                        # Streamlit pages, the sidebar, themes (theme.css), accounts, traces
  agents/                    # Planner and materials agents, and the shared tool-calling loop
  tools/                     # Python tools: courses, prerequisites, solver, materials, deadlines,
                             #   review, export, workload, traces
  ingest/                    # Catalog ingestion and derivation of rules and tags
  db/                        # Repositories and SQL migrations
  models/                    # Pydantic models shared by every layer
  service.py                 # The only module the UI calls
  router.py, memory.py, state.py, accounts.py, tracing.py, llm.py, config.py
data/                        # Cached roster export and cached ingestion outputs
eval/                        # Development and final cases, runner, suites, reports
scripts/                     # Makers of the sample and demo syllabi
tests/                       # Offline tests, fakes, fixtures (including the demo syllabi)
vision.md                    # Project vision
technical-environment.md     # Stack and environment decisions
.aidlc-rule-details/         # AI-DLC rules
aidlc-docs/                  # AI-DLC Inception and Construction artifacts, audit trail, state
```
