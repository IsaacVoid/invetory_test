CREATE TABLE IF NOT EXISTS computers (
    id INTEGER PRIMARY KEY,
    hostname TEXT NOT NULL COLLATE NOCASE UNIQUE,
    service_tag TEXT NOT NULL COLLATE NOCASE UNIQUE,
    site TEXT NOT NULL COLLATE NOCASE,
    device_type TEXT NOT NULL CHECK (device_type IN ('LT', 'DT')),
    model TEXT NOT NULL,
    model_number TEXT NOT NULL,
    location TEXT NOT NULL CHECK (location IN ('warehouse', 'office', 'production', 'user')),
    production_line TEXT,  -- only when location = 'production'
    assigned_user TEXT,    -- only when location = 'user'
    status TEXT NOT NULL CHECK (status IN ('deployed', 'stored', 'maintenance', 'on_loan')),
    warranty_end TEXT      -- YYYY-MM-DD
);

CREATE TABLE IF NOT EXISTS maintenance_records (
    id INTEGER PRIMARY KEY,
    computer_id INTEGER NOT NULL REFERENCES computers (id) ON DELETE RESTRICT,
    date TEXT NOT NULL,    -- YYYY-MM-DD
    agent TEXT NOT NULL COLLATE NOCASE,
    activity TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_maintenance_computer ON maintenance_records (computer_id, date);

CREATE TABLE IF NOT EXISTS maintenance_tags (
    maintenance_id INTEGER NOT NULL REFERENCES maintenance_records (id) ON DELETE CASCADE,
    tag TEXT NOT NULL,
    PRIMARY KEY (maintenance_id, tag)
);
