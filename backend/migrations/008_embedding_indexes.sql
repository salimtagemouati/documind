-- DocuMind migration 008: versioned embedding storage. Additive and idempotent.
-- document_chunks.embedding stays untouched and remains the index used in cloud mode.
CREATE TABLE IF NOT EXISTS embedding_indexes (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    provider          varchar(32) NOT NULL,
    model             varchar(200) NOT NULL,
    model_digest      varchar(128),
    dimensions        integer NOT NULL CHECK (dimensions > 0),
    normalization     varchar(32) NOT NULL DEFAULT 'l2',
    query_instruction text NOT NULL DEFAULT '',
    index_version     integer NOT NULL,
    status            varchar(16) NOT NULL DEFAULT 'building'
                      CONSTRAINT ck_embedding_index_status CHECK (status IN ('building','ready','active','retired','failed')),
    created_at        timestamptz NOT NULL DEFAULT now(),
    activated_at      timestamptz
);
-- At most one index answers queries at any time.
CREATE UNIQUE INDEX IF NOT EXISTS uq_embedding_indexes_active ON embedding_indexes ((true)) WHERE status = 'active';

CREATE TABLE IF NOT EXISTS chunk_embeddings (
    index_id   uuid NOT NULL REFERENCES embedding_indexes(id) ON DELETE CASCADE,
    chunk_id   uuid NOT NULL REFERENCES document_chunks(id) ON DELETE CASCADE,
    embedding  vector NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (index_id, chunk_id)
);
CREATE INDEX IF NOT EXISTS ix_chunk_embeddings_chunk_id ON chunk_embeddings(chunk_id);

ALTER TABLE embedding_indexes ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunk_embeddings ENABLE ROW LEVEL SECURITY;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON embedding_indexes, chunk_embeddings FROM anon;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        REVOKE ALL ON embedding_indexes, chunk_embeddings FROM authenticated;
    END IF;
END
$$;
