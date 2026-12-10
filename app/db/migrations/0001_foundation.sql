-- The tables the router, planner and tracing need. Other units add theirs in their own range.

CREATE TABLE courses (
    term           text NOT NULL,
    course_id      text NOT NULL,
    title          text NOT NULL,
    description    text NOT NULL DEFAULT '',
    cross_listings text[] NOT NULL DEFAULT '{}',
    credits_min    real NOT NULL,
    credits_max    real NOT NULL,
    prereq_text    text,  -- NULL: the catalog did not return the field (DEC-19)
    search tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('english', title), 'A') ||
        setweight(to_tsvector('english', description), 'B')
    ) STORED,
    PRIMARY KEY (term, course_id)
);
CREATE INDEX courses_search_idx ON courses USING gin (search);

CREATE TABLE sections (
    term       text NOT NULL,
    section_id text NOT NULL,
    course_id  text NOT NULL,
    component  text NOT NULL,
    meetings   jsonb NOT NULL DEFAULT '[]',
    start_date date,
    end_date   date,
    PRIMARY KEY (term, section_id),
    FOREIGN KEY (term, course_id) REFERENCES courses ON DELETE CASCADE
);
CREATE INDEX sections_course_idx ON sections (term, course_id);

CREATE TABLE topic_tags (
    term          text NOT NULL,
    course_id     text NOT NULL,
    tag           text NOT NULL,
    confidence    real NOT NULL,
    justification text NOT NULL DEFAULT '',
    uncertain     boolean NOT NULL,
    PRIMARY KEY (term, course_id, tag),
    FOREIGN KEY (term, course_id) REFERENCES courses ON DELETE CASCADE
);

CREATE TABLE sessions (
    session_id text PRIMARY KEY,
    state      jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE messages (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id text NOT NULL REFERENCES sessions ON DELETE CASCADE,
    role       text NOT NULL CHECK (role IN ('user', 'assistant')),
    content    text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX messages_session_idx ON messages (session_id, id);

CREATE TABLE traces (
    trace_id         text PRIMARY KEY,
    session_id       text NOT NULL,
    created_at       timestamptz NOT NULL DEFAULT now(),
    intent           text,
    agent            text,
    has_error        boolean NOT NULL,
    total_latency_ms integer NOT NULL,
    data             jsonb NOT NULL
);
CREATE INDEX traces_created_idx ON traces (created_at DESC);
