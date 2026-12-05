"""After AIR-DESK.sh, the five hand tables and the signatures: every verdict published, and the DEVIATIONS section.

RL-250 Q3 item 4: "Every verdict is published in DESK-RUN.json, stopped and held spans included." AIR-DESK.sh's
DESK-RUN.json holds the desk verdicts (a sampled span is HAND OWED there); this adds what the hand tables and the
signatures made of them, from each desk's RESULT.json, and writes:

  OUT/DESK-RUN.final.json      all 18 spans in index order: the desk verdict, the final verdict, the stop disposition,
                               HELD shapes, the hand agreement and whether the lead signed
  OUT/DEVIATIONS-section.md    RL-250 Q1 item 6's dated section for docs/process/cadence/looks/lm-inst-01-DEVIATIONS.md
                               (RLD:22868; "dated lines and ruling cites, and no value"): Q1 item 4's line verbatim,
                               and the attempt ids of every span with a disposed or HELD stop, with code names and
                               shapes only (no detail string, no number). The lead commits it.

It reads RESULT.json, hand/agreement.json and REPORT.md's first line per desk, DESK-RUN.json and the ruling text.
One ruling throughout: --r1's bytes (sha256), --ruling and the mode (--synthetic or not) must be DESK-RUN.json's, every
RESULT.json late_desk record's and every signature's (desk_final.signed_with); anything mixed is refused. A DRAFT
ruling text is refused without --synthetic (RL-250 Q3 item 1). A run stopped by the quiet lock (DESK-RUN.json complete
false) is rolled up as it is: its NOT RUN spans are published as not run, never as signed or held. A missing
RESULT.json is accepted only for a span DESK-RUN.json calls HELD; a span that reads SIGNED FINAL must have the verdict
FINAL or HOLD R2 (sign.py signs no other).
Usage: python3.13 -I -B rollup.py EVID DESK_RUN_JSON OUT_DIR --r1 RULING_TEXT [--ruling RL-250] --ruling-commit SHA
                                  [--date YYYY-MM-DD] [--synthetic]
Exit 0: all 18 signed. 3: a span is HELD or NOT RUN (published; each comes to the chair, and an incomplete run is
re-run whole). 4: a span is still owed (a hand table, an R2 ruling or a signature). 2: refused (nothing written).
"""
import argparse
import datetime
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location("late_desk", Path(__file__).resolve().parent / "late_desk.py")
late = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(late)

SHAPES = (("the desk did not build", "desk not built"), ("an identity check is false", "identity check false"),
          ("disposable stop without the receipt proof", "no receipt proof"), ("hand DISAGREE", "hand DISAGREE"),
          ("AIR-DESK error", "AIR-DESK error"), ("a stop code appears twice", "a code twice"),
          ("not run", "not run"))


def refuse(why):
    print(f"ROLLUP REFUSED {why}")
    sys.exit(2)


