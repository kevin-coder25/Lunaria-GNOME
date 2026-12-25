#!/usr/bin/env bash
# Runs the calendar widget tests in a private headless compositor, so nothing
# appears on (or touches) the current desktop session. Needs mutter.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
export GTK_A11Y=none PYTHONDONTWRITEBYTECODE=1
exec dbus-run-session -- mutter --headless --wayland --no-x11 \
  --virtual-monitor 1920x1080 --wayland-display="lunaria-test-$$" \
  -- python3 -W ignore::DeprecationWarning -m unittest -v test_calendar_widget "$@"
