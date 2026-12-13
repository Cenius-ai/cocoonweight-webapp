#!/usr/bin/env bash
# CocoonWeight install: project-level dependencies only, then it EXITS.
#
# Run as an ordinary user from anywhere:  bash install.sh
# It never uses sudo, never installs system packages and never starts a server
# (CocoonWeight has no server - it is a command-line tool).
set -euo pipefail
cd "$(dirname "$0")"

PYTHON_BIN="${PYTHON:-python3}"

echo "==> checking the Python interpreter"
"$PYTHON_BIN" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else "CocoonWeight needs Python 3.9 or newer")'
"$PYTHON_BIN" --version

echo "==> upgrading pip, setuptools and wheel"
if ! "$PYTHON_BIN" -m pip install --upgrade pip setuptools wheel >/dev/null 2>&1; then
  echo "    note: could not upgrade pip/setuptools/wheel (offline?); using the installed versions"
fi

echo "==> installing project dependencies (requirements.txt)"
"$PYTHON_BIN" -m pip install -r requirements.txt

echo "==> seeding a starter store"
if [ -f cocoonweight_data.json ]; then
  echo "    cocoonweight_data.json already exists - left untouched"
else
  cp examples/sample_store.json cocoonweight_data.json
  echo "    wrote cocoonweight_data.json from examples/sample_store.json"
  echo "    (start over any time with: rm cocoonweight_data.json)"
fi

echo "==> self-check"
"$PYTHON_BIN" -c 'import cocoonweight; print("    module import ok, version", cocoonweight.VERSION)'
"$PYTHON_BIN" cocoonweight.py --version
"$PYTHON_BIN" cocoonweight.py batch list

echo
echo "Setup complete. No server to start - CocoonWeight is a command-line tool."
echo "  python3 cocoonweight.py --help"
echo "  python3 cocoonweight.py yield report --batch Spring-A"
echo "  bash demo.sh"
