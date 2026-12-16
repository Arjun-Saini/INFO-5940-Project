-- Deadlines the student adds by hand, and deadlines the student removes (04xx: materials).
-- A student's own deadline has no document or source passage. A removed one is kept, with its
-- audit records, so that it can be restored.
ALTER TABLE events ALTER COLUMN document_id DROP NOT NULL;
ALTER TABLE events ALTER COLUMN source_chunk_id DROP NOT NULL;
ALTER TABLE events ADD COLUMN origin text NOT NULL DEFAULT 'syllabus'
    CHECK (origin IN ('syllabus', 'student'));
ALTER TABLE events ADD COLUMN note text NOT NULL DEFAULT '';
ALTER TABLE events ADD CONSTRAINT syllabus_has_a_source
    CHECK (origin = 'student' OR (document_id IS NOT NULL AND source_chunk_id IS NOT NULL));
ALTER TABLE events DROP CONSTRAINT events_status_check;
ALTER TABLE events ADD CONSTRAINT events_status_check
    CHECK (status IN ('awaiting_review', 'confirmed', 'conflict', 'tbd', 'removed'));
