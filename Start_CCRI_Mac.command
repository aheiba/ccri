#!/bin/bash
# Open CCRI Lab on macOS.
#
# The project needs Python 3.11-3.13; this Mac ships 3.9, so the launcher looks
# for a portable 3.12 first and falls back to any suitable interpreter on PATH.
set -u
cd "$(dirname "$0")" || exit 1

find_python() {
  for candidate in \
      "../.runtime/python/bin/python3" \
      "$HOME/.runtime/python/bin/python3" \
      "$HOME/.local/python/bin/python3" \
      "$(command -v python3.12 2>/dev/null)" \
      "$(command -v python3.13 2>/dev/null)" \
      "$(command -v python3.11 2>/dev/null)"
  do
    [ -n "$candidate" ] || continue
    [ -x "$candidate" ] || continue
    if "$candidate" -c 'import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,13) else 1)' 2>/dev/null; then
      echo "$candidate"
      return 0
    fi
  done
  return 1
}

PY=$(find_python)
if [ -z "$PY" ]; then
  echo "No suitable Python found. CCRI needs Python 3.11-3.13."
  echo
  echo "Install one from https://www.python.org/downloads/ and run this file again,"
  echo "or restore the portable runtime this project was set up with."
  read -r -p "Press Enter to close..." _
  exit 1
fi

if ! "$PY" -c 'import numpy, sklearn, pandas, matplotlib' 2>/dev/null; then
  echo "Dependencies are missing for $("$PY" -V 2>&1)."
  echo "Install them once with:"
  echo "  $PY -m pip install -r requirements.txt"
  read -r -p "Press Enter to close..." _
  exit 1
fi

export PYTHONPATH="$PWD/src:${PYTHONPATH:-}"
export MPLCONFIGDIR="${MPLCONFIGDIR:-$HOME/.cache/ccri-matplotlib}"
mkdir -p "$MPLCONFIGDIR" 2>/dev/null

echo "Using $("$PY" -V 2>&1)"
echo "Opening CCRI Lab in your browser."
echo "Close this window, or press Ctrl-C, to stop it."
echo
exec "$PY" scripts/gui.py "$@"
