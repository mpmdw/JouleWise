#!/usr/bin/env python3
"""Print a lead-review packet from one JSON object on stdin.

Use `issue` from a Git worktree. The stdout JSON supplies the heading, pointer
text, body, owner, and supersedes arguments for run_state_add.py. Each digest
entry names a source path and SHA-256, and may override the default Git commit
in `pin`. The renderer reads committed blobs and changes no repository state.

Use `replay-754` with {"runtime_sha256": "..."} for the historical transcription
check. That preview is marked historical and grants no authority.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, time
from hashlib import sha256
import json
import os
from pathlib import PurePosixPath
import re
import subprocess
import sys
from zoneinfo import ZoneInfo

if __package__:
    from . import bytes_oos_common, gen_current, run_state_items
else:
    import bytes_oos_common
    import gen_current
    import run_state_items


SHA256 = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
N1 = "n1-edge-v1"
BYTES = "bytes-oos"
SPANS = {N1: re.compile(r"n1-edge-(?:smoke|s[1-4])"),
         BYTES: re.compile(r"bytes-s(?:10|11|12)-p[12]")}
ISSUE_FIELDS = {
    "campaign", "span", "pin", "digests", "band", "kind", "action",
    "predecessor_item", "continue_predicates", "refusal_keys", "pointer",
}
N1_KIT_DIR = r"(?:kits-a/|tmp/a3/reissue-[0-9a-f]{8}-r[1-9][0-9]*/kits-a/)?"
SOURCE_PATHS = {
    N1: {
        "inputs": "n1-edge-inputs.json",
        "kit_builder": "scripts/n1_edge_kit.py",
        "launcher": "scripts/cadence_legs_runner.py",
    },
    BYTES: {
        "kit_builder": "scripts/bytes_oos_kit.py",
        "order_checker": "scripts/bytes_oos_order.py",
    },
}
BANDS = {
    N1: {"morning": "the 02:35 morning band", "afternoon": "the 13:15 afternoon band"},
    BYTES: {"n1_safe_gap": "the first eligible unarmed gap"},
}
# Operational arm bounds from RUN_STATE item 769, in the measurement host's time zone.
N1_ARM_BANDS = {
    "morning": (time(2, 35), time(10, 40)),
    "afternoon": (time(13, 15), time(13, 47, 10)),
}
PREDICATES = {
    "predecessor_checked": "The predecessor's Check records a clean close and its fence has ended.",
    "predecessor_go": "The predecessor has a recorded GO.",
    "freeze_ok": "The freeze check printed `FREEZE_OK`.",
    "freeze_before_t0": "T0 is after the freeze check's `PRE_CENSUS_AT`.",
    "queue_date": "The queue permits the span on this date.",
    "no_newer_hold": "No newer lead item holds N1.",
    "pack_order": "The next pack follows the committed pack order, with pass 1 before pass 2.",
    "n1_gap": "The full BYTES fence, including desk work, ends at least 60 minutes before "
              "the earliest lawful T0 of any issued N1 span. An N1 span held for the lead "
              "after NO-GO or N1_STOP reserves no gap.",
}
N1_COUNTED = {"predecessor_go", "freeze_ok", "freeze_before_t0", "queue_date", "no_newer_hold"}
REFUSALS = {
    "digest_mismatch": "Hold and relay the digest mismatch to the lead.",
    "predecessor_not_ready": "Hold until the required predecessor Check and disposition are recorded.",
    "band_missed": "Hold until the next lawful band is confirmed.",
    "n1_stop": "Relay the exact N1 stop and return code. Hold N1 for the lead's disposition.",
    "preflight_unspent": "For an unspent stop authorized for retry, repeat Preflight, census and Arm "
                         "inside a lawful band.",
    "pack_refused": "Relay the BYTES refusal and return code. Preserve the attempt for the lead.",
}
HISTORICAL_COMMIT = "755f2cac99409eea6bf2a754e404c960bebc4a48"
HISTORICAL_SHA256 = "695480089b8a9b45a89038bb758a46e53a76cc21803fa2600456a4643248962c"


def _object(value, field, required, optional=()):
    if not isinstance(value, dict) or not required <= value.keys() or value.keys() - required - set(optional):
        raise ValueError(f"{field} has missing or unrecognized fields")


def _match(value, pattern, field):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f"invalid {field}")
    return value


def _choice(value, choices, field):
    if not isinstance(value, str) or value not in choices:
        raise ValueError(f"invalid {field}")
    return value


def _names(value, field, choices):
    if not isinstance(value, list):
        raise ValueError(f"{field} must be an array")
    names = [_choice(name, choices, field) for name in value]
    if len(names) != len(set(names)):
        raise ValueError(f"{field} must contain unique names")
    return names


def _git(*args):
    result = subprocess.run(
        ["git", "--no-replace-objects", *args], capture_output=True,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    )
    if result.returncode:
        raise ValueError("Git could not read the named commit or source")
    return result.stdout


def _commit(value):
    commit = _match(value, COMMIT, "full Git commit ID")
    resolved = _git("rev-parse", "--verify", "--end-of-options", f"{commit}^{{commit}}")
    if resolved != commit.encode("ascii") + b"\n":
        raise ValueError("pin or source commit must be the exact full Git commit ID")
    return commit


def _blob(commit, path):
    entry = _git("ls-tree", "-z", "--full-tree", commit, "--", path)
    metadata, _, name = entry.partition(b"\t")
    parts = metadata.split()
    if name != path.encode() + b"\0" or len(parts) != 3 or parts[:2] not in (
        [b"100644", b"blob"], [b"100755", b"blob"],
    ):
        raise ValueError(f"missing regular Git source at {commit}:{path}")
    return _git("cat-file", "blob", parts[2].decode("ascii"))


def _sources(campaign, span):
    sources = {role: re.escape(path) for role, path in SOURCE_PATHS[campaign].items()}
    if campaign == N1:
        sources.update(
            kit=rf"{N1_KIT_DIR}{span}-[0-9a-f]{{64}}\.json",
            queue=rf"{N1_KIT_DIR}queue-[0-9a-f]{{64}}\.json",
            kit_index=rf"(?:tmp/a3/reissue-[0-9a-f]{{8}}-r[1-9][0-9]*/)?kits-a\.index\.json",
        )
        return sources, {"kit", "queue", "kit_index"}
    sources["pack_plan"] = rf"configs/campaigns/{span}/plan_tree\.json"
    return sources, {"pack_plan"}


def _verified_digests(digests, campaign, span, pin):
    sources, required = _sources(campaign, span)
    _object(digests, "digests", required, sources)
    # Validate every field and path before opening any source blob.
    validated = []
    for role, entry in sorted(digests.items()):
        _object(entry, "digest entry", {"path", "sha256"}, {"commit"})
        path = _match(entry["path"], re.compile(sources[role]), f"allowlisted path for {role}")
        digest = _match(entry["sha256"], SHA256, f"full SHA-256 for {role}")
        if role in {"kit", "queue"} and not path.endswith(f"-{digest}.json"):
            raise ValueError(f"{role} filename SHA-256 differs from the supplied digest")
        commit = _match(entry.get("commit", pin), COMMIT, "full Git source commit ID")
        validated.append((role, path, digest, commit))

    verified = []
    queue = None
    for role, path, digest, commit in validated:
        # The source override can locate a staged artifact. Code and manifests
        # also have to match the tree that will execute the instruction.
        commits = (commit, pin) if role in SOURCE_PATHS[campaign] else (commit,)
        for source_commit in dict.fromkeys(commits):
            raw = _blob(_commit(source_commit), path)
            if sha256(raw).hexdigest() != digest:
                raise ValueError(f"SHA-256 mismatch for {role} at {source_commit}:{path}")
        if role == "queue":
            queue = raw
        verified.append(f"- `{commit}:{path}` — `{digest}`")
    return verified, queue


def _deadline(packet, kind):
    pointer = packet["pointer"]
    _object(pointer, "pointer", {"wait"}, {"deadline"})
    _choice(pointer["wait"], {"none"}, "pointer wait")
    if ("arm_by" in packet) != ("deadline" in pointer):
        raise ValueError("arm_by and pointer deadline must be supplied together")
    if "arm_by" not in packet:
        if kind != "capture_free":
            raise ValueError("arm instructions require arm_by and pointer deadline")
        return None
    arm_by = _match(packet["arm_by"], gen_current.ISO_TIME, "arm_by")
    deadline = _match(pointer["deadline"], gen_current.ISO_TIME, "pointer deadline")
    if gen_current._epoch(arm_by, "arm_by", 1) != gen_current._epoch(deadline, "deadline", 1):
        raise ValueError("pointer deadline differs from arm_by")
    return arm_by


def _n1_queue_span(queue, span, kit):
    doc = json.loads(queue, object_pairs_hook=run_state_items._json_object,
                     parse_constant=run_state_items._bad_constant)
    spans = doc.get("spans") if isinstance(doc, dict) else None
    if not isinstance(spans, list):
        raise ValueError("verified N1 queue must contain a spans list")
    rows = [row for row in spans if isinstance(row, dict) and row.get("span_id") == span]
    if len(rows) != 1:
        raise ValueError(f"verified N1 queue must name exactly one row for {span}")
    expected = {"path": PurePosixPath(kit["path"]).name, "sha256": kit["sha256"]}
    if rows[0].get("kit") != expected:
        raise ValueError(f"verified N1 queue kit differs from the verified kit for {span}")
    return rows[0], doc.get("expires_at")


def _check_n1_deadline(row, expires_at, band, arm_by):
    span = row["span_id"]
    local = datetime.fromisoformat(arm_by).astimezone(ZoneInfo("America/Los_Angeles"))
    earliest, latest = N1_ARM_BANDS[band]
    if band == "afternoon" and span == "n1-edge-smoke":
        latest = time(22, 37, 10)
    if not earliest <= local.time() <= latest:
        raise ValueError(f"arm_by is outside the N1 {band} band for {span}")

    not_before = _match(row.get("not_before"), gen_current.DATE, f"verified N1 queue earliest date for {span}")
    if local.date() < date.fromisoformat(not_before):
        raise ValueError(f"arm_by is earlier than the queue date for {span}")
    expiry = _match(expires_at, gen_current.ISO_TIME, "verified N1 queue expires_at")
    if gen_current._epoch(arm_by, "arm_by", 1) > gen_current._epoch(expiry, "queue expires_at", 1):
        raise ValueError(f"arm_by is after the verified N1 queue expiry for {span}")


def _supersession(packet, action):
    supersedes = packet.get("supersedes", [])
    if not isinstance(supersedes, list):
        raise ValueError("supersedes must be an array of item numbers")
    for number in supersedes:
        _match(number, run_state_items.REFERENCE, "superseded item number")
    if len(supersedes) != len(set(supersedes)):
        raise ValueError("supersedes must name unique items")
    if action == "reissue" and not supersedes:
        raise ValueError("a re-issue must name a superseded item")
    if action == "issue" and supersedes:
        raise ValueError("supersedes requires action reissue")
    return supersedes


def _continue(packet, campaign, span, kind):
    names = _names(packet["continue_predicates"], "continue predicate", PREDICATES)
    required = {"predecessor_checked"}
    if kind == "arm" and campaign == N1:
        required |= {"no_newer_hold"} if span == "n1-edge-smoke" else N1_COUNTED
    if kind == "arm" and campaign == BYTES:
        required |= {"pack_order", "n1_gap"}
    if missing := required - set(names):
        raise ValueError("missing continue predicates " + ", ".join(sorted(missing)))
    return [PREDICATES[name] for name in names]


def _packet(heading, body, next_observable, refusal, supersedes, deadline=None):
    fields = ["owner: magistrate", "wait: none"]
    if deadline is not None:
        fields.append(f"deadline: {deadline}")
    fields.extend([f"on_early_or_refused: {refusal}", f"next_observable: {next_observable}"])
    pointer = "\n".join(fields)
    gen_current.render(f"1. **{heading}**\n\n```pointer\n{pointer}\n```\n")
    return dict(heading=heading, pointer=pointer, body="\n".join(body) + "\n",
                owner="magistrate", supersedes=supersedes)


def render_issue(packet):
    _object(packet, "packet", ISSUE_FIELDS, {"arm_by", "supersedes"})
    campaign = _choice(packet["campaign"], SPANS, "campaign")
    span = _match(packet["span"], SPANS[campaign], "span")
    kind = _choice(packet["kind"], {"arm", "capture_free"}, "packet kind")
    action = _choice(packet["action"], {"issue", "reissue"}, "packet action")
    predecessor = _match(packet["predecessor_item"], run_state_items.REFERENCE, "predecessor item")
    supersedes = _supersession(packet, action)
    arm_by = _deadline(packet, kind)
    band_key = _choice(packet["band"], BANDS[campaign], "band")
    band = BANDS[campaign][band_key]
    conditions = _continue(packet, campaign, span, kind)
    allowed_refusals = {"digest_mismatch", "predecessor_not_ready", "band_missed"}
    if campaign == N1:
        allowed_refusals.add("n1_stop")
        if kind == "arm":
            allowed_refusals.add("preflight_unspent")
    else:
        allowed_refusals.add("pack_refused")
    refusal_keys = _names(packet["refusal_keys"], "refusal key", allowed_refusals)
    if not refusal_keys:
        raise ValueError("refusal_keys must name at least one refusal")
    pin = _commit(packet["pin"])
    digests, queue = _verified_digests(packet["digests"], campaign, span, pin)
    if campaign == N1:
        row, expires_at = _n1_queue_span(queue, span, packet["digests"]["kit"])
        if kind == "arm":
            _check_n1_deadline(row, expires_at, band_key, arm_by)
    elif kind == "arm" and datetime.fromisoformat(arm_by) >= datetime.fromisoformat(bytes_oos_common.END_T0_BEFORE):
        raise ValueError("arm_by must precede the exclusive BYTES T0 cutoff")

    verb = "re-issued" if supersedes else "issued"
    heading = f"Lead — {campaign} {span} {verb} conditionally for {band} after item {predecessor}"
    body = [f"Use {band} after item {predecessor}'s Check.", f"Execution pin `{pin}`."]
    if supersedes:
        body.append("Supersedes " + ", ".join(f"item {ref}" for ref in supersedes) + ".")
    if arm_by is not None:
        body.append(f"Arm by `{arm_by}`." if kind == "arm" else f"Deadline `{arm_by}`.")
    if kind == "capture_free":
        body.append("This hand-off is capture-free and authorizes no arm.")
        observable = f"The capture-free hand-off for {span}, after item {predecessor}'s Check."
    elif campaign == N1:
        attempt = f"cq-{span}-a1"
        body.append("Follow the lead-approved Preflight, freeze as required, census, Arm and Check "
                    f"procedure for `{attempt}`. Run Check after the fence ends.")
        observable = (f"`{attempt}.arm.txt` with ARMED_AT, LAUNCH_RC=0 and FENCE_PID, then "
                      f"`{attempt}.check.txt`, following item {predecessor}'s Check.")
    else:
        body.append("Follow the lead-approved BYTES pack procedure, including the exclusive Friday "
                    "16:00 T0 cutoff. Run Check after the fence ends.")
        observable = f"The `{span}` arm and Check records, following item {predecessor}'s Check."
    refusal = "Read the verdict first. Hold if a required condition is missing. " + " ".join(
        REFUSALS[key] for key in refusal_keys
    )
    body.extend(["", "**Continue only when all conditions hold**", *[f"- {line}" for line in conditions],
                 "", "**Verified SHA-256 digests**", *digests, "", f"**Refusals.** {refusal}"])
    return _packet(heading, body, observable, refusal, supersedes, arm_by)


def replay_754(packet):
    _object(packet, "item 754 replay", {"runtime_sha256"})
    digest = _match(packet["runtime_sha256"], SHA256, "full SHA-256 for before.runtime.txt")
    if digest != HISTORICAL_SHA256:
        raise ValueError("SHA-256 mismatch with item 753's runtime attestation")
    public_state = _blob(_commit(HISTORICAL_COMMIT), "RUN_STATE.md").decode("utf-8")
    item = re.search(r"^753\. \*\*.*?(?=^[1-9][0-9]*[a-z]?\. \*\*|\Z)",
                     public_state, re.MULTILINE | re.DOTALL)
    if item is None or f"`K/before.runtime.txt` hashes to `{digest}`" not in item[0]:
        raise ValueError("missing runtime attestation in the pinned public item 753")
    return _packet(
        "Historical replay of item 754 — BYTES OOS step 3 re-issued after item 753",
        ["This capture-free replay grants no authority to arm or run the item.",
         "The historical step followed the Check for kit 34 L001-L003 and superseded item 751.",
         f"Public item 753 at `{HISTORICAL_COMMIT}` attests to the SHA-256 "
         f"`{digest}` for `before.runtime.txt`."],
        "Item 754's STEP3_OK or REFUSED record following kit 34 L001-L003's Check.",
        "Read the verdict first. Relay the REFUSED line and return code to the lead.", ["751"],
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("issue", "replay-754"))
    args = parser.parse_args(argv)
    render = render_issue if args.mode == "issue" else replay_754
    try:
        packet = json.load(sys.stdin, object_pairs_hook=run_state_items._json_object,
                           parse_constant=run_state_items._bad_constant)
        rendered = render(packet)
    except (ValueError, OSError, RecursionError) as error:
        print(f"REFUSED {error}", file=sys.stderr)
        return 2
    print(json.dumps(rendered, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
