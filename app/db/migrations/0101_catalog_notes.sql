-- Who can enroll, as the catalog words it (DEC-34), and courses that cannot both count (DEC-35).
ALTER TABLE courses
    ADD COLUMN enrollment_note    text NOT NULL DEFAULT '',
    ADD COLUMN forbidden_overlaps text[] NOT NULL DEFAULT '{}';
