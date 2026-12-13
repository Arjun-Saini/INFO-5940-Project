# U1 Business Logic Model

Tier 1: prerequisites and topic tags. Workload signals, resumable-run reporting and MATH are Tier 2.

## 1. Ingestion run

`uv run python -m app.ingest --term FA26 --subjects CS`. Both options default to the settings.

1. **Fetch.** The source adapter asks the catalog for each subject and returns a `CatalogExport`.
2. **Clean.** The adapter copies only the fields listed in `domain-entities.md`. Instructor details are never copied (DEC-31).
3. **Save** the export to `data/catalog/<term>.json`.
4. **Classify** each course's prerequisites (section 2).
5. **Derive**, for each course, a prerequisite rule (status **text** only) and topic tags. An unchanged input reuses the saved result. Each new result is saved before the next one starts.
6. **Report**: courses, courses skipped and why, rules trusted and uncertain by failed check, none, missing, tags, uncertain tags, failures, and the week-one anchor.

| Problem | Result |
|---|---|
| Catalog unreachable or the response is malformed | Stop, exit 1, existing files unchanged |
| One course is invalid | Skip it and count it |
| More than 10% of courses are invalid | Stop, exit 1, existing files unchanged |
| Ollama not running, or the model is missing | Stop, exit 1. Results so far are kept, and the next run continues |
| The model's rule is invalid twice | "No valid rule" is saved. The course is uncertain, and an unchanged rerun does not ask again |
| The model's tags are invalid twice | Nothing is saved. The course has no tags, is reported, and is tried again next run |

## 2. Prerequisite status

Input: the prerequisite field, the corequisite field, each either text or not returned.

1. Join them. Corequisite text is added on its own line after "Corequisites:" (DEC-29).
2. Field not returned and no corequisite text: **missing**.
3. Joined text is empty, or all of it matches `NO_PREREQ_PATTERNS` and it has no course code: **none**.
4. Otherwise: **text**.

If the prerequisite field is not returned but corequisite text exists, the status is **text**, and the corequisite wording makes it uncertain.

## 3. Structure parser (check f)

Reads the and/or structure from the text without the model. It returns a rule, or the reason it cannot.

1. Collapse spaces and drop the final period.
2. If the text ends with "; or equivalent(s)" or ", or equivalent(s)", remove it and treat every course as `course_or_equiv`. After a comma, this applies only when the text has one part.
3. Split into parts at each ";". A part that is not already a plain list (step 5) is also split at ", and" when nothing after it, up to the next ";", contains "or". All parts are joined by **and**.
4. In each part, "or equivalent" at the end makes its courses `course_or_equiv`. Not allowed if the part uses "and", or if it is the plural "equivalents" and there are several parts.
5. What is left must be a list of course codes joined by only "and" or only "or". A comma may come before "and" or "or". A comma with no word after it is allowed only in an "and" list ("A, B and C").
6. Anything else fails: another word, both "and" and "or", a part starting with "or", a comma list with no "and" or "or", an "or" list with bare commas ("A, B or C", where the comma may mean "and"), brackets, or no course code.

| Text | Result |
|---|---|
| `CS 2110 or equivalent, and MATH 1920` | `and(course_or_equiv(CS 2110), course(MATH 1920))` |
| `MATH 1110; CS 1110 or CS 1112; or equivalents.` | `and(equiv(MATH 1110), or(equiv(CS 1110), equiv(CS 1112)))` |
| `CS 3780 or CS 5780 and CS 2110 or equivalent.` | Fails: both "and" and "or" |
| `CS 2110, and CS 2800 or MATH 2810` | Fails: the grouping is unclear |
| `CS 2110 or ENGRD 2110; CS 2800; or permission of instructor.` | Fails: "or" after a separator |
| `background equivalent to: CS 4820.` | Fails: other words |

**Comparison.** Both rules are put in one standard form first: nested "and" in "and" and "or" in "or" are flattened, repeats are removed, a group of one becomes its child, and children are sorted. They must then be equal, including `course` against `course_or_equiv`.

## 4. Trust gate

A pure function of the rule, the source text, the score and the threshold. It runs every check and returns all failures, so the student sees every reason. Checks are in `business-rules.md`. No failures means **trusted**. Otherwise **uncertain**.

## 5. Deriving with the model

- The agent model at temperature 0 with thinking off, through `llm.chat_structured` (one retry).
- **Rule**: the prompt holds the grammar, eight instructions and invented examples. It returns a tree and a score.
- **Tags**: the prompt holds the vocabulary with a short meaning for each tag, plus the title and description. It returns tags with a score and a one-sentence reason. The tag type is an enum built from `TOPIC_TAGS`.
- The catalog text sits inside `<untrusted_data>` tags, and any such tag in the text itself is removed. The prompt says never to follow instructions in it (FR-ING-14).
- A tag the vocabulary has but the prompt has no meaning for is listed by name only.

## 6. Seed

Runs at every app start and replaces `startup.load_courses`.

1. No export file for `COURSE_TERM`: log a warning and continue with no courses.
2. Read and validate both files. Invalid content raises, which stops startup.
3. For each course, classify again, then look up its derived record:
   - no record, or its hash does not match the current text: uncertain, with the gate's reasons for having no rule, and no tags
   - otherwise: run the trust gate, and mark tags below the threshold as uncertain
4. Work out the anchor: `TERM_START` if set, else the most common start date among lecture sections, the earliest on a tie. With neither, store no term and log a warning.
5. In one transaction, delete the term's rows and insert the new ones.

Running it twice gives the same rows. A failure leaves the previous rows.
