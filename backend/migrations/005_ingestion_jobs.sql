-- Existing pending uploads remain eligible for the legacy manual retry path.
CREATE TABLE IF NOT EXISTS ingestion_jobs (
    document_id uuid PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
    lease_id uuid,
    lease_until timestamptz,
    attempts integer NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_ingestion_jobs_lease_until ON ingestion_jobs(lease_until);
ALTER TABLE ingestion_jobs ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ingestion_jobs FROM anon, authenticated;
