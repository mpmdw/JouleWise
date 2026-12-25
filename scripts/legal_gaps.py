#!/usr/bin/env python3
"""Print a seven-day advisory from a single public RUN_STATE/CURRENT snapshot.

The default revision is origin/main as fetched locally. Use --revision and
--as-of together for a historical replay. Times are shown in Pacific time.

An explicit public schedule can use an unindented schedule fence in the
numbered item. Its JSON object gives windows ([[first T0, last arm], ...],
ISO 8601 with offsets), fence_s (full worst case), ready_at (ISO or null),
prerequisites (public proof or outstanding predicates), and priority (positive
integer, lower goes first). ready_at records observed prerequisite clearance
as of the snapshot clock. Item expiry applies separately.
Explicit launch windows and fence durations in public arm pointers are also
supported, including the item 769 fallback.

The advisory reads no host state, runs no plan commands, and issues no arms.
Public arms retain their fence until their matching public Check. The stop
card in the generated RUN_STATE intake suspends the forecast.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from joulewise.pipeline_time import report, runstate  # noqa: E402
from scripts import gen_current, gen_state, run_state_items  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PACIFIC = ZoneInfo("America/Los_Angeles")
DAY_S = 86_400
CLOCK = r"\d{2}:\d{2}:\d{2}"
NUMBER = r"[0-9][0-9,]*"
LOCAL_TIME = r"(\d{2}:\d{2}(?::\d{2})?) (Mon|Tue|Wed|Thu|Fri|Sat|Sun)\b"
ARM_OBSERVABLE = re.compile(r"\b(?:ARMED_AT|LAUNCH_RC=0)\b")
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
CHECK_CLOSE = r"(?:CLOSED|CHECK_DONE|CHECK (?:RECEIPT OK|COMPLETE[D]?))"
UNPROVEN_CLOSE = re.compile(r"\b(?:if|when|until|before|await|pending|not|no|missing|expected|will)\b", re.I)


@dataclass(frozen=True)
class Plan:
    item: int
    name: str
    windows: tuple[tuple[float, float], ...]
    fence_s: int
    ready_at: float | None
    prerequisites: str
    priority: int
    expires: float
    conditional_t0: bool = False

    def slots(self, start: float, end: float = math.inf):
        for first, last in self.windows:
            earliest = math.ceil(max(first, start, self.ready_at if self.ready_at is not None else first))
            latest = math.floor(min(last, end - self.fence_s))
            if math.isfinite(self.expires):
                latest = min(latest, math.ceil(self.expires) - 1)
            if earliest <= latest:
                yield earliest, latest


@dataclass(frozen=True)
class ItemRow:
    number: int | str
    plans: tuple[Plan, ...] = ()
    note: str = ""
    unresolved_until: float | None = None
    display: bool = True
    recorded_arm: tuple[float, float | None] | None = None


@dataclass(frozen=True)
class Gap:
    start: float
    end: float
    candidates: tuple[tuple[Plan, float, float], ...]
    unresolved: bool


def _instant(day, clock):
    return datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=PACIFIC).timestamp()


def _dated_clock(anchor, clock, weekday):
    return _instant(anchor - timedelta(days=(anchor.weekday() - WEEKDAYS.index(weekday.title())) % 7), clock)


def _format(epoch):
    return "UNKNOWN" if epoch is None else datetime.fromtimestamp(epoch, PACIFIC).isoformat(timespec="seconds")


def filler_latest_start(band: float, fence_s: int) -> float:
    return band - fence_s


def filler_fits(start: float, band: float, fence_s: int) -> bool:
    return start <= filler_latest_start(band, fence_s)


def _epoch(text):
    epoch = runstate.parse_time(text) if isinstance(text, str) else None
    if epoch is None:
        raise ValueError("expected an ISO 8601 time with an offset")
    return epoch


def _schedule(number, block, issued, expiry, now):
    data = json.loads(block)
    keys = {"windows", "fence_s", "ready_at", "prerequisites", "priority"}
    if not isinstance(data, dict) or set(data) != keys:
        raise ValueError(f"item {number}: schedule needs {', '.join(sorted(keys))}")
    if any(type(data[key]) is not int or data[key] <= 0 for key in ("fence_s", "priority")):
        raise ValueError(f"item {number}: fence_s and priority must be positive integers")
    if not isinstance(data["prerequisites"], str) or not data["prerequisites"].strip():
        raise ValueError(f"item {number}: public prerequisites or proof required")
    if not isinstance(data["windows"], list) or not data["windows"]:
        raise ValueError(f"item {number}: at least one window required")
    windows = []
    for pair in data["windows"]:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError(f"item {number}: each window needs first T0 and last arm")
        first, last = map(_epoch, pair)
        if first > last:
            raise ValueError(f"item {number}: window ends before it opens")
        windows.append((max(first, issued), last))
    ready = _epoch(data["ready_at"]) if data["ready_at"] is not None else None
    proof = data["prerequisites"]
    if ready is not None and ready > now:
        ready, proof = None, f"clearance is after the snapshot clock ({proof})"
    return Plan(number, "arm", tuple(sorted(windows)), data["fence_s"],
                ready, proof, data["priority"], expiry)


def _pointer_arm(number, pointer, issued, expiry):
    """Bind a stated local window and full fence to this pointer's date."""
    expected = pointer.get("next_observable", "")
    if not ARM_OBSERVABLE.search(expected):
        return ItemRow(number, note="UNKNOWN: explicit arm window, fence or prerequisite proof missing")
    deadline = runstate.parse_time(pointer.get("deadline"))
    opening = re.search(rf"\bt0 (from|after three quiet minutes from) {LOCAL_TIME}", expected, re.I)
    closing = re.search(rf"\b(?:arm(?:ed)? by|t0 no later than) {LOCAL_TIME}", expected, re.I)
    last = None
    if deadline is not None and closing is None:
        # A pointer can use its deadline for launch *only* when the refusal
        # text identifies that exact cutoff. Result/Check deadlines differ.
        wait = re.search(rf"\bnot quiet by {LOCAL_TIME}", pointer.get("on_early_or_refused", ""), re.I)
        local = datetime.fromtimestamp(deadline, PACIFIC)
        if wait and _dated_clock(local.date(), wait[1], wait[2]) == deadline:
            closing = wait
        elif re.search(rf"\barm(?:ed)? by {re.escape(local.time().isoformat())}\b", expected, re.I):
            last = deadline
    duration = re.search(rf"\bfence (?:t0\s*\+\s*)?({NUMBER}) s\b", expected, re.I)
    if deadline is None or (closing is None and last is None) or duration is None:
        return ItemRow(number, note="UNKNOWN: expected arm has no proven window or full fence",
                       unresolved_until=math.inf)

    if closing:
        anchor = datetime.fromtimestamp(deadline, PACIFIC).date()
        last = _dated_clock(anchor, closing[1], closing[2])
    last_day = datetime.fromtimestamp(last, PACIFIC).date()
    first = issued
    if opening:
        first = _dated_clock(last_day, opening[2], opening[3])
    fence_s = int(duration[1].replace(",", ""))
    if not issued <= last <= deadline or first > last or fence_s <= 0:
        return ItemRow(number, note="UNKNOWN: inconsistent public arm window or fence", unresolved_until=math.inf)
    arm = Plan(number, "arm", ((max(issued, first), last),), fence_s, None,
               "public arm prerequisites and Check pending", 1, expiry,
               conditional_t0=bool(opening and opening[1].lower() == "from"))
    return ItemRow(number, (arm,))


