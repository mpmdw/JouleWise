#!/usr/bin/env python3
"""Where a look's ``PUBLIC.json`` stands on ``main``: published now, and in or out at that look's controlling
cutoff. RL-230 §3.4 (RLD:28695-28700), read by GitHub's activity log as RL-201 §5.1 reads its own date (RLD:24944).

Two questions, asked at two times, feed different steps.

1. **Is it published?** ``on-main`` runs right after the look publishes. It checks that the fetched ``main``, equal
   to ``ls-remote``'s tip, holds the look's ``PUBLIC.json`` with the published sha256. It says nothing about the
   cutoff. A15 and B22 wait for this notice only, so ctl can run and publish before the cutoff.
2. **Was it on ``main`` at the cutoff?** ``capture`` records GitHub's activity log and ``main``'s ref, closed by
   GitHub's own ``Date`` header. ``decide`` reads that capture once, after the look's controlling deadline. It feeds
   only B23 and the paper. The state of ``main`` at the deadline is the ``after`` of the last activity at or before
   the deadline; an activity stamped exactly at the deadline counts as before it. The look is IN when that commit's
   tree holds the look's path with the published bytes, and OUT when the path is absent there. First presence does
   not decide. A file pushed before the deadline and removed by it is OUT.

``decide`` gives NO DECISION, and the line goes to the chair, unless all of these hold:

- **The capture was taken after the deadline.** GitHub's ``Date`` on the ref read that closes the capture is later
  than the deadline, and so is this host's clock. A snapshot from before the deadline decides nothing.
- **The log is not behind the ref.** The capture's tip is the newest activity's ``after``. Since the ref is read
  after the log, a push between the two reads shows as a mismatch.
- **The log connects.** In (timestamp, id) order, every entry's ``before`` is the previous entry's ``after``.
  Ids and ``after`` commits are unique. Every entry is for ``refs/heads/main``, of type ``push``, ``pr_merge`` or
  ``merge_queue_merge``. A force push, a deletion or an unknown type decides nothing. At least one entry is at or
  before the deadline, and the last two there do not share a timestamp.
- **The first-parent history is consistent.** The deadline commit, then the ``after`` of every later activity in
  order, lie on the first-parent chain of the capture's tip, ending at the tip.
- **Every lookup is clean.** Git answers every query. An error is never read as absence.
- **The look's own path, and the publication's own bytes.** The path is fixed per look below, after the precedent
  of ``public/lm-interim-01/PUBLIC.json``. ``--published-in`` names the commit of the ``on-main`` notice, and that
  commit must hold exactly the given sha256. A look with no publication digest (withheld, spent or never published)
  is decided with ``--absent``: absent at the deadline is OUT, and anything at the path is NO DECISION.

    python3 -I -B cutoff_state.py on-main --look LOOK --sha256 HEX --tip LS_REMOTE_TIP --repo CHECKOUT
    python3 -I -B cutoff_state.py capture --out CAPTURE.json
    python3 -I -B cutoff_state.py decide --look LOOK --deadline 2026-12-15T07:59:59Z --capture CAPTURE.json \\
        --repo CHECKOUT (--sha256 HEX --published-in COMMIT | --absent)

Fetch ``main`` before ``on-main`` and ``decide``. ``on-main`` exits 0 ON MAIN, 1 NOT ON MAIN (absent), 4 NO
DECISION. ``capture`` exits 0, or 4 with ``CAPTURE FAILED``. ``decide`` exits 0 IN, 1 OUT, 4 NO DECISION. Exit 2
is bad usage. The tools read only the capture and git objects of the checkout. They never print a value from a
``PUBLIC.json`` beyond its sha256.
"""
import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import json
import os
import re
import subprocess
import sys

REPO_SLUG = "mpmdw/JouleWise"
REF = "refs/heads/main"
LOOK_PATHS = {"lm-inst-01": "public/lm-inst-01/PUBLIC.json", "lm-ctl-01": "public/lm-ctl-01/PUBLIC.json"}
ACTIVITY_TYPES = ("push", "pr_merge", "merge_queue_merge")
FIELDS = ("activity_type", "after", "before", "id", "ref", "timestamp")
CAPTURE_SCHEMA = "joulewise.align_cutoff_capture.v1"
STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
COMMIT = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
ACTIVITY_JQ = ".[] | {id, ref, timestamp, activity_type, before, after} | tojson"


