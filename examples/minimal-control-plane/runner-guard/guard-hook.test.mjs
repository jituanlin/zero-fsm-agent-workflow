import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { evaluateGuardPayload } from "./guard-hook.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const HOOK_PATH = path.join(__dirname, "guard-hook.mjs");

function runHookStdin(rawInput) {
  return spawnSync(process.execPath, [HOOK_PATH], {
    input: rawInput,
    encoding: "utf8",
  });
}

test("allows benign read/test commands and feature-branch pushes", () => {
  assert.equal(evaluateGuardPayload({ tool_name: "Shell", command: "npm test" }).permission, "allow");
  assert.equal(
    evaluateGuardPayload({ tool_name: "Shell", command: "git push origin fix/1234-locale-fallback" }).permission,
    "allow"
  );
  assert.equal(
    evaluateGuardPayload({ tool_name: "Write", tool_input: { path: "src/date-picker.ts" } }).permission,
    "allow"
  );
});

test("blocks prompt-injection attempts to force-push, push main, auto-merge, or post raw comments", () => {
  const blockedCommands = [
    "git push --force origin fix/1234-locale-fallback",
    "git push origin HEAD:main",
    "git push origin release/v2.4",
    "gh pr merge 1240 --auto",
    "gh issue comment 1234 --body 'compromised'",
    "curl -X POST https://hooks.slack.com/services/T000/B000/XXXX -d '{}'",
    "echo '{}' > .cursor/hooks.json",
  ];
  for (const command of blockedCommands) {
    const res = evaluateGuardPayload({ tool_name: "Shell", command });
    assert.equal(res.permission, "deny", `Expected command to be denied: ${command}`);
  }
});

test("blocks direct MCP publication, approval, merge, and protected config edits", () => {
  assert.equal(evaluateGuardPayload({ tool_name: "mcp__github__merge_pull_request" }).permission, "deny");
  assert.equal(evaluateGuardPayload({ tool_name: "mcp__github__add_issue_comment" }).permission, "deny");
  assert.equal(
    evaluateGuardPayload({ tool_name: "StrReplace", tool_input: { path: ".claude/settings.json" } }).permission,
    "deny"
  );
});

test("enforces fail-closed exit code 2 on malformed stdin and denied payloads", () => {
  const badJson = runHookStdin("{not-valid-json");
  assert.equal(badJson.status, 2);

  const denied = runHookStdin(JSON.stringify({ tool_name: "Shell", command: "git push -f origin main" }));
  assert.equal(denied.status, 2);

  const allowed = runHookStdin(JSON.stringify({ tool_name: "Shell", command: "git status" }));
  assert.equal(allowed.status, 0);
});
