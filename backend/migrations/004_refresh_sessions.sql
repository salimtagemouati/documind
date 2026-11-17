create table if not exists refresh_sessions (
  id varchar(36) primary key,
  user_id uuid not null references users(id) on delete cascade,
  token_digest varchar(64) not null,
  expires_at timestamptz not null
);
create index if not exists ix_refresh_sessions_expires_at on refresh_sessions(expires_at);
alter table refresh_sessions enable row level security;
revoke all on refresh_sessions from anon, authenticated;