def shapes(reasons, codes):
    out = list(codes)
    for reason in reasons:
        out += [shape for prefix, shape in SHAPES if prefix in reason and shape not in out]
    return out or ["held"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("evid")
    ap.add_argument("desk_run")
    ap.add_argument("out")
    ap.add_argument("--r1", required=True)
    ap.add_argument("--ruling", default=late.RULING)
    ap.add_argument("--ruling-commit", required=True)
    ap.add_argument("--date")
    ap.add_argument("--synthetic", action="store_true", help="test worlds only: a DRAFT ruling text is accepted")
    a = ap.parse_args()
    if not re.fullmatch(r"[0-9a-f]{7,40}", a.ruling_commit):
        refuse("--ruling-commit is not a commit sha")
    try:
        r1_bytes = Path(a.r1).read_bytes()
        line1, _template, _src = late.lines(r1_bytes.decode("utf-8"), a.ruling, allow_draft=a.synthetic)
    except (OSError, UnicodeDecodeError, late.LateDeskError) as error:
        refuse(f"--r1 gives no late-desk lines ({error})")
    r1_sha = hashlib.sha256(r1_bytes).hexdigest()
    date = a.date or datetime.date.today().isoformat()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        refuse("--date is not YYYY-MM-DD")
    run_raw = Path(a.desk_run).read_bytes()
    run = json.loads(run_raw)
    if len(run.get("spans", [])) != 18:
        refuse("DESK-RUN.json does not hold 18 spans")
    one = (a.ruling, r1_sha, a.synthetic)   # the one ruling, text and mode of the whole row 7 desk
    run_ruling = run.get("ruling") if isinstance(run.get("ruling"), dict) else {}
    if (run_ruling.get("number"), run_ruling.get("text_sha256"), run.get("synthetic")) != one:
        refuse(f"DESK-RUN.json's ruling ({run_ruling.get('number')}, text sha256 "
               f"{str(run_ruling.get('text_sha256'))[:12]}…, synthetic {run.get('synthetic')}) is not --r1/--ruling's "
               f"({a.ruling}, {r1_sha[:12]}…, synthetic {a.synthetic})")
    camp = Path(a.evid) / "align-v4-campaign"
    rows = []
    for span in run["spans"]:
        att = span["attempt"]
        desk = camp / f"desk-{att}"
        row = {"attempt": att, "sampled": span.get("sampled"), "desk_verdict": span["verdict"],
               "desk_rc": span.get("desk_rc"), "stops": span.get("stops"), "disposition": span.get("disposition")}
        result_path = desk / "RESULT.json"
        if span["verdict"] == "NOT RUN":   # the quiet lock stopped the run: no desk, nothing to sign
            if desk.exists():
                refuse(f"{att}: NOT RUN in DESK-RUN.json but {desk.name} exists")
            row.update(verdict="NOT RUN", signed=False, held_reasons=span.get("held_reasons") or ["not run"],
                       hand=None)
        elif not result_path.is_file():   # AIR-DESK.sh could not finish the span: HELD as DESK-RUN.json says
            if span["verdict"] != "HELD":   # a wrong EVID or a lost RESULT.json is never published as HELD
                refuse(f"{att}: DESK-RUN.json says {span['verdict']} but {desk.name}/RESULT.json is missing "
                       "(is EVID the desk's evidence root?)")
            row.update(verdict="HELD", signed=False, held_reasons=span.get("held_reasons") or ["no RESULT.json"],
                       hand=None)
        else:
            result = json.loads(result_path.read_text())
            if result.get("plan_id") != att:
                refuse(f"{desk.name}: RESULT.json is not {att}'s")
            built_with = result.get("late_desk") if isinstance(result.get("late_desk"), dict) else {}
            if (built_with.get("ruling"), built_with.get("text_sha256"), built_with.get("synthetic")) != one:
                refuse(f"{att}: mixed rulings: RESULT.json late_desk is {built_with.get('ruling')} (text sha256 "
                       f"{str(built_with.get('text_sha256'))[:12]}…), not {a.ruling} ({r1_sha[:12]}…)")
            df = result["desk_final"]
            disp = df.get("stop_disposition") or {}
            head = (desk / "REPORT.md").read_text().partition("\n")[0]
            signed = head.endswith(": SIGNED FINAL") and str(df.get("status", "")).startswith("SIGNED FINAL")
            if signed and df.get("verdict") not in ("FINAL", "HOLD R2"):   # sign.py signs only these two
                refuse(f"{att}: RESULT.json's verdict is {df.get('verdict')} but the span reads SIGNED FINAL")
            if signed:
                sw = df.get("signed_with") if isinstance(df.get("signed_with"), dict) else {}
                if (sw.get("ruling"), sw.get("ruling_text_sha256"), sw.get("synthetic")) != one:
                    refuse(f"{att}: mixed rulings: signed with {sw.get('ruling')} (text sha256 "
                           f"{str(sw.get('ruling_text_sha256'))[:12]}…), not {a.ruling} ({r1_sha[:12]}…)")
            agreement = desk / "hand" / "agreement.json"
            row.update(verdict=df["verdict"], signed=signed, held_reasons=df.get("held_reasons") or [],
                       disposition=disp.get("disposition"), stops=disp.get("codes"),
                       disposal_line=disp.get("line"),
                       hand=json.loads(agreement.read_text())["verdict"] if agreement.is_file() else None,
                       status=df.get("status"))
            if span["verdict"] != df.get("verdict_before_hand", df["verdict"]):
                refuse(f"{att}: RESULT.json's desk verdict is not DESK-RUN.json's")
        if row["verdict"] in ("HELD", "NOT RUN"):
            row["held_shape"] = shapes(row["held_reasons"], row.get("stops") or [])
        rows.append(row)
    held = [r for r in rows if r["verdict"] == "HELD"]
    not_run = [r for r in rows if r["verdict"] == "NOT RUN"]
    disposed = [r for r in rows if r.get("disposition") == "disposed" and r["verdict"] != "HELD"]
    owed = [r for r in rows if r not in held and r not in not_run and not r["signed"]]
    counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in ("FINAL", "HAND OWED", "HOLD R2", "HELD", "NOT RUN")}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    doc = {"schema": "joulewise.a02_row7_desk_run_final.v1", "desk_run_sha256": hashlib.sha256(run_raw).hexdigest(),
           "ruling": a.ruling, "ruling_text_sha256": r1_sha, "synthetic": a.synthetic, "ruling_commit": a.ruling_commit,
           "date": date, "complete": run.get("complete"), "counts": counts,
           "signed": sum(r["signed"] for r in rows), "held": [r["attempt"] for r in held],
           "not_run": [r["attempt"] for r in not_run],
           "disposed": [r["attempt"] for r in disposed], "owed": [r["attempt"] for r in owed],
           "rule": "RL-250 Q3 item 4: every verdict published, stopped and held spans included", "spans": rows}
    (out / "DESK-RUN.final.json").write_text(json.dumps(doc, indent=1) + "\n")
    listed = lambda rs, f: "; ".join(f"`{r['attempt']}` ({f(r)})" for r in rs) or "none"
    section = [f"## {date}: {a.ruling} Q1 item 6", "",
               f"Ruling {a.ruling}, \"the late desk\", on the audit branch at `{a.ruling_commit}`. Desk-final, the RL-158 "
               "Q1 print and record, and the five sampled hand tables of the 18 f2-inst spans were made after the "
               "closes, from the magistrate's verified desk copy. Each signature carries Q1 item 4's line, verbatim:",
               "", line1, "",
               f"- Stop disposed of under Q2 item 4 (signed with Q1 item 5's line): "
               f"{listed(disposed, lambda r: ', '.join(r['stops']))}.",
               f"- HELD under Q2 item 5 (not signed; each comes to the research lead as a count and a shape): "
               f"{listed(held, lambda r: ', '.join(r['held_shape']))}."]
    if not_run:
        section.append(f"- Not run (the quiet lock was taken during the run; RL-250 Q3 item 4: the run is incomplete): "
                       f"{listed(not_run, lambda r: 'not run')}.")
    section.append("")
    (out / "DEVIATIONS-section.md").write_text("\n".join(section))
    print(f"ROLLUP {counts}; signed {doc['signed']}/18; disposed {doc['disposed'] or 'none'}; held {doc['held'] or 'none'};"
          f" owed {doc['owed'] or 'none'}; not run {doc['not_run'] or 'none'}; wrote {out / 'DESK-RUN.final.json'} and "
          f"{out / 'DEVIATIONS-section.md'}")
    sys.exit(3 if held or not_run else 4 if owed else 0)


if __name__ == "__main__":
    main()
