---
name: zero-fsm-agent-workflow
description: Use when designing or refactoring personal or small-team event-driven engineering automations into a Zero-FSM architecture (0-token computational narrow gate, single-hop headless actor, append-only situational ledger, and fail-closed guardrail hooks) for PR/CI triage, issue/discussion monitoring, release watches, or git worktree hygiene. Do not trigger for ordinary application feature development or high-throughput production microservices.
license: MIT
compatibility: Works with Claude Code, Cursor Agent, Codex CLI, and any Coding Agent supporting local file access, shell execution, and PreToolUse / native hooks; unattended scheduling pairs with macOS launchd/lockf or Linux systemd/flock.
---

# Zero-FSM Event-Driven Agent Workflow

Replace brittle domain-level finite state machines (FSMs) with **0-Token Computational Narrow Gates + Deterministic Pre-hydration Slices + Idempotent Atomic CLIs + Concise Intent `SKILL.md` + Append-Only Situational Ledgers (`actions.jsonl`) + Fail-Closed Native Hooks** — shifting open-world workflow coordination from **ahead-of-time state enumeration** to **just-in-time semantic reconciliation**.

## 1. Scope & The Computational vs. Inferential Boundary

1. **When to Use (Lifecycle Token Economics)**:
   - **Good fit**: Low-frequency triggers (several to dozens per day), \(2^N\) open-ended real-world states, cross-repository reasoning, and code changes in maintainer or small-team workflows (PR unblocking, issue/discussion triage, build watches, worktree cleanup). Eliminates the **State-Machine Premium** (tens of thousands of lines of brittle state glue and millions of build/maintenance tokens).
   - **Poor fit (keep deterministic state machines or durable execution engines)**: High-frequency fixed-rule pipelines (`>10k/day`), sub-100ms latency paths, irreversible financial/order sagas lacking external ground truth, or multi-tenant RBAC backends.
2. **Draw a Crisp Line Between Code and Prompt**:
   - **Keep strictly in deterministic code (well-tested)**: 0-token narrow-gate filtering, watermark deduplication, owner-already-replied auto-clearing, debouncing, `--action-id` idempotency locks, isolated git worktree creation & safe GC, daily token budgets/cooldowns, stateless triage UI projection, and `failClosed` guardrail hooks.
   - **Delegate to `SKILL.md` + runtime reconciliation (never hardcode)**: Deciding whether to reuse an existing cross-day PR branch or cut a fresh branch, correlating follow-up comments with prior commits, diagnosing root causes, drafting human-facing replies, and skipping non-blocking review chatter.
   - **Isolate control state from shared repositories**: Store all external snapshots, ledgers, locks, and headless runner workspaces in a private directory outside shared git repos (e.g., `~/.local/state/<tool>/`, mode `0700`/`0600`).

## 2. Five-Layer Architecture Contract

Read [architecture-templates.md](references/architecture-templates.md) when implementing directory layouts, `stickyRefs` ledger folding, streaming headless invocations, or Cursor/Claude `failClosed` hooks.

### Layer 1: 0-Token Computational Narrow Gate
- **Strict hard-signal allowlist**: Never use an LLM as an expensive `if` filter over raw discussion feeds or local session logs (the **Inferential Routing Tax**). Wake the model **only** when deterministic code confirms one of four conditions:
  1. An issue or discussion explicitly assigns, `@mentions`, or replies to the maintainer, **and** the maintainer has not posted a newer reply by the end of the debounce window;
  2. An active PR owned by the maintainer has an objective hard blocker (merge conflict, failing CI check, or an unanswered substantive review thread);
  3. An explicit `Watch` rule detects a target pipeline/preview fingerprint change;
  4. The maintainer manually dispatches an item from the local triage queue.
- **Symmetric cross-platform noise suppression**:
  - **Issues & discussions**: Drop bot notifications, emoji-only reactions, and bare `"+1 / thanks / resolved"` acks; **auto-clear pending batches at 0 tokens if the maintainer already replied in the web UI during the debounce window**.
  - **Pull requests**: Filter out pure `"Approved / LGTM / +1"` threads so a heavy coding agent is never woken up just to observe an approval.

### Layer 2: Context Delivery — Push Pre-hydration vs. Pull `DATA.md`
Choose one delivery contract per consumer mode to avoid stale documentation debt:
- **Unattended headless runs (Default — Push / Pre-hydration)**: Have the host deterministically assemble a compact JSON delta (`pending_events` + last ~25 messages of referenced threads + `active_matters` + `live_worktrees`) and inject it directly into the prompt. Do not force unused `DATA.md` files into headless state directories.
- **Interactive ad-hoc exploration (Pull mode)**: Only when humans/agents interactively query snapshots, place a concise `<80`-line `data/<source>/DATA.md` documenting Schema, Refresh command, and low-cost `rg`/`jq` slice queries (never `cat` full history archives).

