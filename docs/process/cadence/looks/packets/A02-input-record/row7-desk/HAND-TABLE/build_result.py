"""Extend a SAMPLED f2-inst span's RESULT.json (written by AIR-DESK.sh) with the hand table, in the dev form.

F2 form of desk-cq-dev-05-s01-a2's hand/build_result.py: the same RESULT keys where an own-shaped q600 span has
them (comparison, hand_legs, desk_final, redo, redo_quota, rules_by_hand, restore, LEG_OVERTIME, RL156a,
os_level_census, rule5_placement, check_agreement, hand_sample, span_level_extra). No consumer, so no
consumers_released; no maintenance overlap (the copy holds no maintenance log; row 7 does not need it); the Check
agreement compares the values the lead types from the span's Check item (CHECK_JSON, optional) and says so when
none are typed. desk_final follows hand/agreement.json (agree.py), never a new tolerance.
Usage: python3.13 -I -B build_result.py DESK_DIR [CHECK_JSON]
CHECK_JSON (optional, typed by the lead from the public Check item): {"item": N, "g0_s": {"L00x": s, ...}, "redos": n}
"""
import json
import sys
from pathlib import Path

T = Path(sys.argv[1])
H = T / "hand"
check = json.loads(Path(sys.argv[2]).read_text()) if len(sys.argv) > 2 else None
out = json.loads((T / "RESULT.json").read_text())
ht = json.loads((H / "hand_table.json").read_text())
agreement = json.loads((H / "agreement.json").read_text())
kit = json.loads((T / "kit.json").read_text())
span, legs = ht["span"], ht["legs"]
L = {l["leg_id"]: l for l in legs}
roster = out["legs"]


def lines(name):
    got = {}
    p = H / name
    if p.is_file():
        for line in p.read_text().splitlines():
            if line.strip():
                k, _, v = line.partition(" ")
                got[k] = json.loads(v)
    return got


smp, osl, r5p = lines("sampler.out"), lines("oslevel.out"), lines("rule5_place.out")
factor = kit["stop_rules"]["leg_time_factor"]
n = len(legs)
n_incl = sum(l["included"] for l in legs)
n_adm = sum(1 for v in agreement["inclusion"].values() if v["desk_admitted"])
walls = [(l["leg_id"], round(l["wall_s_stage"], 1), round(l["wall_s_stage"] / l["budget_s"], 4)) for l in legs]
over_limit = [(a, w) for (a, w, r) in walls if r > factor]
restore = span["restore"]
# The span's verdict: AIR-DESK.sh's (RL-250 Q2 items 4 and 5) combined with the hand's agreement. A desk HELD stays
# HELD whatever the hand says; a hand DISAGREE makes the span HELD (Q2 item 5, F-3(b)); never a new tolerance.
desk_final = out["desk_final"]
desk_verdict = desk_final["verdict"]
if desk_verdict not in ("HAND OWED", "HOLD R2", "HELD"):
    raise SystemExit(f"RESULT.json desk_final.verdict is {desk_verdict!r}: not a sampled desk awaiting its hand table")
held = list(desk_final.get("held_reasons") or [])
if agreement["verdict"] == "DISAGREE":   # recorded whether or not the desk had already held the span
    held.append("hand DISAGREE (hand/agreement.json; F-3(b), RL-250 Q2 item 5)")
if desk_verdict == "HELD" or agreement["verdict"] == "DISAGREE":
    verdict = "HELD"
else:
    verdict = {"AGREE": "FINAL", "HOLD": "HOLD R2"}[agreement["verdict"]]
out["comparison"] = {
    "per_leg_values_compared": agreement["per_leg_values_compared"],
    "per_leg_values_differing": agreement["per_leg_values_differing"],
    "fields_per_leg": sorted(legs[0]["compare"]), "span_level_differing": len(ht["diffs"]), "diffs": ht["diffs"],
    "differing": agreement["differing"],
    "scope_notes": ["comparison code is desk-cq-dev-05-s01-a2's hand_table.py with four marked F2 adaptations "
                    "(hand/hand_table.dev05.diff): q600 band (RS444), no span reference (RS444), redo_quota 0 redo "
                    "reasons, deadlines from the inventory; G0 s to 6 dp, wall to 1 dp, else equality",
                    "every leg own-shaped: hand g0_role capture; no consumer, so the desk's span_reference is absent "
                    "and the hand checks that",
                    "the desk's prefill_tokens is the kit nominal; realized counts reported separately (RL-158 Q5)",
                    f'rules 3 and 4 left to the look (meter present {span["meter"].get("present")}, '
                    f'{span["meter"].get("bad_polls")} bad, {span["meter"].get("usb_errors")} usb, proven stopped '
                    f'{span["meter"].get("proven_stopped")})']}