def _s1_day_windows(followups):
    overrides = {}
    for heading, pointer in followups:
        deadline = runstate.parse_time(pointer.get("deadline"))
        if deadline is None:
            continue
        next_event = pointer.get("next_observable", "")
        day = datetime.fromtimestamp(deadline, PACIFIC).date()
        specific_band = re.search(rf"\bS1 at the {LOCAL_TIME} band \(arm by ({CLOCK})\)", next_event)
        if specific_band:
            opening = _dated_clock(day, specific_band[1], specific_band[2])
            date = datetime.fromtimestamp(opening, PACIFIC).date()
            overrides[date] = ((opening, _instant(date, specific_band[3])),)
        elif "S1's first legal morning T0" in next_event and re.search(r"\bamends item \d+'s S1 plan\b", heading):
            overrides.pop(day, None)
    return overrides


def _n1_item(number, text, pointer, expiry, *, followups):
    """The explicit A3 schedule in public item 769, with its named conditions."""
    deadline = runstate.parse_time(pointer.get("deadline"))
    if deadline is None:
        return (), ()
    sunday = datetime.fromtimestamp(deadline, PACIFIC).date()
    monday = sunday + timedelta(days=1)
    first = re.search(rf"T0 from ({CLOCK}) Sun.*?worst close T0\+{NUMBER} s, fence T0\+({NUMBER}) s",
                      pointer.get("next_observable", ""))
    fallback = re.search(rf"^\s*- \*\*Fallback\.\*\*.*?T0 from ({CLOCK}) Mon, arm by \*\*({CLOCK})\*\*",
                         text, re.M)
    full = re.search(rf"worst close T0\+{NUMBER} s, fence T0\+({NUMBER}) s\), then its Check record",
                     pointer.get("next_observable", ""))
    afternoon = re.search(rf"\| S1 to S4, afternoon band \| T0 from ({CLOCK}), arm by \*\*({CLOCK})\*\*", text)
    smoke_afternoon = re.search(rf"\| S0, afternoon band \| T0 from ({CLOCK}), arm by \*\*({CLOCK})\*\*", text)
    queue = re.search(r"queue expires `([^\x60]+)`", text)
    filler = re.search(rf"pin-A three-leg filler's fence is ({NUMBER}) s", text)
    if not all((first, fallback, full, afternoon, queue, filler)):
        return (), ()
    queue_expires = min(expiry, _epoch(queue[1]))
    morning = (_instant(monday, fallback[1]), _instant(monday, fallback[2]))
    smoke_bands = [(_instant(sunday, first[1]), deadline), morning]
    continued = any(re.search(r"\bnext legal S0 band\b", followup.get("on_early_or_refused", ""), re.I)
                    for _, followup in followups)
    s1_overrides = _s1_day_windows(followups)
    bands = []
    day = monday
    while _instant(day, "00:00:00") < queue_expires:
        day_morning = (_instant(day, fallback[1]), _instant(day, fallback[2]))
        day_afternoon = (_instant(day, afternoon[1]), _instant(day, afternoon[2]))
        bands.extend(s1_overrides.get(day, (day_morning, day_afternoon)))
        if continued and smoke_afternoon:
            if day > monday:
                smoke_bands.append(day_morning)
            smoke_bands.append((_instant(day, smoke_afternoon[1]), _instant(day, smoke_afternoon[2])))
        day += timedelta(days=1)
    smoke = Plan(number, "N1 S0", tuple(smoke_bands), int(first[2].replace(",", "")), None,
                 "filler Check or recorded bypass; missed prior arm for a fallback; fresh Preflight and census",
                 1, queue_expires, conditional_t0=True)
    counted = Plan(number, "N1 S1", tuple(bands), int(full[1].replace(",", "")), None,
                   "S0_GO, S0 Check, FREEZE_OK and fresh Preflight and census", 1, queue_expires)
    fence = int(filler[1].replace(",", ""))
    bounds = tuple((opening, filler_latest_start(opening, fence)) for opening in
                   (_instant(sunday, first[1]), morning[0], _instant(monday, afternoon[1])))
    return (smoke, counted), bounds


