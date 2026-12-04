"""Stage 1's front end for the records pin A's runner wrote (RL-233 section 1).

Every ``f2-inst`` span ran on pin A, ``scripts/cadence_legs_runner.py`` at ``2d347f721``. Its span receipt
(``joulewise.cadence_span_receipt.v1``) and leg record (``joulewise.cadence_leg_record.v1``) are nested documents,
not the flat typed records the census reads. This module turns the one into the other by the table RL-233 section
1.3 fixes, member by member, and refuses by sections 1.4 and 1.5. The typed shape itself is unchanged: it is the
shape of the acceptance suite's fixtures, and a manifest with no ``inputs`` still reads it directly.

| Typed member | Pin-A source | Rule |
|---|---|---|
| ``kit_id``, ``kit_sha256``, ``runner_pin``, ``legs`` | receipt ``kit.campaign_id``, ``kit.sha256``, ``kit.frozen_commit``, ``roster`` | copied |
| ``started_epoch_s``, ``batch_windows`` | receipt ``started.epoch_s``, ``batch_windows`` | copied |
| ``attempt`` | the ``-a<N>`` of the index row's attempt ID | the receipt has none |
| ``closed`` | the receipt carries ``ended`` (it is written once, last) | ``rc`` and ``span_result`` judge nothing |
| ``fresh_soak`` | one ``steps`` row ``soak`` with rc 0 before the first leg step, and ``soak_reference`` set | otherwise the span refuses |
| ``power_mode`` | leg record ``result.ac_powermode.value`` | ``Automatic`` only for the integer 0; null or absent fails the check |
| ``leg_status``, ``g0_outcome``, ``quiet_spans_ns``, ``decode_tokens``, ``decode_cap_reached``, ``prefill_tokens`` | leg record ``result.*`` | copied |
| ``loaded_flag`` | the attempt's ``contaminated`` | copied |
| ``wall_s``, ``leg_budget_s``, ``over_time_budget`` | the attempt's ``wall_s``; ``spec.budget_s``, equal to the receipt row's; ``wall_s > budget_s`` | the planner allowance |

Stage 2's native intake (RL-234) needs three more members, none of them in RL-233 section 1.3's table: the leg
record's ``result.bundle`` and ``result.turn_start_ns``, and the receipt's ``feeds.meter.files``. They are carried
as written under ``native`` and typed where they are used (``description_native``), so stage 1 refuses nothing new.

It opens no file. It is handed records already decoded from bytes the caller has checked against the span's
Check-time pin, so the bytes hashed are the bytes parsed (RL-194 condition 3). Operational members only: nothing
here is energy, power or a meter reading. A refusal names the span and the member and carries no value.
"""
from __future__ import annotations

from decimal import Decimal
import re

from .description_prints import Refusal

RECEIPT_SCHEMA = "joulewise.cadence_span_receipt.v1"
LEG_RECORD_SCHEMA = "joulewise.cadence_leg_record.v1"
AUTOMATIC = "Automatic"
WINDOW = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]-(?:[01][0-9]|2[0-3]):[0-5][0-9]")
_LEG = re.compile(r"L(?:00[1-9]|01[0-2])")
# RL-234 section 2: what stage 2 opens of a leg's run bundle, and where a span's meter streams lie.
BUNDLE_MEMBERS = ("metadata.json", "config.json", "events.jsonl", "power_trace.csv", "logs/runtime.log",
                  "outputs/align_episode.json", "outputs/align_thermal.jsonl")
_STREAM = re.compile(r"hazards/meter/stream-[0-9A-Za-z_.-]+\.jsonl")
_SHA = re.compile(r"[0-9a-f]{64}")
# The runner names a leg's steps ``<leg>-blackout-wait``, ``before-<leg>-<feed>`` and ``<leg>.a<n>``.
_LEG_STEP = re.compile(r"(?:before-)?L(?:00[1-9]|01[0-2])[.-]")


def _refuse(span, member, why):
    raise Refusal(f"{span}: pin-A record member {member}: {why}")


def _number(value):
    return type(value) is int or (type(value) is Decimal and value.is_finite())


def _count(value):
    return type(value) is int and value >= 0


def _quiet_spans(value):
    return type(value) is list and all(
        type(span) is list and len(span) == 2 and all(type(edge) is int and edge >= 0 for edge in span)
        and span[0] <= span[1] for span in value)


