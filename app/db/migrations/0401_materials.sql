-- Deadline extraction and week-one overrides (U4).

-- Set once extraction has finished, even if it found nothing (BR-20).
ALTER TABLE documents ADD COLUMN deadlines_extracted_at timestamptz;

-- The student's own week-one date for a course (DEC-06).
CREATE TABLE anchor_overrides (
    session_id text NOT NULL REFERENCES sessions ON DELETE CASCADE,
    course_id  text NOT NULL,
    anchor     date NOT NULL,
    set_at     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (session_id, course_id)
);