### Layer 3: Idempotent Atomic CLIs
Expose deterministic mechanical mutations as thin CLI subcommands:
- **Mandatory `--action-id <key>` idempotency lock**: Any command with external side effects (posting a PR review comment, sending a desktop alert, triggering a build) must check `ledger/actions.jsonl` under a file lock before executing, then atomically append its receipt.
- **Keep destructive safety checks in code**: Before `git worktree remove`, deterministically verify clean working tree, zero unpushed commits, no open PR on the branch, and zero open file descriptors (`lsof`) — never pass `--force`.

### Layer 4: Concise Intent `SKILL.md` & Append-Only Situational Ledger
- **Keep actor `SKILL.md` concise (`<160` lines)**: State desired outcomes, available atomic CLIs, judgment principles, and hard boundaries. Avoid procedural `if-else` trees or rigid branch-naming formulas.
- **Replace monolithic `state.json` with `ledger/actions.jsonl`**: Restrict `action` to minimal container lifecycle verbs (`observed`, `triaged`, `dispatched`, `updated`, `deferred`, `muted`, `snoozed`, `closed`) and record all open-world nuance, evidence, and blockers in freeform `note`.
- **Enforce three ledger invariants**:
  1. **`stickyRefs` fold protection**: When folding `actions.jsonl` into read-only `active-matters.json`, preserve persistent keys (`watch_condition`, `advise_only`, `thread_ids`, `pipeline_id`) when subsequent `updated` rows omit unchanged `refs`;
  2. **Single authoritative writer**: Ensure UI dispatch buttons and worker subprocesses share one `--action-id` (or designate a single writer) to prevent duplicate back-to-back `dispatched` rows;
  3. **Crash & timeout self-healing**: On `SIGTERM` timeout or error, append `action: "deferred"`. On the next wake after cooldown, the fresh actor inspects live Git/PR/preview ground truth first, reuses completed commits/deployments, and finishes remaining work without complex rollback machinery.

### Layer 5: Single-Hop Execution, Streaming Telemetry & `failClosed` Hooks
- **Eliminate two-hop `Pure Reducer -> Actor` routing**: Schedule `launchd` / `systemd --user` to run the 0-token gate first; when actionable work exists, acquire a non-blocking OS lock (`lockf -s -t 0` / `flock -n`) and invoke a **single-hop actor** (`claude -p`, `agent -p`, or `codex exec`) directly.
- **Stream events to disk (`stream-json` / NDJSON)**: Never rely on buffered exit-only JSON output for 10–20 minute tasks; stream progress incrementally so hard timeouts preserve full diagnostic traces and token telemetry.
- **Break the Prompt-Injection Lethal Trifecta with `failClosed` hooks**: Treat all external issues, PR comments, and logs as untrusted data. Mount native pre-tool hooks in an isolated `runner-workspace` (Claude Code `PreToolUse` exit code `2`; Cursor `.cursor/hooks.json` with `failClosed: true`) to physically block: raw external comments/webhooks bypassing atomic CLIs, `git push --force`, pushes to protected branches (`main`/`master`/`release/*`), auto-merging/approving PRs, and edits to `.cursor/`, `.claude/`, `.codex/`, or `.git/hooks/`.
- **Optional Stateless Triage Queue**: Serve a thin `127.0.0.1` UI that projects `active-matters.json` + `reply_draft` cards and forwards human confirmations to atomic CLIs, with zero in-memory polling state.

## 3. Refactoring & Verification Workflow

When migrating an existing daemon or state-machine workflow, consult [migration-checklist.md](references/migration-checklist.md) and execute:

1. **Classify modules (Delete / Harden / Rewrite)**: Delete domain FSMs, regex intent classifiers, and `state.json` mergers; harden 0-token gates, idempotency locks, budgets, and safe GC; rewrite open-world routing into `<160`-line `SKILL.md`.
2. **Isolate state & choose delivery mode**: Provision `~/.local/state/<tool>/` (`0700`) and wire Push Pre-hydration (headless) or Pull `DATA.md` (interactive).
3. **Wire atomic CLIs, streaming runner & `failClosed` hooks**: Add `sync`, `record --action-id`, `wake`, `gc-worktrees`, and native guardrail hooks.
4. **Run static contract audit & 4-point live verification**:
   ```bash
   python3 scripts/audit_workspace.py --mode push --require-guard <control-plane-dir> <state-dir>
   ```
   Verify: (1) **0 LLM calls** on idle ticks, `"+1"` acks, and pure `Approved` reviews; (2) cross-day follow-ups reuse existing open PR branches; (3) replayed `--action-id` calls are idempotently skipped; (4) `SIGTERM` -> `deferred` runs self-heal against live Git/PR state on the next wake.
