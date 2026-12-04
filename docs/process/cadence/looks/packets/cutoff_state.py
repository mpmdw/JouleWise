#!/usr/bin/env python3
"""Was a look's ``PUBLIC.json`` on ``main`` at that look's controlling cutoff? RL-230 §3.4 items 2 and 5
(RLD:28696, 28699), read by GitHub's activity log as RL-201 §5.1 reads its own date (RLD:24944).

The state of ``main`` at the deadline is the ``after`` commit of the last activity at or before the deadline. An
activity stamped exactly at the deadline counts as before it. The look is IN when that commit's tree holds the
path with the published bytes, and OUT when the path is absent from that tree. First presence does not decide:
a file pushed before the deadline and removed by the deadline is OUT.

It decides nothing (NO DECISION, to the chair) when the history cannot carry the answer:

- an activity entry is malformed, or for another ref, or an id repeats;
- no activity is at or before the deadline;
- the last activities at or before the deadline share a timestamp but not an ``after``;
- the first activity after the deadline does not start from the chosen ``after`` (a gap in the log);
- the log's latest ``after`` is not ``main``'s fetched tip (the log is behind);
- the chosen commit is not available locally;
- the path holds other bytes, or is not a file.

    gh api -X GET repos/mpmdw/JouleWise/activity -f ref=refs/heads/main -f per_page=100 --paginate \\
        --jq '.[] | tojson' > ACTIVITY.jsonl
    python3 -I -B cutoff_state.py --look LOOK_ID --activity ACTIVITY.jsonl --deadline 2026-12-15T07:59:59Z \\
        --path REPO_PATH --sha256 HEX --repo CHECKOUT [--main-ref origin/main]

Fetch ``main`` first. Prints one line; exits 0 IN, 1 OUT, 4 NO DECISION, 2 bad usage. It reads only the activity
file and git objects of the checkout; it never reads a value from ``PUBLIC.json`` beyond its sha256.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
import subprocess
import sys

REF = "refs/heads/main"
STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
COMMIT = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")


class NoDecision(Exception):
    pass


def instant(text):
    if type(text) is not str or not STAMP.fullmatch(text):
        raise NoDecision(f"timestamp {text!r} is not YYYY-MM-DDTHH:MM:SSZ")
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise NoDecision(f"timestamp {text!r} is not a date") from None


def entries_of(raw):
    """The activity entries from JSON lines, each checked."""
    out, ids = [], set()
    for number, line in enumerate(raw.decode("utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            raise NoDecision(f"activity line {number} is not JSON") from None
        if type(entry) is not dict or entry.get("ref") != REF or type(entry.get("id")) is not int \
                or type(entry.get("activity_type")) is not str \
                or not all(type(entry.get(k)) is str and COMMIT.fullmatch(entry[k]) for k in ("before", "after")):
            raise NoDecision(f"activity line {number} is not a {REF} entry with id, activity_type, before, after")
        if entry["id"] in ids:
            raise NoDecision(f"activity id {entry['id']} repeats")
        ids.add(entry["id"])
        out.append(dict(entry, at=instant(entry.get("timestamp"))))
    if not out:
        raise NoDecision("the activity log is empty")
    return out


def state_at(entries, deadline, main_tip):
    """The activity whose ``after`` is ``main`` at the deadline."""
    before = [e for e in entries if e["at"] <= deadline]
    if not before:
        raise NoDecision("no activity at or before the deadline: the log does not reach it")
    last = max(e["at"] for e in before)
    tied = [e for e in before if e["at"] == last]
    if len({e["after"] for e in tied}) != 1:
        raise NoDecision("activities share the last timestamp before the deadline with different trees")
    chosen = min(tied, key=lambda e: e["id"])
    later = [e for e in entries if e["at"] > deadline]
    if later:
        first = min(e["at"] for e in later)
        if not any(e["before"] == chosen["after"] for e in later if e["at"] == first):
            raise NoDecision("the first activity after the deadline does not start from the chosen tree: a gap")
    newest = max(entries, key=lambda e: (e["at"], e["id"]))
    if newest["after"] != main_tip:
        raise NoDecision("the log's latest tree is not main's fetched tip: fetch, or wait for the log")
    return chosen


def decide(entries, deadline, path, published_sha256, main_tip, lookup):
    """(verdict, chosen entry). ``lookup(commit, path)`` returns ``("missing", None)``, ``("absent", None)``,
    ``("not-a-file", None)`` or ``("file", sha256)``."""
    chosen = state_at(entries, deadline, main_tip)
    found, sha = lookup(chosen["after"], path)
    if found == "missing":
        raise NoDecision(f"commit {chosen['after']} is not available locally: fetch main")
    if found == "absent":
        return "OUT", chosen
    if found != "file":
        raise NoDecision(f"{path} at {chosen['after']} is not a file")
    if sha != published_sha256:
        raise NoDecision(f"{path} at {chosen['after']} holds other bytes than the published file")
    return "IN", chosen


def git_lookup(repo):
    def git(*args):
        return subprocess.run(["git", "-C", repo, *args], capture_output=True, check=False)

    def lookup(commit, path):
        if git("cat-file", "-e", f"{commit}^{{commit}}").returncode != 0:
            return "missing", None
        object_id = git("rev-parse", "--verify", "--quiet", f"{commit}:{path}")
        if object_id.returncode != 0:
            return "absent", None
        oid = object_id.stdout.decode().strip()
        if git("cat-file", "-t", oid).stdout.decode().strip() != "blob":
            return "not-a-file", None
        blob = git("cat-file", "blob", oid)
        if blob.returncode != 0:
            return "missing", None
        return "file", hashlib.sha256(blob.stdout).hexdigest()
    return lookup


def git_tip(repo, ref):
    result = subprocess.run(["git", "-C", repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
                            capture_output=True, check=False)
    return result.stdout.decode().strip() if result.returncode == 0 else None


def _relative(path):
    return (type(path) is str and path and not path.startswith("/") and not path.endswith("/")
            and all(part not in ("", ".", "..") for part in path.split("/")))


def main(argv=None, *, lookup=None, tip=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False)
    parser.add_argument("--look", required=True)
    parser.add_argument("--activity", required=True)
    parser.add_argument("--deadline", required=True, help="the controlling cutoff in UTC, YYYY-MM-DDTHH:MM:SSZ")
    parser.add_argument("--path", required=True, help="the repository path of PUBLIC.json")
    parser.add_argument("--sha256", required=True, help="the published file's sha256")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--main-ref", default="origin/main")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2
    if not _relative(args.path) or not HEX64.fullmatch(args.sha256) or not STAMP.fullmatch(args.deadline):
        sys.stderr.write("--path is a relative repository path; --sha256 is 64 lower-case hex; --deadline is "
                         "YYYY-MM-DDTHH:MM:SSZ\n")
        return 2
    head = f"{args.look} · deadline {args.deadline}"
    try:
        deadline = instant(args.deadline)
        with open(args.activity, "rb") as stream:
            entries = entries_of(stream.read())
        main_tip = tip if tip is not None else git_tip(args.repo, args.main_ref)
        if main_tip is None:
            raise NoDecision(f"{args.main_ref} is not available: fetch main")
        verdict, chosen = decide(entries, deadline, args.path, args.sha256, main_tip,
                                 lookup or git_lookup(args.repo))
    except NoDecision as error:
        print(f"NO DECISION {head} · {error} · to the chair")
        return 4
    except OSError as error:
        print(f"NO DECISION {head} · the activity file cannot be read: {type(error).__name__} · to the chair")
        return 4
    where = (f"main at the deadline: activity {chosen['id']} {chosen['activity_type']} at {chosen['timestamp']},"
             f" after {chosen['after']}")
    state = f"{args.path} sha256 {args.sha256} present" if verdict == "IN" else f"{args.path} absent"
    print(f"{verdict} {head} · {where} · {state}")
    return 0 if verdict == "IN" else 1


if __name__ == "__main__":
    sys.exit(main())
