#!/usr/bin/env python3
"""Unit tests for zero-fsm-agent-workflow audit_workspace.py."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import audit_workspace as aw  # noqa: E402


class AuditWorkspaceTest(unittest.TestCase):
    def _run_cli(self, *args: str) -> tuple[int, dict]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = aw.main(list(args))
        return rc, json.loads(buf.getvalue())

    def test_push_mode_passes_without_data_md_when_guard_and_ledger_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data/threads").mkdir(parents=True)
            (root / "data/threads/pending-batch.jsonl").write_text(
                '{"event_id":"e1","text":"@owner check pr"}\n', encoding="utf-8"
            )
            (root / "ledger").mkdir(parents=True)
            (root / "ledger/actions.jsonl").write_text(
                '{"ts":"2026-12-03T10:00:00+08:00","matter":"pr-42","action":"updated","note":"Checked PR #42"}\n',
                encoding="utf-8",
            )
            (root / "skills/single-hop-actor").mkdir(parents=True)
            (root / "skills/single-hop-actor/SKILL.md").write_text(
                "# Actor\nRun safely.\n", encoding="utf-8"
            )
            (root / "runner-guard").mkdir(parents=True)
            (root / "runner-guard/hooks.json").write_text('{"version":1}\n', encoding="utf-8")

            rc, report = self._run_cli("--mode", "push", "--require-guard", str(root))
            self.assertEqual(rc, 0)
            self.assertTrue(report["ok"])
            self.assertEqual(report["errors"], [])
            self.assertEqual(report["warnings"], [])

    def test_pull_mode_requires_data_md_and_validates_sections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data/prs").mkdir(parents=True)
            rc, report = self._run_cli("--mode", "pull", str(root))
            self.assertEqual(rc, 1)
            self.assertTrue(any("[missing-contract]" in e for e in report["errors"]))

            (root / "data/prs/DATA.md").write_text(
                "# PRs\n\n## 1. Schema\n- `my-open.json`\n\n## 2. Refresh\n`tool sync prs`\n\n## 3. Query\n`jq .`\n",
                encoding="utf-8",
            )
            rc2, report2 = self._run_cli("--mode", "pull", str(root))
            self.assertEqual(rc2, 0)
            self.assertEqual(report2["errors"], [])

    def test_detects_stale_path_refs_in_push_mode_too(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data/threads").mkdir(parents=True)
            (root / "data/threads/DATA.md").write_text(
                "# Threads\n## 1. Schema\nok\n## 2. Refresh\nRun `collectors/sync-threads.mjs`\n## 3. Query\nok\n",
                encoding="utf-8",
            )
            rc, report = self._run_cli("--mode", "push", str(root))
            self.assertEqual(rc, 1)
            self.assertTrue(any("[stale-path-ref]" in e for e in report["errors"]))

    def test_detects_monolith_state_json_and_unknown_action(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "state.json").write_text("{}\n", encoding="utf-8")
            (root / "ledger").mkdir(parents=True)
            (root / "ledger/actions.jsonl").write_text(
                '{"ts":"2026-12-03T10:00:00+08:00","matter":"m1","action":"waiting_resolve","note":"bad enum"}\n',
                encoding="utf-8",
            )
            rc, report = self._run_cli("--mode", "push", str(root))
            self.assertEqual(rc, 1)
            self.assertTrue(any("[monolith-state-json]" in e for e in report["errors"]))
            self.assertTrue(any("[unknown-action]" in e for e in report["errors"]))

    def test_warns_duplicate_dispatch_and_orphan_dispatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ledger").mkdir(parents=True)
            (root / "ledger/actions.jsonl").write_text(
                "\n".join(
                    [
                        '{"ts":"2026-12-03T08:00:00+08:00","matter":"m1","action":"dispatched","note":"ui click"}',
                        '{"ts":"2026-12-03T08:00:00+08:00","matter":"m1","action":"dispatched","note":"worker start"}',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            errors: list[str] = []
            warnings: list[str] = []
            now = datetime(2026, 12, 3, 12, 0, 0, tzinfo=timezone.utc)
            aw.audit_jsonl_files(root, errors, warnings, now=now)
            self.assertEqual(errors, [])
            self.assertTrue(any("[duplicate-dispatch]" in w for w in warnings))
            self.assertTrue(any("[orphan-dispatch]" in w for w in warnings))

    def test_warns_bloated_skill_and_missing_guardrail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "skills/big").mkdir(parents=True)
            (root / "skills/big/SKILL.md").write_text("# Big\n" + ("line\n" * 230), encoding="utf-8")
            rc, report = self._run_cli("--mode", "push", str(root))
            self.assertEqual(rc, 0)
            self.assertTrue(any("[bloated-skill]" in w for w in report["warnings"]))
            self.assertTrue(any("[missing-guardrail]" in w for w in report["warnings"]))

            rc2, report2 = self._run_cli("--mode", "push", "--require-guard", str(root))
            self.assertEqual(rc2, 1)
            self.assertTrue(any("[missing-guardrail]" in e for e in report2["errors"]))


if __name__ == "__main__":
    unittest.main()
