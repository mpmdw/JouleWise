#!/bin/bash
# run_hand.sh: the row-7 hand table for ONE sampled f2-inst span, after AIR-DESK.sh built its desk. Run by the lead,
# or by a desk seat the lead names that holds only the desk copy (MBP-COPY.sh's tar, extracted by AIR-DESK.sh).
#
#   bash run_hand.sh <desk dir> <copy span dir> [<check.json>]
#     <desk dir>       <evid>/align-v4-campaign/desk-<attempt> (AIR-DESK.sh's; RESULT.json hand_sample.selected true)
#     <copy span dir>  <work>/desk-src/<attempt> (its inventory is <work>/desk-src/inv/<attempt>.SHA256SUMS)
#     <check.json>     optional: the Check item's G0 waits and redo count, typed by the lead (build_result.py)
#
# The dev hand/ pattern (desk-cq-dev-05-s01-a2): the scripts are copied into hand/ and run from there; the key scan
# runs FIRST over every file any hand script opens, and nothing is opened for values unless it hits ac_powermode only;
# then hand_table.py, sampler.py, oslevel.py, rule5_place.py, agree.py (the agreement check against desk-final) and
# build_result.py. Exit 0 AGREE, 3 DISAGREE (kit held, the chair before the look), 5 HOLD (R2), 2 refused.
set -euo pipefail
export LC_ALL=C
unset PYTHONPATH PYTHONHOME PYTHONSTARTUP PYTHONUSERBASE
[ $# -ge 2 ] && [ $# -le 3 ] || { echo "usage: bash run_hand.sh <desk dir> <copy span dir> [<check.json>]" >&2; exit 2; }
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
DESK=$(cd "$1" && pwd -P); DATA=$(cd "$2" && pwd -P); CHECK=${3:-}
ATT=$(basename "$DESK"); ATT=${ATT#desk-}
INV="$(dirname "$DATA")/inv/$ATT.SHA256SUMS"
say() { printf 'HAND %s %s\n' "$ATT" "$*"; }
fail() { say "REFUSED $*"; exit 2; }
[ "$(basename "$DATA")" = "$ATT" ] || fail "the copy span dir is not the desk's attempt"
[ -f "$INV" ] || fail "no staged inventory beside the copy"
[ ! -e "$DESK/hand" ] || fail "hand/ exists; a hand table is made once"
SEL=$(python3.13 -I -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["hand_sample"]["selected"])' "$DESK/RESULT.json")
[ "$SEL" = True ] || fail "not a sampled span (RESULT.json hand_sample.selected is not true)"
LEGS=$(python3.13 -I -B -c 'import json,sys; print(" ".join(json.load(open(sys.argv[1]))["legs"]))' "$DESK/RESULT.json")
H="$DESK/hand"
mkdir "$H"
for f in keyscan.py hand_table.py hand_table.dev05.diff sampler.py oslevel.py rule5_place.py agree.py build_result.py; do
  cp "$HERE/$f" "$H/$f"
done
P="python3.13 -I -B"

# 1 key scan first: every data file a hand script opens (the copy's ident, q1 and hand tiers; the desk bundle is the
#   desk's). Names only; nothing proceeds on any hit but ac_powermode (the pmset mode).
( cd "$DATA" && find . -type f ! -path './desk-bundle/*' | sed 's|^\./||' | sort ) > "$H/keyscan.list"
( cd "$DATA" && $P "$H/keyscan.py" $(cat "$H/keyscan.list") ) > "$H/keyscan.out"
BAD=$($P - "$H/keyscan.out" <<'PY'
import re, sys, ast
bad = []
for line in open(sys.argv[1]):
    m = re.search(r"HITS=(\[.*\])$", line.strip())
    if " ERR " in line or not m or set(ast.literal_eval(m.group(1))) - {"ac_powermode"}:
        bad.append(line.split()[0])
print(len(bad))
PY
)
[ "$BAD" = 0 ] || fail "key scan: $BAD file(s) with a denied key name or unreadable (hand/keyscan.out); nothing opened for values"
say "1 OK key scan: $(wc -l < "$H/keyscan.list" | tr -d ' ') files, hits ac_powermode only"

# 2 hand table and the dev side prints
$P "$H/hand_table.py" "$DATA" "$DESK/auto" "$H/hand_table.json" "$DESK/kit.json" "$INV" > "$H/hand_table.stdout"
$P "$H/sampler.py" "$DATA" $LEGS > "$H/sampler.out"
$P "$H/oslevel.py" "$DATA" $LEGS > "$H/oslevel.out"
$P "$H/rule5_place.py" "$DATA" $LEGS > "$H/rule5_place.out"
date '+%Y-%m-%d %H:%M %Z on the Air (run_hand.sh for the lead; PROPOSED)' > "$H/built.txt"
say "2 OK hand_table.json, sampler.out, oslevel.out, rule5_place.out"

# 3 the agreement check against desk-final, then RESULT.json and REPORT.md
set +e
$P "$H/agree.py" "$DESK" > "$H/agree.stdout"; ARC=$?
set -e
[ "$ARC" = 0 ] || [ "$ARC" = 3 ] || [ "$ARC" = 5 ] || fail "agree.py exited $ARC"
if [ -n "$CHECK" ]; then $P "$H/build_result.py" "$DESK" "$CHECK"; else $P "$H/build_result.py" "$DESK"; fi > "$H/build_result.stdout"

# 4 OPENED.txt: the hand's opens, appended (sha256 of every file, each equal to its inventory line)
$P - "$DESK/OPENED.txt" "$DATA" "$INV" "$H/keyscan.list" <<'PY'
import hashlib, sys
opened, data, inv, listing = sys.argv[1:5]
rows = dict(reversed(l.split("  ./", 1)) for l in open(inv).read().splitlines())
have = {l.split("  ")[1] for l in open(opened).read().splitlines() if l.count("  ") >= 2 and len(l.split("  ")[0]) == 64}
out = ["", "HAND (run_hand.sh; scripts copied into hand/, the dev pattern):",
       "KEYS-ONLY first (hand/keyscan.py; list hand/keyscan.list; output hand/keyscan.out): hits ac_powermode only. "
       "No file was opened for values before the scan.",
       "OPEN hand/hand_table.py: runner_receipt.json, span_plan.json, chain-stages.jsonl, censuses.jsonl, "
       "volume_censuses.jsonl, legs/*/leg_record.json, legs/*/runtime*/load_journal.json (every attempt), counted "
       "outputs/align_thermal.jsonl and align_window_reference.json, kit.json, the staged inventory (deadlines/ names "
       "only), auto/{desk_summary,stops}.json -> hand/hand_table.json.",
       "OPEN hand/sampler.py, hand/oslevel.py: leg records and counted thermal journals (timestamps, errors, coverage, "
       "os_level/pm_state) -> *.out. OPEN hand/rule5_place.py: leg records and load_journal.json (cpu_busy_cores, "
       "cpu_busy_t_s) -> rule5_place.out.",
       "OPEN hand/agree.py: hand/hand_table.json, auto/{desk_summary,stops}.json, RESULT.json -> hand/agreement.json. "
       "OPEN hand/build_result.py: hand/*.out, hand/hand_table.json, hand/agreement.json, kit.json -> RESULT.json, REPORT.md.",
       "", "sha256 of every data file the hand opened that the desk and Q1 print did not (each equals its inventory line)"]
for rel in open(listing).read().split():
    if rel in have:
        continue
    digest = hashlib.sha256(open(f"{data}/{rel}", "rb").read()).hexdigest()
    out.append(f"{digest}  {rel}  inventory={'OK' if rows.get(rel) == digest else 'MISMATCH'}")
open(opened, "a").write("\n".join(out) + "\n")
PY
say "3 $(cat "$H/agree.stdout")"
exit "$ARC"
