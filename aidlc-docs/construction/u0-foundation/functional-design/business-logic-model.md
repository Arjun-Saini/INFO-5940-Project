# U0 Business Logic Model

Covers only what U3 did not already build.

## 1. Startup (`app/startup.py`)

1. Load the settings. The placeholder or an empty password stops startup with a clear message.
2. Wait up to 30 seconds for Postgres.
3. Apply missing migrations, in one transaction.
4. Load the course data from `data/`. U1 supplies this step. Until then, or if `data/` is empty, log a warning and continue, so teammates can work on other screens.
5. Replace the process with Streamlit.

A failure in steps 1 to 3 stops startup with a nonzero exit code. In step 4, missing data is a warning, but **invalid** data stops startup.

## 2. Catalog reads

| Function | Returns | Used by |
|---|---|---|
| `courses_repo.all_courses()` | Every course of the configured term, with sections and tags | U2, to gather candidates |
| `derived_repo.get_prereq(course_id)` | The `PrereqRecord`, or a **missing** record if there is none | U2 `check_prereqs` |
| `derived_repo.get_prereqs(course_ids)` | The same, in one query | U2 solver |
| `derived_repo.get_term()` | The term and its week-one anchor, or nothing | U4 dates |

A course with no stored record is treated as **missing**, which gives `needs_confirmation`. It is never treated as having no prerequisites.

## 3. Embeddings (`app/embeddings.py`)

- The model loads once per process, on first use.
- `embed_passages(texts)` and `embed_query(text)` are separate, because bge models need a short instruction added to queries only.
- Both return normalized vectors of 384 numbers. An empty list returns an empty list.
- At runtime the model loads from local files only. If it is missing, the error says how to download it.

## 4. Chat page (placeholder)

Creates a random session ID, calls `handle_message`, shows the reply as text, and shows `UserFacingError` messages. U5 replaces it.
