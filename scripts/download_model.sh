#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Accept the previous base-pack identifier as a prefix.
if [[ "${1:-}" == tinyasr.en ]]; then shift; fi
exec uv run wispo-asr download "$@"
