-- Stage 3: emails -> applications. What the app decided about each email, and rules learned from you.

ALTER TABLE email ADD COLUMN body_text TEXT;   -- readable text, quoted replies removed (filled on processing)

-- One row per processed email.
CREATE TABLE email_triage (
    source_item_id   TEXT PRIMARY KEY REFERENCES source_item (id) ON DELETE CASCADE,
    status           TEXT NOT NULL CHECK (status IN (
                         'auto',       -- handled automatically
                         'review',     -- waiting for you in the review queue
                         'confirmed',  -- you decided
                         'ignored',    -- not job-related
                         'waiting'     -- needs local AI: no compute device / AI off yet
                     )),
    label            TEXT CHECK (label IN ('application_received', 'rejection', 'interview_invite', 'scheduling',
                                           'offer', 'recruiter_outreach', 'feedback', 'other')),
    confidence       REAL,
    method           TEXT CHECK (method IN ('rule', 'learned', 'llm', 'you')),
    reason           TEXT,                          -- why the app decided this, or why it isn't sure
    company          TEXT,                          -- as read from the email
    role_title       TEXT,
    ats              TEXT,                          -- hiring system that sent it, e.g. Greenhouse
    application_id   TEXT REFERENCES application (id) ON DELETE SET NULL,
    candidates_json  TEXT,                          -- applications it could belong to (review)
    proposed_stage   TEXT,                          -- stage it would move to (review)
    stage_event_id   TEXT REFERENCES stage_event (id) ON DELETE SET NULL,
    processed_at     TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);

CREATE INDEX email_triage_status ON email_triage (status);
CREATE INDEX email_triage_app ON email_triage (application_id);

-- "Treat similar emails from this sender the same way."
CREATE TABLE learned_rule (
    id           TEXT PRIMARY KEY,                  -- ULID
    sender       TEXT NOT NULL,                     -- full address, lower case
    subject_key  TEXT NOT NULL DEFAULT '',          -- subject with names and numbers removed; '' = any subject
    label        TEXT NOT NULL,
    hits         INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL,
    UNIQUE (sender, subject_key)
);
