#!/bin/bash
# AIR-DESK.sh: lm-inst-01 row 7, the automatic desk for the 18 f2-inst spans, on the Air, by the lead (or a desk
# seat the lead names), over the magistrate's desk copy (MBP-COPY.sh's tar). No energy, power, meter-sample, stream,
# transcript or custody file is in the copy, so none can be opened.
#
#   bash AIR-DESK.sh --tar T --tar-sha256 H --conf desk-copy.conf --clone C --pin P --evid E --work W
#                    --r1 RULING_TEXT [--ruling RL-250] [--lock L] [--main REV] [--synthetic]
#
#   --tar/--tar-sha256  the tar and the sha256 the magistrate's "DESK-COPY 6 OK tar" line printed
#   --conf              desk-copy.conf (the same file the magistrate ran; its 18 SPAN lines)
#   --clone             a JouleWise clone with origin/main and the audit commit 8c7f11535 (kits)
#   --pin               a checkout DETACHED at the kits' frozen commit 2d347f721 (pin A), clean; the desk code runs here
#   --evid              the evidence root of an audit-branch worktree: <wt>/docs/research-audits/2026-11-10-fable/evidence
#   --work              a NEW directory (custody-like; e.g. /Volumes/JW-EXT/cadence-desk/f2-inst-row7-<date>) for the
#                       extracted copy, desk TMPDIRs and DESK-RUN.json; never committed
#   --lock              AIR-QUIET.lock path; default the module's (joulewise.cadence.desk.QUIET_LOCK). Every desk build
#                       takes it itself (scripts/air/cadence_desk.py), one span at a time; tests pass a scratch lock
#   --main              the ref holding the span index (default origin/main)
#   --r1                the late-desk ruling's text (RL-250: the draft now, RESEARCH-LEAD-DECISIONS.md once Mythos rules);
#                       Q1 item 5's disposal line is composed from it by HAND-TABLE/late_desk.py, as sign.py does
#   --ruling            the ruling's number (default late_desk.RULING, "RL-250"); a renumbering is this one word
#   --synthetic         test worlds only: mock receipts accepted, chain digests not compared with the printed ones, and
#                       a DRAFT ruling text accepted (without it a draft is refused: RL-250 Q3 item 1)
#
# RL-250 Q3 item 1: no real desk runs before Mythos's batch has ruled on RL-250 Q2. Q3 item 4: all 18 spans run in
# one run, in index order; no span is run, skipped or re-run on its own, and every verdict is in DESK-RUN.json.
#
# Steps (every line starts "AIR-DESK "; a refusal is "AIR-DESK REFUSED <step>: <shape>", exit 2; lock busy exit 4):
#   1 the tar: sha256 equals --tar-sha256; members are regular files and directories under desk-src/ only
#   2 the copy: COPY.sha256 covers every file; every copied file equals its span inventory's line; each inventory
#     equals the conf's digest and line count; COPY.json's spans equal the conf's; no denied name but the meter exception
#   3 the conf against the committed record at --main: the span index's canonical sha256 is INDEX_SHA256, the conf's
#     18 rows equal its attempt/kit/legs/kit sha256 in order, the sample is DRAW_SAMPLE, and each inventory's digest
#     and line count equal the Check-printed ones. A printed-digest mismatch is HOLD R2 (the pending A02 ruling for
#     chain[9] and chain[15]), never silently passed: the span's desk is built and cannot be signed until the ruling
#   4 the pin: HEAD is 2d347f721, status clean, and desk.py, stops.py, queue.py, kit.py, kit_v11.py, legs.py equal
#     every kit's frozen hashes; the kits from 8c7f11535 equal their sha256 (and the receipts' kit sha256)
#   5 per span, in index order: scripts/air/cadence_desk.py build --kit (WITH --kit, never --adapter) into
#     <evid>/align-v4-campaign/desk-<attempt>/auto, then the identity checks (desk-final conditions), the receipt
#     proof and the verdict (late_desk.decide), THEN the Q1 print (HAND-TABLE/q1print.py) into q1/, and OPENED.txt,
#     RESULT.json and REPORT.md (PROPOSED). A span that fails is HELD and the run goes on: it never stops mid-run
#   6 DESK-RUN.json in --work (all 18 verdicts, held spans included); the pin is clean again; one line per span.
#     Exit 0, or 3 when any span is HELD or a Q1 print failed (after the whole run), 2 if the pin changed.
#     The one stop: if a desk cannot take the quiet lock (rc 4), that span and every later one are NOT RUN (each a full
#     row in DESK-RUN.json; the lock-hit span's desk directory, made by this run, is removed), and the exit is 4
#
# Desk-final verdict per span (RESULT.json desk_final; RL-218 section 4.1 as RL-250 Q2 item 4 reads it):
#   FINAL       built, identity checks true, no hold, and stops.json [] or disposed (non-sampled spans)
#   HAND OWED   as FINAL, sampled span: HAND-TABLE/run_hand.sh must agree before it can be signed
#   HOLD R2     as FINAL or HAND OWED, but the inventory's digest is not the Check-printed one (RL-249, pending)
#   HELD        RL-250 Q2 item 5: a REFUSAL, an INSTRUMENT_FAULT or any other code; a LEG_OVERTIME or
#               CONTAMINATED_REDOS without the receipt proof; a desk that did not build; an identity check false.
#               (A hand DISAGREE also makes a sampled span HELD: build_result.py.) Never signed; it comes to the chair
# Stop disposition (RESULT.json desk_final.stop_disposition): none (stops.json []); disposed (only LEG_OVERTIME and/or
# CONTAMINATED_REDOS, and the receipt shows restore lines read back and feeds proven stopped: late_desk.receipt_proof;
# the desk slot reads admissible and sign.py adds Q1 item 5's line); held. The Q1 print gates nothing (Q3 item 6).
set -euo pipefail
umask 022
export LC_ALL=C
unset PYTHONPATH PYTHONHOME PYTHONSTARTUP PYTHONUSERBASE PYTHONSAFEPATH
SELF=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)/$(basename "${BASH_SOURCE[0]}")
SEAT=$(dirname "$SELF")
PY=$(command -v python3.13) || { echo "AIR-DESK REFUSED env: python3.13 is not on PATH"; exit 2; }

