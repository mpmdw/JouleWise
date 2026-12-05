"""The lead's signature on one f2-inst span's desk-final, and its typed Q1 completion record (the dev desks' step).

The dev desks (audit 522815544, c39ec7993) end with REPORT.md headed "...: SIGNED FINAL" and a "**Signed by the lead**
(identity, date, ISO time):" numbered list, and the Q1 record (signer "<identity>, <date>", as dev-05's) cadence-standing/q1/<plan_id>.json
(joulewise.cadence_q1_record.v1). This writes both, for ONE span, under RL-250 (the late desk; number provisional).

Every signature carries RL-250 Q1 item 4's line VERBATIM, taken by program (late_desk.lines) from the ruling text
that --r1 names: the draft now, RESEARCH-LEAD-DECISIONS.md once Mythos rules. --ruling is the number (default
late_desk.RULING, "RL-250"); a renumbering is that one word. A span whose stop was disposed of (RL-250 Q2 item 4)
also carries Q1 item 5's line, composed here from auto/stops.json (codes and detail copied, never typed); it must
equal the line AIR-DESK.sh recorded, and the codes that line names must equal auto/stops.json's.

It refuses unless:
  - --r1's bytes (sha256) and --ruling are the ones AIR-DESK.sh built this desk with (RESULT.json late_desk), and the
    desk was built in the same mode (--synthetic or not). A DRAFT ruling text is refused without --synthetic
    (RL-250 Q3 item 1: test worlds only);
  - RESULT.json desk_final.verdict is FINAL, or HOLD R2 and --r2 names the ruling that admits the staged inventory for
    this span (--r2 on any other verdict is refused); a HELD span never signs (RL-250 Q2 item 5: a REFUSAL, an
    INSTRUMENT_FAULT, any other code, a disposable code without the receipt proof, a desk build or identity failure,
    a hand DISAGREE); every identity check is true and the desk slot reads admissible;
  - a sampled span has its hand table built in (build_result.py ran: hand_sample.hand_table_supplied true) and
    hand/agreement.json is this span's, with inclusion and stops agreeing and identity all true: AGREE on a FINAL
    span, HOLD on a HOLD R2 span; hand_table.json has no diff;
  - auto/stops.json is [] with no disposition recorded, or it holds only LEG_OVERTIME and/or CONTAMINATED_REDOS,
    RESULT.json records it disposed with every receipt-proof check true, the file is byte-equal to the one AIR-DESK.sh
    read (sha256), and the disposal line is the composed one;
  - the Q1 print exists (q1/q1print.out and RESULT.json RL158_Q1): presence only, no Q1 value is read here, so the Q1
    print gates nothing (RL-250 Q3 item 6);
  - REPORT.md is still PROPOSED and the Q1 record does not exist yet;
  - --signer, and --r2 when given, are each one line that is not empty or white space only.
The Q1 record is checked with joulewise.cadence.desk_final.validate_q1_record's rules (PR #799 branch, copied here:
closed keys, schema, plan/span/attempt, signer, ISO 8601 with offset, print_ref, no denied word).
Usage: python3.13 -I -B sign.py DESK_DIR EVID_ROOT --signer "Laptop lead (interactive, <model>, Air session <id>)"
                                --r1 RULING_TEXT [--ruling RL-250] [--r2 TEXT] [--at ISO8601] [--synthetic]
"""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location("late_desk", Path(__file__).resolve().parent / "late_desk.py")
late = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(late)

Q1_SCHEMA = "joulewise.cadence_q1_record.v1"
Q1_KEYS = {"schema", "plan_id", "span_id", "attempt", "signer", "recorded_at", "print_ref"}
DENIED_WORD = re.compile(r"(?i)\b(\w*energy\w*|joules?|\w*power_w\w*|watts?|slots?|slot_\w+|\w*transcripts?|"
                         r"\w*meter_samples\w*|\w*samples_w\w*|\w*token_ids\w*|\w*output_text\w*|"
                         r"\w*prompt_text\w*|\w*_j|j_\w+)\b")   # desk_final._DENIED_WORD (PR #799), verbatim
EVID_PREFIX = "docs/research-audits/2026-11-10-fable/evidence"
PROOF_KEYS = tuple(late.receipt_proof({}))


