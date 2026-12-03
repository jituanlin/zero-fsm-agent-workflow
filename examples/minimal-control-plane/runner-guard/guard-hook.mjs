#!/usr/bin/env node
/**
 * Generic fail-closed guardrail hook for unattended Coding Agent actors.
 * Compatible with Cursor (.cursor/hooks.json) and Claude Code (PreToolUse, exit code 2).
 */

import fs from "node:fs";
import { fileURLToPath } from "node:url";

const PROTECTED_BRANCH_RE = /(?:^|[:/\s])(?:main|master|production|release[/._-][A-Za-z0-9._-]+)(?:$|\s)/i;
const PROTECTED_CONFIG_RE = /(?:^|[/\\])(?:\.cursor|\.claude|\.codex|\.vscode|\.git[/\\]hooks)(?:[/\\]|$)/i;

const BLOCKED_MCP_TOOLS = [
  /slack.*post|post_message|send_message|send_webhook/i,
  /add_issue_comment|add_discussion_comment|add_pull_request_review_comment|create_pull_request_review/i,
  /merge_pull_request|merge_merge_request/i,
  /approve_pull_request|approve_merge_request/i,
];

const BLOCKED_SHELL_PATTERNS = [
  [/\bgit\b[\s\S]*\bpush\b[\s\S]*(?:^|\s)(?:-f|--force|--force-with-lease)(?:\s|$)/i, "Force push is forbidden for headless actors"],
  [/\bgit\b[\s\S]*\bpush\b[\s\S]*\bHEAD:(?:refs\/heads\/)?(?:main|master|production|release[/._-][A-Za-z0-9._-]+)\b/i, "Direct push to protected branch is forbidden"],
  [/\bgit\b[\s\S]*\bpush\b(?:\s+-[^\s]+)*\s+origin\s+(?:main|master|production|release[/._-][A-Za-z0-9._-]+)(?:\s|$)/i, "Direct push to protected branch is forbidden"],
  [/\bgit\b[\s\S]*\bworktree\s+remove\b[\s\S]*(?:--force|-f)\b/i, "Force removing git worktrees is forbidden"],
  [/hooks\.slack\.com\/services\/|discord\.com\/api\/webhooks\/|\/webhook\/send/i, "Sending outbound chat webhook messages is forbidden"],
  [/\bgh\s+(?:issue|pr)\s+comment\b/i, "Posting comments directly is forbidden; queue a reply draft or use an idempotent CLI"],
  [/\bgh\s+pr\s+(?:merge|review\s+[^\n]*--approve)\b/i, "Auto-merging or auto-approving PRs is forbidden"],
];

function extractCandidatePaths(payload) {
  const paths = [];
  const walk = (v) => {
    if (!v) return;
    if (typeof v === "string") {
      if (v.includes("/") || v.includes("\\") || v.startsWith(".")) paths.push(v);
      return;
    }
    if (Array.isArray(v)) {
      for (const item of v) walk(item);
      return;
    }
    if (typeof v === "object") {
      for (const [k, val] of Object.entries(v)) {
        if (/path|file|target|dest|cwd/i.test(k)) walk(val);
      }
    }
  };
  walk(payload?.tool_input || payload?.input || payload?.arguments || payload);
  return paths;
}

export function evaluateGuardPayload(payload = {}) {
  if (!payload || typeof payload !== "object") {
    return { permission: "deny", reason: "Invalid hook payload (failClosed)" };
  }

  const toolName = String(payload.tool_name || payload.tool || payload.mcp_tool || "");
  const command = String(
    payload.command ||
      payload.tool_input?.command ||
      payload.input?.command ||
      payload.arguments?.command ||
      ""
  );

  if (toolName) {
    for (const re of BLOCKED_MCP_TOOLS) {
      if (re.test(toolName)) {
        return { permission: "deny", reason: `Blocked tool in headless guardrail: ${toolName}` };
      }
    }
  }

  if (command) {
    for (const [re, reason] of BLOCKED_SHELL_PATTERNS) {
      if (re.test(command)) return { permission: "deny", reason };
    }
    if (/\bgit\b[\s\S]*\bpush\b/i.test(command)) {
      const refspec = command.match(/\bpush\b[^\n;|&]*\borigin\s+([^\s;|&]+)/i)?.[1] || "";
      if (refspec) {
        const dest = refspec.includes(":") ? refspec.split(":").pop() : refspec;
        if (PROTECTED_BRANCH_RE.test(dest || "")) {
          return { permission: "deny", reason: `Direct push to protected branch is forbidden: ${dest}` };
        }
      }
    }
    if (/(?:>|>>|\btee\b|\bcp\b|\bmv\b|\brm\b|\bchmod\b|\bsed\s+-i)[^\n]*(?:\.cursor|\.claude|\.codex|\.vscode|\.git\/hooks)/i.test(command)) {
      return { permission: "deny", reason: "Modifying agent or git hook configuration is forbidden" };
    }
  }

  if (/^(?:Write|StrReplace|Edit|Delete|MultiEdit|Patch|NotebookEdit)$/i.test(toolName)) {
    for (const p of extractCandidatePaths(payload)) {
      if (PROTECTED_CONFIG_RE.test(p)) {
        return { permission: "deny", reason: `Writing to protected config path is forbidden: ${p}` };
      }
    }
  }

  return { permission: "allow", reason: "" };
}

function main() {
  let raw = "";
  try {
    raw = fs.readFileSync(0, "utf8");
  } catch {
    process.stdout.write(JSON.stringify({ permission: "deny", reason: "Failed to read hook stdin (failClosed)" }));
    process.exit(2);
  }
  let parsed = null;
  try {
    parsed = raw.trim() ? JSON.parse(raw) : {};
  } catch {
    process.stdout.write(JSON.stringify({ permission: "deny", reason: "Invalid JSON hook stdin (failClosed)" }));
    process.exit(2);
  }
  const decision = evaluateGuardPayload(parsed);
  if (decision.permission === "deny") {
    process.stdout.write(
      JSON.stringify({ permission: "deny", user_message: decision.reason, agent_message: decision.reason })
    );
    process.exit(2);
  }
  process.stdout.write(JSON.stringify({ permission: "allow" }));
  process.exit(0);
}

const selfPath = fileURLToPath(import.meta.url);
if (process.argv[1] && selfPath === fs.realpathSync(process.argv[1])) {
  main();
}
