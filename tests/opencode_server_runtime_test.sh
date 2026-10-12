#!/usr/bin/env bash
# Maintained opt-in host evidence entrypoint. See docs/opencode-v2-qualification.md
# for explicit bundle/data roots, staging and exit codes. Never defaults to live
# HOME, checkout outputs, unauthenticated HTTP, or numeric-PID cleanup.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
exec python3 "$(dirname "$(realpath "$0")")/opencode_runtime/run.py" "$@"