def _visible_items(text):
    """Group canonical visible prose, pointers and explicit schedules by heading."""
    lines = text.splitlines()
    items = {}
    number = None
    for entry in run_state_items._scan(text):
        if entry.kind == "heading":
            heading = gen_current.HEADING.match(entry.text)
            number = int(heading[1]) if not heading[2] else heading[1] + heading[2]
            items[number] = (entry.text, {}, [], [])
        elif number is not None:
            _, pointer, prose, schedules = items[number]
            if entry.kind == "pointer":
                pointer.update(runstate.parse_pointer_body(list(entry.content)))
            if entry.kind == "prose":
                if entry.text == gen_state.RS_BEGIN:
                    number = None
                    continue
                prose.append(entry.text)
                if entry.text == "```schedule":
                    stop = next((i for i in range(entry.number, len(lines)) if lines[i] == "```"), None)
                    if stop is None:
                        raise ValueError(f"item {number}: unclosed schedule")
                    schedules.append("\n".join(lines[entry.number:stop]))
    return items


def _stop_source(text):
    visible = "\n".join(entry.text for entry in run_state_items._scan(text)
                        if entry.kind in ("prose", "blank"))
    sections = re.findall(r"^## ACTIVE_STOP_CARD[ \t]*\n(.*?)(?=^## |\Z)", visible, re.M | re.S)
    for section in sections:
        statuses = re.findall(r"^Status:[ \t]*(.+)$", section, re.M)
        for status in statuses:
            if not re.match(r"^NONE(?:[ \t]+—|[ \t]*$)", status):
                return status
        if len(statuses) != 1 or "Normal lane selection is SUSPENDED" in section:
            return "RUN_STATE.md generated stop-card intake"
    if not sections and gen_state.RS_BEGIN in visible.splitlines():
        return "RUN_STATE.md generated intake has no stop-card status"
    return None