out["hand_legs"] = [{
    "leg": l["leg_id"], "attempts": l["attempts"], "g0": l["g0_outcome_journal"],
    "g0_s": None if l["g0_s_journal"] is None else round(l["g0_s_journal"], 3), "g0_role": l["g0_role_hand"],
    "g0_shape": l["g0_shape_hand"], "prefill_tokens_realized": l["prefill_tokens"],
    "prefill_tokens_nominal": l["prefill_tokens_nominal_kit"], "prefill_deviation_pct": l["prefill_deviation_pct"],
    "decode": f'{l["decode_tokens"]}/{l["decode_cap"]}', "leg_status": l["leg_status"],
    "wall_s": round(l["wall_s_stage"], 1), "budget_s": l["budget_s"], "leg_record_ac_powermode": l["ac_powermode"],
    "rule5_longest_run_over_0p5_core_s": l["load_counted"]["longest_run_over_0p5_s"],
    "rule5_max_busy_cores": round(l["load_counted"]["max_cores"], 3), "contaminated": l["redo"],
    "redone": l["redone"], "os_level_max_turn": l["os_level_max_turn"], "pm_nominal_turn": l["pm_nominal_turn"],
    "included": l["included"], "excluded_by": l["excluded_by"], "rules": l["rules"],
    "capture_checks": l.get("capture_checks"),
    "own_window_reference_record_sha256": l["own_window_reference"]["record_sha256"]} for l in legs]
desk_final.update({   # AIR-DESK.sh's stop_disposition, desk_slot and the rest are kept
    "verdict": verdict, "verdict_before_hand": desk_verdict,
    "status": ("HELD (never signed; RL-250 Q2 item 5: it comes to the chair as a count and a shape)"
               if verdict == "HELD" else "PROPOSED (the lead signs)"),
    "desk_slot": "held" if verdict == "HELD" else desk_final.get("desk_slot"),
    "meaning": "automatic desk = independent hand table on every value, inclusion and stops included (kit v1.1 fields "
               "too); auto/stops.json [] or its stop disposed of (RL-218 section 4.1 as RL-250 Q2 item 4 reads it)",
    "basis": (f"{agreement['per_leg_values_differing']} of {agreement['per_leg_values_compared']} per-leg and "
              f"{len(ht['diffs'])} span-level values differ; {n_incl} of {n} included by hand, {n_adm} of {n} admitted "
              f"by desk; stops.json {agreement['desk_stops']} and hand stops {agreement['stops_by_hand']}; "
              f"desk verdict {desk_verdict}"),
    "hold": agreement["hold"], "held_reasons": held, "agreement": "hand/agreement.json"})
out["redo"] = ({l["leg_id"]: {"attempts": [{"attempt": a["attempt"], "output_dir": a["output_dir"],
                                            "recorded_contaminated": a["recorded"]["contaminated"],
                                            "redo_reason": a["recorded"]["redo_reason"],
                                            "redone": a["recorded"]["redone"],
                                            "hand_longest_run_s": a["hand_load"]["longest_run_over_0p5_s"],
                                            "hand_fires": a["hand_load"]["fires"],
                                            "coverage_ok": a["hand_load"]["coverage_ok"],
                                            "hand_agrees_with_record": a["hand_agrees_with_record"]}
                                           for a in l["attempt_detail"]],
                              "verdict": ("excluded, not redone (redo_quota 0): the counted attempt fires by hand "
                                          "and was recorded contaminated" if not l["included"] and l["redo"]
                                          else "contaminated attempt recorded")}
                for l in legs if l["redo"]} or "none")
out["redo_quota"] = (f'{span["load_redos_used"]} used of quota {span["redo_quota_kit"]} (contaminated_redos stop at '
                     f'{kit["stop_rules"]["contaminated_redos_max"]}, scope {kit["stop_rules"]["contaminated_redos_scope"]})')
out["rules_by_hand"] = {
    "1_ran_to_cap": f"{sum(l['rules']['1_ran_to_cap'] for l in legs)}/{n}",
    "2_g0_released": f"{sum(l['rules']['2_g0_released'] for l in legs)}/{n} ("
                     + ", ".join(f'{l["leg_id"]} {l["g0_s_journal"]:.1f} s' for l in legs if l["g0_s_journal"] is not None) + ")",
    "5_not_contaminated": f"{sum(l['rules']['5_not_contaminated'] for l in legs)}/{n} (longest run over 0.5 core, "
                          "counted attempts: " + ", ".join(f'{l["leg_id"]} {l["load_counted"]["longest_run_over_0p5_s"]}'
                                                           for l in legs) + " s of 60)",
    "6_power_mode_0": f"{sum(l['rules']['6_power_mode_0'] for l in legs)}/{n} (restore observed {restore.get('observed')})",
    "3_4": "at the look"}
