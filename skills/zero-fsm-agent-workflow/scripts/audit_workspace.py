#!/usr/bin/env python3
"""Deterministic workspace & contract auditor for zero-fsm-agent-workflow.

Audits control-plane and isolated state directories with zero external dependencies:
1. Anti-regression: rejects monolithic `state.json` reappearing at state root.
2. JSONL integrity: validates every `.jsonl` file under `data/` and `ledger/` has
   non-blank JSON objects, valid lifecycle actions, and freeform `note` strings.
3. Ledger operational hygiene: warns on duplicate back-to-back `dispatched` rows
   (dual-writer bug) and stale orphaned `dispatched` matters (>2h without follow-up).
4. Contract & documentation debt:
   - `--mode push` (default for headless Pre-hydration): `DATA.md` is optional,
     but any existing `DATA.md` is still validated for stale dead path references.
   - `--mode pull`: requires `DATA.md` (Schema / Refresh / Low-cost Query) in every
     `data/<source>/` directory.
   - Checks relative path references in all existing `DATA.md` and `skills/*/SKILL.md`.
5. Skill & guardrail hygiene: warns on bloated `SKILL.md` (>220 lines, excessive
   procedure risk) and missing `failClosed` guardrail hooks on control planes.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import re
import sys
from pathlib import Path

VALID_ACTIONS = {
    "observed",
    "triaged",
    "dispatched",
    "updated",
    "deferred",
    "muted",
    "snoozed",
    "closed",
}

REQUIRED_DATA_SECTIONS = (
    re.compile(r"^##\s+.*(?:数据|字段|Schema|Files)", re.IGNORECASE | re.MULTILINE),
    re.compile(r"^##\s+.*(?:刷新|获取|同步|Refresh|Fetch)", re.IGNORECASE | re.MULTILINE),
    re.compile(r"^##\s+.*(?:读取|检索|查询|Query|Read|Slice)", re.IGNORECASE | re.MULTILINE),
)

BACKTICK_REL_PATH_RE = re.compile(
    r"`((?:\./|\.\./|data/|ledger/|collectors/|scripts/|bin/|references/|runner-guard/|skills/)[A-Za-z0-9_./-]+)`"
)

SKILL_LINE_WARN = 220
DATA_MD_LINE_WARN = 120
DUPLICATE_DISPATCH_WINDOW_SEC = 5
ORPHAN_DISPATCH_HOURS = 2


def _parse_iso_ts(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    val = raw.strip()
    if val.endswith("Z"):
        val = val[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(val)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def audit_data_dirs(root: Path, mode: str, errors: list[str], warnings: list[str]) -> int:
    data_root = root / "data"
    if not data_root.is_dir():
        return 0

    checked = 0
    for sub in sorted(p for p in data_root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        checked += 1
        data_md = sub / "DATA.md"
        if not data_md.is_file():
            if mode == "pull":
                errors.append(f"[missing-contract] {sub.relative_to(root)}/DATA.md not found (required in pull mode)")
            continue
        text = data_md.read_text(encoding="utf-8", errors="replace")
        for idx, pattern in enumerate(REQUIRED_DATA_SECTIONS, 1):
            if not pattern.search(text):
                errors.append(
                    f"[incomplete-contract] {data_md.relative_to(root)} missing required section #{idx} "
                    "(Schema / Refresh / Low-cost Query)"
                )
        line_count = len(text.splitlines())
        if line_count > DATA_MD_LINE_WARN:
            warnings.append(
                f"[bloated-contract] {data_md.relative_to(root)} has {line_count} lines (recommended <= 80)"
            )
    return checked


def audit_jsonl_files(root: Path, errors: list[str], warnings: list[str], now: datetime | None = None) -> int:
    count = 0
    ref_now = now or datetime.now(timezone.utc)
    for folder_name in ("data", "ledger"):
        base = root / folder_name
        if not base.is_dir():
            continue
        for jsonl_path in sorted(base.rglob("*.jsonl")):
            count += 1
            is_actions = jsonl_path.name == "actions.jsonl"
            parsed_actions: list[tuple[int, dict]] = []
            for lineno, raw_line in enumerate(
                jsonl_path.read_text(encoding="utf-8", errors="replace").splitlines(), 1
            ):
                if not raw_line.strip():
                    errors.append(f"[blank-jsonl-line] {jsonl_path.relative_to(root)}:{lineno}")
                    continue
                try:
                    obj = json.loads(raw_line)
                except json.JSONDecodeError as exc:
                    errors.append(f"[invalid-jsonl] {jsonl_path.relative_to(root)}:{lineno}: {exc}")
                    continue
                if not isinstance(obj, dict):
                    errors.append(f"[non-object-jsonl] {jsonl_path.relative_to(root)}:{lineno}")
                    continue
                if is_actions:
                    parsed_actions.append((lineno, obj))
                    for key in ("ts", "action"):
                        if not isinstance(obj.get(key), str) or not obj[key].strip():
                            errors.append(
                                f"[invalid-action-row] {jsonl_path.relative_to(root)}:{lineno} missing '{key}'"
                            )
                    action = obj.get("action")
                    if isinstance(action, str) and action.strip() and action not in VALID_ACTIONS:
                        errors.append(
                            f"[unknown-action] {jsonl_path.relative_to(root)}:{lineno} invalid action '{action}'"
                        )
                    if action not in ("closed", "muted") and (
                        not isinstance(obj.get("note"), str) or not obj["note"].strip()
                    ):
                        errors.append(
                            f"[missing-freeform-note] {jsonl_path.relative_to(root)}:{lineno} "
                            "active action row should include non-empty string 'note'"
                        )

            if is_actions and parsed_actions:
                _audit_action_hygiene(jsonl_path.relative_to(root), parsed_actions, warnings, ref_now)
    return count


def _audit_action_hygiene(
    rel_path: Path,
    rows: list[tuple[int, dict]],
    warnings: list[str],
    ref_now: datetime,
) -> None:
    last_by_matter: dict[str, tuple[int, dict, datetime | None]] = {}
    for lineno, obj in rows:
        matter = str(obj.get("matter") or "").strip()
        if not matter:
            continue
        ts = _parse_iso_ts(obj.get("ts"))
        prev = last_by_matter.get(matter)
        if prev and obj.get("action") == "dispatched" and prev[1].get("action") == "dispatched":
            prev_ts = prev[2]
            if ts and prev_ts and abs((ts - prev_ts).total_seconds()) <= DUPLICATE_DISPATCH_WINDOW_SEC:
                same_or_empty_aid = (not obj.get("action_id") and not prev[1].get("action_id")) or (
                    obj.get("action_id") == prev[1].get("action_id")
                )
                if same_or_empty_aid:
                    warnings.append(
                        f"[duplicate-dispatch] {rel_path}:{lineno} repeats 'dispatched' for matter '{matter}' "
                        f"within {DUPLICATE_DISPATCH_WINDOW_SEC}s of line {prev[0]} (use a single writer or shared --action-id)"
                    )
        last_by_matter[matter] = (lineno, obj, ts)

    for matter, (lineno, obj, ts) in sorted(last_by_matter.items()):
        if obj.get("action") == "dispatched" and ts is not None:
            age_hours = (ref_now - ts).total_seconds() / 3600.0
            if age_hours > ORPHAN_DISPATCH_HOURS:
                warnings.append(
                    f"[orphan-dispatch] {rel_path}:{lineno} matter '{matter}' stuck in 'dispatched' "
                    f"for {age_hours:.1f}h without updated/closed/deferred follow-up"
                )


def audit_referenced_paths_and_skills(
    root: Path,
    errors: list[str],
    warnings: list[str],
    extra_roots: list[Path] | None = None,
) -> int:
    md_files: list[Path] = []
    for pattern in (
        "data/*/DATA.md",
        "data-contracts/*.md",
        "skills/*/SKILL.md",
        ".cursor/skills/*/SKILL.md",
        ".claude/skills/*/SKILL.md",
    ):
        md_files.extend(sorted(root.glob(pattern)))

    search_roots = [root, *(extra_roots or [])]
    checked_refs = 0
    for md_path in md_files:
        text = md_path.read_text(encoding="utf-8", errors="replace")
        if md_path.name == "SKILL.md":
            line_count = len(text.splitlines())
            if line_count > SKILL_LINE_WARN:
                warnings.append(
                    f"[bloated-skill] {md_path.relative_to(root)} has {line_count} lines "
                    f"(recommended <= 160 to avoid excessive procedure)"
                )
        for match in BACKTICK_REL_PATH_RE.finditer(text):
            rel = match.group(1)
            if "*" in rel or "<" in rel or ">" in rel or "YYYY" in rel:
                continue
            checked_refs += 1
            candidates = [(md_path.parent / rel).resolve(), *((r / rel).resolve() for r in search_roots)]
            if not any(c.exists() for c in candidates):
                errors.append(
                    f"[stale-path-ref] {md_path.relative_to(root)} references missing path '{rel}'"
                )
    return checked_refs


def audit_anti_regression_and_guards(
    root: Path,
    errors: list[str],
    warnings: list[str],
    all_roots: list[Path],
    require_guard: bool = False,
) -> None:
    monolith = root / "state.json"
    if monolith.is_file():
        errors.append(
            f"[monolith-state-json] {monolith} exists ({monolith.stat().st_size} bytes); "
            "replace with data/<source>/ + ledger/actions.jsonl"
        )

    has_skills_or_runner = (root / "skills").is_dir() or (root / "runner-workspace").is_dir()
    if has_skills_or_runner:
        guard_candidates = [
            ".cursor/hooks.json",
            ".claude/settings.json",
            "runner-guard/hooks.json",
            "runner-guard/guard-hook.mjs",
            "runner-guard/guard-hook.py",
            "runner-workspace/.cursor/hooks.json",
            "runner-workspace/.claude/settings.json",
        ]
        found_guard = any((r / rel).is_file() for r in all_roots for rel in guard_candidates)
        if not found_guard:
            msg = (
                f"[missing-guardrail] no failClosed hook config found across audited roots "
                f"(expected e.g. runner-guard/hooks.json, .cursor/hooks.json, or .claude/settings.json)"
            )
            if require_guard:
                errors.append(msg)
            else:
                warnings.append(msg)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit a zero-fsm-agent-workflow control-plane or isolated state directory."
    )
    parser.add_argument(
        "roots",
        nargs="+",
        help="One or more control-plane or isolated state directories to inspect",
    )
    parser.add_argument(
        "--mode",
        choices=("push", "pull"),
        default="push",
        help="push (default): headless Pre-hydration mode (DATA.md optional but checked if present); "
        "pull: interactive query mode (requires DATA.md in every data/<source>/ dir)",
    )
    parser.add_argument(
        "--require-guard",
        action="store_true",
        help="Treat missing failClosed guardrail hook configuration as an error instead of a warning",
    )
    args = parser.parse_args(argv)

    resolved_roots = [Path(raw).expanduser().resolve() for raw in args.roots]
    all_errors: list[str] = []
    all_warnings: list[str] = []
    summary: list[dict[str, object]] = []

    for root in resolved_roots:
        if not root.is_dir():
            all_errors.append(f"[missing-root] {root} is not a directory")
            continue
        errors: list[str] = []
        warnings: list[str] = []
        data_sources = audit_data_dirs(root, args.mode, errors, warnings)
        jsonl_files = audit_jsonl_files(root, errors, warnings)
        checked_refs = audit_referenced_paths_and_skills(
            root, errors, warnings, extra_roots=[r for r in resolved_roots if r != root]
        )
        audit_anti_regression_and_guards(
            root, errors, warnings, all_roots=resolved_roots, require_guard=args.require_guard
        )
        all_errors.extend(errors)
        all_warnings.extend(warnings)
        summary.append(
            {
                "root": str(root),
                "mode": args.mode,
                "data_sources_checked": data_sources,
                "jsonl_files_checked": jsonl_files,
                "path_refs_checked": checked_refs,
                "error_count": len(errors),
                "warning_count": len(warnings),
            }
        )

    report = {
        "ok": len(all_errors) == 0,
        "mode": args.mode,
        "summary": summary,
        "errors": all_errors,
        "warnings": all_warnings,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not all_errors else 1


if __name__ == "__main__":
    sys.exit(main())
