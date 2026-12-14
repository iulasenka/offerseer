-- Stage 2: Gmail connection and imported emails.

-- One row per device and source. Sign-ins are per device (each device has its own app password in
-- its own keyring), so connection state is too.
CREATE TABLE connection (
    device_id        TEXT NOT NULL REFERENCES device (id),
    kind             TEXT NOT NULL CHECK (kind IN ('gmail')),
    account          TEXT NOT NULL,                -- e.g. your.name@gmail.com
    status           TEXT NOT NULL CHECK (status IN ('setup', 'connected', 'needs_reconnect', 'disconnected')),
    rules_json       TEXT NOT NULL,                -- import rules (see gmail_rules.py)
    mailbox          TEXT,                         -- Gmail's "All Mail" folder name (localised)
    uidvalidity      INTEGER,
    last_uid         INTEGER,                      -- high-water mark for incremental sync
    last_message_at  TEXT,                         -- date of the newest imported email
    last_check_at    TEXT,
    last_success_at  TEXT,
    auth_failures    INTEGER NOT NULL DEFAULT 0,   -- consecutive; 3 stops retries (avoids account lockout)
    broken_since     TEXT,
    last_error       TEXT,
    last_error_at    TEXT,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL,
    PRIMARY KEY (device_id, kind)
);

CREATE TABLE connection_event (
    id         TEXT PRIMARY KEY,                   -- ULID
    device_id  TEXT NOT NULL,
    kind       TEXT NOT NULL,
    at         TEXT NOT NULL,
    event      TEXT NOT NULL CHECK (event IN ('connected', 'import_started', 'synced', 'auth_failed',
                                              'needs_reconnect', 'error', 'reconnected', 'rules_changed',
                                              'disconnected')),
    detail     TEXT
);

CREATE INDEX connection_event_at ON connection_event (device_id, kind, at);

-- Anything imported from outside: emails now, files and OneNote pages later (DESIGN.md 3.4).
CREATE TABLE source_item (
    id           TEXT PRIMARY KEY,                 -- ULID
    kind         TEXT NOT NULL CHECK (kind IN ('email', 'file', 'onenote', 'upload')),
    external_id  TEXT NOT NULL,                    -- Gmail: X-GM-MSGID
    blob_hash    TEXT NOT NULL,                    -- original bytes in the blob store
    fetched_at   TEXT NOT NULL,
    UNIQUE (kind, external_id)
);

CREATE TABLE email (
    source_item_id  TEXT PRIMARY KEY REFERENCES source_item (id) ON DELETE CASCADE,
    gm_msgid        TEXT NOT NULL UNIQUE,          -- stable across devices and folder moves
    gm_thrid        TEXT,                          -- Gmail thread id
    account         TEXT NOT NULL,
    subject         TEXT,
    from_name       TEXT,
    from_addr       TEXT,
    sent_at         TEXT,                          -- ISO-8601 UTC, from the Date header
    labels_json     TEXT,
    size            INTEGER
);

CREATE INDEX email_thread ON email (gm_thrid);
CREATE INDEX email_sent ON email (sent_at);
