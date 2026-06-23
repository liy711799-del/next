PRAGMA journal_mode = DELETE;
PRAGMA foreign_keys = ON;

-- users (auth)
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  username TEXT NOT NULL UNIQUE,
  hashed_password TEXT NOT NULL,
  is_admin INTEGER NOT NULL DEFAULT 0,
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);

-- projects
CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL,
  name TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_projects_owner ON projects(owner_id);

-- runs
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  name TEXT NOT NULL,
  status TEXT NOT NULL,
  dataset_dir TEXT,
  current_step TEXT,
  pinned_facts_ref TEXT,
  llm_profile_id TEXT,
  cancel_req INTEGER NOT NULL DEFAULT 0,
  cancelled_at TEXT,
  last_event_seq INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
);

-- threads (default 1:1 with run, but keep table for future expansion)
CREATE TABLE IF NOT EXISTS threads (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE
);

-- messages
CREATE TABLE IF NOT EXISTS messages (
  id TEXT PRIMARY KEY,
  thread_id TEXT NOT NULL,
  role TEXT NOT NULL,
  type TEXT NOT NULL,
  content_text TEXT,
  content_ref TEXT,
  superseded_by TEXT,
  supersedes TEXT,
  token_count INTEGER,
  importance TEXT NOT NULL DEFAULT 'normal',
  created_at TEXT NOT NULL,
  FOREIGN KEY(thread_id) REFERENCES threads(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_messages_thread_created_at ON messages(thread_id, created_at);

-- events (replay backbone)
CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  seq INTEGER NOT NULL,
  kind TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE,
  UNIQUE(run_id, seq)
);

CREATE INDEX IF NOT EXISTS idx_events_run_seq ON events(run_id, seq);

-- tool approvals (HITL: approval-required tool calls)
CREATE TABLE IF NOT EXISTS tool_approvals (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  thread_id TEXT NOT NULL,
  assistant_message_id TEXT,
  turn_id TEXT,
  part_id TEXT,
  tool_call_id TEXT NOT NULL,
  tool_name TEXT NOT NULL,
  arguments_json TEXT NOT NULL, -- full args (<= 1MB) or minimal if payload_ref is used
  preview_json TEXT, -- lightweight UI preview (<= ~64KB)
  payload_ref TEXT, -- when args too large, store JSON under workspace and keep ref here
  payload_sha256 TEXT, -- integrity for payload_ref
  status TEXT NOT NULL DEFAULT 'pending', -- pending | approved | rejected | executed
  decided_by TEXT,
  created_at TEXT NOT NULL,
  decided_at TEXT,
  executed_at TEXT,
  FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE,
  FOREIGN KEY(thread_id) REFERENCES threads(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_tool_approvals_run_status_created ON tool_approvals(run_id, status, created_at);

-- turns (durable assistant/user turn objects — canonical transcript)
CREATE TABLE IF NOT EXISTS turns (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  thread_id TEXT NOT NULL,
  role TEXT NOT NULL,                -- user | assistant | system
  kind TEXT NOT NULL,                -- user_input | assistant_response | control
  anchor_turn_id TEXT,               -- assistant -> user turn it replies to
  superseded_by_turn_id TEXT,
  supersedes_turn_id TEXT,
  status TEXT NOT NULL,              -- pending | streaming | done | error | interrupted | awaiting_approval
  finish_reason TEXT,
  continuable INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE,
  FOREIGN KEY(thread_id) REFERENCES threads(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_turns_thread_created_at ON turns(thread_id, created_at);
CREATE INDEX IF NOT EXISTS idx_turns_run_created_at ON turns(run_id, created_at);
CREATE INDEX IF NOT EXISTS idx_turns_anchor ON turns(anchor_turn_id);
CREATE INDEX IF NOT EXISTS idx_turns_superseded ON turns(superseded_by_turn_id);

-- parts (ordered durable fragments within a turn)
CREATE TABLE IF NOT EXISTS parts (
  id TEXT PRIMARY KEY,
  turn_id TEXT NOT NULL,
  part_seq INTEGER NOT NULL,
  type TEXT NOT NULL,                -- reasoning | text | tool_call | tool_group | control_notice | approval_notice
  step_id TEXT,
  batch_id TEXT,
  tool_call_id TEXT,
  call_index INTEGER,
  state_json TEXT,                   -- tool state / control meta
  content_text TEXT,                 -- plain text (reasoning / text parts)
  content_json TEXT,                 -- structured payload (tool_group / control blocks)
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY(turn_id) REFERENCES turns(id) ON DELETE CASCADE,
  UNIQUE(turn_id, part_seq)
);

CREATE INDEX IF NOT EXISTS idx_parts_turn_seq ON parts(turn_id, part_seq);
CREATE INDEX IF NOT EXISTS idx_parts_batch ON parts(batch_id, call_index);
CREATE INDEX IF NOT EXISTS idx_parts_tool_call ON parts(tool_call_id);