def q1_problems(doc, plan_id, span_id, attempt):
    problems = []
    if any(isinstance(v, str) and DENIED_WORD.search(v) for v in doc.values()):
        problems.append("a denied word in its text")
    if set(doc) != Q1_KEYS:
        problems.append("keys are not the closed set")
    if doc.get("schema") != Q1_SCHEMA:
        problems.append("schema")
    for key, want in (("plan_id", plan_id), ("span_id", span_id), ("attempt", attempt)):
        if doc.get(key) != want:
            problems.append(key)
    if not (isinstance(doc.get("signer"), str) and doc["signer"].strip()):
        problems.append("signer")
    try:
        if datetime.datetime.fromisoformat(doc["recorded_at"].replace("Z", "+00:00")).tzinfo is None:
            problems.append("recorded_at has no offset")
    except (KeyError, ValueError, AttributeError):
        problems.append("recorded_at is not ISO 8601")
    if not (isinstance(doc.get("print_ref"), str) and doc["print_ref"].strip()):
        problems.append("print_ref")
    return problems


def refuse(why):
    print(f"SIGN REFUSED {why}")
    sys.exit(2)


def disposal(att, desk, stops, disp, template):
    """RL-250 Q2 item 4 / Q1 item 5: the second line, or a refusal. Reads auto/stops.json and RESULT.json only."""
    stops_path = desk / "auto" / "stops.json"
    if stops == []:
        if disp.get("disposition") != "none" or disp.get("codes") or disp.get("line") is not None:
            refuse(f"{att}: auto/stops.json is [] but RESULT.json records a stop disposition")
        return None
    if not isinstance(stops, list) or not all(isinstance(s, dict) for s in stops):
        refuse(f"{att}: auto/stops.json is not a list of stops")
    codes = [s.get("code") for s in stops]
    if disp.get("disposition") != "disposed":
        refuse(f"{att}: auto/stops.json {codes} is not disposed of (RL-250 Q2 item 5: HELD)")
    if set(codes) - set(late.DISPOSABLE):
        refuse(f"{att}: auto/stops.json {codes} holds a code that is not disposable (RL-250 Q2 item 5: HELD)")
    if hashlib.sha256(stops_path.read_bytes()).hexdigest() != disp.get("stops_json_sha256"):
        refuse(f"{att}: auto/stops.json is not the file AIR-DESK.sh read (sha256)")
    if disp.get("codes") != codes or disp.get("details") != [s.get("detail") for s in stops]:
        refuse(f"{att}: RESULT.json's stop codes or details are not auto/stops.json's")
    proof = disp.get("receipt_proof")
    if not isinstance(proof, dict) or set(proof) != set(PROOF_KEYS) or not all(proof[k] is True for k in PROOF_KEYS):
        false = [k for k in PROOF_KEYS if not isinstance(proof, dict) or proof.get(k) is not True]
        refuse(f"{att}: the receipt does not show restore lines read back and feeds proven stopped "
               f"(false or missing: {false}; keys {sorted(proof) if isinstance(proof, dict) else type(proof).__name__})")
    try:
        line = late.disposal_line(stops, template)
    except late.LateDeskError as error:
        refuse(f"{att}: {error}")
    recorded = disp.get("line")
    try:
        named = late.codes_in_line(recorded, template) if isinstance(recorded, str) else None
    except late.LateDeskError:
        named = None
    if named != codes:
        refuse(f"{att}: the disposal line names {named}, auto/stops.json holds {codes}")
    if recorded != line:
        refuse(f"{att}: the disposal line is not Q1 item 5's line composed from auto/stops.json (a typed or changed "
               "detail, or another ruling number)")
    return line


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("desk")
    ap.add_argument("evid")
    ap.add_argument("--signer", required=True)
    ap.add_argument("--r1", required=True, help="the ruling text: Q1 item 4's line is taken from it verbatim")
    ap.add_argument("--ruling", default=late.RULING)
    ap.add_argument("--r2")
    ap.add_argument("--at")
    ap.add_argument("--synthetic", action="store_true", help="test worlds only: a DRAFT ruling text is accepted")
    a = ap.parse_args()
    desk, evid = Path(a.desk).resolve(), Path(a.evid).resolve()
    for name, text in (("--signer", a.signer), ("--r2", a.r2)):
        if text is None:
            continue
        if not text.strip():
            refuse(f"{name} is empty or only white space; it names {'the signer' if name == '--signer' else 'the R2 ruling'}")
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
            refuse(f"{name} holds a line break or another control character; it is one line of the signature")
    try:
        r1_bytes = Path(a.r1).read_bytes()
        line1, template, source_number = late.lines(r1_bytes.decode("utf-8"), a.ruling, allow_draft=a.synthetic)
    except (OSError, UnicodeDecodeError, late.LateDeskError) as error:
        refuse(f"--r1 {a.r1!r} gives no late-desk lines ({error}); it names the ruling text, never a typed line")
    r1_sha = hashlib.sha256(r1_bytes).hexdigest()
    if not (desk / "RESULT.json").is_file():
        refuse(f"{desk.name}: no RESULT.json (AIR-DESK.sh did not finish this span; it is HELD)")
    result = json.loads((desk / "RESULT.json").read_text())
    att, span_id, attempt = result["plan_id"], result["span"], result["attempt"]
    if f"cq-{span_id}-a{attempt}" != att or desk.name != f"desk-{att}":
        refuse(f"{desk.name}: plan_id, span and attempt do not name this desk")
    built_with = result.get("late_desk") if isinstance(result.get("late_desk"), dict) else {}
    if (built_with.get("ruling"), built_with.get("text_sha256")) != (a.ruling, r1_sha):
        refuse(f"{att}: --r1/--ruling ({a.ruling}, text sha256 {r1_sha[:12]}…) are not the ruling AIR-DESK.sh built this "
               f"desk with ({built_with.get('ruling')}, text sha256 {str(built_with.get('text_sha256'))[:12]}…; "
               "RESULT.json late_desk)")
    if built_with.get("synthetic") is not a.synthetic:
        refuse(f"{att}: the desk was built {'with' if built_with.get('synthetic') else 'without'} --synthetic and this "
               f"signature is {'with' if a.synthetic else 'without'} it")
    df = result["desk_final"]
    verdict, hold = df["verdict"], df.get("hold")
    if verdict == "HELD":
        refuse(f"{att}: HELD ({'; '.join(df.get('held_reasons') or [])}); never signed (RL-250 Q2 item 5)")
    if verdict == "HOLD R2" and not a.r2:
        refuse(f"{att}: HOLD R2 is open ({hold}); --r2 must name the ruling")
    if verdict not in ("FINAL", "HOLD R2"):
        refuse(f"{att}: desk-final verdict is {verdict}, not FINAL")
    if a.r2 and verdict != "HOLD R2":
        refuse(f"{att}: --r2 is given but the verdict is {verdict}, not HOLD R2")
    identity = result.get("identity")
    if not (isinstance(identity, dict) and identity and all(v is True for v in identity.values())):
        refuse(f"{att}: an identity check is not true")
    if df.get("desk_slot") != "admissible":
        refuse(f"{att}: the desk slot reads {df.get('desk_slot')!r}, not admissible")
    stops = json.loads((desk / "auto" / "stops.json").read_text())
    line2 = disposal(att, desk, stops, df.get("stop_disposition") or {}, template)
    if result["hand_sample"]["selected"]:
        if result["hand_sample"].get("hand_table_supplied") is not True:
            refuse(f"{att}: sampled span and its hand table is not built in (run_hand.sh with build_result.py)")
        files = [desk / "hand" / n for n in ("agreement.json", "hand_table.json")]
        if not all(p.is_file() for p in files):
            refuse(f"{att}: sampled span without hand/agreement.json and hand/hand_table.json")
        agreement, ht = (json.loads(p.read_text()) for p in files)
        want = {"FINAL": "AGREE", "HOLD R2": "HOLD"}[verdict]
        if (agreement.get("plan_id") != att or agreement.get("verdict") != want or ht.get("diffs") != []
                or type(agreement.get("per_leg_values_differing")) is not int   # a JSON false is not 0
                or agreement.get("per_leg_values_differing") != 0 or agreement.get("inclusion_agree") is not True
                or agreement.get("stops_agree") is not True or agreement.get("identity_all_true") is not True
                or df.get("agreement") != "hand/agreement.json"):
            refuse(f"{att}: sampled span and the hand table does not agree with the desk (hand/agreement.json: plan "
                   f"{agreement.get('plan_id')}, verdict {agreement.get('verdict')}, want {want})")
    # presence of the Q1 print only; no Q1 value is read (RL-250 Q3 item 6: the Q1 print gates nothing)
    q1_print = desk / "q1" / "q1print.out"
    if not q1_print.is_file() or not q1_print.stat().st_size or "soak_reference_line" not in result.get("RL158_Q1", {}):
        refuse(f"{att}: no Q1 print")
    report = (desk / "REPORT.md").read_text()
    head, _, body = report.partition("\n")
    if not head.endswith(": PROPOSED"):
        refuse(f"{att}: REPORT.md is not PROPOSED (signed already?)")
    q1_path = evid / "cadence-standing" / "q1" / f"{att}.json"
    if q1_path.exists():
        refuse(f"{att}: the Q1 record exists already")
    at = datetime.datetime.fromisoformat(a.at) if a.at else datetime.datetime.now().astimezone().replace(microsecond=0)
    if at.tzinfo is None:
        refuse("--at needs an offset")
    iso = at.isoformat()
    proposed = [l for l in body.splitlines() if l.startswith("**Proposed** (")]
    if len(proposed) != 1:
        refuse(f"{att}: REPORT.md has not one **Proposed** line")
    items = [l for l in body.splitlines() if re.match(r"\d+\. ", l)]
    lines = body.split("\n")
    cut = next(i for i, l in enumerate(lines) if l.startswith("Signature: "))
    body = "\n".join(lines[:cut]).rstrip("\n")
    body = body.replace(proposed[0], f"**Signed by the lead** ({a.signer}, {at.date().isoformat()}, {iso}):")
    extra = [line1] + ([line2] if line2 else [])
    if a.r2:
        extra.append(f"Inventory authentication (ROW7-PLAN.md R2): {a.r2}")
    extra = [f"{len(items) + i}. {text}" for i, text in enumerate(extra, 1)]
    signed = head[: -len("PROPOSED")] + "SIGNED FINAL\n" + body + "\n" + "\n".join(extra) + "\n"
    q1 = {"schema": Q1_SCHEMA, "plan_id": att, "span_id": span_id, "attempt": attempt,
          "signer": f"{a.signer}, {at.date().isoformat()}",
          "recorded_at": iso,
          "print_ref": f"{EVID_PREFIX}/align-v4-campaign/desk-{att}/q1/q1print.out (RESULT.json key RL158_Q1)"}
    problems = q1_problems(q1, att, span_id, attempt)
    if problems:
        refuse(f"{att}: the Q1 record fails validate_q1_record's rules: {problems}")
    if DENIED_WORD.search(" ".join([a.signer, line1, line2 or "", a.r2 or ""])):
        refuse("a denied word in the signer, the late-desk lines or the R2 text")
    q1_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(q1_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "w") as handle:
        handle.write(json.dumps(q1, indent=1) + "\n")
    (desk / "REPORT.md").write_text(signed)
    df["status"] = f"SIGNED FINAL ({a.signer}, {iso})"
    df["signed_with"] = {"ruling": a.ruling, "ruling_text_sha256": r1_sha, "ruling_text_number": source_number,
                         "synthetic": a.synthetic,
                         "q1_item4_line_sha256": hashlib.sha256(line1.encode("utf-8")).hexdigest(),
                         "q1_item5_line": line2}
    if a.r2:
        df["hold_ruled"] = a.r2
    (desk / "RESULT.json").write_text(json.dumps(result, indent=1) + "\n")
    for p in (desk / "REPORT.md", q1_path):
        print(f"SIGNED {att} {hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(evid)}")
    print(f"SIGNED {att} lines: {a.ruling} Q1 item 4" + (" and Q1 item 5 (disposed: " + ", ".join(
        s["code"] for s in stops) + ")" if line2 else ""))


if __name__ == "__main__":
    main()
