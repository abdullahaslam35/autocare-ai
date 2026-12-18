-- SQLite mirror of schema.postgres.sql, used for local development and tests.
-- Only difference: DocumentChunk.embedding is stored as JSON text.

CREATE TABLE IF NOT EXISTS vehicle (
    vehicle_id    TEXT PRIMARY KEY,
    manufacturer  TEXT NOT NULL,
    model         TEXT NOT NULL,
    variant       TEXT,
    year          INTEGER NOT NULL,
    engine        TEXT,
    transmission  TEXT,
    fuel_type     TEXT
);

CREATE TABLE IF NOT EXISTS uservehicle (
    user_vehicle_id    TEXT PRIMARY KEY,
    user_id            TEXT NOT NULL,
    vehicle_id         TEXT NOT NULL REFERENCES vehicle(vehicle_id),
    registration_year  INTEGER,
    current_mileage    INTEGER,
    last_reading_date  DATE,
    usage_profile      TEXT
);

CREATE TABLE IF NOT EXISTS document (
    document_id    TEXT PRIMARY KEY,
    vehicle_id     TEXT REFERENCES vehicle(vehicle_id),
    document_name  TEXT NOT NULL,
    document_type  TEXT NOT NULL,
    version        TEXT,
    source         TEXT,
    license_note   TEXT,
    ingest_date    DATE
);

CREATE TABLE IF NOT EXISTS documentchunk (
    chunk_id     TEXT PRIMARY KEY,
    document_id  TEXT NOT NULL REFERENCES document(document_id) ON DELETE CASCADE,
    section      TEXT,
    page_number  INTEGER,
    text         TEXT NOT NULL,
    embedding    TEXT,
    chunk_type   TEXT
);

CREATE TABLE IF NOT EXISTS diagnosticcode (
    code             TEXT PRIMARY KEY,
    description      TEXT NOT NULL,
    system           TEXT,
    possible_causes  TEXT,
    symptoms         TEXT,
    severity         TEXT,
    source_ref       TEXT
);

CREATE TABLE IF NOT EXISTS diagnosticcase (
    case_id             TEXT PRIMARY KEY,
    user_vehicle_id     TEXT REFERENCES uservehicle(user_vehicle_id),
    symptom_text        TEXT NOT NULL,
    language            TEXT,
    code                TEXT REFERENCES diagnosticcode(code),
    predicted_category  TEXT,
    component_group     TEXT,
    predicted_urgency   TEXT,
    confidence          REAL,
    evidence_refs       TEXT,
    outcome             TEXT,
    provenance          TEXT
);

CREATE INDEX IF NOT EXISTS ix_document_vehicle  ON document(vehicle_id);
CREATE INDEX IF NOT EXISTS ix_documentchunk_doc ON documentchunk(document_id);

-- DECISION (flagged in README): sign-in and roles need a user table, which the ER
-- diagram does not have (uservehicle.user_id had no parent table). Roles: owner |
-- mechanic | admin.
CREATE TABLE IF NOT EXISTS appuser (
    user_id        TEXT PRIMARY KEY,
    full_name      TEXT NOT NULL,
    email          TEXT NOT NULL UNIQUE,
    password_hash  TEXT NOT NULL,
    role           TEXT NOT NULL,
    created_at     TEXT NOT NULL
);

