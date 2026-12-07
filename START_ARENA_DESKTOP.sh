#!/usr/bin/env bash
# Launches Arena Desktop on Linux. Linux counterpart of START_ARENA_DESKTOP.bat.
set -u

cd "$(dirname "$(readlink -f "$0")")" || exit 1

export PYTHONUTF8=1
export PYWEBVIEW_GUI="${PYWEBVIEW_GUI:-gtk}"
export PYSTRAY_BACKEND="${PYSTRAY_BACKEND:-appindicator}"

VENV=".venv"
VENV_PY="$VENV/bin/python"
MARKER="$VENV/.deps-installed"

pause() {
    # Keep the terminal open on errors when launched from a file manager or desktop entry.
    if [ -t 0 ]; then
        read -rp "Press Enter to close..." _
    fi
}

setup_error() {
    echo "Setup failed. Check your internet connection and the error above." >&2
    echo "You can delete the incomplete .venv folder and run this launcher again." >&2
    pause
    exit 1
}

# First launch: create the virtual environment.
if [ ! -x "$VENV_PY" ]; then
    if ! command -v python3 >/dev/null 2>&1; then
        echo "Python 3 was not found. Install it (sudo pacman -S python) and try again." >&2
        pause
        exit 1
    fi
    if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
        echo "Python 3.11 or newer is required." >&2
        pause
        exit 1
    fi
    echo "First launch: creating a virtual environment and installing dependencies."
    echo "This needs internet access."
    python3 -m venv --system-site-packages "$VENV" || setup_error
fi

# Install dependencies on first launch, and again whenever requirements.txt changes.
if [ ! -f "$MARKER" ] || [ requirements.txt -nt "$MARKER" ]; then
    echo "Installing dependencies from requirements.txt..."
    "$VENV_PY" -m pip install -r requirements.txt || setup_error
    touch "$MARKER"
fi

# Warn (don't stop) if the Qt WebEngine backend for pywebview is missing.
if [ "$PYWEBVIEW_GUI" = "qt" ] && ! "$VENV_PY" -c "import PyQt6.QtWebEngineWidgets" >/dev/null 2>&1; then
    echo "Warning: PyQt6 WebEngine is missing. Install it with:" >&2
    echo "  $VENV_PY -m pip install pyqt6 pyqt6-webengine" >&2
fi

echo "Starting Arena Desktop..."
"$VENV_PY" -m arena.desktop "$@"
status=$?

if [ "$status" -ne 0 ]; then
    echo >&2
    echo "Application exited with an error (code $status). Check the message above and desktop.log." >&2
    pause
fi
exit "$status"
