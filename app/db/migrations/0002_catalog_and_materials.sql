-- Tables for ingestion (U1), eligibility (U2), and materials and deadlines (U4).

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;

-- Cornell ties a course's lectures, discussions and labs to an enrollment group.
ALTER TABLE sections ADD COLUMN enroll_group integer NOT NULL DEFAULT 1 CHECK (enroll_group >= 1);

CREATE TABLE terms (
    term          text PRIMARY KEY,
    anchor        date NOT NULL,
    anchor_source text NOT NULL CHECK (anchor_source IN ('derived', 'override')),
    loaded_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE prereq_records (
    term           text NOT NULL,
    course_id      text NOT NULL,
    status         text NOT NULL,
    rule           jsonb,
    source_text    text NOT NULL DEFAULT '',
    model_score    real CHECK (model_score BETWEEN 0 AND 1),
    failed_checks  text[] NOT NULL DEFAULT '{}',
    input_hash     text,  -- these four are NULL when no model call was needed
    model          text,
    prompt_version text,
    derived_at     timestamptz,
    PRIMARY KEY (term, course_id),
    FOREIGN KEY (term, course_id) REFERENCES courses ON DELETE CASCADE,
    CHECK (rule IS NULL OR jsonb_typeof(rule) = 'object'),
    -- The second line of defense behind PrereqRecord: nothing is trusted without evidence.
    CONSTRAINT status_matches_evidence CHECK (
        CASE status
            WHEN 'trusted' THEN rule IS NOT NULL AND model_score IS NOT NULL
                                AND cardinality(failed_checks) = 0
            WHEN 'uncertain' THEN cardinality(failed_checks) > 0
            WHEN 'none' THEN rule IS NULL AND cardinality(failed_checks) = 0
            WHEN 'missing' THEN rule IS NULL AND cardinality(failed_checks) = 0
            ELSE false
        END
    )
);

-- Student data below belongs to a session and is deleted with it. Course IDs are not foreign
-- keys, because reloading the catalog replaces its rows.

CREATE TABLE documents (
    document_id text PRIMARY KEY,
    session_id  text NOT NULL REFERENCES sessions ON DELETE CASCADE,
    course_id   text NOT NULL,
    filename    text NOT NULL,
    page_count  integer NOT NULL CHECK (page_count >= 1),
    uploaded_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX documents_session_idx ON documents (session_id, course_id);

CREATE TABLE chunks (
    chunk_id    text PRIMARY KEY,
    document_id text NOT NULL REFERENCES documents ON DELETE CASCADE,
    heading     text,
    page_start  integer NOT NULL CHECK (page_start >= 1),
    page_end    integer NOT NULL,
    text        text NOT NULL,
    embedding   public.vector(384) NOT NULL,
    search tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('english', coalesce(heading, '')), 'A') ||
        setweight(to_tsvector('english', text), 'B')
    ) STORED,
    CHECK (page_end >= page_start)
);
CREATE INDEX chunks_document_idx ON chunks (document_id);
CREATE INDEX chunks_search_idx ON chunks USING gin (search);

CREATE TABLE events (
    event_id         text PRIMARY KEY,
    session_id       text NOT NULL REFERENCES sessions ON DELETE CASCADE,
    document_id      text NOT NULL REFERENCES documents ON DELETE CASCADE,
    course_id        text NOT NULL,
    assignment       text NOT NULL,
    original_wording text NOT NULL,
    due_date         date,         -- all-day deadlines
    due_at           timestamptz,  -- deadlines with a stated time
    all_day          boolean NOT NULL DEFAULT false,
    source_chunk_id  text NOT NULL REFERENCES chunks ON DELETE CASCADE,
    status           text NOT NULL DEFAULT 'awaiting_review'
                     CHECK (status IN ('awaiting_review', 'confirmed', 'conflict', 'tbd')),
    anchor_source    text,
    CHECK (due_date IS NULL OR due_at IS NULL),
    CONSTRAINT confirmed_has_a_date CHECK (
        status <> 'confirmed' OR due_date IS NOT NULL OR due_at IS NOT NULL
    )
);
CREATE INDEX events_session_idx ON events (session_id, course_id);

CREATE TABLE event_audit (
    id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id text NOT NULL REFERENCES events ON DELETE CASCADE,
    at       timestamptz NOT NULL DEFAULT now(),
    before   jsonb NOT NULL,
    after    jsonb NOT NULL
);
CREATE INDEX event_audit_event_idx ON event_audit (event_id, id);

CREATE FUNCTION refuse_audit_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit records cannot be changed';
END $$;
CREATE TRIGGER event_audit_is_append_only BEFORE UPDATE ON event_audit
    FOR EACH ROW EXECUTE FUNCTION refuse_audit_update();
