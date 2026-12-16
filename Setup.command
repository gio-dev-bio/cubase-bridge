#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
python3.12 -m venv .venv
.venv/bin/python -m pip install mcp==1.30.0 python-rtmidi==1.5.8
echo "Bridge pronto. Avvia Monitor.command."
