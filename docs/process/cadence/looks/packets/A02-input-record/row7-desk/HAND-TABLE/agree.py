"""Row 7 agreement check for one SAMPLED f2-inst span: the hand table against the automatic desk (desk-final).

F-3(b) (RLD:18687ff): "A disagreement holds that kit and comes to the chair before the look." This script is the
mechanical half: it reads hand/hand_table.json (hand_table.py's own comparison of every per-leg value with
auto/desk_summary.json, the span-level result/meter/feeds/stops comparison, and the hand's own named stops),
auto/stops.json and RESULT.json (identity checks and hold), and writes hand/agreement.json with one verdict:

  AGREE       0 per-leg values differ, 0 span-level diffs (so the hand's stops equal auto/stops.json, the hand's
              RESTORE_UNPROVEN included), included == admitted on every leg, identity all true, no hold
  DISAGREE    anything else: the span is HELD (RL-250 Q2 item 5, F-3(b)) and comes to the chair before lm-inst-01
              reads any span; build_result.py writes HELD
  HOLD        the hand and the desk agree but RESULT.json carries a hold (R2): signable only after the ruling
Since RL-250 a stop is no longer a disagreement: the hand recomputes the stops and must equal the desk's. Whether a stop
is disposed of (Q2 item 4) or HELD (Q2 item 5) is AIR-DESK.sh's verdict in RESULT.json, which build_result.py keeps.

Opens no data file: hand_table.json, auto/{desk_summary,stops}.json and RESULT.json only.
Usage: python3.13 -I -B agree.py DESK_DIR          exit 0 AGREE, 3 DISAGREE, 5 HOLD
"""
import json
import sys
from pathlib import Path

desk = Path(sys.argv[1])
ht = json.loads((desk / "hand" / "hand_table.json").read_text())
ds = json.loads((desk / "auto" / "desk_summary.json").read_text())
desk_stops = json.loads((desk / "auto" / "stops.json").read_text())
result = json.loads((desk / "RESULT.json").read_text())
legs = ht["legs"]
compared = sum(len(l["compare"]) for l in legs)
differ = [(l["leg_id"], k, c["hand"], c["desk"]) for l in legs for k, c in l["compare"].items() if not c["agree"]]
inclusion = {l["leg_id"]: {"hand_included": l["included"], "desk_admitted": a["admitted"], "excluded_by": l["excluded_by"]}
             for l, a in zip(legs, ds["legs"])}
inclusion_agree = all(v["hand_included"] == v["desk_admitted"] for v in inclusion.values()) and len(legs) == len(ds["legs"])
hand_stops = ht["span"]["stops_by_hand"]
identity = result.get("identity") or {}
hold = (result.get("desk_final") or {}).get("hold")
stops_agree = sorted(hand_stops) == sorted(s["code"] for s in desk_stops)
agree = (not differ and not ht["diffs"] and inclusion_agree and stops_agree
         and identity and all(identity.values()))
verdict = ("HOLD" if hold else "AGREE") if agree else "DISAGREE"
doc = {"plan_id": result["plan_id"], "verdict": verdict,
       "per_leg_values_compared": compared, "per_leg_values_differing": len(differ),
       "differing": [f"{leg} {k}: hand={h!r} desk={d!r}" for leg, k, h, d in differ],
       "span_level_diffs": ht["diffs"], "inclusion": inclusion, "inclusion_agree": inclusion_agree,
       "stops_by_hand": hand_stops, "desk_stops": [s["code"] for s in desk_stops], "stops_agree": stops_agree,
       "desk_stop_disposition": ((result.get("desk_final") or {}).get("stop_disposition") or {}).get("disposition"),
       "identity_all_true": bool(identity) and all(identity.values()), "hold": hold,
       "rule": "F-3(b) and RL-250 Q2 item 5: a disagreement makes the span HELD and it comes to the chair before the "
               "look; RL-218 section 4.1 as RL-250 Q2 item 4 reads it: desk-final shows auto/stops.json [] or a "
               "disposed stop, and is committed before the review"}
(desk / "hand" / "agreement.json").write_text(json.dumps(doc, indent=1) + "\n")
print(json.dumps({k: doc[k] for k in ("plan_id", "verdict", "per_leg_values_compared", "per_leg_values_differing",
                                       "span_level_diffs", "inclusion_agree", "stops_by_hand", "desk_stops", "hold")}))
sys.exit({"AGREE": 0, "DISAGREE": 3, "HOLD": 5}[verdict])
