"""RL-250 (draft; the number is provisional and a parameter): the late desk's fixed lines and its stop disposal rule.

AIR-DESK.sh and sign.py both import this file, so both compose the same bytes. It reads no data file: the ruling
text, a parsed runner_receipt.json and a parsed auto/stops.json are passed in.

  lines(text, ruling)       Q1 item 4's line, VERBATIM, and Q1 item 5's line with its two slots, both taken from the
                            ruling text by program. If the text is the draft and carries another number than
                            `ruling`, only the ruling's own number is replaced, in its two self-references
                            ("Late desk (RL-n)" and "(RL-n Q2)"): RL-250 Q1 item 4, "if the number changes, the line
                            carries the final one". A non-draft text with another number is refused.
  disposal_line(stops, t)   Q1 item 5's line for a disposed span: the codes and the detail strings copied from
                            auto/stops.json, never typed.
  codes_in_line(line, t)    the codes a disposal line names (to check them against auto/stops.json).
  receipt_proof(receipt)    RL-250 Q2 item 4's "restore lines read back and feeds proven stopped", in pin-A terms:
    restore_read_back           the close step "restore" has rc 0 and its result ok true, exit_code 0, observed 0:
                                powermode.restore_automatic runs the restore and READS BACK AC powermode, ok only if
                                exit 0 and the read-back is 0 (joulewise/align/apple/powermode.py:519-534);
                                run_align_r1_smoke.restore_power returns it with rc 0 only if ok
                                (scripts/run_align_r1_smoke.py:105-117); the runner's close records it as step
                                "restore" (scripts/cadence_legs_runner.py:512, the step recorder :345-363)
    restore_lines_rc_0          every close step ("restore", "stop-*", "close-*") has rc 0: the restore lines, as
                                public RUN_STATE item 394 names them ("The receipt also carries the runner's own close
                                steps (`restore`, `stop-*`, `close-*`); report them as the restore lines")
    feeds_are_the_runner_feeds  the receipt's feeds and its stop-* steps are exactly agents, meter, volumes
                                (cadence_legs_runner.py:303; the mock's are the same names, :720-721)
    every_feed_proven_stopped   each feed's stop record (receipt "feeds"/<name>/"stop", written at
                                cadence_legs_runner.py:518) and its stop-<name> step result have rc 0 and
                                proven_stopped true (CensusFeed.stop run_align_r1_smoke.py:149-152; MeterFeed.stop
                                :253-269, which proves the KM003C process group gone)
    meter_proven_stopped        the receipt's meter health has proven_stopped true (legs.meter_health,
                                joulewise/cadence/legs.py:471)
  The desk itself sees only the meter's proof (desk.py:278 feeds_proven_stopped = meter.proven_stopped), so the
  agents and volumes feeds are checked here, from the receipt.
"""
import re

RULING = "RL-250"   # the default ruling number: a renumbering is this one word, or --ruling on the command line
DISPOSABLE = ("LEG_OVERTIME", "CONTAMINATED_REDOS")   # RL-250 Q2 item 4; every other code is HELD (Q2 item 5)
FEEDS = ("agents", "meter", "volumes")
CODES_SLOT = "<the codes in auto/stops.json>"
DETAIL_SLOT = "<the stop's detail string from auto/stops.json>"
# Q1 items 4 and 5, found by their fixed lead-in words; each must occur exactly once in the text
ITEM4 = re.compile(r'^4\. \*\*Each of the 18 signatures carries this line verbatim\*\*[^"\n]*: '
                   r'"(Late desk \((RL-\d+[a-z]?)\): [^"\n]+)"$', re.M)
ITEM5 = re.compile(r'^5\. A desk whose stop is disposed of under Q2 item 4 adds a second line: '
                   r'"(Named stop <the codes in auto/stops\.json> found at the late desk[^"\n]+)"$', re.M)


class LateDeskError(ValueError):
    pass


def lines(text, ruling=RULING):
    """Return (line1, line2_template, source_number) from the ruling text."""
    if not re.fullmatch(r"RL-\d+[a-z]?", ruling):
        raise LateDeskError(f"--ruling {ruling!r} is not a ruling number (RL-n)")
    m4, m5 = ITEM4.findall(text), ITEM5.findall(text)
    if len(m4) != 1 or len(m5) != 1:
        raise LateDeskError(f"the ruling text holds Q1 item 4's line {len(m4)} times and item 5's {len(m5)} times, "
                            "not once each")
    (line1, src), template = m4[0], m5[0]
    self1, self5 = f"Late desk ({src}): ", f"({src} Q2)"
    if template.count(CODES_SLOT) != 1 or template.count(DETAIL_SLOT) != 1 or template.count(self5) != 1:
        raise LateDeskError("Q1 item 5's line does not have its two slots and one self-reference")
    if template.index(CODES_SLOT) > template.index(DETAIL_SLOT):
        raise LateDeskError("Q1 item 5's line names the detail before the codes")
    if src != ruling:
        if not re.search(rf"^# {re.escape(src)} \(DRAFT", text, re.M):
            raise LateDeskError(f"the ruling text carries {src}, not {ruling}, and is not the draft")
        line1 = f"Late desk ({ruling}): " + line1[len(self1):]
        template = template.replace(self5, f"({ruling} Q2)")
    return line1, template, src