-- ER: DamageImage (M10, Story 12). file_ref stays NULL: photos are not stored until the
-- consent process for keeping them exists (proposal §9). label_source = model:<method> for
-- predictions, team:<name> for human labels.
CREATE TABLE IF NOT EXISTS damageimage (
    image_id            TEXT PRIMARY KEY,
    case_id             TEXT REFERENCES diagnosticcase(case_id),
    vehicle_id          TEXT REFERENCES vehicle(vehicle_id),
    file_ref            TEXT,
    predicted_severity  TEXT,
    predicted_location  TEXT,
    model_confidence    REAL,
    label_source        TEXT,
    reviewed            INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_damageimage_case ON damageimage(case_id);

-- MaintenanceRecord (M7, Story 10 & 11)
CREATE TABLE IF NOT EXISTS maintenancerecord (
    record_id        TEXT PRIMARY KEY,
    user_vehicle_id  TEXT NOT NULL REFERENCES uservehicle(user_vehicle_id) ON DELETE CASCADE,
    service_type     TEXT NOT NULL,
    service_date     DATE NOT NULL,
    mileage          INTEGER NOT NULL,
    cost             REAL,
    notes            TEXT,
    verified         INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_maintenancerecord_uv ON maintenancerecord(user_vehicle_id);

-- Knowledge Graph (M6, Story 8)
CREATE TABLE IF NOT EXISTS graphnode (
    node_id         TEXT PRIMARY KEY,
    node_type       TEXT NOT NULL, -- component | symptom | code | fluid | action
    canonical_name  TEXT NOT NULL,
    aliases         TEXT,          -- JSON list of aliases/translations
    vehicle_scope   TEXT           -- JSON list or NULL for universal
);

CREATE TABLE IF NOT EXISTS graphedge (
    edge_id           TEXT PRIMARY KEY,
    source_node       TEXT NOT NULL REFERENCES graphnode(node_id),
    target_node       TEXT NOT NULL REFERENCES graphnode(node_id),
    relation_type     TEXT NOT NULL, -- causes | indicates | depends_on | addressed_by | co_occurs_with
    evidence_chunk_id TEXT REFERENCES documentchunk(chunk_id),
    confidence        REAL DEFAULT 1.0,
    review_status     TEXT DEFAULT 'reviewed'
);
CREATE INDEX IF NOT EXISTS ix_graphedge_source ON graphedge(source_node);
CREATE INDEX IF NOT EXISTS ix_graphedge_target ON graphedge(target_node);

-- VerificationRecord (M5, Story 7)
CREATE TABLE IF NOT EXISTS verificationrecord (
    verification_id     TEXT PRIMARY KEY,
    case_id             TEXT REFERENCES diagnosticcase(case_id),
    proposed_repair     TEXT NOT NULL,
    verdict             TEXT NOT NULL, -- supported | partially_supported | unsupported
    supporting_evidence TEXT,          -- JSON array of evidence citations / text
    graph_path_found    INTEGER DEFAULT 0,
    model_score         REAL,
    alternatives        TEXT,          -- JSON array of alternative repairs
    explanation         TEXT,
    created_at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_verification_case ON verificationrecord(case_id);

-- PriceReference (Tier 2, Section 7.9)
CREATE TABLE IF NOT EXISTS pricereference (
    price_id          TEXT PRIMARY KEY,
    vehicle_id        TEXT REFERENCES vehicle(vehicle_id),
    part_or_service   TEXT NOT NULL,
    part_type         TEXT, -- oem | aftermarket | labour
    price_low         REAL NOT NULL,
    price_high        REAL NOT NULL,
    city              TEXT,
    source            TEXT,
    collected_on      DATE,
    observation_count INTEGER DEFAULT 1
);

-- MileageVerification Audit Log (Section 12)
CREATE TABLE IF NOT EXISTS mileage_audit_log (
    entry_id            TEXT PRIMARY KEY,
    user_vehicle_id     TEXT NOT NULL,
    mileage_km          INTEGER NOT NULL,
    ocr_extracted_km    INTEGER,
    submission_source   TEXT NOT NULL,
    photo_ref           TEXT,
    verification_status TEXT NOT NULL,
    discrepancy_note    TEXT,
    explanation         TEXT,
    submitted_by        TEXT NOT NULL,
    submitted_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_mileage_audit_uv ON mileage_audit_log(user_vehicle_id);

-- Consent-based Customer Image Governance (Section 4)
CREATE TABLE IF NOT EXISTS customer_image_consent (
    consent_id      TEXT PRIMARY KEY,
    user_id         TEXT NOT NULL,
    vehicle_id      TEXT,
    image_sha256    TEXT NOT NULL,
    purpose         TEXT NOT NULL,
    consent_granted INTEGER NOT NULL DEFAULT 0,
    pii_redacted    INTEGER NOT NULL DEFAULT 0,
    retention_days  INTEGER NOT NULL DEFAULT 30,
    deleted         INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_image_consent_user ON customer_image_consent(user_id);


-- [2026-05-13] test(dtc): [AUT-102] add asser

-- [2026-05-13] test(dtc): [AUT-102] add assertions by Talha Ali Bhatti