def _fresh_soak(record):
    """One ``soak`` step with rc 0 before the first leg step, and the span's soak reference set."""
    steps = record.get("steps")
    if type(steps) is not list or any(type(step) is not dict for step in steps):
        return False
    names = [step.get("name") for step in steps]
    soaks = [index for index, name in enumerate(names) if name == "soak"]
    first_leg = next((index for index, name in enumerate(names)
                      if type(name) is str and _LEG_STEP.match(name) is not None), len(names))
    reference = record.get("soak_reference")
    return (len(soaks) == 1 and type(steps[soaks[0]].get("rc")) is int and steps[soaks[0]]["rc"] == 0
            and soaks[0] < first_leg and type(reference) is str and bool(reference))


def kit_id(record, *, span):
    """The kit a pin-A receipt names: all that the census asks of a bundle its roster does not list."""
    if type(record) is not dict or record.get("schema") != RECEIPT_SCHEMA:
        _refuse(span, "schema", "not a pin-A span receipt")
    kit = record.get("kit")
    if type(kit) is not dict or type(kit.get("campaign_id")) is not str:
        _refuse(span, "kit.campaign_id", "null or mistyped")
    return kit["campaign_id"]


def receipt(record, *, span, attempt):
    """A pin-A span receipt as the census's typed receipt. ``attempt`` is the index row's: the receipt has none.

    Beside the typed members it carries ``member_legs`` (the legs that have a row, a prefix of the roster by
    RL-200a section 1), ``unrun`` (the roster legs that have none, as position keys) and ``leg_rows`` (each leg's
    receipt row, for ``leg``).
    """
    if type(record) is not dict or record.get("schema") != RECEIPT_SCHEMA:
        _refuse(span, "schema", "not a pin-A span receipt")
    if record.get("mock") is not False:
        _refuse(span, "mock", "not false")
    kit = record.get("kit")
    if type(kit) is not dict or any(type(kit.get(name)) is not str for name in ("campaign_id", "sha256", "frozen_commit")):
        _refuse(span, "kit", "campaign_id, sha256 or frozen_commit is null or mistyped")
    roster = record.get("roster")
    if (type(roster) is not list or not roster or len(set(map(str, roster))) != len(roster)
            or any(type(leg) is not str or _LEG.fullmatch(leg) is None for leg in roster)):
        _refuse(span, "roster", "not a list of distinct leg IDs")
    started = record.get("started")
    epoch = started.get("epoch_s") if type(started) is dict else None
    if not _number(epoch):
        _refuse(span, "started.epoch_s", "null or mistyped")
    windows = record.get("batch_windows")
    if type(windows) is not list or any(type(window) is not str or WINDOW.fullmatch(window) is None for window in windows):
        _refuse(span, "batch_windows", "not a list of HH:MM-HH:MM windows")
    rows = record.get("legs")
    if type(rows) is not list or any(type(row) is not dict for row in rows):
        _refuse(span, "legs", "not a list of leg rows")
    ran = [row.get("leg_id") for row in rows]
    if ran != roster[:len(ran)]:
        _refuse(span, "legs", "the leg rows are not a prefix of the roster, same IDs and order")
    ended = record.get("ended")
    feeds = record.get("feeds")
    meter = feeds.get("meter") if type(feeds) is dict else None
    return {"closed": type(ended) is dict and _number(ended.get("epoch_s")), "kit_id": kit["campaign_id"],
            "kit_sha256": kit["sha256"], "runner_pin": kit["frozen_commit"], "legs": list(roster), "attempt": attempt,
            "fresh_soak": _fresh_soak(record), "started_epoch_s": epoch, "batch_windows": list(windows),
            "member_legs": ran, "unrun": [f"{kit['campaign_id']}/{leg}" for leg in roster[len(ran):]],
            "leg_rows": dict(zip(ran, rows)),
            "native": {"meter_files": meter.get("files") if type(meter) is dict else None}}


# A complete leg carries each of these typed. On a leg that is not complete a null the writer writes there is a
# failed check, read as the value beside it: a realised decode of 0, no quiet span, no release, no cap.
_RESULT_MEMBERS = {
    "g0_outcome": (lambda value: type(value) is str, ""),
    "quiet_spans_ns": (_quiet_spans, []),
    "decode_tokens": (_count, 0),
    "decode_cap_reached": (lambda value: type(value) is bool, False),
    "prefill_tokens": (_count, None),
}


