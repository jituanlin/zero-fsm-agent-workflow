#!/bin/sh
set -eu
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
STATE_DIR="${STEWARD_STATE_DIR:-${HOME}/.local/state/steward}"
mkdir -p "${STATE_DIR}/locks"

# 1. 0-Token narrow-gate sync (exit cleanly with 0 LLM calls if nothing actionable)
if ! "${SCRIPT_DIR}/steward" sync --all --quiet-if-unchanged; then
  exit 0
fi

# 2. Non-blocking OS file lock to serialize single-hop headless wakes
if command -v lockf >/dev/null 2>&1; then
  exec lockf -s -t 0 "${STATE_DIR}/locks/wake.lock" "${SCRIPT_DIR}/steward" wake
else
  exec flock -n "${STATE_DIR}/locks/wake.lock" "${SCRIPT_DIR}/steward" wake
fi
