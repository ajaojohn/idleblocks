#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
uv tool install --editable .
idleblocks install
echo "Installed. In an agent chat, send: /idleblocks on"