class NoDecision(Exception):
    pass


def instant(text):
    if type(text) is not str or not STAMP.fullmatch(text):
        raise NoDecision(f"timestamp {text!r} is not YYYY-MM-DDTHH:MM:SSZ")
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise NoDecision(f"timestamp {text!r} is not a date") from None


def strict_json(raw, what):
    """One strict JSON value from UTF-8 bytes: a repeated key, NaN or Infinity, bad UTF-8 or bad JSON decides
    nothing."""
    def pairs(items):
        doc = {}
        for key, value in items:
            if key in doc:
                raise NoDecision(f"{what} repeats the key {key!r}")
            doc[key] = value
        return doc

    def constant(name):
        raise NoDecision(f"{what} holds {name}")

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
    except UnicodeDecodeError:
        raise NoDecision(f"{what} is not UTF-8") from None
    except json.JSONDecodeError:
        raise NoDecision(f"{what} is not JSON") from None


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


# The activity log ------------------------------------------------------------------------------------------------

def check_log(items):
    """The capture's activity entries, checked and in (timestamp, id) order, each with its instant as ``at``."""
    if type(items) is not list or not items:
        raise NoDecision("the activity log is empty")
    out, ids, afters = [], set(), set()
    for number, entry in enumerate(items, start=1):
        if type(entry) is not dict or tuple(sorted(entry)) != FIELDS:
            raise NoDecision(f"activity entry {number} does not have exactly {', '.join(FIELDS)}")
        if entry["ref"] != REF or type(entry["id"]) is not int or type(entry["activity_type"]) is not str \
                or not all(type(entry[k]) is str and COMMIT.fullmatch(entry[k]) for k in ("before", "after")):
            raise NoDecision(f"activity entry {number} is not a {REF} entry with an integer id and two commits")
        if entry["activity_type"] not in ACTIVITY_TYPES:
            raise NoDecision(f"activity {entry['id']} is a {entry['activity_type']!r}: main's history is not "
                             "linear by fast-forward or merge")
        if entry["id"] in ids:
            raise NoDecision(f"activity id {entry['id']} repeats")
        if entry["after"] in afters:
            raise NoDecision(f"commit {entry['after']} is the after of two activities")
        ids.add(entry["id"])
        afters.add(entry["after"])
        out.append(dict(entry, at=instant(entry["timestamp"])))
    out.sort(key=lambda e: (e["at"], e["id"]))
    for previous, entry in zip(out, out[1:]):
        if entry["before"] != previous["after"]:
            raise NoDecision(f"the log does not connect: activity {entry['id']} starts from {entry['before']}, "
                             f"not from {previous['after']} (activity {previous['id']})")
    return out


def state_at(log, deadline):
    """(index, entry) of the activity whose ``after`` is ``main`` at the deadline."""
    upto = [i for i, e in enumerate(log) if e["at"] <= deadline]
    if not upto:
        raise NoDecision("no activity at or before the deadline: the log does not reach it")
    index = upto[-1]
    if index > 0 and log[index - 1]["at"] == log[index]["at"]:
        raise NoDecision("the last two activities at or before the deadline share a timestamp")
    return index, log[index]


def check_capture(doc, deadline, now):
    """The capture's log, after checking that it was taken after the deadline and is not behind its ref."""
    if type(doc) is not dict or doc.get("schema") != CAPTURE_SCHEMA or doc.get("repo") != REPO_SLUG \
            or doc.get("ref") != REF or type(doc.get("tip")) is not str or not COMMIT.fullmatch(doc["tip"]):
        raise NoDecision(f"the capture is not a {CAPTURE_SCHEMA} of {REPO_SLUG} {REF}")
    captured = instant(doc.get("captured_at"))
    if captured <= deadline:
        raise NoDecision(f"the capture was taken at {doc['captured_at']}, not after the deadline")
    if now <= deadline:
        raise NoDecision("this host's clock is not past the deadline")
    log = check_log(doc.get("activity"))
    if log[-1]["after"] != doc["tip"]:
        raise NoDecision("the capture's ref is not the newest activity's after: the log is behind, capture again")
    return log


