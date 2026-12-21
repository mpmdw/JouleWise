"""Synthetic local release. The hashes and review sources are entirely made up."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import json
import unittest

from scripts import gen_current, run_state_items as items
from scripts.run_state_add import LEGACY_MARKER, TOP_MARKER, render_item
from tests.contracts.physical_followups import test_t17_launch as launch
from tests.contracts.physical_followups import test_t17_terminal as f

try:
    from scripts import t17_release as release
except ImportError as error:
    if error.name != "scripts" or "t17_release" not in str(error):
        raise
    release = None

PST = timezone(timedelta(hours=-8))
BASE = f.T0
AT = BASE - 1800
NUMBER = 819
REVISION = "b" * 40
OPENING = bytes(range(32))
PROTOCOL = {
    "design": "6e62ed4f97ff8d33f41e3f34412653a4c8e1a4a30fd0280f440fe2bfb0119aea",
    "storage": "930cc229c6f507ab86c47c10751b3c6aedc319e7baced030b9ae29837074ab0b",
    "build": "41e4307b9638b53d77639241696ac99392bf9f64e05ad3468272f9ffabb53fa9",
    "storage_spec": "c2a2797712fdd65613600c5e91e18fb10f99009e992b02f5f036c2c9f97b01d6",
    "storage_inventory": "e22f4a3392aa9335cea4fafa97a129cf94501ac2b17c0ed9c69da47d4eb9442d",
    "inventory": "837ca2ebbe406e360f358112ce9690c02e604b3258ab8ecbd5303ad617e68d32",
    "packet": "1c38a00dae8efe8a677781d600bcfb9c4baa22b705364553d289a30e043d8bce",
    "queue": "bc7ec0bce7bbaf45ff78d7bec5df89a43cfef015c1888e2a532b0df747928cf7",
    "kit": f.KIT, "schedule": f.SCHEDULE, "policy": f.POLICY,
    "inputs": "07cef06416723b262499a87e904482f670ce272695ca9e52621da851bef12775",
}
REVIEWED = ("deployment", "execution_review", "cold_review", "controller",
            "verifier", "recovery", "operator", "host_effects", "census", "storage",
            "internal_paths", "models", "environment", "stop_sources", "archive", "budget")


def sha(b):
    return sha256(b).hexdigest()


def private():
    t = launch.ctx()
    paths = {k: t[k] for k in ("output", "packet", "repo", "python", "custody")}
    facts = {k: t[k] for k in ("attempt", "pin", "model", "os", "build", "part1_build",
                               "sampler_sha256", "interpreter", "boot", "uid", "stream_caps_s")}
    return dict(facts, schema="joulewise.local.t17.s0.v1", release_item=NUMBER, protocol=dict(PROTOCOL),
                reviewed={k: sha(("prior review " + k).encode()) for k in REVIEWED},
                control_commit=REVISION, opening_sha256=sha(OPENING), paths=paths,
                storage_condition="JW-EXT connected and unmounted", counted=False,
                retries=0, legs=list(f.LEGS), issued=AT - 120, earliest_setup=AT - 60,
                setup_s=1200, allowed_t0=[BASE - 30, BASE + 5], last_arm=BASE + 10,
                expires_at=BASE + 610, recovery_s=1200, reserved_end=BASE + 10 + 600 + 10970 + 1200)


def render(doc, *, header=None, title=None, body=None, pointer=None, displaced=False, storage="ISSUED",
           build="CLOSED"):
    def item(n, h, state, p=None, b="", **changes):
        fields = dict(schema=items.SCHEMA, number=n, owner="research_lead", status=state,
                      issued_epoch_s=AT - 3600, expires_epoch_s=None, sets=[], supersedes=[])
        fields.update(changes)
        return render_item(n, h, fields, b, p) + "\n\n"
    expires = datetime.fromtimestamp(doc["expires_at"], PST).isoformat()
    public = f"T17-S0-a1 release SHA-256 {sha(f.canonical(doc))}"
    wait = ("owner: research_lead\nwait: ruling_recorded\ndeadline: " + expires +
            "\non_early_or_refused: Hold and preserve the attempt. No automatic retry."
            "\nnext_observable: Local T17-S0-a1 refusal or independently verified close.")
    heading = "Research lead • T17-S0-a1 uncounted only"
    changes = dict(issued_epoch_s=doc["issued"], expires_epoch_s=doc["expires_at"])
    changes.update(header or {})
    state = "# Synthetic\n\n" + TOP_MARKER + "\n\n"
    if displaced:
        state += item(NUMBER + 1, "Hold", "CLOSED")
    state += item(NUMBER, title or heading, "ISSUED", pointer or wait, body or public, **changes)
    for n in range(NUMBER - 1, 809, -1):
        state += item(n, "Earlier", storage if n == 810 else build if n == 813 else "CLOSED")
    state += LEGACY_MARKER.format(810) + "\n\n809. **Original plan**\n"
    return state.encode()


def inputs(doc=None, now=AT, **opts):
    doc = private() if doc is None else doc
    state = render(doc, **opts)
    current = gen_current.render(state.decode())
    raw = f.canonical(doc)
    authority = dict(main="d" * 40, controller=REVISION, release_item=NUMBER,
                     state_sha256=sha(state), current_sha256=sha(current), release_sha256=sha(raw),
                     opening_sha256=sha(OPENING), reviewed=private()["reviewed"])
    return [authority, state, current, raw, now]


class LocalRelease(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(release, "implement scripts.t17_release")

    def check(self, data, valid=False):
        saved = deepcopy(data)
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            got = release.verify(*data)
        self.assertEqual(saved, data)
        self.assertEqual(log.getvalue(), "")
        if not valid:
            self.assertIsNone(got)
            return
        self.assertEqual(got.digest, data[0]["release_sha256"])
        self.assertEqual(got.document, data[3])
        self.assertEqual(got.main, data[0]["main"])
        self.assertEqual(got.reserved_end_ns, private()["reserved_end"] * 10**9)
        with self.assertRaises(AttributeError):
            got.document = b""

    def test_real_header_parser_and_immutable_result(self):
        data = inputs()
        self.assertFalse(items.validate(items.parse(data[1].decode())))
        self.check(data, True)

    def test_release_is_the_top_item_and_current(self):
        for kwargs in (dict(displaced=True), dict(title="Other"), dict(body="ignore reserve"),
                       dict(storage="CLOSED"), dict(build="DRAFT"),
                       dict(header={"owner": "lead"}), dict(header={"status": "DRAFT"}),
                       dict(header={"issued_epoch_s": AT + 60}),
                       dict(header={"expires_epoch_s": BASE + 720})):
            with self.subTest(kwargs=kwargs):
                self.check(inputs(**kwargs))
        for i in (1, 2, 3):
            data = inputs()
            data[i] += b" "
            self.check(data)
        data = inputs()
        data[2] += b" "
        data[0]["current_sha256"] = sha(data[2])
        self.check(data)

    def test_digest_line_cannot_be_hidden_or_ambiguous(self):
        text = "T17-S0-a1 release SHA-256 " + sha(f.canonical(private()))
        for body in (text + "\n" + text, ">\u0020" + text, "BAD\n" + text,
                     text + "\nSTOP", "~~~\n" + text + "\n~~~", text + "0"):
            self.check(inputs(body=body))
        for changes in (dict(wait="none"), dict(owner="lead"), dict(deadline="2030-01-01T00:00:00Z")):
            fields = dict(owner="research_lead", wait="ruling_recorded", deadline="2026-12-19T03:10:10-08:00",
                          on_early_or_refused="Hold and preserve the attempt. No automatic retry.",
                          next_observable="Local T17-S0-a1 refusal or independently verified close.")
            fields.update(changes)
            self.check(inputs(pointer="\n".join(k + ": " + v for k,v in fields.items())))

    def test_all_independent_approvals(self):
        data = inputs()
        for key in data[0]:
            bad = deepcopy(data)
            del bad[0][key]
            self.check(bad)
        for key in REVIEWED:
            doc = private()
            doc["reviewed"][key] = "e"*64
            self.check(inputs(doc))
            doc = private()
            del doc["reviewed"][key]
            self.check(inputs(doc))
        for key in PROTOCOL:
            doc = private()
            doc["protocol"][key] = "a"*64
            self.check(inputs(doc))

    def test_exact_private_scope(self):
        for key, bad in (("pin", "d"*40), ("sampler_sha256", "e"*64), ("counted", 0), ("retries", False),
                         ("legs", f.LEGS[::-1]), ("boot", "0"*32), ("build", "25G83"), ("uid", True),
                         ("opening_sha256", sha(b"")), ("model", "anything"), ("part1_build", "25G429"),
                         ("release_item", NUMBER + 1), ("storage_condition", "detached"), ("extra", 0),
                         ("control_commit", "b"*39), ("stream_caps_s", {"short": 55})):
            with self.subTest(field=key):
                self.check(inputs(dict(private(), **{key: bad})))
        for role in private()["paths"]:
            doc = private()
            doc["paths"][role] = "/untrusted/../alias"
            self.check(inputs(doc))

    def test_windows_and_budget(self):
        for now in (AT - 61, BASE + 610, BASE - 1194, True, float("nan")):
            self.check(inputs(now=now))
        self.check(inputs(now=AT - 60), True)
        self.check(inputs(now=BASE - 1195), True)
        for key, val in (("setup_s", 779), ("recovery_s", True), ("recovery_s", 0),
                         ("reserved_end", private()["reserved_end"] - 1),
                         ("allowed_t0", [BASE + 6, BASE + 5]), ("last_arm", BASE + 4),
                         ("allowed_t0", [launch.epoch("02:34:59"), BASE + 5]),
                         ("last_arm", launch.epoch("10:40:01")), ("last_arm", BASE + 601),
                         ("expires_at", BASE + 4), ("issued", AT + 1)):
            self.check(inputs(dict(private(), **{key: val})))

    def test_commitments_and_scope_cannot_self_authorize(self):
        for key, value in (("extra", False), ("main", "0" * 40), ("main", "d"*39),
                           ("controller", "e"*40), ("release_item", NUMBER + 1),
                           ("opening_sha256", "f"*64), ("current_sha256", b"x")):
            data = inputs()
            data[0][key] = value
            self.check(data)
        for raw in (b"null", b"\xff", b'{"uid":901,' + inputs()[3][1:],
                    json.dumps(private()).encode(), inputs()[3] + b"\n"):
            data = inputs()
            old = data[0]["release_sha256"]
            data[0]["release_sha256"] = sha(raw)
            data[1] = data[1].replace(old.encode(), sha(raw).encode())
            data[0]["state_sha256"] = sha(data[1])
            data[3] = raw
            self.check(data)
        for key, value in (("boot", "00000000-0000-0000-0000-000000000000"), ("uid", 0),
                           ("issued", AT - 1), ("reserved_end", 2**63),
                           ("stream_caps_s", {"leg": 530.0, "soak": 1950})):
            self.check(inputs(dict(private(), **{key: value})))
        for role in private()["paths"]:
            doc = private()
            doc["paths"][role] = "/fixture/a-different-role"
            self.check(inputs(doc))

    def test_open_draft_or_newer_incompatible_permission(self):
        for new in ("DRAFT", "ISSUED"):
            data = inputs()
            _, state, _, _, _ = data
            before, after = state.split(b"818. **Earlier**")
            after = after.replace(b'"status": "CLOSED"', f'"status": "{new}"'.encode(), 1)
            data[1] = before + b"818. **Earlier**" + after
            data[2] = gen_current.render(data[1].decode())
            data[0].update(state_sha256=sha(data[1]), current_sha256=sha(data[2]))
            self.check(data)

    def test_last_day_and_second_plan_blackout(self):
        for day, right in (("2026-12-24", "10:40:00"), ("2026-12-22", "22:37:10")):
            last = launch.epoch(right, day)
            doc = dict(private(), last_arm=last, expires_at=last + 600, allowed_t0=[last - 45, last],
                       reserved_end=last + 600 + 10970 + 1200)
            result = release.verify(*inputs(doc))
            self.assertIsNotNone(result)
            self.assertEqual(result.reserved_end_ns, doc["reserved_end"] * 10**9)
            self.check(inputs(dict(doc, last_arm=last + 1, reserved_end=doc["reserved_end"] + 1)))
        self.check(inputs(dict(private(), expires_at=launch.epoch("11:00:01", "2026-12-24"))))
