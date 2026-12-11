#!/bin/sh
# Install, or with --uninstall remove, the pipeline and seat watcher LaunchAgents.
# --dry-run prints the rendered plist, the wrapper and the commands, and changes nothing.
# The lead installs after review; persistent services are not loaded by builders.
set -eu
LABEL=com.joulewise.pipeline-watch
SEAT_LABEL=com.joulewise.pipeline-seat
ITEM_LABEL=com.joulewise.pipeline-items
MODE=install
DRY=0
for arg in "$@"; do
  case "$arg" in
    --uninstall) MODE=uninstall ;;
    --dry-run) DRY=1 ;;
    *) echo "usage: $0 [--uninstall] [--dry-run]" >&2; exit 2 ;;
  esac
done
REPO=${JW_AIR_REPO:-$(cd "$(dirname "$0")/../.." && pwd -P)}
PYTHON=${JW_AIR_PYTHON:-$(command -v python3.13 || true)}
AGENTS="$HOME/Library/LaunchAgents"
PLIST="$AGENTS/$LABEL.plist"
SEAT_PLIST="$AGENTS/$SEAT_LABEL.plist"
ITEM_PLIST="$AGENTS/$ITEM_LABEL.plist"
LOG="$HOME/Library/Logs/JouleWise/pipeline-watch.log"
STATEDIR="$HOME/Library/Application Support/JouleWise/pipeline-watch"
WRAPPER="$STATEDIR/pipeline-watch-run.sh"
SEAT_PROGRAM="$STATEDIR/pipeline-seat.py"
LAUNCHCTL=${JW_LAUNCHCTL:-launchctl}
GH=${JW_GH:-gh}
DOMAIN="gui/$(id -u)"

run() {
  if [ "$DRY" = 1 ]; then echo "+ $*"; else "$@"; fi
}

if [ "$MODE" = uninstall ]; then
  for label in "$LABEL" "$SEAT_LABEL" "$ITEM_LABEL"; do
    run "$LAUNCHCTL" bootout "$DOMAIN/$label" 2>/dev/null || true
  done
  run rm -f "$PLIST" "$WRAPPER" "$SEAT_PLIST" "$ITEM_PLIST" "$SEAT_PROGRAM"
  [ "$DRY" = 1 ] || echo "uninstalled $LABEL (idempotent; state and ledger kept)"
  exit 0
fi

case "$PYTHON" in /*) ;; *) echo "python3.13 not found; set JW_AIR_PYTHON" >&2; exit 2 ;; esac
"$PYTHON" -IB -c '
from pathlib import Path
import sys, sysconfig
paths = (sys.executable, sysconfig.get_path("stdlib"), sys.argv[1])
if any(Path(p).resolve().is_relative_to("/Volumes") for p in paths):
    sys.exit("Seat watcher requires Python, its standard library and state on the internal disk.")
' "$STATEDIR"
for v in "$REPO" "$PYTHON" "$LOG" "$STATEDIR"; do
  case "$v" in *[\&\<\>\"@#\'\\]*) echo "unsupported character in path: $v" >&2; exit 2 ;; esac
done
[ -f "$REPO/scripts/pipeline_watch.py" ] || { echo "not a JouleWise checkout: $REPO" >&2; exit 2; }
render() {
  sed -e "s#@REPO@#$REPO#g" -e "s#@PYTHON@#$PYTHON#g" -e "s#@LOG@#$LOG#g" \
    -e "s#@STATEDIR@#$STATEDIR#g" "$REPO/scripts/air/$1"
}
render_poll() {
  render pipeline-local-poll.plist.template |
    sed -e "s#@LABEL@#$1#g" -e "s#@PROGRAM@#$2#g" -e "s#@MODE@#$3#g" -e "s#@INTERVAL@#$4#g"
}
RENDERED=$(render "$LABEL.plist.template")
SEAT_RENDERED=$(render_poll "$SEAT_LABEL" "$SEAT_PROGRAM" poll 60)
ITEM_RENDERED=$(render_poll "$ITEM_LABEL" "$REPO/scripts/pipeline_watch.py" items 120)
RUNNER=$(render pipeline-watch-run.sh.template)

if [ "$DRY" = 1 ]; then
  printf '%s\n' "$RENDERED"
  printf '\n%s\n' "$SEAT_RENDERED"
  printf '\n%s\n' "$ITEM_RENDERED"
  printf '# %s:\n%s\n' "$WRAPPER" "$RUNNER"
  echo "+ mkdir -p /Volumes/JW-EXT/ledger/profiles"
  echo "+ $GH label create pipeline-alarm --repo mpmdw/JouleWise --force"
  echo "+ $LAUNCHCTL bootout $DOMAIN/$LABEL"
  echo "+ $LAUNCHCTL bootout $DOMAIN/$SEAT_LABEL"
  echo "+ $LAUNCHCTL bootout $DOMAIN/$ITEM_LABEL"
  echo "+ install -m 700 pipeline_seat.py -> $SEAT_PROGRAM"
else
  mkdir -p "$AGENTS" "$(dirname "$LOG")" "$STATEDIR" /Volumes/JW-EXT/ledger/profiles
  "$GH" label create pipeline-alarm --repo mpmdw/JouleWise --color D93F0B \
    --description "Non-agent pipeline watcher alarm (RL-127)" --force >/dev/null 2>&1 \
    || echo "warning: could not create the pipeline-alarm label; issue alarms will fail until it exists" >&2
  for label in "$LABEL" "$SEAT_LABEL" "$ITEM_LABEL"; do
    "$LAUNCHCTL" bootout "$DOMAIN/$label" 2>/dev/null || true
    i=0
    while [ "$i" -lt 10 ] && "$LAUNCHCTL" print "$DOMAIN/$label" >/dev/null 2>&1; do
      sleep 1
      i=$((i+1))
    done
  done
  printf '%s\n' "$RUNNER" > "$WRAPPER"
  chmod 755 "$WRAPPER"
  printf '%s\n' "$RENDERED" > "$PLIST"
  seat_tmp=$(mktemp "$STATEDIR/.pipeline-seat.XXXXXXXX")
  install -m 700 "$REPO/scripts/air/pipeline_seat.py" "$seat_tmp"
  mv -f "$seat_tmp" "$SEAT_PROGRAM"
  printf '%s\n' "$SEAT_RENDERED" > "$SEAT_PLIST"
  printf '%s\n' "$ITEM_RENDERED" > "$ITEM_PLIST"
fi
run "$LAUNCHCTL" bootstrap "$DOMAIN" "$PLIST"
run "$LAUNCHCTL" bootstrap "$DOMAIN" "$SEAT_PLIST"
run "$LAUNCHCTL" bootstrap "$DOMAIN" "$ITEM_PLIST"
[ "$DRY" = 1 ] || echo "installed $PLIST; log: $LOG; alarms: /Volumes/JW-EXT/ledger/alarms.jsonl"
