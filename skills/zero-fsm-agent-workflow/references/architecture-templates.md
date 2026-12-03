# Zero-FSM Architecture Contracts & Configuration Templates

Reference templates for implementing a Zero-FSM event-driven Coding Agent control plane. All directory names, forge CLIs, and runtime languages (Node.js / Python / Go / Rust) are vendor-neutral and adaptable to your stack.

---

## 1. Physical Separation: Versioned Control Plane vs. Private State Directory

Keep deterministic scripts and guardrail hooks in a version-controlled control-plane repository, while isolating all external event snapshots, situational ledgers, locks, and headless runner workspaces in a private host directory (`0700` / `0600`) outside shared repositories:

```text
<control-plane-repo>/                # Version-controlled control plane
├── README.md
├── <tool>                           # Thin CLI entrypoint (sync / record / dispatch / wake / gc-worktrees / serve)
├── sync.*                           # 0-Token narrow-gate collectors & Pre-hydration delta builder
├── ledger.*                         # actions.jsonl append, stickyRefs fold, daily budget & cooldown gates
├── actor.*                          # Single-hop headless invoker, streaming logs & crash->deferred fallback
├── http-server.*                    # Optional: stateless 127.0.0.1 triage queue (read-only projection + CLI forwarder)
├── skills/
│   └── single-hop-actor/SKILL.md    # <160-line outcome-oriented actor protocol
└── runner-guard/
    ├── hooks.json                   # Cursor failClosed hook config (or Claude Code settings.json)
    └── guard-hook.mjs               # Deterministic PreToolUse / Shell / MCP blocker (exit code 2)

~/.local/state/<tool>/               # Private runtime state directory (chmod 0700, never committed to shared repos)
├── data/
│   ├── threads/                     # cursor.json + recent-context.jsonl + pending-batch.jsonl
│   ├── prs/                         # my-open.json + referenced.json
│   └── worktrees/                   # snapshot.json
├── ledger/
│   ├── actions.jsonl                # Append-only lifecycle + freeform `note` ledger (single source of truth)
│   ├── active-matters.json          # Read-only projection mechanically folded from actions.jsonl
│   └── usage.jsonl                  # Per-wake input / output / cacheRead / reasoning token telemetry
├── locks/
│   ├── wake.lock                    # lockf / flock non-blocking mutex
│   └── quota-cooldown.json          # Rate-limit / budget backoff state
├── logs/                            # Streaming NDJSON / stream-json execution traces
└── runner-workspace/                # Empty isolated workspace mounting guard hooks & minimal read-only MCPs
```

---

## 2. Context Delivery: Push Pre-hydration (Default) vs. Pull `DATA.md`

### 2.1 Push / Pre-hydration Delta Slice (Recommended for Headless Actors)
Before invoking the single-hop actor, deterministic host code assembles a compact JSON payload and injects it directly into the prompt — eliminating 2–3 cold-start file-discovery tool calls and preventing stale `DATA.md` path drift:

```json
{
  "pending_events": [
    {
      "event_id": "gh:example/ui-kit#1234:comment-9001",
      "thread_id": "example/ui-kit#1234",
      "source": "issue_comment",
      "author": "reporter-a",
      "ts": "2026-10-20T10:05:00+08:00",
      "text": "@maintainer Reproducible under zh-TW locale as well; the date picker falls back to English.",
      "mentions_owner": true,
      "pr_refs": ["example/ui-kit#1240"]
    }
  ],
  "recent_thread_context": {
    "example/ui-kit#1234": ["...last 20-25 sanitized messages in thread..."]
  },
  "active_matters": ["...compact active items from active-matters.json..."],
  "local_repos": [{ "repo": "example/ui-kit", "path": "/path/to/repos/ui-kit" }],
  "live_worktrees": [{ "path": "/path/to/_wt/ui-kit-1234", "branch": "fix/1234-locale-fallback", "dirty": 0 }]
}
```

### 2.2 Pull-Mode `DATA.md` Contract (Interactive Exploration Only)
When interactive sessions need to query snapshots on demand, add a concise `<80`-line `DATA.md` per `data/<source>/` directory and validate with `audit_workspace.py --mode pull`:

```markdown
# Data Source: <source-name>

## 1. Schema & Files
- `pending-batch.jsonl`: Debounced high-signal events passing the narrow gate (primary key: `event_id`).
- `recent-context.jsonl`: Rolling 25-message window per thread (filter by `thread_id`).
- `cursor.json`: Collector watermark (read-only to agents).

## 2. How to Refresh
`<tool> sync threads` (credentials read strictly from keychain/env in memory; never persisted under `data/`).

## 3. Low-Cost Query Patterns
- Inspect `pending-batch.jsonl` first; slice thread context via `rg '"thread_id":"<ID>"' data/threads/recent-context.jsonl`.
- Never `cat` full historical archives into context.
```

---

## 3. Append-Only Situational Ledger (`ledger/actions.jsonl`) & `stickyRefs` Folding

### 3.1 Single-Row Receipt Format (Zero Domain State Enums)
Restrict `action` to 8 container lifecycle verbs (`observed`, `triaged`, `dispatched`, `updated`, `deferred`, `muted`, `snoozed`, `closed`). Capture all domain nuance in freeform `note`:

