"""Synthetic evidence around the fixed S0 dispatch, handoff and review limits."""

from unittest import TestCase

from scripts import t17_launch as launch, t17_release as release
from tests.contracts.physical_followups import test_t17_launch as l
from tests.contracts.physical_followups import test_t17_release as r


class Limits(TestCase):
    def test_exit_uses_the_earliest_dispatch_and_both_clocks(self):
        ctx = l.ctx()
        for axis in (0, 1):
            for delta in (-1, 0, 1):
                with self.subTest(axis=axis, delta=delta):
                    tx = l.transfer(ctx)
                    tx["owner_exit"] = [v + 180 * l.NS - 1 for v in tx["dispatch"]]
                    tx["owner_exit"][axis] += 1 + delta
                    self.assertIs(launch.claimed(ctx, tx), delta < 0)

    def test_off_must_precede_the_entire_census(self):
        ctx = l.ctx()
        for key in ("epoch_s", "monotonic_s"):
            for delay in (0.0, .000001):
                with self.subTest(key=key, delay=delay):
                    p = l.prepared(ctx)
                    wall, mono = p["census"][0]["start"]
                    p["network_off"].update(epoch_s=wall / l.NS - 600,
                                            monotonic_s=mono / l.NS - 600)
                    p["network_off"][key] += delay
                    self.assertIs(launch.prepared(ctx, p) is not None, delay == 0)

    def test_cap_and_positive_coverage_match_on_both_paths(self):
        c = l.ctx()
        t = c["t0"]
        for field, bad in (
            ("allowed_t0", [c["armed_at"] - 601, t]),
            ("allowed_t0", [t, c["last_arm"] + 1]),
            ("expires_at", c["last_arm"] + 179),
            ("expires_at", l.epoch("11:00:01", "2026-12-24")),
            ("reservation_begin", l.at(t - 779)),
            ("reservation_sha256", "0" * 64),
            ("reservation_sha256", c["release_sha256"]),
            ("release_sha256", "0" * 64),
        ):
            with self.subTest(field=field, value=bad):
                ctx = dict(c, **{field: bad})
                self.assertIsNone(launch.prepared(ctx, l.prepared(ctx)))
                self.assertFalse(launch.claimed(ctx, l.transfer(ctx)))

    def test_dispatch_must_fit_both_clocks_even_for_a_fast_handoff(self):
        for age, delta, life in ((1, 420, 600), (1, 0, 180), (600, 270, 600)):
            ctx = l.ctx(age=age)
            when = ctx["armed_at"] + delta
            ctx["expires_at"] = ctx["armed_at"] + life
            for axis in (0, 1):
                for extra in (0, 1):
                    with self.subTest(age=age, life=life, axis=axis, extra=extra):
                        d = l.at(when)
                        d[axis] += extra
                        p = dict(l.prepared(ctx), dispatch=d)
                        tx = dict(l.transfer(ctx), dispatch=d, wrapper_birth_us=(when + 1) * 10**6,
                                  transfer=l.at(when + 2), observed=l.at(when + 3),
                                  owner_exit=l.at(when + 4))
                        self.assertIs(launch.prepared(ctx, p) is not None, extra == 0)
                        self.assertIs(launch.claimed(ctx, tx), extra == 0)

    def test_release_must_cover_last_possible_handoff(self):
        for life in (179, 180):
            doc = r.private()
            doc["expires_at"] = doc["last_arm"] + life
            self.assertIs(release.verify(*r.inputs(doc)) is not None, life == 180)

    def test_approval_objects_must_be_separate_nonplaceholder_evidence(self):
        for bad in (r.private()["reviewed"]["cold_review"], l.SAMPLER, r.PROTOCOL["kit"],
                    r.sha(b""), r.sha(bytes(32)), "a" * 64):
            with self.subTest(bad=bad):
                doc = r.private()
                doc["reviewed"]["execution_review"] = bad
                args = r.inputs(doc)
                args[0]["reviewed"] = doc["reviewed"]
                self.assertIsNone(release.verify(*args))
                with self.assertRaises(ValueError):
                    release._grant(args[0], args[3], args[4])
        doc = dict(r.private(), opening_sha256="7" * 64)
        args = r.inputs(doc)
        args[0]["opening_sha256"] = doc["opening_sha256"]
        self.assertIsNone(release.verify(*args))
        with self.assertRaises(ValueError):
            release._grant(args[0], args[3], args[4])


class CensusEdges(TestCase):
    def test_interpreter_suffixes_and_runtime_wrappers(self):
        from scripts import t17_census as census
        from tests.contracts.physical_followups.test_t17_census import BIN, add, boundary, image

        for name in ("python3.13td", "python3.13dt", "python3.13-intel64", "python3-intel64",
                     "pypy3.10-c", "ts-node", "tsx", "uv", "uvx", "pipx", "electron", "busybox",
                     "expect", "wish", "awk"):
            with self.subTest(name=name):
                case = boundary()
                add(case, 88, 1, image(BIN + name), "base")
                self.assertFalse(census.clean(*case))

    def test_deny_names_cover_the_same_enclosures_as_bundle_identity(self):
        from scripts import t17_census as census
        from tests.contracts.physical_followups.test_t17_census import add, boundary, image

        for suffix in ("app", "ApPeX", "xpC"):
            with self.subTest(extension=suffix):
                case = boundary()
                code = image(f"/Fixture/CoDeX.{suffix}/Contents/MacOS/Main", "org.example.fixture")
                add(case, 87, 1, code, "base")
                self.assertFalse(census.clean(*case))

    def test_restore_disallows_aliases_and_cross_role_reuse(self):
        from scripts import t17_census as census
        from tests.contracts.physical_followups.test_t17_census import recovery

        for i in (0, 1):
            ctx, seen = recovery()
            seen["events"][0]["record_sha256"] = ctx["apps"][i]["quit_sha256"]
            self.assertFalse(census.restored(ctx, seen))
        ctx, seen = recovery()
        seen["events"][0]["record_sha256"] = ctx["resolution_sha256"]
        self.assertFalse(census.restored(ctx, seen))
        for p, q in (("File", "FILE"), ("Café", "CAFE\u0301")):
            with self.subTest(p=p):
                ctx, seen = recovery()
                for i, name in enumerate((p, q)):
                    ctx["apps"][i]["path"] = seen["events"][i]["path"] = f"/Fixture/{name}.app"
                self.assertFalse(census.restored(ctx, seen))

    def test_census_uses_canonical_lowercase_after_authentication(self):
        from scripts import t17_census as census
        from tests.contracts.physical_followups.test_t17_census import boundary

        boot = "abcde123-aaaa-4111-8111-111111111111"
        for spelling in (boot, boot.upper()):
            ctx, seen = boundary()
            ctx["scope"]["boot"] = seen["scope"]["boot"] = spelling
            self.assertIs(census.clean(ctx, seen), spelling == boot)