HELPER=$(cat <<'PY'
import argparse, ast, datetime, hashlib, json, os, re, shutil, subprocess, sys, tarfile, time
from pathlib import Path

FROZEN = "2d347f721552fe03bdd19f113e7bad7a7c24908e"
KIT_COMMIT = "8c7f11535"
KITS = {"f2-inst-01": ("651d1815ca87ee23640a8db1483d4ecaf42d70d029855ad03c14bfa076116f2b",
                       "docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/item-drafts-f2/f2-inst-01.v1.1.json"),
        "f2-inst-02": ("cfd03677e3629b34a8bcd794a623ee3eaae1033408492eb1d1ddb3229273ed65",
                       "docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/item-drafts-f2-0203/f2-inst-02/f2-inst-02.v1.1.json"),
        "f2-inst-03": ("286842217313e13ac5f8f25917b3325e3e512cd621b90b78b6201d331e9dcf25",
                       "docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/item-drafts-f2-0203/f2-inst-03/f2-inst-03.v1.1.json")}
INDEX_MODULE = "joulewise/cadence_looks/inst01_span_index.py"
RECORD = "docs/research-audits/2026-11-10-fable/evidence/align-v4-campaign/looks/lm-inst-01.input-record.json"
CODE = ("joulewise/cadence/desk.py", "joulewise/cadence/stops.py", "joulewise/cadence/queue.py",
        "joulewise/cadence/kit.py", "joulewise/cadence/kit_v11.py", "joulewise/cadence/legs.py")
DESK_CLI = "scripts/air/cadence_desk.py"
METER_PATH = "desk-bundle/span/meter.json"
DENY = re.compile(r"(?i)energy|power|joule|watt|meter|km003c|stream|transcript|turns|episode|trace|events|hazard"
                  r"|telemetry|battery|slot|restricted|withheld|seal|registration|secret|sample|(?:^|/)keys?(?:[/._-]|$)"
                  r"|\.(?:csv|enc|tgz|tar|bin|npz|npy|parquet|plist|log|gz|zst|xz|zip)$")
HAND = Path(os.environ["AIR_DESK_SEAT"]) / "HAND-TABLE"
import importlib.util
_spec = importlib.util.spec_from_file_location("late_desk", HAND / "late_desk.py")
late = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(late)   # RL-250's lines, the receipt proof and the verdict rule (shared with sign.py)


class Refused(Exception):
    pass


def say(text):
    print(f"AIR-DESK {text}", flush=True)


def stop(step, shape):
    raise Refused(f"{step}: {shape}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fsha(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def git(repo, *args, binary=False):
    run = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=120)
    if run.returncode:
        stop("git", f"git {' '.join(args[:2])} failed in {repo}")
    return run.stdout if binary else run.stdout.decode()


def canonical_sha256(value):   # inst01_span_index.canonical_sha256, verbatim rule
    return sha(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def read_conf(path):
    spans, c = [], {}
    for raw in Path(path).read_text().splitlines():
        parts = raw.split()
        if not parts or parts[0].startswith("#"):
            continue
        if parts[0] == "SPAN" and len(parts) == 8:
            _, att, kit, d, sums, lines, legs, mark = parts
            spans.append({"attempt": att, "kit": kit, "dir": d, "sums": sums, "lines": int(lines),
                          "legs": legs.split(","), "sampled": mark == "sample"})
        elif parts[0] != "SPAN":
            c[parts[0]] = parts[1:]
        else:
            stop("conf", "a SPAN line is not 8 fields")
    if len(spans) != 18:
        stop("conf", "not 18 SPAN lines")
    return spans


def module_constants(text):
    out = {}
    for node in ast.parse(text).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id in ("INDEX_SHA256", "DRAW_SAMPLE", "DRAW_SEED", "FROZEN_PIN"):
                out[node.targets[0].id] = ast.literal_eval(node.value)
    return out


def span_names(attempt):
    m = re.fullmatch(r"cq-(.+)-a(\d+)", attempt)
    return m.group(1), int(m.group(2))


def base_row(s, verdict, held_reasons, desk_rc=None):
    """Every DESK-RUN.json row has these keys, whether the span ran, failed or did not run (RL-250 Q3 item 4)."""
    return {"attempt": s["attempt"], "kit": s["kit"], "legs": s["legs"], "sampled": s["sampled"], "desk_rc": desk_rc,
            "desk_dir": None, "stops": None, "disposition": None, "disposal_line": None, "receipt_proof": None,
            "receipt_proof_false": None, "admitted": None, "identity": None, "identity_line": None, "q1_print": None,
            "verdict": verdict, "hold": None, "held_reasons": held_reasons}


def q1_parse(stdout, legs):
    """q1print.py's lines: the soak reference line and one JSON object per leg. Raises on anything else."""
    got = {}
    for line in stdout.splitlines():
        if line.startswith("soak_reference"):
            got["soak_reference_line"] = line
        elif line.strip():
            key, _, value = line.partition(" ")
            got[key] = json.loads(value)
    if "soak_reference_line" not in got or not all(isinstance(got.get(l), dict) for l in legs):
        raise ValueError("the print does not hold the soak reference line and one object per leg")
    return got


def q1_record(q1, legs, att):
    """RESULT.json RL158_Q1 from the parsed print. Raises on a missing field; the caller records a failed print."""
    return {
        "print": "q1/q1print.out: the soak reference, each leg's own capture, each leg's G0 release reading and "
                 "G0 wait (thermal sensor readings only; own-shaped legs, no consumer)",
        "gates": "nothing (RL-250 Q3 item 6): no verdict or signature reads these values",
        "soak_reference_line": q1["soak_reference_line"],
        "own_captures": {l: q1[l].get("own_reference") for l in legs},
        "release_readings": {l: (q1[l].get("g0") or {}).get("release") for l in legs},
        "g0_wait_s": {l: (round(q1[l]["g0"]["duration_s"], 1) if q1[l].get("g0") else None) for l in legs},
        "g0_reference_equals_own_capture": {l: q1[l].get("g0_reference_equals_own_capture") for l in legs},
        "marks": "none: every leg is own-shaped (g0_shape own, q600); no span reference is consumed, so no "
                 "'reference from a redo' or 'reference from an excluded leg' mark",
        "completion_record_draft": f"cadence-standing/q1/{att}.json (joulewise.cadence_q1_record.v1; written by "
                                   "HAND-TABLE/sign.py at signature)"}


def main():
    ap = argparse.ArgumentParser()
    for name in ("tar", "tar-sha256", "conf", "clone", "pin", "evid", "work"):
        ap.add_argument("--" + name, required=True)
    ap.add_argument("--r1", required=True)
    ap.add_argument("--ruling", default=late.RULING)
    ap.add_argument("--lock")
    ap.add_argument("--main", default="origin/main")
    ap.add_argument("--synthetic", action="store_true")
    a = ap.parse_args()
    tar, conf, clone, pin, evid, work = (Path(x).resolve() for x in (a.tar, a.conf, a.clone, a.pin, a.evid, a.work))
    started = datetime.datetime.now().astimezone()
    say(f"0 START {started.isoformat(timespec='seconds')} host {os.uname().nodename.split('.')[0]}"
        + ("  SYNTHETIC (test world: mock receipts accepted; printed digests not compared)" if a.synthetic else ""))
    say(f"0 helper sha256 {sha(Path(__file__).read_bytes()) if '__file__' in globals() else 'inline'}; "
        f"q1print.py sha256 {fsha(HAND / 'q1print.py')}; late_desk.py sha256 {fsha(HAND / 'late_desk.py')}")
    try:
        r1_path = Path(a.r1).resolve(strict=True)
        r1_bytes = r1_path.read_bytes()
        line1, template, source_number = late.lines(r1_bytes.decode("utf-8"), a.ruling, allow_draft=a.synthetic)
    except (OSError, UnicodeDecodeError, late.LateDeskError) as error:
        stop("r1", f"the ruling text gives no late-desk lines ({error})")
    ruling = {"number": a.ruling, "text": str(r1_path), "text_sha256": sha(r1_bytes), "source_number": source_number,
              "synthetic": a.synthetic, "q1_item4_line": line1, "q1_item5_template": template}
    say(f"0 ruling {a.ruling} text sha256 {ruling['text_sha256']} ({r1_path.name}"
        + (f"; draft number {source_number} replaced" if source_number != a.ruling else "") + "); Q1 item 4 line sha256 "
        f"{sha(line1.encode())}")
    spans = read_conf(conf)
    say(f"0 conf sha256 {fsha(conf)} {conf}")

    # 1 the tar
    if not re.fullmatch(r"[0-9a-f]{64}", a.tar_sha256):
        stop("args", "--tar-sha256 is not 64 lowercase hex")
    if fsha(tar) != a.tar_sha256:
        stop("tar", "sha256 is not the magistrate's printed digest")
    if work.exists():
        stop("work", f"{work} exists; the extraction is made once into a new directory")
    for s in spans:
        if (evid / "align-v4-campaign" / f"desk-{s['attempt']}").exists():
            stop("evid", f"desk-{s['attempt']} already exists under the evidence root")
    # the module's own default (desk.QUIET_LOCK at the pin) unless a test passes a scratch lock; read, never imported
    m = re.search(r'^QUIET_LOCK = Path\("([^"]+)"\)$', (pin / "joulewise/cadence/desk.py").read_text(), re.M)
    if not m:
        stop("lock", "desk.QUIET_LOCK not found at the pin")
    lock = Path(a.lock).resolve() if a.lock else Path(m.group(1))
    if lock.exists():   # before anything is written: a held lock leaves --work unmade, so the same command can re-run
        stop("lock", f"{lock} exists (held or stale); the lead clears it with identity evidence")
    work.mkdir(parents=True, mode=0o700)
    with tarfile.open(tar) as t:
        members = t.getmembers()
        for m in members:
            parts = m.name.split("/")
            if (m.name.startswith("/") or ".." in parts or parts[0] != "desk-src"
                    or not (m.isfile() or m.isdir())):
                stop("tar", "a member is not a regular file or directory under desk-src/")
        t.extractall(work, filter="data")
    say(f"1 OK tar {tar.name} sha256 {a.tar_sha256} bytes {tar.stat().st_size}; "
        f"{sum(m.isfile() for m in members)} files extracted into {work / 'desk-src'}")

    # 2 the copy
    src = work / "desk-src"
    listed = {}
    for line in (src / "COPY.sha256").read_text().splitlines():
        digest, rel = line.split("  ./", 1)
        listed[rel] = digest
    files = {p.relative_to(src).as_posix() for p in src.rglob("*") if p.is_file() or p.is_symlink()}
    if files != set(listed) | {"COPY.sha256"}:
        stop("copy", "desk-src's files are not exactly COPY.sha256's list")
    for rel, digest in listed.items():
        if fsha(src / rel) != digest:
            stop("copy", f"{rel} does not equal COPY.sha256")
    copy = json.loads((src / "COPY.json").read_text())
    for s, cs in zip(spans, copy["spans"], strict=True):
        if (cs["attempt"], cs["kit"], cs["dir"], cs["legs"], cs["sampled"], cs["sums_sha256"]) != (
                s["attempt"], s["kit"], s["dir"], s["legs"], s["sampled"], s["sums"]):
            stop("copy", f"COPY.json's span {cs['attempt']} is not the conf's")
        inv_raw = (src / "inv" / f"{s['attempt']}.SHA256SUMS").read_bytes()
        if sha(inv_raw) != s["sums"] or inv_raw.count(b"\n") != s["lines"]:
            stop("copy", f"{s['attempt']}: the copied inventory is not the conf's digest and line count")
        inv = dict(reversed(line.split("  ./", 1)) for line in inv_raw.decode().splitlines())
        here = sorted(p.relative_to(src / s["attempt"]).as_posix() for p in (src / s["attempt"]).rglob("*") if p.is_file())
        if here != sorted(f["path"] for f in cs["files"]):
            stop("copy", f"{s['attempt']}: the span's files are not COPY.json's list")
        for rel in here:
            if inv.get(rel) != fsha(src / s["attempt"] / rel):
                stop("copy", f"{s['attempt']}: {rel} is not its inventory line")
            if DENY.search(rel) and rel != METER_PATH:
                stop("copy", f"{s['attempt']}: a copied name is in the energy/power/meter/stream/transcript class")
        s["inv"], s["files"] = inv, cs["files"]
    # RL-175 E: the key scan runs first, on the reader's side too (the dev keyscan.py, names only, never a value)
    (work / "keyscan").mkdir()
    for s in spans:
        names = sorted(f["path"] for f in s["files"])
        scan = subprocess.run(["python3.13", "-I", "-B", str(HAND / "keyscan.py"), *names], cwd=src / s["attempt"],
                              capture_output=True, text=True, timeout=300, env={"PATH": os.environ["PATH"], "LC_ALL": "C"})
        (work / "keyscan" / f"{s['attempt']}.list").write_text("\n".join(names) + "\n")
        (work / "keyscan" / f"{s['attempt']}.out").write_text(scan.stdout)
        rows = scan.stdout.splitlines()
        bad = [r.split()[0] for r in rows if " ERR " in r or not re.search(r"HITS=(\[.*\])$", r)
               or set(ast.literal_eval(re.search(r"HITS=(\[.*\])$", r).group(1))) - {"ac_powermode"}]
        if scan.returncode or len(rows) != len(names) or bad:
            stop("keys", f"{s['attempt']}: key scan finds {len(bad)} file(s) with a denied key name or unreadable")
    say(f"2 OK copy: {len(listed) - 1 - 18} span files and 18 inventories equal COPY.sha256 and their inventory "
        f"lines; COPY.json spans equal the conf; no denied name (meter exception {METER_PATH} only); key scan "
        "(keyscan.py, names only) over every copied file first: hits ac_powermode only")

    # 3 the conf against the committed record
    main_commit = git(clone, "rev-parse", a.main + "^{commit}").strip()
    consts = module_constants(git(clone, "show", f"{main_commit}:{INDEX_MODULE}"))
    record = json.loads(git(clone, "show", f"{main_commit}:{RECORD}"))
    index = record["span_index"]
    if canonical_sha256(index) != consts["INDEX_SHA256"]:
        stop("index", "the record's span index is not the one INDEX_SHA256 closes")
    if consts["FROZEN_PIN"] != FROZEN:
        stop("index", "FROZEN_PIN is not pin A")
    if tuple(s["attempt"] for s in spans if s["sampled"]) != tuple(consts["DRAW_SAMPLE"]):
        stop("index", "the conf's sample is not DRAW_SAMPLE")
    holds = {}
    # RL-193 section 6 (the record's lost_positions): 34 of 36 admitted; f2-inst-02 L005 and f2-inst-03 L007 are
    # not_qualified:loaded. The desk's admission must say the same, or the span comes to the lead (NOT FINAL)
    lost = {}
    for entry in record["lost_positions"]:
        lost.setdefault(entry["attempt_id"], []).append(entry["leg_id"])
    for s, row in zip(spans, index, strict=True):
        s["lost"] = sorted(lost.get(s["attempt"], []))
        if (row["attempt_id"], row["kit_id"], row["legs"], row["kit_sha256"]) != (
                s["attempt"], s["kit"], s["legs"], KITS[s["kit"]][0]):
            stop("index", f"conf span {s['attempt']} is not span index row {row['attempt_id']} (attempt, kit, legs, kit sha256)")
        s["row"] = row
        if a.synthetic:
            continue
        head, _, tail = row["offload_manifest_sha256_printed"].partition("…")
        if row["offload_manifest_files_printed"] != s["lines"]:
            stop("index", f"{s['attempt']}: inventory line count is not the Check-printed file count")
        if not (s["sums"].startswith(head) and s["sums"].endswith(tail)):
            holds[s["attempt"]] = (f"HOLD R2: inventory sha256 {s['sums'][:8]}…{s['sums'][-4:]} is not the Check-printed "
                                   f"{row['offload_manifest_sha256_printed']} (item {row['check_item']['number']}); the "
                                   "pending A02 ruling decides whether this staged inventory authenticates the span")
    say(f"3 OK conf = span index at {a.main} {main_commit[:12]} (INDEX_SHA256 {consts['INDEX_SHA256'][:12]}…, 18 rows, "
        f"sample = DRAW_SAMPLE seed {consts['DRAW_SEED']}); printed digests: "
        + ("not compared (synthetic)" if a.synthetic else f"{18 - len(holds)} equal, {len(holds)} HOLD R2 {sorted(holds)}"))

    # 4 the pin and the kits
    head = git(pin, "rev-parse", "HEAD").strip()
    if head != FROZEN:
        stop("pin", f"HEAD {head[:12]} is not pin A {FROZEN[:12]}")
    if git(pin, "status", "--porcelain", "--untracked-files=all").strip():
        stop("pin", "the pin checkout is not clean")
    kits = {}
    for kit_id, (kit_sha, path) in KITS.items():
        data = git(clone, "show", f"{KIT_COMMIT}:{path}", binary=True)
        if sha(data) != kit_sha:
            stop("kit", f"{kit_id} at {KIT_COMMIT} is not sha256 {kit_sha[:12]}")
        kit = json.loads(data)
        for rel in CODE:
            want = kit["frozen"]["paths"].get(rel)
            if want is None or fsha(pin / rel) != want:
                stop("pin", f"{rel} at the pin is not {kit_id}'s frozen hash")
        kits[kit_id] = (data, kit)
    say(f"4 OK pin {pin} HEAD {FROZEN[:12]} clean; {len(CODE)} desk/runner modules equal all three kits' frozen hashes; "
        f"{DESK_CLI} sha256 {fsha(pin / DESK_CLI)[:12]}…; kits from {KIT_COMMIT} equal their sha256")
    if lock.exists():
        stop("lock", f"{lock} exists (held or stale); the lead clears it with identity evidence")

    # 5 per span, in index order. A span that fails in any way is HELD and published; the run goes on (RL-250 Q3 item 4)
    camp = evid / "align-v4-campaign"
    table, lock_busy = [], None
    for s in spans:
        if lock_busy:
            table.append(base_row(s, "NOT RUN", [f"not run: the quiet lock was taken at {lock_busy}"]))
            continue
        try:
            row = span_run(s, src=src, camp=camp, kits=kits, holds=holds, lock=lock, pin=pin, work=work, tar=tar, a=a,
                           started=started, main_commit=main_commit, ruling=ruling)
        except Exception as error:   # a tool fault on one span (RL-250 Q3 item 5: fixed, then all 18 re-run)
            text = f"AIR-DESK error on this span: {type(error).__name__}: {error}"[:400]
            row = base_row(s, "HELD", [text])
            desk = camp / f"desk-{s['attempt']}"
            if desk.is_dir():   # marked: this partial desk is no desk-final
                (desk / "AIR-DESK-ERROR.txt").write_text(text + "\n")
                row["desk_dir"] = desk.name
        if row.get("lock"):
            lock_busy = s["attempt"]
            say(f"REFUSED lock: {s['attempt']}: the desk could not take the quiet lock ({row['detail']}); its desk "
                "directory is removed; no further desk runs; DESK-RUN.json records the run as incomplete")
            row = base_row(s, "NOT RUN", [f"not run: the desk could not take the quiet lock (rc 4; {row['detail']}); "
                                          "its desk directory, made by this run, was removed"], desk_rc=4)
        table.append(row)
        if row["verdict"] != "NOT RUN":
            say(f"5 {row['attempt']:<30} desk rc {row['desk_rc']} stops {row.get('stops')} admitted {row.get('admitted')} "
                f"identity {row.get('identity_line', '-')} q1 {'ok' if row.get('q1_print') else 'FAILED'} -> "
                f"{row['verdict']}{' (sampled)' if row['sampled'] else ''}"
                + (f" [stop {row['disposition']}]" if row.get("disposition") not in (None, "none") else "")
                + (f" HELD: {'; '.join(row['held_reasons'])}" if row["verdict"] == "HELD" else ""))

    # 6 publish every verdict, then the pin check and the exit code
    try:
        pin_ok = (not git(pin, "status", "--porcelain", "--untracked-files=all").strip()
                  and git(pin, "rev-parse", "HEAD").strip() == FROZEN)
    except Refused:
        pin_ok = False
    verdicts = ("FINAL", "HAND OWED", "HOLD R2", "HELD", "NOT RUN")
    counts = {v: sum(1 for r in table if r["verdict"] == v) for v in verdicts}
    held = [r["attempt"] for r in table if r["verdict"] == "HELD"]
    not_run = [r["attempt"] for r in table if r["verdict"] == "NOT RUN"]
    disposed = [r["attempt"] for r in table if r.get("disposition") == "disposed"]
    q1_failed = [r["attempt"] for r in table if r["verdict"] != "NOT RUN" and r.get("q1_print") is False]
    doc = {"schema": "joulewise.a02_row7_air_desk_run.v2", "started": started.isoformat(timespec="seconds"),
           "ended": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "tar": str(tar),
           "tar_sha256": a.tar_sha256, "conf_sha256": fsha(conf), "main": main_commit, "pin": FROZEN,
           "synthetic": a.synthetic, "ruling": ruling, "complete": lock_busy is None, "pin_clean_after": pin_ok,
           "counts": counts, "held": held, "not_run": not_run, "lock_taken_at": lock_busy, "disposed": disposed,
           "q1_print_failed": q1_failed,
           "rule": "RL-250 Q3 item 4: all 18 spans in one run, in index order; every verdict published, stopped and "
                   "held spans included. Q3 item 6: the Q1 print gates nothing (verdicts are decided before it runs)",
           "spans": table}
    (work / "DESK-RUN.json").write_text(json.dumps(doc, indent=1) + "\n")
    say(f"6 DESK-RUN.json in {work}: verdicts {counts}; disposed {disposed or 'none'}; held {held or 'none'}"
        + (f"; Q1 print FAILED {q1_failed}" if q1_failed else ""))
    if lock_busy:
        return 4
    if not pin_ok:
        say("REFUSED pin: the pin checkout changed during the run (DESK-RUN.json written)")
        return 2
    if held or q1_failed:
        say(f"HELD: {len(held)} span(s) held{' and Q1 print failures' if q1_failed else ''}; nothing held is signed; "
            "each comes to the chair as a count and a shape (RL-250 Q2 item 5); exit 3 after the whole run")
        return 3
    say("6 OK pin clean after")
    say("DONE: next HAND-TABLE/run_hand.sh on the 5 sampled spans, then HAND-TABLE/sign.py per span, then "
        "HAND-TABLE/rollup.py (ROW7-PLAN.md section 6)")
    return 0


def span_run(s, *, src, camp, kits, holds, lock, pin, work, tar, a, started, main_commit, ruling):
    att = s["attempt"]
    span_id, attempt_no = span_names(att)
    desk = camp / f"desk-{att}"
    (desk / "auto").mkdir(parents=True)
    kit_data, kit = kits[s["kit"]]
    (desk / "kit.json").write_bytes(kit_data)
    for ext in ("list", "out"):
        shutil.copyfile(work / "keyscan" / f"{att}.{ext}", desk / f"keyscan.{ext}")
    tmp = work / "tmp" / att
    tmp.mkdir(parents=True)
    argv = ["python3.13", "-B", DESK_CLI, "build", "--plan-id", att, "--input", str(src / att / "desk-bundle"),
            "--out", str(desk / "auto"), "--kit", str(desk / "kit.json"), "--lock", str(lock)]
    env = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/"), "LC_ALL": "C", "TMPDIR": str(tmp)}
    run = subprocess.run(argv, cwd=pin, env=env, capture_output=True, text=True, timeout=600)
    (desk / "desk.stdout").write_text(run.stdout + (("STDERR " + run.stderr) if run.stderr.strip() else ""))
    rc = run.returncode
    if rc == 4:   # the desk could not take the quiet lock. This desk directory was made by this run a moment ago (step 1
        # refuses an existing one) and holds only AIR-DESK's own copies: removed, so no partial desk is left
        detail = run.stdout.strip()[:160]
        shutil.rmtree(desk)
        return {"lock": True, "detail": detail}
    built = rc in (0, 3) and all((desk / "auto" / n).is_file() for n in ("desk_summary.json", "stops.json"))
    auto = {}
    if built:
        auto = {"summary": json.loads((desk / "auto" / "desk_summary.json").read_text()),
                "stops": json.loads((desk / "auto" / "stops.json").read_text())}
    # identity checks (the desk-final conditions the copy can show)
    rec = json.loads((src / att / "runner_receipt.json").read_text())
    plan = json.loads((src / att / "span_plan.json").read_text())
    ident = {
        "receipt_equals_inventory_line": s["inv"].get("runner_receipt.json") == fsha(src / att / "runner_receipt.json"),
        "span_plan_equals_inventory_line": s["inv"].get("span_plan.json") == fsha(src / att / "span_plan.json"),
        "desk_inputs_equal_inventory_lines": all(
            s["inv"].get(f["path"]) == f["sha256"] for f in s["files"] if f["tier"] == "desk"),
        "receipt_kit_is_the_kit": rec.get("kit") == {"campaign_id": s["kit"], "sha256": KITS[s["kit"]][0],
                                                     "frozen_commit": FROZEN},
        "receipt_roster_is_the_index_roster": rec.get("roster") == s["legs"],
        "span_plan_roster_is_the_index_roster": [l["leg_id"] for l in plan.get("legs", [])] == s["legs"],
        "receipt_not_mock": rec.get("mock") is False or a.synthetic,
        "desk_plan_id_and_adapter": built and auto["summary"].get("plan_id") == att
                                    and auto["summary"].get("adapter") == kit["desk"]["adapter"] == "leg-summary-v1",
        "desk_legs_are_the_roster": built and [l["leg_id"] for l in auto["summary"]["legs"]] == s["legs"],
        "desk_result_is_the_receipt_result": built and auto["summary"].get("result") == rec.get("span_result"),
        "desk_meter_is_the_receipt_meter": (built and isinstance(rec.get("meter"), dict) and bool(rec["meter"])
                                            and isinstance(auto["summary"].get("meter"), dict)
                                            and {k: auto["summary"]["meter"].get(k) for k in rec["meter"]}
                                            == rec["meter"]),
        "desk_unadmitted_are_the_record_lost_positions": built and sorted(
            l["leg_id"] for l in auto["summary"]["legs"] if not l.get("admitted")) == s["lost"],
    }
    stops = auto.get("stops") if built else None
    admitted = [l["leg_id"] for l in auto["summary"]["legs"] if l.get("admitted")] if built else []
    # RL-250 Q2 items 4 and 5: the verdict and the stop disposition, decided BEFORE the Q1 print runs (Q3 item 6)
    proof = late.receipt_proof(rec)
    verdict, disposition, held = late.decide(built=built, stops=stops or [], identity_ok=all(ident.values()),
                                             proof=proof, hold=holds.get(att), sampled=s["sampled"])
    if not built:
        why = (run.stdout.strip().splitlines() or ["no output"])[0][:200]
        held[0] = (f"the desk did not build (rc {rc}: {why})" if rc == 1 and run.stdout.startswith("REFUSE ") else
                   f"the desk did not build (rc {rc} without a REFUSE line: a crash, not a desk verdict; desk.stdout)")
    line2 = late.disposal_line(stops, ruling["q1_item5_template"]) if disposition == "disposed" else None
    # Q1 print (every span), after the verdict: nothing it prints is read by any verdict or signature, and nothing
    # it does can change one (RL-250 Q3 item 6): any failure, a non-zero exit, unparsable output or a missing field,
    # is recorded as a failed print (q1/q1print.err, DESK-RUN.json q1_print_failed) and the verdict stands
    (desk / "q1").mkdir()
    q1_result = None
    try:
        shutil.copyfile(HAND / "q1print.py", desk / "q1" / "q1print.py")
        q1 = subprocess.run(["python3.13", "-I", "-B", str(HAND / "q1print.py"), str(src / att)], capture_output=True,
                            text=True, timeout=300, env={"PATH": os.environ["PATH"], "LC_ALL": "C", "TMPDIR": str(tmp)})
        (desk / "q1" / "q1print.out").write_text(q1.stdout)
        if q1.returncode:
            raise RuntimeError(f"q1print.py exit {q1.returncode}; stderr: {q1.stderr[-4000:]}")
        q1_result = q1_record(q1_parse(q1.stdout, s["legs"]), s["legs"], att)
    except Exception as error:
        (desk / "q1" / "q1print.err").write_text(f"Q1 print FAILED (gates nothing): {type(error).__name__}: {error}\n")
    stops_sha = fsha(desk / "auto" / "stops.json") if built else None
    write_span(desk, s, att, span_id, attempt_no, rc, auto, ident, verdict, disposition, held, proof, line2,
               stops_sha, holds.get(att), admitted, q1_result, kit, rec, main_commit, tar, a, started, ruling)
    row = base_row(s, verdict, held, desk_rc=rc)
    row.update(desk_dir=desk.name, stops=[x["code"] for x in stops] if stops else ([] if built else None),
               disposition=disposition, disposal_line=line2,
               receipt_proof=all(proof.values()), receipt_proof_false=[k for k, v in proof.items() if not v],
               admitted=f"{len(admitted)}/{len(s['legs'])}", identity=all(ident.values()),
               identity_line="ok" if all(ident.values()) else [k for k, v in ident.items() if not v],
               q1_print=q1_result is not None, hold=holds.get(att))
    return row


def write_span(desk, s, att, span_id, attempt_no, rc, auto, ident, verdict, disposition, held, proof, line2,
               stops_sha, hold, admitted, q1_result, kit, rec, main_commit, tar, a, started, ruling):
    now = datetime.datetime.now().astimezone()
    stops = auto.get("stops")
    legs = s["legs"]
    opened = [f for f in s["files"] if f["tier"] in ("desk", "ident", "q1")]
    lines = [f"{started.strftime('%Y-%m-%d %H:%M:%S %Z')} NOTE automatic desk for {att} ({s['kit']}, kit "
             f"{s['kit']}.v1.1) on the Air by AIR-DESK.sh; PROPOSED, the lead signs.",
             f"NOTE data: the magistrate's desk copy (MBP-COPY.sh), tar {tar.name} sha256 {a.tar_sha256}; span "
             f"directory {s['dir']}; every copied file equals its line in the span's staged inventory "
             f"({s['sums']}, {s['lines']} lines; item 741).",
             f"NOTE code: desk at pin A {FROZEN} (clean before and after; desk.py, stops.py, queue.py, kit.py, kit_v11.py, "
             f"legs.py equal the kit's frozen hashes); kit.json = git show {KIT_COMMIT}:{KITS[s['kit']][1]} "
             f"(sha256 {KITS[s['kit']][0]}, asserted); span index at {main_commit[:12]}.",
             f"NOTE ruling: {ruling['number']} (late desk), text {Path(ruling['text']).name} sha256 {ruling['text_sha256']}.",
             f"KEYS-ONLY first (HAND-TABLE/keyscan.py, the dev script, over every copied file of the span; list "
             f"keyscan.list, output keyscan.out): {len(s['files'])} files, hits ac_powermode only; the magistrate's copy "
             "had key-scanned the same files (MBP-COPY.sh step 5). No file was opened for values before the scan.",
             f"DESK (scripts/air/cadence_desk.py build --kit, never --adapter; AIR-QUIET.lock taken by the desk) reads "
             f"desk-bundle/legs/*/leg_summary.json and desk-bundle/span/{{meter,result}}.json -> auto/ (rc {rc}; desk.stdout).",
             "OPEN identity and receipt proof (AIR-DESK.sh): runner_receipt.json (kit, roster, mock, span_result, meter, "
             "steps, feeds), span_plan.json (roster) -> RESULT.json identity and desk_final.stop_disposition.",
             "OPEN q1/q1print.py: runner_receipt.json (roster), soak/soak_reference.json, soak/idle_soak/sensors/"
             "align_thermal.jsonl, legs/*/leg_record.json, counted outputs/{align_thermal.jsonl, "
             "align_window_reference.json} (thermal sensor readings and G0 rows only) -> q1/q1print.out. It runs after "
             "the verdict; no verdict or signature reads it (RL-250 Q3 item 6).",
             "NOT IN THE COPY (so never opened): every energy, power, meter-sample, stream, powermetrics, transcript, "
             "turns, episode, telemetry, battery, hazard, withheld, slot and log file; runtime results and custody; "
             "leg specs. No energy value printed. No SSH. No commit, push or PR by the script.",
             "", "sha256 of every opened data file (each equals its inventory line: yes)"]
    lines += [f"{f['sha256']}  {f['path']}  inventory=OK" for f in sorted(opened, key=lambda f: f["path"])]
    (desk / "OPENED.txt").write_text("\n".join(lines) + "\n")
    summary = auto.get("summary") or {}
    codes = [x["code"] for x in stops] if stops else []
    final_basis = (f"desk rc {rc}; stops.json {stops}; {len(admitted)} of {len(legs)} admitted "
                   f"({', '.join(l for l in legs if l not in admitted) or 'none'} not admitted); identity "
                   f"{'all true' if all(ident.values()) else [k for k, v in ident.items() if not v]}; receipt proof "
                   f"{'all true' if all(proof.values()) else [k for k, v in proof.items() if not v]}")
    out = {
        "plan_id": att, "span": span_id, "attempt": attempt_no, "legs": legs,
        "built": f"{now.strftime('%Y-%m-%d %H:%M %Z')} on the Air (AIR-DESK.sh for the lead; PROPOSED)",
        "work_order": f"items {s['row']['issue_item']['number']} (issue), {s['row']['check_item']['number']} (Check); "
                      f"item 741 (raw directory and inventory); origin/main",
        "data": f"desk copy {s['dir']} from tar sha256 {a.tar_sha256} (every copied file equals its staged inventory "
                f"line; inventory sha256 {s['sums']}, {s['lines']} lines)",
        "code": f"{FROZEN} (pin A, detached, git status empty before and after)",
        "kit": {"source": f"git show {KIT_COMMIT}:{KITS[s['kit']][1]}, copied outside the checkout (kit.json)",
                "sha256": KITS[s["kit"]][0], "sha_asserted": True, "receipt_kit": rec.get("kit")},
        "desk_command": f"TMPDIR=<work>/tmp/{att} python3.13 -B scripts/air/cadence_desk.py build --plan-id {att} "
                        f"--input <copy>/{att}/desk-bundle --out <desk>/auto --kit <desk>/kit.json (rc {rc}; WITH --kit, "
                        "never --adapter; AIR-QUIET.lock)",
        "desk_rc": rc, "desk_stops_json": stops,
        "desk_legs": [{k: l.get(k) for k in ("leg_id", "admitted", "g0_outcome", "g0_s", "band_reached", "attempts",
                                              "contaminated_redos", "redo_reasons", "g0_shape", "g0_role")}
                      for l in summary.get("legs", [])],
        "identity": ident,
        "desk_final": {"verdict": verdict,
                       "status": ("HELD (never signed; RL-250 Q2 item 5: it comes to the chair as a count and a shape)"
                                  if verdict == "HELD" else "PROPOSED (the lead signs)"),
                       "desk_slot": "held" if verdict == "HELD" else "admissible",
                       "meaning": ("automatic desk on the copy, identity checks true, and auto/stops.json [] or its stop "
                                   "disposed of (RL-218 section 4.1 as RL-250 Q2 item 4 reads 'open': not disposed of)"
                                   + ("; sampled span: the hand table must agree before signature" if s["sampled"] else "")),
                       "basis": final_basis, "hold": hold, "held_reasons": held,
                       "stop_disposition": {
                           "disposition": disposition, "codes": codes,
                           "details": [x["detail"] for x in stops] if stops else [],
                           "stops_json_sha256": stops_sha, "receipt_proof": proof, "line": line2,
                           "rule": ("RL-250 Q2 item 4: only LEG_OVERTIME and/or CONTAMINATED_REDOS, and the receipt "
                                    "shows restore lines read back and feeds proven stopped: disposed, the desk slot "
                                    "admissible, signed with Q1 item 5's line (codes and detail copied from "
                                    "auto/stops.json by HAND-TABLE/late_desk.py); Q2 item 5: anything else HELD")}},
        "late_desk": {"ruling": ruling["number"], "text_sha256": ruling["text_sha256"],
                      "source_number": ruling["source_number"], "synthetic": ruling["synthetic"],
                      "rule": "sign.py and rollup.py refuse a --r1 or --ruling that is not this record's"},
        "LEG_OVERTIME": "yes" if "LEG_OVERTIME" in codes else "no",
        "RL158_Q1": q1_result or {"print": "FAILED (q1/q1print.err)"},
        "hand_sample": {"law": "lm-inst-01.row7-draw.v1", "seed": 230, "ruling": "RL-232 section 2.1",
                        "selected": s["sampled"],
                        "why": ("drawn: DRAW_SAMPLE (seed 230)" if s["sampled"] else "not drawn (RL-230 section 6.3 "
                                "item 1: row 7 is the sample, not eighteen hand tables)"),
                        "hand_table_supplied": False},
        "span_level": {"rc": rec.get("rc"), "mock": rec.get("mock"), "batch_windows": rec.get("batch_windows"),
                       "span_result": rec.get("span_result"), "meter": rec.get("meter"),
                       "legs_finished": rec.get("legs_finished"), "legs_planned": rec.get("legs_planned"),
                       "load_redos_used": rec.get("load_redos_used")},
        "time_calendar_only": {"receipt_started_epoch_s": (rec.get("started") or {}).get("epoch_s"),
                               "receipt_ended_epoch_s": (rec.get("ended") or {}).get("epoch_s")},
    }
    (desk / "RESULT.json").write_text(json.dumps(out, indent=1) + "\n")
    if disposition == "disposed":
        stop_item = (f"5. Stop: {', '.join(codes)} DISPOSED (RL-250 Q2 item 4): the receipt shows restore lines read "
                     "back and feeds proven stopped (RESULT.json desk_final.stop_disposition); the desk slot reads "
                     "admissible; the signature adds Q1 item 5's line (RESULT.json desk_final.stop_disposition.line).")
    elif verdict == "HELD":
        stop_item = f"5. HELD (RL-250 Q2 item 5): {'; '.join(held)}. Never signed; it comes to the chair."
    else:
        stop_item = "5. Stop: none (auto/stops.json [])."
    report = [f"# {span_id} attempt {attempt_no} desk ({att}, {legs[0]}-{legs[-1]}, kit {s['kit']}.v1.1): PROPOSED",
              "",
              f"Desk built on the Air {now.strftime('%Y-%m-%d %H:%M %Z')} by AIR-DESK.sh for the lead, desk pin "
              f"`{FROZEN[:9]}` (clean before/after), from the magistrate's desk copy (tar `{a.tar_sha256[:8]}…"
              f"{a.tar_sha256[-4:]}`; every copied file equals its staged inventory line, inventory `{s['sums'][:8]}…"
              f"{s['sums'][-4:]}`). The copy holds operational names only, key-scanned at copy (hits: ac_powermode "
              "only); every open in OPENED.txt; no energy, power, meter-sample, telemetry, transcript, slot or hazard "
              "file exists in it. Full values: RESULT.json.",
              "",
              f"**Proposed** ({verdict}):",
              f"1. Desk: rc {rc}; stops.json `{json.dumps(stops)}`; {len(admitted)} of {len(legs)} admitted; kit "
              f"{s['kit']}.v1.1 `{KITS[s['kit']][0][:8]}…{KITS[s['kit']][0][-4:]}` at `{FROZEN[:9]}`.",
              f"2. Identity: {'all checks true' if all(ident.values()) else 'FALSE: ' + ', '.join(k for k, v in ident.items() if not v)}"
              " (receipt and plan equal their inventory lines; receipt kit, roster and result equal the kit, the span "
              "index and the desk).",
              "3. Q1: print q1/q1print.out" + (f"; G0 waits {' / '.join(str(q1_result['g0_wait_s'][l]) for l in legs)} s; "
                                              "marks none (own-shaped legs)" if q1_result else " FAILED")
              + f"; record `cadence-standing/q1/{att}.json` at signature; the print gates nothing (RL-250 Q3 item 6).",
              ("4. Hand table: DRAWN (DRAW_SAMPLE, seed 230, RL-232 section 2.1); owed before signature (hand/)."
               if s["sampled"] else "4. Hand table: not drawn (row 7 is the sample)."),
              stop_item,
              ]
    if hold:
        report.append(f"6. {hold}.")
    report += ["", "Signature: HAND-TABLE/sign.py writes the lead's block here and the Q1 record. Every signature "
               f"carries {ruling['number']} Q1 item 4's line verbatim, and a disposed stop adds Q1 item 5's line. It "
               "refuses a HELD span, an unagreed sampled span and an open R2 hold."]
    (desk / "REPORT.md").write_text("\n".join(report) + "\n")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Refused as error:
        print(f"AIR-DESK REFUSED {error}", flush=True)
        sys.exit(2)
PY
)

LOG_DIR=${TMPDIR:-/tmp}
LOG="$LOG_DIR/air-desk-$(date -u +%Y%m%dT%H%M%SZ)-$$.log"
echo "AIR-DESK 0 script sha256 $(shasum -a 256 "$SELF" | cut -c1-64) $SELF (log $LOG)"
set +e
AIR_DESK_SEAT="$SEAT" "$PY" -I -B -c "$HELPER" "$@" 2>&1 | tee "$LOG"
rc=${PIPESTATUS[0]}
set -e
exit "$rc"
