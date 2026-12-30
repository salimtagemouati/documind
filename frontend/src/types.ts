export interface DocumentItem {
  id: string
  filename: string
  original_filename?: string
  file_type: string
  file_size_bytes: number
  status: string
  chunk_count: number
  token_count: number
  page_count?: number | null
  error_message?: string | null
  created_at: string
  /** Private mode only. Null is a personal document. */
  organization_id?: string | null
  owner_user_id?: string
  /** What the signed-in user may do. Absent when the server does not say. */
  permissions?: DocumentPermission[]
}

export interface SourceChunk {
  content: string
  chunk_index: number
  page_number?: number | null
  similarity_score: number
}

export interface MultiSourceChunk extends SourceChunk {
  document_id: string
  document_name: string
  rerank_score?: number | null
}

export type AnswerStatus = 'answered' | 'insufficient_evidence' | 'extractive_fallback' | 'conflicting_evidence' | 'needs_clarification'

/** A quote the server found in the evidence. `source` matches [Source N] in the answer. */
export interface Citation {
  source: number
  document_id: string
  page_number?: number | null
  quote: string
}

export interface QueryAnswer {
  question: string
  answer: string
  sources: SourceChunk[]
  model_used: string
  tokens_used: number
  latency_ms: number
  from_cache: boolean
  reranked: boolean
  query_id: string
  status?: AnswerStatus | null
  citations?: Citation[]
}

export interface MultiQueryAnswer extends Omit<QueryAnswer, 'sources'> {
  sources: MultiSourceChunk[]
  documents_queried: Array<{ id: string; name: string }>
}

export interface SentimentAnalysis {
  label: string
  score: number
  confidence: number
  tone: string
  explanation: string
}

export interface DocumentAnalysis {
  summary?: string | null
  keywords?: string[] | null
  sentiment?: SentimentAnalysis | null
  entities?: Record<string, string[]> | null
}

export interface QueryHistoryItem {
  id: string
  question: string
  answer: string
  tokens_used: number
  latency_ms?: number | null
  from_cache: boolean
  /** The user lost access to a document behind this answer, so the server left the answer out. */
  access_revoked?: boolean
}

export interface UsageStats {
  documents_stored: number
  document_limit: number
  queries_today: number
  daily_query_limit: number
}

// ─── Private platform ────────────────────────────────────────────────────────
export type Mode = 'demo' | 'private' | 'cloud'

export interface RuntimeStatus {
  provider: string
  model?: string | null
  available: boolean
  reason?: 'runtime' | 'missing' | 'several' | 'stale' | 'other' | null
  detail?: string | null
}

export interface SystemStatus {
  mode: Mode
  external_processing: boolean
  generation: RuntimeStatus & { digest?: string | null; quantization?: string | null; context_tokens?: number | null }
  embeddings: RuntimeStatus & { dimensions?: number | null; index_version?: string | number | null; stale_documents?: number | null }
  database?: string | null
  storage?: string | null
}

export type Role = 'owner' | 'admin' | 'member' | 'auditor'
export type DocumentPermission = 'read' | 'query' | 'manage' | 'delete' | 'share'

export interface Organization { id: string; name: string; role: Role }
export interface GroupMember { user_id: string; email: string; full_name?: string | null }
export interface Member extends GroupMember { role: Role }
export interface Group { id: string; name: string; member_count: number }

export interface Grant {
  id: string
  grantee_type: 'user' | 'group'
  grantee_id: string
  grantee_name: string
  permission: DocumentPermission
  created_at: string
}

export interface DocumentAccess {
  can_share: boolean
  owner: { user_id: string; email: string }
  grants: Grant[]
}

export interface AuditEvent {
  id: string
  occurred_at: string
  actor_user_id?: string | null
  action: string
  resource_type?: string | null
  resource_id?: string | null
  outcome: 'success' | 'denied' | 'failure'
  correlation_id?: string | null
  provider?: string | null
  model?: string | null
  error_category?: string | null
}

export interface AuditFilters { action?: string; actor_user_id?: string; outcome?: string; from?: string; to?: string }
export interface AuditPage { items: AuditEvent[]; next_cursor: string | null }