```json
{"ts":"2026-10-21T19:07:54+08:00","action_id":"reconcile:issue-1234:20261021T1907","matter":"issue-1234-locale-fallback","action":"updated","title":"Fix date-picker locale fallback (#1234)","refs":{"pr":"example/ui-kit#1240","branch":"fix/1234-locale-fallback","thread_ids":["example/ui-kit#1234"],"preview_url":"https://preview.example.com/pr-1240","reply_draft":"Updated fallback order per review; the preview environment is live on the latest commit."},"note":"Post-timeout reconciliation: verified commit 3f9e2c1 was already pushed to fix/1234-locale-fallback and deployed to preview before SIGTERM; skipped redundant edits and drafted reply"}
```

### 3.2 Deterministic Fold with `stickyRefs` Protection
```javascript
const STICKY_REF_KEYS = ["watch_condition", "advise_only", "thread_ids", "pipeline_id"];

export function foldActions(rows, nowMs = Date.now()) {
  const byMatter = new Map();
  for (const row of rows) {
    const matter = String(row?.matter || "").trim();
    if (!matter) continue;
    const prev = byMatter.get(matter) || { matter, title: matter, refs: {}, timeline: [], created_at: row.ts };
    const mergedRefs = row.refs && typeof row.refs === "object" ? { ...prev.refs, ...row.refs } : { ...prev.refs };
    // Preserve sticky constraints when follow-up `updated` calls omit unchanged refs
    for (const key of STICKY_REF_KEYS) {
      if (prev.refs?.[key] !== undefined && (row.refs?.[key] === undefined || row.refs?.[key] === "")) {
        mergedRefs[key] = prev.refs[key];
      }
    }
    byMatter.set(matter, {
      matter,
      title: String(row.title || prev.title || matter),
      action: String(row.action || prev.action || "observed"),
      note: typeof row.note === "string" && row.note.trim() ? row.note.trim() : prev.note || "",
      refs: mergedRefs,
      snooze_until: row.action === "snoozed" ? Number(row.snooze_until || 0) : 0,
      updated_at: row.ts || prev.updated_at,
      created_at: prev.created_at || row.ts,
      timeline: [...prev.timeline, { ts: row.ts, action: row.action, note: row.note || "" }].slice(-12),
    });
  }
  const active = [], deferred = [], snoozed = [], closed = [];
  for (const item of byMatter.values()) {
    if (item.action === "closed" || item.action === "muted") closed.push(item);
    else if (item.action === "snoozed" && item.snooze_until > nowMs) snoozed.push(item);
    else {
      active.push(item);
      if (item.action === "deferred") deferred.push(item);
    }
  }
  return { active, deferred, snoozed, closed: closed.slice(0, 80) };
}
```

---

## 4. Serialized Unattended Wake & Streaming Telemetry

```sh
#!/bin/sh
set -eu
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
STATE_DIR="${TOOL_STATE_DIR:-${HOME}/.local/state/<tool>}"
mkdir -p "${STATE_DIR}/locks"

# 1. 0-Token computational narrow gate (exit immediately with 0 LLM calls when idle)
if ! "${SCRIPT_DIR}/<tool>" sync --all --quiet-if-unchanged; then
  exit 0
fi

# 2. Non-blocking file lock serializes single-hop wakes across overlapping timer ticks
if command -v lockf >/dev/null 2>&1; then
  exec lockf -s -t 0 "${STATE_DIR}/locks/wake.lock" "${SCRIPT_DIR}/<tool>" wake
else
  exec flock -n "${STATE_DIR}/locks/wake.lock" "${SCRIPT_DIR}/<tool>" wake
fi
```

- **Streaming output**: Invoke `claude -p --output-format stream-json --verbose`, `agent -p --output-format stream-json`, or `codex exec --json` and `tee` line-by-line to `logs/<tag>-<ts>.jsonl`. If a 20-minute run hits `SIGTERM`, record `action: "deferred"` with the partial log path so the next wake reconciles cleanly.

---

## 5. Dual-Client `failClosed` Guardrail Hooks

### 5.1 Cursor Isolated Workspace (`runner-workspace/.cursor/hooks.json`)
```json
{
  "version": 1,
  "hooks": {
    "beforeShellExecution": [{ "command": "node /abs/path/to/guard-hook.mjs", "timeout": 5, "failClosed": true }],
    "beforeMCPExecution": [{ "command": "node /abs/path/to/guard-hook.mjs", "timeout": 5, "failClosed": true }],
    "preToolUse": [{ "command": "node /abs/path/to/guard-hook.mjs", "matcher": "Write|StrReplace|Edit|Delete|Shell|MCP:", "timeout": 5, "failClosed": true }]
  }
}
```

### 5.2 Claude Code Isolated Workspace (`runner-workspace/.claude/settings.json`)
```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|Write|Edit|MultiEdit|mcp__.*",
        "hooks": [
          { "type": "command", "command": "node /abs/path/to/guard-hook.mjs", "timeout": 5 }
        ]
      }
    ]
  }
}
```
