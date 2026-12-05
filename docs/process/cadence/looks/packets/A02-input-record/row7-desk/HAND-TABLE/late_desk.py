"""RL-250 (draft; the number is provisional and a parameter): the late desk's fixed lines and its stop disposal rule.

AIR-DESK.sh and sign.py both import this file, so both compose the same bytes. It reads no data file: the ruling
text, a parsed runner_receipt.json and a parsed auto/stops.json are passed in.

  lines(text, ruling, allow_draft=False)
                            Q1 item 4's line, VERBATIM, and Q1 item 5's line with its two slots, both taken from the
                            ruling text by program. A text whose "# RL-n (" heading line holds the word draft (any
                            case, inside or after the parentheses) is refused unless
                            allow_draft (the tools' --synthetic, test worlds only): RL-250 Q3 item 1, no real desk
                            runs before Mythos has ruled. Without allow_draft the text must carry exactly one
                            "# RL-n (" heading (the ruling log's form). If a draft carries another number than
                            `ruling`, only the ruling's own number is replaced, in its two self-references
                            ("Late desk (RL-n)" and "(RL-n Q2)"): RL-250 Q1 item 4, "if the number changes, the line
                            carries the final one". A non-draft text with another number is refused.
  disposal_line(stops, t)   Q1 item 5's line for a disposed span: the codes and the detail strings copied from
                            auto/stops.json, never typed.
  codes_in_line(line, t)    the codes a disposal line names (to check them against auto/stops.json).
  receipt_proof(receipt)    RL-250 Q2 item 4's "restore lines read back and feeds proven stopped", in pin-A terms:
    restore_read_back           exactly one close step "restore", with rc 0, no error, and its result a dict with ok
                                true, exit_code 0, observed 0: powermode.restore_automatic runs the restore and READS
                                BACK AC powermode, ok only if exit 0 and the read-back is 0
                                (joulewise/align/apple/powermode.py:519-534); run_align_r1_smoke.restore_power returns
                                it with rc 0 only if ok (scripts/run_align_r1_smoke.py:105-117); the runner's close
                                records it as step "restore" (scripts/cadence_legs_runner.py:512, the step recorder
                                :345-363)
    restore_lines_rc_0          the close steps are exactly the ones the pin-A runner writes, each once, each rc 0 with
                                no error and a result whose rc, if it has one, is 0 (the recorder sets the row's rc
                                from it, :352, so on a real receipt the two agree): the restore lines, as public
                                RUN_STATE item 394 names them ("The receipt also
                                carries the runner's own close steps (`restore`, `stop-*`, `close-*`); report them as
                                the restore lines"). _close (cadence_legs_runner.py:511-527) records "restore" and
                                "stop-<feed>" once each (:512-521), then "close-<feed>" for each feed with a close
                                method (:522-527). The production feeds (:303) are AgentFeed, MeterFeed and VolumeFeed,
                                and only VolumeFeed has close (run_align_r1_smoke.py:201-205; CensusFeed :122-157 and
                                MeterFeed :217ff have none), so every receipt of these kits holds restore, stop-volumes,
                                stop-meter, stop-agents and close-volumes, as the public f2-inst Checks print them
                                ("including restore, stop-volumes, stop-meter, stop-agents, close-volumes"). The
                                recorder appends each row before the step runs (:346-347), so a step that raised is
                                still there, with an error (:357-360). (The bare mock's FakeFeed, :617-652, has no
                                close; the test worlds add close-volumes to their receipts, as the real ones have it.)
    feeds_are_the_runner_feeds  the receipt's feeds and its stop-* steps are exactly agents, meter, volumes
                                (cadence_legs_runner.py:303; the mock's are the same names, :720-721)
    every_feed_proven_stopped   each feed's stop record (receipt "feeds"/<name>/"stop", written at
                                cadence_legs_runner.py:518) and EVERY stop-<name> step (row rc and result) have rc 0
                                and proven_stopped true (CensusFeed.stop run_align_r1_smoke.py:149-152; MeterFeed.stop
                                :253-269, which proves the KM003C process group gone)
    meter_proven_stopped        the receipt's meter health has proven_stopped true (legs.meter_health,
                                joulewise/cadence/legs.py:471)
  Every rc, exit_code and observed must be an int 0 (a JSON false is not 0), and proven_stopped and ok must be true.
  The desk itself sees only the meter's proof (desk.py:278 feeds_proven_stopped = meter.proven_stopped), so the
  agents and volumes feeds are checked here, from the receipt.
"""
import re