def disposal_line(stops, template):
    """Q1 item 5's line, with the codes and details copied from auto/stops.json (a list of {code, detail})."""
    if not isinstance(stops, list) or not stops:
        raise LateDeskError("no stop to dispose of")
    codes, details = [], []
    for stop in stops:
        if not isinstance(stop, dict) or set(stop) != {"code", "detail"}:
            raise LateDeskError("a stops.json entry is not {code, detail}")
        codes.append(stop["code"])
        details.append(stop["detail"])
    if len(set(codes)) != len(codes) or set(codes) - set(DISPOSABLE):
        raise LateDeskError(f"codes {codes} are not distinct disposable codes {list(DISPOSABLE)}")
    if any(not isinstance(d, str) or not d.strip() or "\n" in d or '"' in d for d in details):
        raise LateDeskError("a detail string is empty or not one plain line")
    # one stop: its detail string as stops.json holds it; several: each prefixed by its code, in stops.json's order
    detail = details[0] if len(stops) == 1 else " | ".join(f"{c}: {d}" for c, d in zip(codes, details))
    return template.replace(CODES_SLOT, ", ".join(codes), 1).replace(DETAIL_SLOT, detail, 1)


def codes_in_line(line, template):
    """The codes a disposal line names, read between the template's fixed words."""
    head, rest = template.split(CODES_SLOT, 1)
    middle = rest.split(DETAIL_SLOT, 1)[0]
    if not line.startswith(head) or middle not in line[len(head):]:
        raise LateDeskError("the line is not Q1 item 5's line")
    return line[len(head): line.index(middle, len(head))].split(", ")


def receipt_proof(receipt):
    """RL-250 Q2 item 4's receipt proof, each check named (see the module text for the pin-A lines)."""
    steps = receipt.get("steps") if isinstance(receipt.get("steps"), list) else []
    names = [s.get("name") if isinstance(s, dict) else None for s in steps]
    restore = [s for s in steps if isinstance(s, dict) and s.get("name") == "restore"]
    result = (restore[0].get("result") or {}) if len(restore) == 1 else {}
    close = [s for s, n in zip(steps, names) if isinstance(n, str) and (n == "restore" or n.startswith(("stop-", "close-")))]
    stop_steps = {n[5:]: s for s, n in zip(steps, names) if isinstance(n, str) and n.startswith("stop-")}
    feeds = receipt.get("feeds") if isinstance(receipt.get("feeds"), dict) else {}

    def proven(record):
        return isinstance(record, dict) and record.get("rc") == 0 and record.get("proven_stopped") is True

    return {
        "restore_read_back": (len(restore) == 1 and restore[0].get("rc") == 0 and result.get("ok") is True
                              and result.get("exit_code") == 0 and result.get("observed") == 0),
        "restore_lines_rc_0": len(close) >= 1 + len(FEEDS) and all(s.get("rc") == 0 and "error" not in s for s in close),
        "feeds_are_the_runner_feeds": sorted(feeds) == sorted(FEEDS) == sorted(stop_steps),
        "every_feed_proven_stopped": all(proven((feeds.get(f) or {}).get("stop")) and
                                         proven((stop_steps.get(f) or {}).get("result")) for f in FEEDS),
        "meter_proven_stopped": (receipt.get("meter") or {}).get("proven_stopped") is True,
    }


def decide(*, built, stops, identity_ok, proof, hold, sampled):
    """One span's desk verdict under RL-250 Q2 items 4 and 5. It takes no Q1 input: the Q1 print gates nothing
    (RL-250 Q3 item 6), and AIR-DESK.sh calls this before the Q1 print exists.

    Returns (verdict, disposition, held_reasons):
      verdict      FINAL | HAND OWED (sampled) | HOLD R2 | HELD
      disposition  none (stops.json []) | disposed (Q2 item 4) | held (a stop that is not disposed of)
    """
    held, codes = [], [s.get("code") for s in stops or []]
    if not built:
        held.append("the desk did not build")
    elif not identity_ok:
        held.append("an identity check is false")
    disposition = "none"
    if codes:
        other = [c for c in codes if c not in DISPOSABLE]
        if other:
            held.append(f"stop {', '.join(map(str, other))}: not disposable (RL-250 Q2 item 5)")
        elif len(set(codes)) != len(codes):
            held.append("a stop code appears twice")
        elif not all(proof.values()):
            held.append("disposable stop without the receipt proof: "
                        + ", ".join(k for k, v in proof.items() if not v) + " false")
        disposition = "held" if held else "disposed"
    if held:
        return "HELD", disposition, held
    if hold:
        return "HOLD R2", disposition, []
    return ("HAND OWED" if sampled else "FINAL"), disposition, []
