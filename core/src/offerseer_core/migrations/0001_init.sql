-- Stage 0: devices and settings. Applications and the rest arrive in later migrations.
-- Every table uses a ULID primary key (or a natural key) and updated_at, ready for two-device sync.
-- Which device *this* copy runs on is NOT stored here (the database is shared between devices):
-- it lives in device.json in the local data folder.

CREATE TABLE device (
    id                TEXT PRIMARY KEY,        -- ULID
    name              TEXT NOT NULL,           -- hostname at first launch
    detected_profile  TEXT NOT NULL CHECK (detected_profile IN ('compute', 'light')),
    profile_override  TEXT CHECK (profile_override IN ('compute', 'light')),
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);

CREATE TABLE setting (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,                 -- JSON-encoded
    updated_at  TEXT NOT NULL
);
