#!/bin/bash
# MBP-COPY.sh: lm-inst-01 row 7, the desk copy. One magistrate run on the MBP, in an unarmed gap, no judgement.
#
#   bash MBP-COPY.sh <desk-copy.conf>             copy, key-scan, tar; prints DESK-COPY lines
#   bash MBP-COPY.sh <desk-copy.conf> --census    names only: what each tier selects per span; opens no span file
#
# It copies, from each of the 18 raw attempt directories under CAMPAIGN_OUT/<kit>/<dir>, only inventory-listed paths
# that one of four exact tiers selects, into <STAGE>/desk-src/<attempt>/<same relative path>, and tars desk-src:
#
#   desk   (18 spans)  joulewise.cadence.desk.ALLOWED_FILES["leg-summary-v1"] where the pinned runner writes them
#                      (scripts/cadence_legs_runner.py and legs.write_desk_bundle at 2d347f721):
#                      desk-bundle/legs/<leg>/leg_summary.json, desk-bundle/span/result.json, desk-bundle/span/meter.json
#   ident  (18 spans)  runner_receipt.json, span_plan.json: the identity desk-final's conditions 1, 2 and 4 read
#   q1     (18 spans)  the RL-158 Q1 print's inputs (dev hand/r1print.py; RS444/RS453's own-shaped print):
#                      soak/soak_reference.json, soak/idle_soak/sensors/align_thermal.jsonl, legs/<leg>/leg_record.json,
#                      legs/<leg>/runtime/runs/<run>/outputs/align_thermal.jsonl and .../align_window_reference.json
#   hand   (5 sampled) the dev hand_table.py's other inputs: chain-stages.jsonl, censuses.jsonl, volume_censuses.jsonl,
#                      legs/<leg>/runtime[.rejected<N>]/load_journal.json (every attempt), and rejected attempts'
#                      thermal journals and window references
#
# TIERS in the conf may drop q1 and hand (desk and ident are always copied). Every selected path is then refused if
# its name says energy, power, meter, stream, transcript or another custody class, with ONE named exception: the
# exact path desk-bundle/span/meter.json, the runner's KM003C health projection (legs.meter_health: present,
# proven_stopped, bad_polls, usb_errors, elapsed_s, polls), which desk.ALLOWED_FILES names and without which the
# desk fires INSTRUMENT_FAULT. That file must carry exactly those keys with scalar values, checked keys-only.
#
# What it opens: <STAGE>/inv/* (item 741's staged inventories; bytes hashed, the 18 SHA256SUMS parsed as path lists);
# the selected files (each read once, hashed against its inventory line, written O_EXCL, then key-scanned: key names
# only, never a value printed). Names and lstat of the kit directories. Nothing else: no stream, bundle, power,
# meter-sample, transcript, telemetry, hazard or withheld file is opened, and none can be selected.
#
# Output: every line starts "DESK-COPY ". A refusal prints "DESK-COPY REFUSED <step>: <shape>" and exits 2; the
# magistrate posts it and stops. "DESK-COPY DONE" with the tar's sha256 and bytes is the only success.
set -euo pipefail
umask 077
export LC_ALL=C
unset PYTHONPATH PYTHONHOME PYTHONSTARTUP PYTHONUSERBASE

say() { printf 'DESK-COPY %s\n' "$*"; }
fail() { say "REFUSED $*"; exit 2; }