def _item_key(label):
    number = str(label).rstrip("abcdefghijklmnopqrstuvwxyz")
    return int(number), str(label)[len(number):]


def _public_close(clauses, item, plan_id):
    # Bind terminal wording to the exact plan/item. Awaiting a Check, a
    # different plan on the same line, and an unrelated CLOSED are no proof.
    names = [rf"item {re.escape(str(item))}"]
    if plan_id:
        names.append(re.escape(plan_id))
    reference = rf"(?<![\w-])(?:{'|'.join(names)})(?![\w-])"
    before = rf"{reference}`?(?:['’]s)?[ \t]+(?:(?:is|was)[ \t]+)?{CHECK_CLOSE}\b"
    after = rf"\b{CHECK_CLOSE}[ \t]*[:—][ \t]*`?(?:night-results/)?{reference}"
    return any(re.search(before, clause, re.I) or re.search(after, clause, re.I) for clause in clauses)


def _close_records(visible, headers):
    checks = []
    for number, (heading, _, prose, _) in visible.items():
        heading = runstate.heading_text(heading.split("**", 1)[1])
        owner = headers.get(number, {}).get("owner", runstate.author_of(heading))
        if owner in ("magistrate", "lead"):
            clauses = [clause for line in (heading, *prose) if not line.lstrip().startswith(">")
                       for clause in line.split(";")
                       if re.search(CHECK_CLOSE, clause, re.I) and not UNPROVEN_CLOSE.search(clause)]
            if clauses:
                checks.append((_item_key(number), clauses))
    return checks


def _closed_by_record(checks, number, plan_id):
    arm_key = _item_key(number)
    return any(key > arm_key and _public_close(clauses, number, plan_id) for key, clauses in checks)


def _pointer_arms(visible, checks, headers):
    typed_closes = {change["item"] for header in headers.values() for change in header["sets"]
                    if change["status"] == "CLOSED"}
    for number, (_, pointer, _, _) in visible.items():
        if "armed" not in pointer or number in typed_closes:
            continue
        if _closed_by_record(checks, number, pointer["armed"]):
            continue
        yield ItemRow(number, display=False, recorded_arm=(_epoch(pointer["t0"]), _epoch(pointer["latest_end"])))


