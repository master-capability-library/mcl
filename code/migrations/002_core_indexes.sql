-- MCL migration 002 — F03 Core Engine read paths. Indexes and planner statistics only:
-- no table, column or row of source data is created, changed or removed.
-- Justification (measured on the real staging DB, SQLite 3.45.3, Windows):
--   memberships by member_key: 823 ms full scan  -> version history per observation
--   observations by kind / evidence: ~300 ms scans -> structured filters
--   auxiliary_rows by key_b: full scan             -> incoming relations / key history
CREATE INDEX IF NOT EXISTS mem_member_key ON memberships(member_key);
CREATE INDEX IF NOT EXISTS obs_kind ON observations(kind, snapshot);
CREATE INDEX IF NOT EXISTS obs_evidence_norm ON observations(evidence_source_normalized, snapshot);
CREATE INDEX IF NOT EXISTS obs_evidence_decl ON observations(evidence_declared, snapshot);
CREATE INDEX IF NOT EXISTS aux_key_b ON auxiliary_rows(key_b) WHERE key_b IS NOT NULL;
ANALYZE;
