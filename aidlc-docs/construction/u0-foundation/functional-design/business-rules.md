# U0 Business Rules

| ID | Rule | Source |
|---|---|---|
| BR-U0-01 | The app does not start with an empty or placeholder database password | NFR-SEC-09 |
| BR-U0-02 | A migration runs once, in order. A failure rolls back all of them | FN-4 |
| BR-U0-03 | A **trusted** prerequisite record has a rule and no failed checks | NFR-COR-02 |
| BR-U0-04 | An **uncertain** record has at least one failed check. Its rule may be absent, if the model's output was unusable | FR-ING-07 |
| BR-U0-05 | A **none** or **missing** record has no rule | FR-ING-02 |
| BR-U0-06 | BR-U0-03 to 05 are enforced twice: by the Pydantic model and by database constraints | NFR-SEC-11, MC-04 |
| BR-U0-07 | A course without a stored record counts as **missing** | NFR-COR-02 |
| BR-U0-08 | In a rule tree, `course` and `course_or_equiv` have a course and no children. `and` and `or` have at least two children and no course | FR-ING-03 |
| BR-U0-09 | A rule tree has at most 6 levels and 40 courses | SECURITY-05 |
| BR-U0-10 | Documents, chunks and events store their session ID, and deleting a session deletes them | NFR-PRIV-02 |
| BR-U0-11 | A confirmed event must have a date | FR-DL-04 |
| BR-U0-12 | Event audit records are only ever added | FR-DL-07 |
