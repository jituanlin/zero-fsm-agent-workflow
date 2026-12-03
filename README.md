# zero-fsm-agent-workflow

[![CI](https://github.com/jituanlin/zero-fsm-agent-workflow/actions/workflows/ci.yml/badge.svg)](https://github.com/jituanlin/zero-fsm-agent-workflow/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent_Skills-Compatible-0f172a)](https://agentskills.io)

**English** | [简体中文](README.zh-CN.md)

> **Computational controls at the perimeter, semantic reconciliation at the core.**  
> An architectural Agent Skill, zero-dependency static workspace auditor, and fail-closed guardrail reference for building event-driven Coding Agent workflows without brittle domain state machines.

![Zero-FSM Architecture](assets/architecture.svg)

---

## The Architectural Trade-Off

When moving Coding Agents from interactive chat sessions into continuous engineering workflows — triaging repository issues and discussions, unblocking pull requests, watching deploy pipelines, or pruning merged git worktrees — teams commonly oscillate between two costly extremes:

1. **The State-Machine Premium (*Ahead-of-Time Enumeration*)**: Encoding domain workflows as sprawling finite state machines (`pending_triage -> reproducing -> awaiting_review -> ...`), branch-naming formulas, and monolithic `state.json` mergers. Every unanticipated real-world nuance (such as a reporter posting follow-up reproduction parameters the day after a fix PR was already opened) breaks rigid transition rules and demands ongoing glue-code maintenance.
2. **The Inferential Routing Tax (*Unfiltered LLM Polling*)**: Stripping out deterministic gates and feeding raw event streams into a lightweight classifier LLM (`Pure Reducer -> Actor`). In production telemetry across multi-source developer streams, **up to 98%+ of model invocations burn tokens merely deciding "no code change needed"**, while weak-signal noise occasionally hallucinates spurious tasks.

**Zero-FSM** occupies the disciplined middle ground between computational and inferential controls:

| Dimension | Heavy Domain FSM | Two-Hop LLM Router (`Reducer -> Actor`) | Durable Replay Engine (`Temporal` / `Restate`) | **Zero-FSM Narrow-Gate** |
| :--- | :--- | :--- | :--- | :--- |
| **Idle & Noise Cost** | 0 LLM tokens | High (**95%+ wasted wakes**) | Low–Medium | **0 LLM tokens** |
| **Edge-Case Adaptability** | Brittle (compile-time enum) | High, but prone to over-triggering | Medium (requires deterministic replay versioning) | **High (JIT reconciliation against live Git/PR state)** |
| **Control-Plane Code Footprint** | 10k+ LOC + state merger tests | Medium | Medium + external runtime infra | **Compact deterministic gates + `<160`-line `SKILL.md`** |
| **Crash / Timeout Recovery** | Custom state rollback logic | Ad-hoc | Deterministic event-log replay | **`deferred` receipt + next-wake ground-truth check** |
| **Best Fit** | `>10k/day` fixed-rule or `<100ms` SLA paths | Exploratory prototypes | Multi-week financial/order sagas | **Maintainer & small-team R&D automation** |

---

## Core Design Principles

1. **0-Token Computational Narrow Gate**: Deterministic sync scripts filter out bot chatter, `"+1 / thanks"` acks, threads already answered by the maintainer, and pure `"Approved / LGTM"` PR reviews. Models wake **only** on high-certainty hard signals.
2. **Push Pre-hydration over Stale Docs**: For unattended runs, the host deterministically assembles a compact delta slice (`pending_events` + rolling thread context + `active_matters` + `live_worktrees`) directly into the single-hop prompt — eliminating cold-start file discovery and stale `DATA.md` drift.
3. **Append-Only Situational Ledger (`actions.jsonl`)**: Domain workflow enums are replaced by minimal container lifecycle verbs (`dispatched`, `updated`, `deferred`, `snoozed`, `closed`) plus a freeform `note`. Because Git branches, commits, PRs, and preview deployments already live in authoritative external systems, a timed-out (`SIGTERM`) run simply records `deferred` and reconciles against live ground truth on the next wake.
4. **Fail-Closed Computational Sensors**: Untrusted issue bodies and PR comments never share an unguarded boundary with repository credentials. Native pre-tool hooks (`PreToolUse` / `hooks.json` with exit code `2`) physically block force-pushes, protected-branch pushes, auto-merges, config tampering, and raw external comments bypassing `--action-id` idempotent CLIs.

---

## When *Not* to Use Zero-FSM

Zero-FSM is a targeted architectural pattern, not a universal silver bullet:

- **High-Throughput or Sub-100ms Pipelines**: Cold-starting a Coding Agent incurs seconds of latency and thousands of base context tokens. Keep deterministic code state machines for high-frequency fixed rules.
- **Irreversible External Commitments Without Ground Truth**: Self-healing via `deferred` works in software engineering because Git and forge APIs expose inspectable, idempotent state. Use durable execution engines with explicit Saga compensations for billing, inventory, or legacy systems lacking state inspection.
- **Multi-Tenant Shared Backends**: Flat `.jsonl` ledgers excel for single-maintainer consoles or high-trust small teams (stored in private `0700` host directories outside shared repos), not multi-tenant RBAC services.

---

## Installation

### Option 1: via `skills` CLI

```bash
npx skills add jituanlin/zero-fsm-agent-workflow
```

### Option 2: Direct Symlink / Copy

```bash
git clone https://github.com/jituanlin/zero-fsm-agent-workflow.git

# Cursor / Codex / shared ~/.agents directory
mkdir -p ~/.agents/skills
ln -s "$(pwd)/zero-fsm-agent-workflow/skills/zero-fsm-agent-workflow" ~/.agents/skills/zero-fsm-agent-workflow

# Claude Code
mkdir -p ~/.claude/skills
ln -s "$(pwd)/zero-fsm-agent-workflow/skills/zero-fsm-agent-workflow" ~/.claude/skills/zero-fsm-agent-workflow
```

---

## Repository Contents

```text
.
├── skills/
│   └── zero-fsm-agent-workflow/
│       ├── SKILL.md                             # Concise 5-layer architectural skill (<140 lines)
│       ├── references/
│       │   ├── architecture-templates.md        # State isolation, Pre-hydration JSON, stickyRefs fold, Cursor & Claude hooks
│       │   └── migration-checklist.md           # Delete / Harden / Rewrite refactoring matrix & 6-point acceptance suite
│       └── scripts/
│           ├── audit_workspace.py               # Zero-dependency Python 3 workspace & contract auditor
│           └── test_audit_workspace.py          # Unit tests for Push/Pull auditing & ledger hygiene
└── examples/
    └── minimal-control-plane/                   # Minimal reference control plane & fail-closed guardrail hook
        ├── wake.sh                              # 0-token gate + non-blocking lockf/flock single-hop wrapper
        ├── runner-guard/
        │   ├── hooks.json                       # Cursor failClosed hook configuration
        │   ├── guard-hook.mjs                   # Deterministic PreToolUse / Shell / MCP blocker (exit code 2)
        │   └── guard-hook.test.mjs              # Prompt-injection red-team test suite (node --test)
        ├── skills/single-hop-actor/SKILL.md     # Concise outcome-oriented actor protocol
        └── state-example/ledger/actions.jsonl   # Sample append-only ledger (timeout -> deferred -> live reconciliation)
```

---

## Static Workspace Auditor & Guardrail Verification

Run the zero-dependency Python 3 auditor and Node.js guardrail red-team tests locally:

```bash
# 1. Audit a Push / Pre-hydration control plane and state directory
python3 skills/zero-fsm-agent-workflow/scripts/audit_workspace.py \
  --mode push --require-guard \
  examples/minimal-control-plane \
  examples/minimal-control-plane/state-example

# 2. Audit an interactive Pull-mode workspace requiring per-source DATA.md contracts
python3 skills/zero-fsm-agent-workflow/scripts/audit_workspace.py \
  --mode pull /path/to/control-plane /path/to/state-dir

# 3. Run unit & prompt-injection red-team test suites
python3 -m unittest discover -s skills/zero-fsm-agent-workflow/scripts -p "test_*.py" -v
node --test examples/minimal-control-plane/runner-guard/guard-hook.test.mjs
```

The auditor deterministically catches:
- Re-introduction of monolithic `state.json` files (`[monolith-state-json]`);
- Invalid JSONL rows, ad-hoc domain state enums, or missing freeform `note` fields (`[unknown-action]`, `[missing-freeform-note]`);
- Dual-writer duplicate `dispatched` bugs and orphaned stuck runs (`[duplicate-dispatch]`, `[orphan-dispatch]`);
- Stale backticked path references in `SKILL.md` / `DATA.md` and procedural skill bloat (`[stale-path-ref]`, `[bloated-skill]`);
- Missing `failClosed` guardrail hooks (`[missing-guardrail]`).

---

## Further Reading & Prior Art

- **Architectural Essay**: *[Event-Driven Coding Agents: From Finite State Machines to Runtime Semantic Reconciliation](https://jituanlin.github.io/blog/zero-fsm-agent-workflow/)* — Full three-generation architecture evolution, production telemetry, and failure recovery walkthrough behind this skill.
- Birgitta Böckeler, *[Harness engineering for coding agent users](https://martinfowler.com/articles/harness-engineering.html)*, martinfowler.com, 2026 — Computational vs. Inferential controls and Guides vs. Sensors.
- Stripe Engineering, *[Minions: Stripe's one-shot, end-to-end coding agents](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents)* — Deterministic context pre-hydration for unattended coding agents.
- Kiran Prakash, *[Long-horizon agents and durable execution](https://martinfowler.com/articles/durable-execution-agents.html)*, martinfowler.com, 2026 — Durable execution trade-offs in long-running workflows.
- Simon Willison, *[The Lethal Trifecta for AI Agents](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/)* — Isolating untrusted inputs, private credentials, and external exfiltration/publication channels.
- Empirical studies on instruction conciseness and context competition: *Evaluating AGENTS.md* (`arXiv:2602.11988`), *SWE-Skills-Bench* (`arXiv:2603.15401`), *Agent Skills Can Be Harmful* (`arXiv:2608.11888`), *Length Is Cheap, Competition Is Not* (`arXiv:2611.04169`), and *When Instruction Files Go Stale* (`arXiv:2611.09802`).

---

## License

Released under the [MIT License](LICENSE).
