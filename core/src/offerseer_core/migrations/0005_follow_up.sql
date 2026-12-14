-- New email type: follow_up (reminders, requests for information or documents, check-ins).
-- SQLite can't change a CHECK constraint, so the table is rebuilt with the same data.

CREATE TABLE email_triage_new (
    source_item_id   TEXT PRIMARY KEY REFERENCES source_item (id) ON DELETE CASCADE,
    status           TEXT NOT NULL CHECK (status IN ('auto', 'review', 'confirmed', 'ignored', 'waiting')),
    label            TEXT CHECK (label IN ('application_received', 'rejection', 'interview_invite', 'scheduling',
                                           'follow_up', 'offer', 'recruiter_outreach', 'feedback', 'other')),
    confidence       REAL,
    method           TEXT CHECK (method IN ('rule', 'learned', 'llm', 'you')),
    reason           TEXT,
    company          TEXT,
    role_title       TEXT,
    ats              TEXT,
    application_id   TEXT REFERENCES application (id) ON DELETE SET NULL,
    candidates_json  TEXT,
    proposed_stage   TEXT,
    stage_event_id   TEXT REFERENCES stage_event (id) ON DELETE SET NULL,
    processed_at     TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);

INSERT INTO email_triage_new SELECT source_item_id, status, label, confidence, method, reason, company, role_title,
    ats, application_id, candidates_json, proposed_stage, stage_event_id, processed_at, updated_at FROM email_triage;

DROP TABLE email_triage;
ALTER TABLE email_triage_new RENAME TO email_triage;
CREATE INDEX email_triage_status ON email_triage (status);
CREATE INDEX email_triage_app ON email_triage (application_id);

-- Emails still waiting in the review queue are sorted again with the new type. Your own decisions stay.
DELETE FROM email_triage WHERE status = 'review' AND (method IS NULL OR method <> 'you');
