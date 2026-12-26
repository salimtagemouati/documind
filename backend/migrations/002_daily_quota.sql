-- DocuMind migration: daily question quota on users. Idempotent.
ALTER TABLE users ADD COLUMN IF NOT EXISTS daily_queries_count INTEGER DEFAULT 0;
ALTER TABLE users ADD COLUMN IF NOT EXISTS daily_queries_date TIMESTAMPTZ;