RULING = "RL-250"   # the default ruling number: a renumbering is this one word, or --ruling on the command line
DISPOSABLE = ("LEG_OVERTIME", "CONTAMINATED_REDOS")   # RL-250 Q2 item 4; every other code is HELD (Q2 item 5)
FEEDS = ("agents", "meter", "volumes")
CLOSE_STEPS = ("restore", "stop-volumes", "stop-meter", "stop-agents", "close-volumes")   # each once (pin-A _close)
CODES_SLOT = "<the codes in auto/stops.json>"
DETAIL_SLOT = "<the stop's detail string from auto/stops.json>"
# Q1 items 4 and 5, found by their fixed lead-in words; each must occur exactly once in the text
ITEM4 = re.compile(r'^4\. \*\*Each of the 18 signatures carries this line verbatim\*\*[^"\n]*: '
                   r'"(Late desk \((RL-\d+[a-z]?)\): [^"\n]+)"$', re.M)
ITEM5 = re.compile(r'^5\. A desk whose stop is disposed of under Q2 item 4 adds a second line: '
                   r'"(Named stop <the codes in auto/stops\.json> found at the late desk[^"\n]+)"$', re.M)


class LateDeskError(ValueError):
    pass


def lines(text, ruling=RULING, *, allow_draft=False):
    """Return (line1, line2_template, source_number) from the ruling text. A DRAFT text only with allow_draft."""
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
    heads = re.findall(rf"^# {re.escape(src)} \(([^\n]*)", text, re.M)   # the whole heading line after "# RL-n ("
    draft = any(re.search(r"\bdraft\b", head, re.I) for head in heads)    # the word, any case, anywhere in it
    if draft and not allow_draft:
        raise LateDeskError(f"the ruling text is {src}'s DRAFT: no real desk runs or signs before Mythos has ruled "
                            "(RL-250 Q3 item 1); a draft is for test worlds only (--synthetic)")
    if not allow_draft and len(heads) != 1:
        raise LateDeskError(f"the ruling text has {len(heads)} '# {src} (' headings, not one: it is not the ruling's text")
    if src != ruling:
        if not draft:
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
    receipt = receipt if isinstance(receipt, dict) else {}
    rows = [s if isinstance(s, dict) else {} for s in receipt.get("steps")] if isinstance(receipt.get("steps"), list) else []
    close = [s for s in rows if isinstance(s.get("name"), str)
             and (s["name"] == "restore" or s["name"].startswith(("stop-", "close-")))]
    restore = [s for s in close if s["name"] == "restore"]
    result = restore[0].get("result") if len(restore) == 1 else None
    result = result if isinstance(result, dict) else {}
    stops = [(s["name"][5:], s) for s in close if s["name"].startswith("stop-")]
    feeds = receipt.get("feeds") if isinstance(receipt.get("feeds"), dict) else {}
    meter = receipt.get("meter") if isinstance(receipt.get("meter"), dict) else {}

    def zero(value):   # an int 0: a JSON false (Python False == 0) is not a zero exit
        return type(value) is int and value == 0

    def proven(record):
        return isinstance(record, dict) and zero(record.get("rc")) and record.get("proven_stopped") is True

    def feed_stopped(feed):
        record = feeds.get(feed)
        rows_of = [s for name, s in stops if name == feed]
        return (isinstance(record, dict) and proven(record.get("stop")) and bool(rows_of)
                and all(zero(s.get("rc")) and "error" not in s and proven(s.get("result")) for s in rows_of))

    return {
        "restore_read_back": (len(restore) == 1 and zero(restore[0].get("rc")) and "error" not in restore[0]
                              and result.get("ok") is True and zero(result.get("exit_code"))
                              and zero(result.get("observed"))),
        "restore_lines_rc_0": (sorted(s["name"] for s in close) == sorted(CLOSE_STEPS)
                               and all(zero(s.get("rc")) and "error" not in s and isinstance(s.get("result"), dict)
                                       and zero(s["result"].get("rc", 0)) for s in close)),
        "feeds_are_the_runner_feeds": sorted(feeds) == sorted(FEEDS) == sorted({name for name, _ in stops}),
        "every_feed_proven_stopped": all(feed_stopped(f) for f in FEEDS),
        "meter_proven_stopped": meter.get("proven_stopped") is True,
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
