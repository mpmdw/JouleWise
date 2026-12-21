"""Offline material and private diagnostic replay for a proposed T17 exit check.

No execution, installation or authority. Nothing here can certify an exit.
"""

from __future__ import annotations

import plistlib
import re
from uuid import UUID


# Keep the pinned Bash cleanup branch and signal dispositions. The only
# command is self-unload of a fixed, disposable label. There is no launcher.
_PROGRAM = rb"""#!/bin/bash
set -euo pipefail
umask 077
[[ "$UID" == @UID@ && "$EUID" == @UID@ && "$#" == 0 ]] || exit 2
[[ "$PWD" == '@ROOT@' && "$0" == '@ROOT@/wrapper.sh' ]] || exit 2
readonly launchctl_bin=/bin/launchctl
readonly service_target='@TARGET@'
cleanup() {
    local code=$?
    trap - EXIT
    trap '' TERM INT HUP
    local bootout_output bootout_code=0
    if bootout_output=$("$launchctl_bin" bootout "$service_target" 2>&1); then
        :
    else
        bootout_code=$?
        if [[ "$bootout_code" -eq 113 && "$bootout_output" == *[Cc]ould\ not\ find\ service* ]] ||
           [[ "$bootout_code" -eq 3 && "$bootout_output" == *[Nn]o\ such\ process* ]]; then
            : # Already unloaded; repeating cleanup is harmless.
        else
            echo "LaunchAgent bootout failed for $service_target: $bootout_output" >&2
            code=2
        fi
    fi
    printf 'JW-Q1 RETURN %s %d %d %d %d\n%s' "$service_target" "$$" "$bootout_code" "$code" \
        "${#bootout_output}" "$bootout_output"
    exit "$code"
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
trap 'exit 129' HUP
printf 'JW-Q1 BEGIN %s %d\n' "$service_target" "$$"
exit 0
"""


def _target(uid, token):
    if type(uid) is not int or not 0 < uid < 2**31 or type(token) is not str or len(token) != 32:
        raise ValueError
    parsed = UUID(token)
    if parsed.hex != token or parsed.version != 4:
        raise ValueError
    label = "com.joulewise.qual-t17." + token
    return label, f"gui/{uid}/{label}".encode("ascii"), "/private/tmp/jw-q1-" + token


def material(uid, token):
    """Return the candidate plist and wrapper bytes. Neither artifact is written."""
    try:
        label, target, root = _target(uid, token)
    except ValueError:
        return None
    program = (_PROGRAM.replace(b"@UID@", str(uid).encode("ascii"))
               .replace(b"@ROOT@", root.encode("ascii")).replace(b"@TARGET@", target))
    job = dict(Label=label, ProgramArguments=["/bin/bash", root + "/wrapper.sh"],
               RunAtLoad=True, WorkingDirectory=root, ProcessType="Interactive", ExitTimeOut=400,
               EnvironmentVariables=dict(PATH="/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin", LC_ALL="C"),
               StandardOutPath=root + "/stdout.log", StandardErrorPath=root + "/stderr.log")
    return plistlib.dumps(job), program


def _fields(obj, names):
    if (type(obj) is not dict or any(type(k) is not str for k in obj)
            or set(obj) != set(names.split())):
        raise ValueError


def _stamp(observation):
    _fields(observation, "boot at")
    boot, at = observation["boot"], observation["at"]
    if type(boot) is not str or len(boot) != 36 or type(at) is not list or len(at) != 2:
        raise ValueError
    parsed = UUID(boot)
    if (not parsed.int or boot not in (str(parsed), str(parsed).upper())
            or any(type(n) is not int or not 0 < n < 2**63 for n in at)):
        raise ValueError
    return parsed, at


def _unsigned(field, upper):
    if not re.fullmatch(rb"0|[1-9][0-9]*", field) or len(field) > len(str(upper)):
        raise ValueError
    value = int(field)
    if value > upper:
        raise ValueError
    return value


def _transcript(target, raw, stderr):
    first, newline, rest = raw.partition(b"\n")
    prefix = b"JW-Q1 BEGIN " + target + b" "
    if not newline or not first.startswith(prefix):
        raise ValueError
    pid = first[len(prefix):]
    if _unsigned(pid, 2**31 - 1) < 2:
        raise ValueError
    if not rest:
        return "RETURN_MISSING"
    last, newline, text = rest.partition(b"\n")
    prefix = b"JW-Q1 RETURN " + target + b" " + pid + b" "
    if not newline or not last.startswith(prefix) or b"\x00" in text or text.endswith(b"\n"):
        raise ValueError
    status, requested, size = last[len(prefix):].split(b" ")
    if _unsigned(size, len(text)) != len(text):
        raise ValueError
    rc, code = _unsigned(status, 255), _unsigned(requested, 255)
    missing = ((rc == 113 and re.search(rb"[Cc]ould not find service", text))
               or (rc == 3 and re.search(rb"[Nn]o such process", text)))
    failed = b"LaunchAgent bootout failed for "
    if rc and not missing:
        if code != 2 or stderr != failed + target + b": " + text + b"\n":
            raise ValueError
        return "UNLOAD_FAILED"
    if failed in stderr:
        raise ValueError
    if missing:
        return "SERVICE_MISSING"
    if text or code:
        return "DIAGNOSTIC"
    return None


def inspect_trial(uid, token, record) -> str:
    """Screen supplied bytes. Even a complete packet requires independent review."""
    try:
        _, target, _ = _target(uid, token)
        _fields(record, "machine build plist program begin end bootstrap stdout stderr teardown native")
        for key, wanted in (("machine", "Mac15,9"), ("build", "25G429")):
            if type(record[key]) is not str or record[key] != wanted:
                raise ValueError
        start, begin = _stamp(record["begin"])
        finish, end = _stamp(record["end"])
        if start != finish or any(b <= a for a, b in zip(begin, end, strict=True)):
            raise ValueError
        if any(type(record[k]) is not bytes for k in ("plist", "program", "stdout", "stderr")):
            raise ValueError
        if (record["plist"], record["program"]) != material(uid, token):
            raise ValueError
        if any(record[k] is not None and type(record[k]) is not bytes for k in ("teardown", "native")):
            raise ValueError
        sent = record["bootstrap"]
        _fields(sent, "rc out err")
        if (type(sent["rc"]) is not int or not 0 <= sent["rc"] <= 255
                or type(sent["out"]) is not bytes or type(sent["err"]) is not bytes):
            raise ValueError
        if sent["rc"]:
            return "INCOMPLETE" if record["stdout"] or record["stderr"] else "SUBMISSION_FAILED"
        result = _transcript(target, record["stdout"], record["stderr"])
        if result is not None:
            return result
        if record["stderr"] or sent["err"] or sent["out"]:
            return "DIAGNOSTIC"
        if not record["teardown"]:
            return "TEARDOWN_MISSING"
        if not record["native"]:
            return "EXIT_RECORD_MISSING"
        return "REVIEW_REQUIRED"
    except ValueError:
        return "INCOMPLETE"
