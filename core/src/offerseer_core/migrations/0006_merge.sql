-- Merging duplicate applications.

-- Every merge, with a copy of the application that was merged away (its row, as JSON).
CREATE TABLE application_merge (
    id             TEXT PRIMARY KEY,               -- ULID
    kept_id        TEXT NOT NULL,                  -- the application that remains
    merged_id      TEXT NOT NULL,                  -- the application that was folded into it
    snapshot_json  TEXT NOT NULL,
    merged_at      TEXT NOT NULL
);

CREATE INDEX application_merge_kept ON application_merge (kept_id);

-- Other spellings of a company ("Quarryhealth" for "Quarry Health"), learned from merges, so emails
-- under either name find the same application.
CREATE TABLE company_alias (
    alias_key   TEXT PRIMARY KEY,                  -- casefolded, spaces collapsed
    company_id  TEXT NOT NULL REFERENCES company (id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL
);

-- Pairs you said are different applications: never suggested as duplicates again.
CREATE TABLE not_duplicate (
    a_id        TEXT NOT NULL,                     -- the smaller id of the pair
    b_id        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    PRIMARY KEY (a_id, b_id)
);
