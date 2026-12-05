"""RL-158 Q1 print for one f2-inst span (every leg own-shaped, q600; no consumer), from the desk copy only.

F2 form of desk-cq-dev-05-s01-a2's hand/r1print.py (same reads, same line shapes) with RS444/RS453's own-shaped
print: the soak reference, each leg's OWN window reference capture, and each leg's G0 release reading and G0 wait.
RL-158 Q1 names "the first leg's capture, each consumer's release reading and G0 wait"; an f2-inst span has no
consumer, so every leg is printed as its own capture and its own release (ROW7-PLAN.md section 2, lead decision L2).
Roster from runner_receipt.json; the counted attempt is leg_record.json's last attempt (redo_quota 0: one attempt).

Reads ONLY: runner_receipt.json (roster), soak/soak_reference.json (sensors_c), soak/idle_soak/sensors/
align_thermal.jsonl, legs/<L>/leg_record.json, and the counted attempt's outputs/align_thermal.jsonl and
outputs/align_window_reference.json. Thermal sensor readings (T??? / F?Ac keys), G0 gate rows and window-reference
status only. Gates nothing.
Usage: python3.13 -I -B q1print.py DATA     (DATA = one span directory of the desk copy)
"""
import json
import statistics
import sys
from pathlib import Path

root = Path(sys.argv[1])
KEYS = ("TV0h", "TV1h", "Tf08")


def rows(path):
    out = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        if d.get("module") == "temperature" and d.get("kind") in ("reading", "align_thermal_gate"):
            out.append(d)
    return out


def reading(d):
    return d["started"]["monotonic_ns"], (d["values"].get("sensors") or {})


rec = json.loads((root / "runner_receipt.json").read_text())
soak = json.loads((root / "soak" / "soak_reference.json").read_text())
sj = [reading(d) for d in rows(root / "soak" / "idle_soak" / "sensors" / "align_thermal.jsonl") if d["kind"] == "reading"]
end = sj[-1][0]
tail = [s for t, s in sj if t > end - 1200 * 10**9]
tf08 = [s["Tf08"] for s in tail if isinstance(s.get("Tf08"), (int, float))]
print("soak_reference", {k: soak["sensors_c"].get(k) for k in ("TV0h", "TV1h")},
      "Tf08_last1200s_mean", statistics.fmean(tf08) if tf08 else None)
for leg in rec["roster"]:
    lr = json.loads((root / "legs" / leg / "leg_record.json").read_text())
    res = lr.get("result") or {}
    bname = res.get("bundle")
    if not bname or not lr.get("attempts"):
        print(leg, json.dumps({"no_bundle": True, "leg_status": res.get("leg_status")}, sort_keys=True))
        continue
    counted = lr["attempts"][-1]
    out = root / counted["output_dir"] / bname / "outputs"
    j = rows(out / "align_thermal.jsonl")
    reads = [reading(d) for d in j if d["kind"] == "reading"]
    rp = out / "align_window_reference.json"
    ref = json.loads(rp.read_text()) if rp.is_file() else None
    ref_tf08 = []
    if ref and ref.get("span_ns"):
        lo, hi = ref["span_ns"]
        ref_tf08 = [s["Tf08"] for t, s in reads if lo <= t <= hi and isinstance(s.get("Tf08"), (int, float))]
    g0s = [d["values"]["gate"] for d in j if d["kind"] == "align_thermal_gate"
           and d["values"].get("gate", {}).get("kind") == "G0"]
    g0 = g0s[0] if len(g0s) == 1 else None
    at = next((s for t, s in reads if g0 and t == g0.get("exit_sample_ns")), {})
    row_ref = (g0 or {}).get("reference") or {}
    print(leg, json.dumps({
        "attempt": counted["attempt"], "g0_shape": res.get("g0_shape"), "g0_role": res.get("g0_role"),
        "own_reference": None if ref is None else {"status": ref.get("status"), "TV0h": ref.get("fast_c"),
                                                   "TV1h": ref.get("slow_c"),
                                                   "Tf08_median": statistics.median(ref_tf08) if ref_tf08 else None,
                                                   "record_sha256": ref.get("record_sha256")},
        "own_reference_file": "present" if ref else "absent",
        "g0_reference_equals_own_capture": None if (g0 is None or ref is None) else bool(
            row_ref.get("span_ns") == ref.get("span_ns") and row_ref.get("fast_c") == ref.get("fast_c")),
        "g0_rows": len(g0s),
        "g0": None if g0 is None else {"outcome": g0.get("outcome"), "duration_s": g0.get("duration_s"),
                                       "row_reference": row_ref, "row_release": g0.get("release"),
                                       "release": {k: at.get(k) for k in KEYS}}}, sort_keys=True))