# Git ------------------------------------------------------------------------------------------------------------

def _git(repo, *args):
    try:
        return subprocess.run(["git", "-C", repo, *args], capture_output=True, check=False)
    except OSError as error:
        raise NoDecision(f"git cannot run: {type(error).__name__}") from None


def has_commit(repo, commit):
    return _git(repo, "cat-file", "-e", f"{commit}^{{commit}}").returncode == 0


def tree_entry(repo, commit, path):
    """``("absent", None)``, ``("not-a-file", None)`` or ``("file", sha256)`` for ``path`` in ``commit``'s tree. Any
    git error raises NoDecision: an error is never absence."""
    if not has_commit(repo, commit):
        raise NoDecision(f"commit {commit} is not available locally: fetch main")
    listed = _git(repo, "ls-tree", "-z", "--full-tree", commit, "--", path)
    if listed.returncode != 0:
        raise NoDecision(f"git ls-tree {commit} failed (exit {listed.returncode}): not read as absence")
    matches = []
    for record in listed.stdout.split(b"\0"):
        if not record:
            continue
        head, _, name = record.partition(b"\t")
        fields = head.split(b" ")
        if len(fields) != 3 or not name:
            raise NoDecision(f"git ls-tree {commit} printed a line it should not: not read as absence")
        if name == os.fsencode(path):
            matches.append(fields)
    if not matches:
        return "absent", None
    if len(matches) != 1:
        raise NoDecision(f"git ls-tree {commit} listed {path} twice")
    mode, kind, oid = (field.decode("ascii", "replace") for field in matches[0])
    if kind != "blob" or mode not in ("100644", "100755"):
        return "not-a-file", None
    blob = _git(repo, "cat-file", "blob", oid)
    if blob.returncode != 0:
        raise NoDecision(f"git cat-file blob {oid} failed (exit {blob.returncode})")
    return "file", hashlib.sha256(blob.stdout).hexdigest()


def first_parent_chain(repo, tip):
    """``tip`` and its first-parent ancestors, newest first."""
    listed = _git(repo, "rev-list", "--first-parent", tip)
    if listed.returncode != 0:
        raise NoDecision(f"git rev-list --first-parent {tip} failed (exit {listed.returncode})")
    chain = listed.stdout.decode("ascii", "replace").split()
    if not chain or chain[0] != tip or not all(COMMIT.fullmatch(c) for c in chain):
        raise NoDecision(f"git rev-list --first-parent {tip} printed an unexpected list")
    return chain


def check_history(log, index, chain):
    """The deadline commit, then every later activity's ``after`` in order, on the first-parent chain, ending at the
    tip. Returns the number of first-parent commits from the deadline commit to the tip."""
    position = {commit: i for i, commit in enumerate(chain)}
    steps = [log[index]] + log[index + 1:]
    last = None
    for entry in steps:
        here = position.get(entry["after"])
        if here is None:
            raise NoDecision(f"commit {entry['after']} (activity {entry['id']}) is not on the tip's first-parent "
                             "chain")
        if last is not None and here >= last:
            raise NoDecision(f"activity {entry['id']} is out of first-parent order")
        last = here
    if last != 0:
        raise NoDecision("the latest activity does not end at the capture's tip")
    return position[log[index]["after"]]


# The three commands -----------------------------------------------------------------------------------------------

def on_main(*, look, sha256, tip, repo, main_ref, ref_tip=None):
    """(exit code, line). ``ref_tip`` overrides the fetched ref's resolution (tests)."""
    path = LOOK_PATHS[look]
    head = f"{look} · {path}"
    try:
        if ref_tip is None:
            resolved = _git(repo, "rev-parse", "--verify", "--quiet", f"{main_ref}^{{commit}}")
            ref_tip = resolved.stdout.decode("ascii", "replace").strip() if resolved.returncode == 0 else None
        if ref_tip != tip:
            raise NoDecision(f"{main_ref} is {ref_tip or 'not available'}, not ls-remote's tip {tip}: fetch again")
        found, sha = tree_entry(repo, tip, path)
        if found == "absent":
            return 1, f"NOT ON MAIN {head} · absent at main {tip} · commit it, then check again"
        if found != "file" or sha != sha256:
            raise NoDecision(f"{path} at main {tip} is {'not a file' if found != 'file' else 'other bytes'}")
    except NoDecision as error:
        return 4, f"NO DECISION {head} · {error} · to the chair"
    return 0, (f"ON MAIN {head} sha256 {sha256} at main {tip} (= ls-remote) · publication only; not a cutoff "
               "decision")