def read_items(text, current, now):
    parsed = run_state_items.parse(text)
    headers = {item.number: item.header for item in parsed.items}
    if any(header["issued_epoch_s"] > now for header in headers.values()):
        raise ValueError("RUN_STATE contains items issued after --as-of; supply the public revision in force at that time")
    visible = _visible_items(text)
    checks = _close_records(visible, headers)
    # CURRENT projects the final status. Read the timestamp of that status
    # from the validated typed transition, independently of its pointer arm.
    arm_times = {change["item"]: change["at_epoch_s"] for setter in sorted(headers)
                 for change in headers[setter]["sets"] if change["status"] == "ARMED"}
    followups = []
    for record in reversed(current["open_items"]):
        if record["status"] != "ISSUED" or record["item"] <= 769:
            continue
        if record["expires_epoch_s"] is not None and now >= record["expires_epoch_s"]:
            continue
        heading, pointer, _, _ = visible[record["item"]]
        if re.search(r"\bitem 769\b", " ".join((heading, *pointer.values())), re.I):
            followups.append((heading, pointer))
    completed = set()
    for number, (heading, _, _, _) in visible.items():
        if number in headers:
            if match := re.search(r"\bitem (\d+) A02 chain fill done\b", heading):
                completed.add(int(match[1]))

    rows, filler_bounds = [], []
    for entry in current["open_items"]:
        number = entry["item"]
        expiry = entry["expires_epoch_s"]
        if entry["status"] not in ("ISSUED", "ARMED"):
            continue
        unlimited = math.inf if expiry is None else expiry
        heading, pointer, prose, schedules = visible[number]
        body = "\n".join(prose)
        if number in completed:
            rows.append(ItemRow(number, note="COMPLETE in a later public Check"))
        elif "A record item with no MBP action." in pointer.get("on_early_or_refused", ""):
            rows.append(ItemRow(number, note="NO MBP ACTION"))
        elif schedules:
            plans = tuple(_schedule(number, block, headers[number]["issued_epoch_s"], unlimited, now) for block in schedules)
            rows.append(ItemRow(number, plans))
        elif number == 769 and "N1 edge v1 re-issued under amendment A3" in heading:
            plans, bounds = _n1_item(number, body, pointer, unlimited, followups=followups)
            rows.append(ItemRow(number, plans, "UNKNOWN: N1 bands or fence missing" if not plans else "",
                                unlimited if not plans else None))
            filler_bounds.extend(bounds)
        elif number in (770, 771) and "item 769" in " ".join(pointer.values()):
            rows.append(ItemRow(number, note="UNKNOWN: follow-up to item 769; separate prerequisite proof absent"))
        else:
            rows.append(_pointer_arm(number, pointer, headers[number]["issued_epoch_s"], unlimited))
        if (entry["status"] == "ARMED" or len(rows[-1].plans) == 1) and _closed_by_record(checks, number, pointer.get("armed")):
            rows[-1] = ItemRow(number, note="COMPLETE in a later public Check")
            continue
        if entry["status"] == "ARMED":
            started = arm_times[number]
            duration = max((plan.fence_s for plan in rows[-1].plans), default=None)
            rows[-1] = ItemRow(number, display=False,
                               recorded_arm=(started, started + duration if duration is not None else None))
    kept = []
    for row in rows:
        expiry = headers[row.number]["expires_epoch_s"]
        if row.recorded_arm is not None or expiry is None or now < expiry:
            kept.append(row)
        elif (row.unresolved_until or 0) > now or any(
                last + plan.fence_s > now for plan in row.plans for _, last in plan.slots(-math.inf)):
            kept.append(replace(row, display=False))
    pointer_arms = list(_pointer_arms(visible, checks, headers))
    # Keep the longer known fence when both public formats describe the same
    # arm. A typed status by itself contributes no competing unknown bound.
    declared = {(row.number, row.recorded_arm[0]): row.recorded_arm[1] for row in pointer_arms}
    for idx, row in enumerate(kept):
        if row.recorded_arm is None:
            continue
        t0, end = row.recorded_arm
        if same := declared.get((row.number, t0)):
            kept[idx] = replace(row, recorded_arm=(t0, max(end or same, same)))
            pointer_arms = [arm for arm in pointer_arms if (arm.number, arm.recorded_arm[0]) != (row.number, t0)]
    return kept + pointer_arms, filler_bounds


def gaps(rows, armed, start, end):
    plans = [plan for row in rows for plan in row.plans]
    blocked = [(start, min(end, row.unresolved_until)) for row in rows if row.unresolved_until is not None]
    for plan in plans:
        # Every eligible start before the snapshot remains a possible arm.
        # A future alternative cannot release an earlier window's fence.
        for first, last in plan.slots(-math.inf):
            if plan.ready_at is None or first < start:
                blocked.append((max(start, first), min(end, last + plan.fence_s)))
    recorded = [row.recorded_arm for row in rows if row.recorded_arm is not None]
    if armed:
        recorded.append((armed["t0_epoch_s"], armed["latest_end_epoch_s"]))
    reserved = report.clip([(t0, fence) for t0, fence in recorded if fence is not None], start, end)
    # An open recorded arm still needs a public Check when its fence ends.
    blocked.extend((max(start, fence if fence is not None else t0), end) for t0, fence in recorded)

    blocked = report.merge_intervals(blocked)
    cuts = sorted({start, end} | {time for lo, hi in (*blocked, *reserved) if lo < hi for time in (lo, hi)})
    for left, right in zip(cuts, cuts[1:]):
        if any(lo <= left < hi for lo, hi in reserved):
            continue
        unresolved = any(lo <= left < hi for lo, hi in blocked)
        candidates = []
        if not unresolved:
            for plan in plans:
                if plan.ready_at is None:
                    continue
                higher = [first for other in plans if other.ready_at is not None and other.priority < plan.priority
                          for first, _ in other.slots(left, right)]
                cutoff = min([right, *higher])
                candidates.extend((plan, first, last) for first, last in plan.slots(left, cutoff))
        yield Gap(left, right, tuple(sorted(candidates, key=lambda row: (row[1], row[0].priority, row[0].item))),
                  unresolved)


