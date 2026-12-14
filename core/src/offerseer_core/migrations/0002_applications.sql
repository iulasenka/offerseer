-- Stage 1: the manual tracker. Applications, the companies and people around them, and their history.

CREATE TABLE company (
    id          TEXT PRIMARY KEY,              -- ULID
    name        TEXT NOT NULL,
    name_key    TEXT NOT NULL UNIQUE,          -- casefolded, spaces collapsed: "Acme  Inc" = "acme inc"
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

-- Referrers and recruiters. One recruiter can be linked to several applications.
CREATE TABLE contact (
    id            TEXT PRIMARY KEY,            -- ULID
    name          TEXT NOT NULL,
    kind          TEXT NOT NULL CHECK (kind IN ('referrer', 'recruiter')),
    organisation  TEXT,                        -- recruiter's agency or employer; referrer's employer
    name_key      TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    UNIQUE (kind, name_key)
);

CREATE TABLE application (
    id                    TEXT PRIMARY KEY,    -- ULID
    company_id            TEXT REFERENCES company (id),   -- NULL: agency hasn't named the employer yet
    role_title            TEXT NOT NULL,
    location              TEXT,
    work_mode             TEXT CHECK (work_mode IN ('onsite', 'hybrid', 'remote')),
    job_url               TEXT,
    channel               TEXT NOT NULL CHECK (channel IN ('job_board', 'company_site', 'referral', 'recruiter', 'network')),
    job_board             TEXT,                -- e.g. LinkedIn, when channel = job_board
    referrer_contact_id   TEXT REFERENCES contact (id),
    recruiter_contact_id  TEXT REFERENCES contact (id),
    recruiter_type        TEXT CHECK (recruiter_type IN ('in_house', 'agency')),
    client_disclosed      INTEGER NOT NULL DEFAULT 1 CHECK (client_disclosed IN (0, 1)),
    salary_min            INTEGER,
    salary_max            INTEGER,
    notes                 TEXT,
    current_stage         TEXT NOT NULL,
    -- Last active stage before the application was paused or closed: where "resume" and "reopen"
    -- go back to, and e.g. Withdrawn from Offer = offer turned down.
    closed_from_stage     TEXT,
    furthest_stage        TEXT NOT NULL,       -- furthest stage on the pipeline ever reached (analytics)
    applied_on            TEXT,                -- YYYY-MM-DD
    created_at            TEXT NOT NULL,
    updated_at            TEXT NOT NULL,
    CHECK (company_id IS NOT NULL OR client_disclosed = 0)
);

CREATE INDEX application_stage ON application (current_stage);
CREATE INDEX application_company ON application (company_id);

-- Every stage change, including the first stage. Corrections supersede the event they fix.
CREATE TABLE stage_event (
    id              TEXT PRIMARY KEY,          -- ULID
    application_id  TEXT NOT NULL REFERENCES application (id) ON DELETE CASCADE,
    from_stage      TEXT,                      -- NULL for the first event
    to_stage        TEXT NOT NULL,
    occurred_at     TEXT NOT NULL,             -- when it happened (you can back-date)
    recorded_at     TEXT NOT NULL,             -- when OfferSeer recorded it
    source          TEXT NOT NULL CHECK (source IN ('you', 'timer', 'email', 'seed')),
    source_item_id  TEXT,                      -- the email etc. behind it (Stage 3)
    confidence      REAL,
    user_verified   INTEGER NOT NULL DEFAULT 0 CHECK (user_verified IN (0, 1)),
    is_correction   INTEGER NOT NULL DEFAULT 0 CHECK (is_correction IN (0, 1)),
    superseded      INTEGER NOT NULL DEFAULT 0 CHECK (superseded IN (0, 1)),
    note            TEXT
);

CREATE INDEX stage_event_app ON stage_event (application_id, occurred_at);

CREATE TABLE application_note (
    id              TEXT PRIMARY KEY,          -- ULID
    application_id  TEXT NOT NULL REFERENCES application (id) ON DELETE CASCADE,
    occurred_at     TEXT NOT NULL,
    text            TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE INDEX application_note_app ON application_note (application_id, occurred_at);
