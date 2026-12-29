#!/bin/sh
# Run the checkout without changing the caller's working directory.
set -eu
root=$(CDPATH= cd -P "$(dirname "$0")" && pwd)
if [ -x "$root/.venv/bin/python" ]; then
    python="$root/.venv/bin/python"
else
    python=python3
fi
if ! "$python" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
    echo "Filegnos needs Python 3.11 or later. See README.md for setup." >&2
    exit 2
fi
export PYTHONPATH="$root${PYTHONPATH:+:$PYTHONPATH}"
exec "$python" -P -m filegnos.launcher "$@"