def render(text, current, now):
    if json.loads(gen_current.render(text)) != current:
        raise ValueError("CURRENT.json does not match this RUN_STATE snapshot")
    if source := _stop_source(text):
        return f"HELD — {source}\nNo gaps offered while the public intake is held."
    rows, bounds = read_items(text, current, now)
    end = now + 7 * DAY_S
    arm_starts = [row.recorded_arm[0] for row in rows if row.recorded_arm is not None]
    conditional_cutoff = min(arm_starts, default=math.inf)
    plan_end = max((last + plan.fence_s for row in rows for plan in row.plans for _, last in plan.windows), default=end)
    available = list(gaps(rows, None, now, max(end, plan_end)))
    candidates = {}
    for gap in available:
        for plan, first, last in gap.candidates:
            candidates.setdefault(plan, []).append((first, last))
    lines = ["Advisory only. Public schedule and declared fences; host state is unverified.", "",
             f"As of {_format(now)} through {_format(end)}", ""]
    for row in rows:
        if row.recorded_arm is not None:
            started, fence = row.recorded_arm
            lines.append(f"Item {row.number} ARMED at {_format(started)} | Worst-case fence end {_format(fence)} | Check outstanding")
    lines += ["", "Item | Earliest T0 | Worst-case fence end | Basis"]
    for row in rows:
        if not row.display:
            continue
        if not row.plans:
            lines.append(f"{row.number} | UNKNOWN | UNKNOWN | {row.note}")
        for plan in row.plans:
            if plan.ready_at is not None:
                slots = candidates.get(plan, ())
                fence_slots = slots[:1]
            else:
                # Conditional timing can come from the item itself, subject
                # to the same declared armed start and unresolved Check.
                slots = tuple(plan.slots(now, conditional_cutoff))
                fence_slots = slots[:1] or tuple(plan.slots(-math.inf))[-1:]
            earliest = slots[0][0] if slots and (plan.ready_at is not None or plan.conditional_t0) else None
            latest_fence = max((latest for _, latest in fence_slots), default=None)
            if latest_fence is not None:
                latest_fence += plan.fence_s
            basis = ("conditional: " if plan.ready_at is None else "") + plan.prerequisites
            if not slots:
                basis = "UNKNOWN: no future start fits the available gaps"
            lines.append(f"{plan.item} {plan.name} | {_format(earliest)} | {_format(latest_fence)} | {basis}")
    if bounds:
        lines += ["", "Item 769 filler bounds (full fence may end exactly at band opening)"]
        lines.extend(f"{_format(band)} band: start by {_format(latest)}" for band, latest in bounds if band >= now)

    lines += ["", "Projected unarmed gaps (candidate start times inclusive)"]
    for gap in available:
        if gap.start >= end:
            break
        label = "UNRESOLVED" if gap.unresolved else "NO PROVEN CANDIDATE"
        options = [(plan, first, min(last, math.floor(end - plan.fence_s)))
                   for plan, first, last in gap.candidates if first + plan.fence_s <= end]
        if options:
            label = "; ".join(f"{plan.item} {plan.name} {_format(first)} to {_format(last)}"
                              for plan, first, last in options)
        lines.append(f"{_format(gap.start)} to {_format(min(gap.end, end))} | {label}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--revision", default="origin/main", help="locally available public revision")
    parser.add_argument("--as-of", help="ISO 8601 time with an offset (default now)")
    args = parser.parse_args(argv)
    try:
        now = _epoch(args.as_of) if args.as_of else time.time()
        sha = subprocess.check_output(["git", "rev-parse", "--verify", "--end-of-options", args.revision + "^{commit}"],
                                      cwd=ROOT, text=True, timeout=30).strip()
        text, current = (subprocess.check_output(["git", "show", f"{sha}:{path}"], cwd=ROOT, text=True, timeout=30)
                         for path in ("RUN_STATE.md", "docs/process/CURRENT.json"))
        print(render(text, json.loads(current), now))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