out["restore"] = restore
out["restore_proven_hand"] = span["close_steps"]["restore"] == 0 and restore.get("ok") is True and restore.get("observed") == 0
out["close_steps_rc"] = span["close_steps"]
out["LEG_OVERTIME"] = "no" if len(over_limit) < 2 else "yes"
out["LEG_OVERTIME_detail"] = (f"max wall/budget {max(r for *_, r in walls)}; {len(over_limit)} legs over the {factor} x "
                              "limit, stop needs 2")
out["RL158_Q5_prefill_deviation"] = {a: {"nominal": L[a]["prefill_tokens_nominal_kit"], "realized": L[a]["prefill_tokens"],
                                         "pct": L[a]["prefill_deviation_pct"]} for a in roster}
out["RL156a"] = {"thermal_sampler": smp,
                 "load_sampler": {l["leg_id"]: {"samples": l["load_counted"]["samples"],
                                                "max_gap_s": round(l["load_counted"]["max_gap_s"], 3),
                                                "coverage_ok": l["load_counted"]["coverage_ok"]} for l in legs}}
out["os_level_census"] = osl
out["rule5_placement"] = r5p
if check:
    chk = {"g0_s_rounded_equal": all(round(L[k]["g0_s_journal"], 1) == v for k, v in check["g0_s"].items()),
           "redos_equal": sum(len(l["redo"]) for l in legs) == check["redos"]}
    out["check_agreement"] = {"item": check["item"], **chk, "all": all(chk.values()),
                              "note": "the Check is the magistrate's close script (separate code); values typed by the "
                                      "lead from the public RUN_STATE item"}
else:
    out["check_agreement"] = {"item": out["work_order"], "all": None,
                              "note": "not compared: no Check values typed (CHECK_JSON absent)"}
out["hand_sample"]["hand_table_supplied"] = True
out["span_level_extra"] = {"soak_s": round(span["soak_s"], 1),
                           "soak_steps": [s for s in span["step_names"] if s.startswith("soak")],
                           "volume_census": f'{sum(v[0] == "PASS" for v in span["volume_census"])}/{len(span["volume_census"])} PASS',
                           "agent_census": span["agent_census"], "deadlines_files": span["deadlines_files"],
                           "redo_quota_kit": span["redo_quota_kit"], "stages_unclosed": span["stages_unclosed"],
                           "stages_end_rc_nonzero": span["stages_end_rc_nonzero"], "steps_nonzero": span["steps_nonzero"]}
out["built_hand"] = (H / "built.txt").read_text().strip() if (H / "built.txt").is_file() else None
(T / "RESULT.json").write_text(json.dumps(out, indent=1) + "\n")
# REPORT.md: the proposed verdict and the hand line (sign.py turns PROPOSED into SIGNED FINAL)
rep = (T / "REPORT.md").read_text()
head, _, rest = rep.partition("\n")
proposed = [l for l in rest.splitlines() if l.startswith("**Proposed** (")]
if len(proposed) != 1:
    raise SystemExit("REPORT.md: not one **Proposed** line")
rest = rest.replace(proposed[0], f"**Proposed** ({verdict}):")
hand_line = [l for l in rest.splitlines() if l.startswith("4. Hand table:")]
if len(hand_line) != 1:
    raise SystemExit("REPORT.md: not one hand-table line")
rest = rest.replace(hand_line[0], (
    f"4. Hand table: DRAWN (DRAW_SAMPLE, seed 230, RL-232 section 2.1); hand/hand_table.json: "
    f"{agreement['per_leg_values_differing']} of {agreement['per_leg_values_compared']} per-leg and "
    f"{len(ht['diffs'])} span-level values differ; {n_incl}/{n} included = {n_adm}/{n} admitted"
    f"{' (' + ', '.join(l['leg_id'] + ' ' + '/'.join(l['excluded_by']) for l in legs if not l['included']) + ')' if n_incl < n else ''}; "
    f"hand stops {agreement['stops_by_hand']}; agreement {agreement['verdict']} (hand/agreement.json)."))
if agreement["verdict"] == "DISAGREE":   # the hand holds it (too): the stop line names every reason
    stop_line = [l for l in rest.splitlines() if l.startswith("5. ")]
    if len(stop_line) != 1:
        raise SystemExit("REPORT.md: not one stop line (5.)")
    rest = rest.replace(stop_line[0], f"5. HELD (RL-250 Q2 item 5): {'; '.join(held)}. Never signed; it comes to the chair.")
(T / "REPORT.md").write_text(head + "\n" + rest + ("\n" if not rest.endswith("\n") else ""))
print(json.dumps({"plan_id": out["plan_id"], "desk_final": out["desk_final"]["verdict"],
                  "basis": out["desk_final"]["basis"], "check": out["check_agreement"].get("all")}))