def _gh(run, *args):
    try:
        result = run(["gh", "api", *args], capture_output=True, check=False)
    except OSError as error:
        raise NoDecision(f"gh cannot run: {type(error).__name__}") from None
    if result.returncode != 0:
        raise NoDecision(f"gh api {args[-1] if args else ''} failed (exit {result.returncode})")
    return result.stdout


def _date_and_body(raw):
    """GitHub's ``Date`` and the JSON body from ``gh api --include`` output."""
    split = re.search(rb"\r?\n\r?\n", raw)
    if split is None:
        raise NoDecision("the ref read has no header block")
    head, body = raw[:split.start()], raw[split.end():]
    lines = head.decode("latin-1").splitlines()
    if not lines or not re.fullmatch(r"HTTP/\S+ 200( .*)?", lines[0].strip()):
        raise NoDecision("the ref read did not answer 200")
    dates = [line.split(":", 1)[1].strip() for line in lines[1:] if line.lower().startswith("date:")]
    if len(dates) != 1:
        raise NoDecision("the ref read does not carry exactly one Date header")
    try:
        when = parsedate_to_datetime(dates[0]).astimezone(timezone.utc)
    except (TypeError, ValueError):
        raise NoDecision("the ref read's Date header is not a date") from None
    return when.strftime("%Y-%m-%dT%H:%M:%SZ"), dates[0], strict_json(body, "the ref read")


def capture(run=subprocess.run):
    """The capture document's bytes: the activity log first, then the ref with GitHub's Date."""
    lines = _gh(run, "-X", "GET", f"repos/{REPO_SLUG}/activity", "-f", f"ref={REF}", "-f", "per_page=100",
                "--paginate", "--jq", ACTIVITY_JQ)
    activity = [strict_json(line, "an activity line") for line in lines.splitlines() if line.strip()]
    captured_at, date_header, body = _date_and_body(_gh(run, "--include", f"repos/{REPO_SLUG}/git/ref/heads/main"))
    target = body.get("object") if type(body) is dict else None
    if type(body) is not dict or body.get("ref") != REF or type(target) is not dict \
            or target.get("type") != "commit" or type(target.get("sha")) is not str \
            or not COMMIT.fullmatch(target["sha"]):
        raise NoDecision("the ref read is not main's commit")
    return canonical({"schema": CAPTURE_SCHEMA, "repo": REPO_SLUG, "ref": REF, "captured_at": captured_at,
                      "date_header": date_header, "tip": target["sha"], "activity": activity})


def decide(*, look, deadline_text, capture_raw, repo, sha256, published_in, now):
    """(exit code, line) for one look at its deadline from one capture."""
    path = LOOK_PATHS[look]
    capture_sha = hashlib.sha256(capture_raw).hexdigest()
    head = f"{look} · deadline {deadline_text} · capture {capture_sha}"
    try:
        deadline = instant(deadline_text)
        doc = strict_json(capture_raw, "the capture")
        log = check_capture(doc, deadline, now)
        index, chosen = state_at(log, deadline)
        if not has_commit(repo, doc["tip"]):
            raise NoDecision(f"the capture's tip {doc['tip']} is not available locally: fetch main")
        distance = check_history(log, index, first_parent_chain(repo, doc["tip"]))
        if sha256 is not None:
            published, sha = tree_entry(repo, published_in, path)
            if published != "file" or sha != sha256:
                raise NoDecision(f"the publication commit {published_in} does not hold {path} with sha256 {sha256}")
        found, sha = tree_entry(repo, chosen["after"], path)
        if found == "absent":
            verdict, state = "OUT", f"{path} absent"
        elif sha256 is None:
            raise NoDecision(f"something is at {path} in main at the deadline: decide with its publication digest")
        elif found == "file" and sha == sha256:
            verdict, state = "IN", f"{path} sha256 {sha256} present (published in {published_in})"
        else:
            raise NoDecision(f"{path} at {chosen['after']} is {'not a file' if found != 'file' else 'other bytes'}")
    except NoDecision as error:
        return 4, f"NO DECISION {head} · {error} · to the chair"
    where = (f"main at the deadline: activity {chosen['id']} {chosen['activity_type']} at {chosen['timestamp']}, "
             f"after {chosen['after']}")
    proof = (f"captured {doc['captured_at']} (GitHub Date), tip {doc['tip']}; log of {len(log)} connected; "
             f"{distance} first-parent commits from the deadline commit to the tip")
    return (0 if verdict == "IN" else 1), f"{verdict} {head} · {where} · {proof} · {state}"


