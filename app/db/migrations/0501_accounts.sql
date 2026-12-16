-- Accounts (05xx: UI). Each account owns one session, so signing in brings back its record,
-- schedules, documents and deadlines. Passwords are stored only as scrypt hashes.
CREATE TABLE accounts (
    username      text PRIMARY KEY,
    password_hash text NOT NULL,
    session_id    text NOT NULL UNIQUE,
    created_at    timestamptz NOT NULL DEFAULT now()
);