[ $# -ge 1 ] && [ $# -le 2 ] || { echo "usage: bash MBP-COPY.sh <desk-copy.conf> [--census]" >&2; exit 2; }
MODE=full
if [ $# -eq 2 ]; then [ "$2" = --census ] || fail "usage: second argument must be --census"; MODE=census; fi
[ -f "$1" ] && [ ! -L "$1" ] || fail "conf: not a regular file"
CONF=$(cd "$(dirname "$1")" && pwd -P)/$(basename "$1")
SELF=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)/$(basename "${BASH_SOURCE[0]}")
PY=$(command -v python3.13) || fail "python3.13 is not on PATH"
"$PY" -I -B -c 'import sys; sys.exit(sys.version_info[:2] != (3, 13))' || fail "python3.13 is not CPython 3.13"

HELPER=$(cat <<'PY'
import hashlib, json, os, re, stat, sys

ATT = re.compile(r"cq-f2-inst-(?:p1|0[123]-l\d{3}(?:-l\d{3})?)-a\d+")
SAMPLE = ("cq-f2-inst-01-l009-l010-a1", "cq-f2-inst-02-l003-l004-a1", "cq-f2-inst-02-l005-l006-a1",
          "cq-f2-inst-03-l007-l008-a1", "cq-f2-inst-03-l011-l012-a1")   # inst01_span_index.DRAW_SAMPLE (RL-232 2.1)
HEX64 = re.compile(r"[0-9a-f]{64}")
SAFE = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")
LEG = r"(L\d{3})"
RUN = r"runs/[A-Za-z0-9_.-]+/outputs"
TIER_RULES = {
    "desk": [rf"desk-bundle/legs/{LEG}/leg_summary\.json", r"desk-bundle/span/result\.json",
             r"desk-bundle/span/meter\.json"],
    "ident": [r"runner_receipt\.json", r"span_plan\.json"],
    "q1": [r"soak/soak_reference\.json", r"soak/idle_soak/sensors/align_thermal\.jsonl",
           rf"legs/{LEG}/leg_record\.json", rf"legs/{LEG}/runtime/{RUN}/align_thermal\.jsonl",
           rf"legs/{LEG}/runtime/{RUN}/align_window_reference\.json"],
    "hand": [r"chain-stages\.jsonl", r"censuses\.jsonl", r"volume_censuses\.jsonl", rf"legs/{LEG}/leg_record\.json",
             rf"legs/{LEG}/runtime(?:\.rejected\d+)?/load_journal\.json",
             rf"legs/{LEG}/runtime(?:\.rejected\d+)?/{RUN}/align_(?:thermal\.jsonl|window_reference\.json)"],
}
TIER_RE = {t: [re.compile(p) for p in ps] for t, ps in TIER_RULES.items()}
METER_PATH = "desk-bundle/span/meter.json"
RESULT_PATH = "desk-bundle/span/result.json"
RESULT_KEYS = {"chain_exit_code", "chain_outcome", "fault", "outcome", "verdict"}               # desk.RESULT_KEYS (2d347f721 :53)
METER_KEYS = {"present", "proven_stopped", "bad_polls", "usb_errors", "elapsed_s", "polls"}   # desk.METER_KEYS
LEG_SUMMARY_KEYS = {"leg_id", "seed", "start_band", "band_reached", "g0_s", "g0_outcome", "wall_s", "budget_s",
                    "attempts", "contaminated_redos", "redo_reasons", "os_level_max", "pm_nominal",
                    "started_epoch_s", "ended_epoch_s", "admitted", "prefill_tokens", "g0_shape", "g0_role",
                    "span_reference"}                                                         # desk.LEG_SUMMARY_KEYS
# Names that say energy, power, meter, stream, transcript or another custody class. A false positive refuses.
DENY = re.compile(r"(?i)energy|power|joule|watt|meter|km003c|stream|transcript|turns|episode|trace|events|hazard"
                  r"|telemetry|battery|slot|restricted|withheld|seal|registration|secret|sample|(?:^|/)keys?(?:[/._-]|$)"
                  r"|\.(?:csv|enc|tgz|tar|bin|npz|npy|parquet|plist|log|gz|zst|xz|zip)$")
# Key names (the dev keyscan.py's pattern, plus desk.DENIED_KEY_RE's). Only ac_powermode (the pmset mode) may hit.
# Lead 12-05 (Neon review HIGH-2): desk.DENIED_KEY_RE's _j$, ^j_ and completion were missing; now a strict superset.
KEY_DENY = re.compile(r"(?i:energy|power|joule|watt|slot|transcript|_mw\b|^mw$|_mw_|meter_samples|samples_w"
                      r"|token_ids|output_text|prompt_text|_j$|^j_|completion)|mW")
KEY_ALLOWED_HITS = {"ac_powermode"}
SENSOR_KEY = re.compile(r"T[!-~]{3}|F[!-~]Ac")   # thermal.validate_policy: temperature and fan keys only


def stop(step, shape):
    print(f"DESK-COPY REFUSED {step}: {shape}")
    sys.exit(2)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def conf(path):
    c, spans = {}, []
    for raw in open(path, encoding="utf-8").read().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if parts[0] == "SPAN":
            if len(parts) != 8:
                stop("conf", "SPAN lines are: attempt kit directory sums_sha256 lines legs sample|-")
            _, att, kit, d, sums, lines, legs, mark = parts
            roster = legs.split(",")
            if (not ATT.fullmatch(att) or kit not in ("f2-inst-01", "f2-inst-02", "f2-inst-03")
                    or not re.fullmatch(re.escape(att) + r"-\d{8}T\d{6}Z", d) or not HEX64.fullmatch(sums)
                    or not lines.isdigit() or not all(re.fullmatch(r"L\d{3}", l) for l in roster)
                    or len(set(roster)) != len(roster) or mark not in ("sample", "-")):
                stop("conf", f"SPAN {att}: a field is not in its form")
            spans.append({"attempt": att, "kit": kit, "dir": d, "sums": sums, "lines": int(lines), "legs": roster,
                          "sampled": mark == "sample"})
        elif parts[0] in ("STAGE", "CAMPAIGN_OUT", "INV_SUMS_SHA256") and len(parts) == 2 and parts[0] not in c:
            c[parts[0]] = parts[1]
        elif parts[0] == "TIERS" and "TIERS" not in c:
            c["TIERS"] = parts[1:]
        else:
            stop("conf", f"unknown, repeated or malformed key {parts[0]!r}")
    for key in ("STAGE", "CAMPAIGN_OUT", "INV_SUMS_SHA256", "TIERS"):
        if key not in c:
            stop("conf", f"{key} is missing")
    if not HEX64.fullmatch(c["INV_SUMS_SHA256"]) or not all(os.path.isabs(c[k]) for k in ("STAGE", "CAMPAIGN_OUT")):
        stop("conf", "INV_SUMS_SHA256 is not 64 hex, or a path is not absolute")
    tiers = c["TIERS"]
    if tiers[:2] != ["desk", "ident"] or not set(tiers) <= set(TIER_RULES) or len(set(tiers)) != len(tiers):
        stop("conf", "TIERS starts 'desk ident' and may add q1 and hand, each once")
    if len(spans) != 18 or len({s["attempt"] for s in spans}) != 18:
        stop("conf", "exactly 18 distinct SPAN lines")
    if tuple(s["attempt"] for s in spans if s["sampled"]) != SAMPLE:
        stop("conf", "the sampled spans are not DRAW_SAMPLE, in index order")
    c["SPANS"] = spans
    return c


def lstat_or_none(path):
    try:
        return os.lstat(path)
    except FileNotFoundError:
        return None


def read_nofollow(root, rel):
    """Bytes of root/rel; every component must be a real directory or file (no symlink anywhere)."""
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        parts = rel.split("/")
        for part in parts[:-1]:
            nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nxt
        leaf = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd)
    finally:
        os.close(fd)
    try:
        if not stat.S_ISREG(os.fstat(leaf).st_mode):
            raise OSError("not a regular file")
        chunks = []
        while True:
            chunk = os.read(leaf, 1 << 20)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(leaf)


def inventories(c):
    inv = os.path.join(c["STAGE"], "inv")
    listing = read_nofollow(c["STAGE"], "inv/SHA256SUMS")
    if sha(listing) != c["INV_SUMS_SHA256"]:
        stop("inv", "inv/SHA256SUMS sha256 is not item 741's")
    entries = {}
    for line in listing.decode("utf-8").splitlines():
        m = re.fullmatch(r"([0-9a-f]{64}) [ *](?:\./)?(\S+)", line)
        if (not m or not SAFE.fullmatch(m.group(2)) or ".." in m.group(2).split("/")   # Neon LOW-2
                or m.group(2) in entries):
            stop("inv", "inv/SHA256SUMS is not '<sha256>  <relative path>' lines, each path once")
        entries[m.group(2)] = m.group(1)
    for rel, digest in entries.items():   # every staged file, as MBP-STEP.sh's inventory() checks them
        if sha(read_nofollow(inv, rel)) != digest:
            stop("inv", f"inv/{rel}: bytes are not inv/SHA256SUMS's line")
    found = {}
    for s in c["SPANS"]:
        hits = [rel for rel in entries if rel.rsplit("/", 1)[-1] == f"{s['attempt']}.SHA256SUMS"]
        if len(hits) != 1:
            stop("inv", f"{s['attempt']}: {len(hits)} inventories named <attempt>.SHA256SUMS in inv/")
        raw = read_nofollow(inv, hits[0])
        if sha(raw) != s["sums"]:
            stop("inv", f"{s['attempt']}: inventory sha256 is not item 741's")
        if raw.count(b"\n") != s["lines"]:
            stop("inv", f"{s['attempt']}: inventory line count is not item 741's")
        rows = {}
        text = raw.decode("utf-8")
        if not text.endswith("\n") or "\r" in text:
            stop("inv", f"{s['attempt']}: inventory is not line-feed-terminated lines")
        for line in text[:-1].split("\n"):
            m = re.fullmatch(r"([0-9a-f]{64})  \./(\S+)", line)
            if not m or not SAFE.fullmatch(m.group(2)) or ".." in m.group(2).split("/") or m.group(2) in rows:
                stop("inv", f"{s['attempt']}: inventory is not '<sha256>  ./<path>' lines, each path once")
            rows[m.group(2)] = m.group(1)
        found[s["attempt"]] = (raw, rows)
    return found


def raw_dirs(c):
    for s in c["SPANS"]:
        kit_dir = os.path.join(c["CAMPAIGN_OUT"], s["kit"])
        st = lstat_or_none(kit_dir)
        if st is None or not stat.S_ISDIR(st.st_mode):
            stop("raw", f"{s['kit']}: the kit directory is missing, a symlink or not a directory")
        fits = sorted(n for n in os.listdir(kit_dir) if n == s["attempt"] or n.startswith(s["attempt"] + "-"))
        if fits != [s["dir"]]:
            stop("raw", f"{s['attempt']}: {len(fits)} directories under its kit fit the attempt, not item 741's one")
        st = lstat_or_none(os.path.join(kit_dir, s["dir"]))
        if st is None or not stat.S_ISDIR(st.st_mode):
            stop("raw", f"{s['attempt']}: the raw directory is a symlink or not a directory")


def select(c, s, rows):
    """{path: tier} from the inventory's own path list, by the exact tier rules; refuses on any shape problem."""
    tiers = [t for t in c["TIERS"] if t != "hand" or s["sampled"]]
    chosen = {}
    for rel in rows:
        for tier in tiers:
            for rx in TIER_RE[tier]:
                m = rx.fullmatch(rel)
                if m:
                    if m.groups() and m.group(1) not in s["legs"]:
                        stop("select", f"{s['attempt']}: a {tier} path names a leg outside the roster")
                    chosen.setdefault(rel, tier)
    for rel in chosen:
        if DENY.search(rel) and rel != METER_PATH:
            stop("names", f"{s['attempt']}: a selected path's name is in the energy/power/meter/stream/transcript "
                          f"class ({chosen[rel]} tier)")
    n = len(s["legs"])
    def count(rx):
        return sum(1 for rel in chosen if re.fullmatch(rx, rel))
    want = [("desk", rf"desk-bundle/legs/{LEG}/leg_summary\.json", n), ("desk", r"desk-bundle/span/result\.json", 1),
            ("desk", r"desk-bundle/span/meter\.json", 1), ("ident", r"runner_receipt\.json", 1),
            ("ident", r"span_plan\.json", 1)]
    if "q1" in tiers:
        want += [("q1", r"soak/soak_reference\.json", 1), ("q1", r"soak/idle_soak/sensors/align_thermal\.jsonl", 1),
                 ("q1", rf"legs/{LEG}/leg_record\.json", n), ("q1", rf"legs/{LEG}/runtime/{RUN}/align_thermal\.jsonl", n)]
    if "hand" in tiers:
        want += [("hand", r"chain-stages\.jsonl", 1), ("hand", r"censuses\.jsonl", 1),
                 ("hand", r"volume_censuses\.jsonl", 1), ("hand", rf"legs/{LEG}/runtime/load_journal\.json", n)]
    for tier, rx, k in want:
        if count(rx) != k:
            stop("select", f"{s['attempt']}: {tier} tier finds {count(rx)} path(s) of the form {rx!r}, wants {k}")
    return chosen


# The SMC temperature POLICY block (thermal.validate_policy at 2d347f721, thermal.py:22-45) is also stored under a
# "sensors" key, in align_window_reference.json. Its keys are role names and its values are SMC key NAMES and one
# hash, never readings. It is admitted only in exactly that shape; anything else under "sensors" is a sensor map.
POLICY_FIELDS = {"s_fast", "s_slow", "fan_keys", "r0_sha256"}
TEMP_KEY = re.compile(r"T[!-~]{3}")
FAN_KEY = re.compile(r"F[!-~]Ac")


def is_policy_block(v):
    if not (isinstance(v, dict) and POLICY_FIELDS <= set(v) and set(v) <= POLICY_FIELDS | {"record_keys"}):
        return False
    names = lambda xs, rx: isinstance(xs, list) and all(isinstance(x, str) and rx.fullmatch(x) for x in xs)
    return (all(isinstance(v[r], str) and TEMP_KEY.fullmatch(v[r]) for r in ("s_fast", "s_slow"))
            and names(v["fan_keys"], FAN_KEY) and names(v.get("record_keys", []), TEMP_KEY)
            and isinstance(v["r0_sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", v["r0_sha256"]) is not None)


def keys_of(node, out, sensors, policy_ok=False):
    if isinstance(node, dict):
        for k, v in node.items():
            out.add(str(k))
            if k in ("sensors", "sensors_c") and isinstance(v, dict):
                if policy_ok and k == "sensors" and is_policy_block(v):   # Neon NIT-1: window reference only
                    continue   # key names and a hash only; nothing below it is a reading
                sensors.update(str(x) for x in v)
            keys_of(v, out, sensors, policy_ok)
    elif isinstance(node, list):
        for v in node:
            keys_of(v, out, sensors, policy_ok)


def keyscan(rel, data, attempt):
    """Key names only. Refuses a denied key name, a sensor key that is not a temperature or fan key, and a meter.json
    or leg_summary.json outside the desk's key sets. Never prints a value."""
    keys, sensors = set(), set()
    pol = rel.endswith("/align_window_reference.json")
    try:
        text = data.decode("utf-8")
        if rel.endswith(".jsonl"):
            for line in text.splitlines():
                if line.strip():
                    keys_of(json.loads(line), keys, sensors, pol)
        else:
            doc = json.loads(text)
            keys_of(doc, keys, sensors, pol)
    except (UnicodeDecodeError, ValueError):
        stop("keys", f"{attempt}: {rel} is not UTF-8 JSON or JSON lines")
    hits = sorted(k for k in keys if KEY_DENY.search(k))
    bad = sorted(set(hits) - KEY_ALLOWED_HITS)
    if bad:   # key NAMES only, as the dev keyscan.py prints them; never a value
        stop("keys", f"{attempt}: {rel} carries denied key name(s) {[k[:40] for k in bad[:8]]}")
    odd = sorted(k for k in sensors if not SENSOR_KEY.fullmatch(k))
    if odd:
        stop("keys", f"{attempt}: {rel} carries sensor key(s) that are not temperature or fan keys "
                     f"{[k[:12] for k in odd[:8]]}")
    if rel == METER_PATH:
        if not (isinstance(doc, dict) and set(doc) <= METER_KEYS
                and all(v is None or isinstance(v, (bool, int, float)) for v in doc.values())):
            stop("keys", f"{attempt}: {METER_PATH} is not the KM003C health projection (desk.METER_KEYS, scalars)")
    if rel == RESULT_PATH and not (isinstance(doc, dict) and set(doc) <= RESULT_KEYS):   # Neon HIGH-2 item 2
        stop("keys", f"{attempt}: {RESULT_PATH} carries keys outside desk.RESULT_KEYS {sorted(set(doc) - RESULT_KEYS)[:8] if isinstance(doc, dict) else 'not an object'}")
    if rel.startswith("desk-bundle/legs/") and not (isinstance(doc, dict) and set(doc) <= LEG_SUMMARY_KEYS):
        stop("keys", f"{attempt}: {rel} carries keys outside desk.LEG_SUMMARY_KEYS")
    return len(keys), hits


def write_new(path, data):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def cmd(mode, conf_path, dest):
    c = conf(conf_path)
    print(f"DESK-COPY 1 OK conf: 18 spans in index order, sample = DRAW_SAMPLE, tiers {' '.join(c['TIERS'])}")
    found = inventories(c)
    print(f"DESK-COPY 2 OK inv/SHA256SUMS sha256 {c['INV_SUMS_SHA256']}: every staged file matches it; 18 "
          "inventories equal item 741's digests and line counts")
    raw_dirs(c)
    print("DESK-COPY 3 OK 18 raw attempt directories (names and lstat only)")
    plan, totals = [], {}
    for s in c["SPANS"]:
        _, rows = found[s["attempt"]]
        chosen = select(c, s, rows)
        by = {t: sum(1 for v in chosen.values() if v == t) for t in TIER_RULES}
        for t, k in by.items():
            totals[t] = totals.get(t, 0) + k
        plan.append((s, rows, chosen))
        print(f"DESK-COPY   {s['attempt']}: {len(rows)} listed; selects desk {by['desk']}, ident {by['ident']}, "
              f"q1 {by['q1']}, hand {by['hand']}{' (sampled)' if s['sampled'] else ''}")
    n = sum(totals.values())
    print(f"DESK-COPY 4 OK selection: {n} files (desk {totals['desk']}, ident {totals['ident']}, q1 {totals['q1']}, "
          f"hand {totals['hand']}); no selected name in the energy/power/meter/stream/transcript class except "
          f"{METER_PATH} (18, keys checked at copy)")
    if mode == "census":
        print("DESK-COPY CENSUS DONE (no span file opened, nothing written)")
        return
    if lstat_or_none(dest) is not None:
        stop("dest", "desk-src already exists; a copy is made once")
    os.mkdir(dest, 0o700)
    copy_lines, index, total_bytes, hit_count = [], [], 0, 0
    for s, rows, chosen in plan:
        raw = os.path.join(c["CAMPAIGN_OUT"], s["kit"], s["dir"])
        files = []
        for rel in sorted(chosen):
            try:
                data = read_nofollow(raw, rel)
            except OSError as error:
                stop("copy", f"{s['attempt']}: a selected path is not a readable regular file without a symlink "
                             f"({type(error).__name__})")
            digest = sha(data)
            if digest != rows[rel]:
                stop("copy", f"{s['attempt']}: a selected file's bytes are not its inventory line ({chosen[rel]} tier)")
            nkeys, hits = keyscan(rel, data, s["attempt"])
            hit_count += len(hits)
            write_new(os.path.join(dest, s["attempt"], rel), data)
            copy_lines.append(f"{digest}  ./{s['attempt']}/{rel}\n")
            files.append({"path": rel, "tier": chosen[rel], "sha256": digest, "bytes": len(data), "keys": nkeys,
                          "key_hits": hits})
            total_bytes += len(data)
        inv_raw, _ = found[s["attempt"]]
        write_new(os.path.join(dest, "inv", f"{s['attempt']}.SHA256SUMS"), inv_raw)
        copy_lines.append(f"{sha(inv_raw)}  ./inv/{s['attempt']}.SHA256SUMS\n")
        index.append({"attempt": s["attempt"], "kit": s["kit"], "dir": s["dir"], "legs": s["legs"],
                      "sampled": s["sampled"], "sums_sha256": s["sums"], "files": files})
        print(f"DESK-COPY   {s['attempt']}: copied {len(files)} files, {sum(f['bytes'] for f in files)} bytes; "
              f"every file equals its inventory line; key hits: {sorted({h for f in files for h in f['key_hits']}) or 'none'}")
    doc = {"schema": "joulewise.a02_row7_desk_copy.v1", "tiers": c["TIERS"], "spans": index,
           "rules": TIER_RULES, "meter_exception": METER_PATH}
    write_new(os.path.join(dest, "COPY.json"), (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode())
    copy_lines.append(f"{sha(open(os.path.join(dest, 'COPY.json'), 'rb').read())}  ./COPY.json\n")
    write_new(os.path.join(dest, "COPY.sha256"), "".join(copy_lines).encode())
    print(f"DESK-COPY 5 OK copied {n} files, {total_bytes} bytes, plus 18 inventories and COPY.json; key-name hits "
          f"{hit_count}, all ac_powermode (the pmset mode)")


if __name__ == "__main__":
    cmd(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
PY
)

say "0 START $(date '+%Y-%m-%d %H:%M:%S %Z') mode $MODE host $(hostname -s) user $(id -un)"
say "0 script sha256 $(shasum -a 256 "$SELF" | cut -c1-64) $SELF"
say "0 conf   sha256 $(shasum -a 256 "$CONF" | cut -c1-64) $CONF"
STAGE=$(awk '$1=="STAGE"{print $2}' "$CONF")
[ -n "$STAGE" ] && [ -d "$STAGE" ] && [ ! -L "$STAGE" ] || fail "stage: STAGE is not an existing directory"
DEST="$STAGE/desk-src"
if [ "$MODE" = census ]; then
  "$PY" -I -B -c "$HELPER" census "$CONF"
  exit 0
fi
[ ! -e "$DEST" ] || fail "dest: $DEST already exists; a copy is made once"
UTC=$(date -u +%Y%m%dT%H%M%SZ)
WORK=$(mktemp -d "$STAGE/desk-copy-$UTC-XXXXXX")   # mode 0700; a refused run leaves its copy.log here
exec > >(tee "$WORK/copy.log") 2>&1
"$PY" -I -B -c "$HELPER" full "$CONF" "$DEST"
TAR="$WORK/desk-src-$UTC.tar"
# The tar holds desk-src/ only; no macOS metadata, xattrs or ACLs, so its members are exactly the copied files.
COPYFILE_DISABLE=1 tar --no-mac-metadata --no-xattrs --no-acls -cf "$TAR" -C "$STAGE" desk-src
# Members: every regular file under desk-src, and nothing else that is not a directory.
( cd "$STAGE" && find desk-src -type f | sort ) > "$WORK/files.txt"
tar -tf "$TAR" | grep -v '/$' | sort > "$WORK/members.txt"
cmp -s "$WORK/files.txt" "$WORK/members.txt" || fail "tar: members are not exactly desk-src's files"
( cd "$DEST" && shasum -a 256 -c COPY.sha256 --quiet ) || fail "tar: desk-src no longer matches COPY.sha256"
NF=$(wc -l < "$WORK/files.txt" | tr -d ' ')
say "6 OK tar $TAR sha256 $(shasum -a 256 "$TAR" | cut -c1-64) bytes $(stat -f %z "$TAR") members $NF"
say "6 OK COPY.sha256 sha256 $(shasum -a 256 "$DEST/COPY.sha256" | cut -c1-64); COPY.json sha256 $(shasum -a 256 "$DEST/COPY.json" | cut -c1-64)"
say "DONE $(date '+%Y-%m-%d %H:%M:%S %Z'): post every DESK-COPY line in the Check; leave $DEST and $TAR in place; the lead fetches the tar"