def main(argv=None, *, run=subprocess.run, now=None, ref_tip=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("on-main", allow_abbrev=False)
    one.add_argument("--look", required=True, choices=sorted(LOOK_PATHS))
    one.add_argument("--sha256", required=True)
    one.add_argument("--tip", required=True, help="main's tip from git ls-remote")
    one.add_argument("--repo", required=True)
    one.add_argument("--main-ref", default="origin/main")
    two = sub.add_parser("capture", allow_abbrev=False)
    two.add_argument("--out", required=True)
    three = sub.add_parser("decide", allow_abbrev=False)
    three.add_argument("--look", required=True, choices=sorted(LOOK_PATHS))
    three.add_argument("--deadline", required=True, help="the controlling cutoff in UTC, YYYY-MM-DDTHH:MM:SSZ")
    three.add_argument("--capture", required=True)
    three.add_argument("--repo", required=True)
    three.add_argument("--sha256")
    three.add_argument("--published-in", help="the commit of the on-main notice")
    three.add_argument("--absent", action="store_true", help="no publication digest exists for this look")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2
    if args.command == "on-main":
        if not HEX64.fullmatch(args.sha256) or not COMMIT.fullmatch(args.tip):
            sys.stderr.write("--sha256 is 64 lower-case hex; --tip is 40 lower-case hex\n")
            return 2
        code, line = on_main(look=args.look, sha256=args.sha256, tip=args.tip, repo=args.repo,
                             main_ref=args.main_ref, ref_tip=ref_tip)
    elif args.command == "capture":
        try:
            payload = capture(run)
            with open(args.out, "xb") as stream:
                stream.write(payload)
        except NoDecision as error:
            print(f"CAPTURE FAILED · {error}")
            return 4
        except OSError as error:
            print(f"CAPTURE FAILED · {args.out} cannot be written new: {type(error).__name__}")
            return 4
        doc = json.loads(payload)
        print(f"CAPTURE {args.out} sha256 {hashlib.sha256(payload).hexdigest()} · captured {doc['captured_at']} "
              f"(GitHub Date) · tip {doc['tip']} · {len(doc['activity'])} activities")
        return 0
    else:
        digest = args.sha256 is not None or args.published_in is not None
        if not STAMP.fullmatch(args.deadline) or args.absent == digest or (digest and not (
                args.sha256 and HEX64.fullmatch(args.sha256) and args.published_in
                and COMMIT.fullmatch(args.published_in))):
            sys.stderr.write("--deadline is YYYY-MM-DDTHH:MM:SSZ; give --sha256 (64 hex) with --published-in "
                             "(40 hex), or --absent alone\n")
            return 2
        try:
            with open(args.capture, "rb") as stream:
                capture_raw = stream.read()
        except OSError as error:
            print(f"NO DECISION {args.look} · deadline {args.deadline} · the capture cannot be read: "
                  f"{type(error).__name__} · to the chair")
            return 4
        code, line = decide(look=args.look, deadline_text=args.deadline, capture_raw=capture_raw, repo=args.repo,
                            sha256=args.sha256, published_in=args.published_in,
                            now=now if now is not None else datetime.now(timezone.utc))
    print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