def leg(record, row, leg_id, *, span):
    """One leg's pin-A record, with the leg's row of its span's receipt, as the census's typed leg record.

    Refuses (RL-233 section 1.4): other than one attempt row, on either side; ``redone`` not false;
    ``contaminated`` differing between the leg record and the receipt row; a planner allowance that differs between
    them; a null or mistyped member on a ``complete`` leg; a mistyped member on any leg. The census adds the last
    refusal of that section, a leg the table qualifies that the runner's own summary did not admit, from
    ``runner_admitted``.
    """
    def fail(member, why):
        _refuse(span, f"{leg_id} {member}", why)
    if type(record) is not dict or record.get("schema") != LEG_RECORD_SCHEMA:
        fail("schema", "not a pin-A leg record")
    if type(row) is not dict:
        fail("receipt row", "the span's receipt has no row for this leg")
    spec, result = record.get("spec"), record.get("result")
    if type(spec) is not dict or spec.get("leg_id") != leg_id:
        fail("spec.leg_id", "not this leg")
    attempts = {}
    for side, rows in (("leg record", record.get("attempts")), ("receipt row", row.get("attempts"))):
        if type(rows) is not list or len(rows) != 1 or type(rows[0]) is not dict:
            fail(f"{side} attempts", "other than one attempt row")
        if rows[0].get("redone") is not False:
            fail(f"{side} attempts[0].redone", "not false")
        if type(rows[0].get("contaminated")) is not bool:
            fail(f"{side} attempts[0].contaminated", "null or mistyped")
        attempts[side] = rows[0]
    attempt = attempts["leg record"]
    if attempt["contaminated"] is not attempts["receipt row"]["contaminated"]:
        fail("attempts[0].contaminated", "differs between the leg record and the receipt row")
    budget, wall = spec.get("budget_s"), attempt.get("wall_s")
    if type(budget) is not int or budget < 1:
        fail("spec.budget_s", "null or mistyped")
    if type(row.get("budget_s")) is not int or row["budget_s"] != budget:
        fail("spec.budget_s", "differs from the receipt row's planner allowance")
    if not _number(wall) or wall < 0:
        fail("attempts[0].wall_s", "null or mistyped")
    if type(result) is not dict:
        fail("result", "null or mistyped")
    status = result.get("leg_status")
    if status is not None and type(status) is not str:
        fail("result.leg_status", "mistyped")
    complete = status == "complete"
    typed = {}
    for member, (well_typed, failed) in _RESULT_MEMBERS.items():
        value = result.get(member)
        if value is None and not complete:
            value = failed
        elif not well_typed(value):
            fail(f"result.{member}", "null or mistyped" if complete else "mistyped")
        typed[member] = value
    mode = result.get("ac_powermode")
    mode = mode.get("value") if type(mode) is dict else None
    summary = row.get("summary")
    projected = {"leg_id": leg_id, "leg_status": status if type(status) is str else "", **typed,
                 "loaded_flag": attempt["contaminated"], "wall_s": wall, "leg_budget_s": budget,
                 "over_time_budget": wall > budget,
                 "power_mode": AUTOMATIC if type(mode) is int and mode == 0 else "not Automatic",
                 "runner_admitted": summary.get("admitted") if type(summary) is dict else None,
                 "native": {"bundle": result.get("bundle"), "turn_start_ns": result.get("turn_start_ns")}}
    reference = row.get("span_reference")
    if type(reference) is dict and "leg_id" in reference:
        projected["reference_source_leg_id"] = reference["leg_id"]
    return projected


def bundle_directory(leg, key):
    """A typed leg's run bundle below its span's directory. Pin A names the run ``cadence-<campaign>-<leg>``
    (``cadence_leg.py:185``) and records it relative to the leg's ``runtime`` directory."""
    kit, leg_id = key.split("/")
    name = leg["native"]["bundle"]
    if name != f"runs/cadence-{kit}-{leg_id}":
        _refuse(key, "result.bundle", "not the run pin A names for this leg")
    return f"legs/{leg_id}/runtime/{name}"


def meter_streams(receipt, *, span):
    """The meter streams a typed receipt lists, as (path below the span's directory, sha256), in its order. The
    runner lists every file of the feed; a stream is one named ``stream-*`` (``cadence_legs_runner.py:536``)."""
    member = "feeds.meter.files"
    files = receipt["native"]["meter_files"]
    if files is None:
        return []
    if type(files) is not list or any(type(entry) is not dict or type(entry.get("path")) is not str
                                      or type(entry.get("sha256")) is not str for entry in files):
        _refuse(span, member, "not a list of {path, sha256}")
    streams = [(entry["path"], entry["sha256"]) for entry in files
               if entry["path"].rsplit("/", 1)[-1].startswith("stream-")]
    if (any(_STREAM.fullmatch(path) is None or _SHA.fullmatch(sha) is None for path, sha in streams)
            or len({path for path, _ in streams}) != len(streams)):
        _refuse(span, member, "a stream is not one hazards/meter/stream-*.jsonl with its sha256")
    return streams
