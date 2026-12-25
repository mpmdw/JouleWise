"""Typed item parser, transition and CLI acceptance tests."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts import gen_current, gen_state, render_item_packet as renderer, run_state_items as items, run_state_show
from scripts.run_state_add import LEGACY_MARKER, TOP_MARKER, render_item
from tests.git_fixture import init_git_fixture


ISSUED = 1795000000
EXPIRY = ISSUED + 100
LEGACY = """# Synthetic RUN_STATE

9. **Old nine**
10. **Old ten**
11. **Old eleven**
12. **Old twelve**

20. **Legacy twenty**

19. **Legacy nineteen**

1. **Desks**
2. **Notes**

18. **Legacy eighteen**
"""
EARLY, LATE = LEGACY.split("20. **", 1)
LATE = "20. **" + LATE
POINTER = "owner: lead\nwait: none\nnext_observable: fixture observable"


def doc(typed=(), cutover=21):
    return EARLY + TOP_MARKER + "\n\n" + "".join(typed) + LEGACY_MARKER.format(cutover) + "\n\n" + LATE


def header(number, **changes):
    return {"schema": items.SCHEMA, "number": number, "owner": "lead", "status": "ISSUED",
            "issued_epoch_s": ISSUED, "expires_epoch_s": None, "sets": [], "supersedes": [],
            **changes}


def item(number, *, body="", pointer=None, **changes):
    return render_item(number, f"Item {number}", header(number, **changes), body, pointer) + "\n\n"


def change(target, status, at=ISSUED):
    return {"item": target, "status": status, "at_epoch_s": at}


def codes(text):
    return [error.code for error in items.validate(items.parse(text))]


class RunStateItemsTests(unittest.TestCase):
    def test_r01_legacy_accepts_prose(self):
        parsed = items.parse(LEGACY)
        self.assertIsNone(parsed.cutover)
        self.assertEqual(items.validate(parsed), [])

    def test_r02_item_block_without_markers(self):
        self.assertEqual(codes(LEGACY + item(21)), ["ITEM_BEFORE_CUTOVER"])
        self.assertEqual(codes(LEGACY + "````markdown\n" + item(999) + "````\n"), [])

    def test_r03_valid_reversed_items(self):
        parsed = items.parse(doc([item(23), item(22, status="CLOSED"), item(21, status="DRAFT")]))
        self.assertEqual([entry.number for entry in parsed.items], [23, 22, 21])
        self.assertEqual(items.validate(parsed), [])
        self.assertEqual(items.replay(parsed), {21: "DRAFT", 22: "CLOSED", 23: "ISSUED"})

    def test_r04_duplicate_names_both_lines(self):
        parsed = items.parse(doc([item(22), item(22)]))
        first, second = (entry.line for entry in parsed.items)
        error, = items.validate(parsed)
        self.assertEqual(error.code, "DUPLICATE_NUMBER")
        self.assertIn(f"lines {first} and {second}", error.detail)
        self.assertIn("DUPLICATE_NUMBER", codes(doc([item(20)])))

    def test_r05_header_number_disagrees_with_heading(self):
        self.assertEqual(codes(doc([item(22).replace("22. **", "23. **")])), ["NUMBER_MISMATCH"])

    def test_r06_typed_items_must_descend(self):
        self.assertEqual(codes(doc([item(21), item(22)])), ["ORDER"])

    def test_r07_first_item_immediately_follows_marker(self):
        self.assertEqual(codes(doc(["prose\n", item(21)])), ["ORDER"])

    def test_r08_high_number_headings_need_blocks(self):
        self.assertEqual(codes(doc([item(23), "24. **x**\n"])), ["UNTYPED_ITEM"])

    def test_r09_low_number_body_headings_and_fences(self):
        body = "1. **Desks**\n2. **Notes**\n\n````markdown\n999. **Example**\n```item\n````"
        self.assertEqual(codes(doc([item(21, body=body)])), [])

    def test_r10_pointer_before_item_keeps_selection(self):
        typed = doc([item(22), item(21, pointer=POINTER)])
        self.assertEqual(codes(typed), [])
        legacy = LEGACY + f"\n21. **Item 21**\n\n```pointer\n{POINTER}\n```\n"
        actual = json.loads(gen_current.render(typed))
        self.assertEqual(actual.pop("open_items"), items.open_items(items.parse(typed)))
        self.assertEqual({**actual, "open_items": []}, json.loads(gen_current.render(legacy)))

    def test_r11_invalid_placement_and_second_block(self):
        valid = item(21)
        for broken, code in (
            (valid.replace("```item", "prose\n```item"), "MISPLACED_ITEM_BLOCK"),
            (valid.removesuffix("```\n\n"), "MISPLACED_ITEM_BLOCK"),
            (valid + valid.split("\n\n", 1)[1], "SECOND_ITEM_BLOCK"),
        ):
            with self.subTest(code=code, broken=broken):
                self.assertIn(code, codes(doc([broken])))

    def test_r12_json_and_canonical_format(self):
        original = item(21)
        for raw, code in (
            ("{", "BAD_JSON"),
            ('{"number": 21, "number": 21}', "BAD_JSON"),
            ('{"number": NaN}', "BAD_JSON"),
            ('{"number": Infinity}', "BAD_JSON"),
            ('{"number": 1e999}', "BAD_JSON"),
            (json.dumps(header(21), sort_keys=True, separators=(",", ":")), "NONCANONICAL"),
            (json.dumps(header(21)), "NONCANONICAL"),
        ):
            with self.subTest(raw=raw):
                self.assertIn(code, codes(doc([original.replace(items.canonical(header(21)), raw)])))

    def test_r13_exact_keys_and_closed_enums(self):
        valid = header(21)
        variations = [{k: v for k, v in valid.items() if k != removed} for removed in valid]
        variations += [{**valid, **bad} for bad in (
            {"unknown": False}, {"status": "ARMED"}, {"owner": "builder"},
            {"sets": [change(19, "SUPERSEDED")]},
            {"sets": [{**change(19, "VOID"), "extra": 1}]},
            {"supersedes": ["19", "19"]},
        )]
        for variation in variations:
            with self.subTest(header=variation):
                self.assertEqual(codes(doc([render_item(21, "Item", variation, "", None) + "\n"])), ["SCHEMA"])

    def test_r14_epoch_type_and_bounds(self):
        for value in (float(ISSUED), True, gen_current.MIN_EPOCH - 1, 1924992000):
            for fields in ({"issued_epoch_s": value}, {"expires_epoch_s": value},
                           {"sets": [change(19, "ISSUED", value)]}):
                with self.subTest(fields=fields):
                    self.assertEqual(codes(doc([item(21, **fields)])), ["BAD_TIME"])

    def test_r15_expiry_order_and_closed_expiry(self):
        for expiry in (ISSUED, ISSUED - 1):
            self.assertEqual(codes(doc([item(21, expires_epoch_s=expiry)])), ["EXPIRY_ORDER"])
        self.assertEqual(codes(doc([item(21, status="CLOSED", expires_epoch_s=EXPIRY)])), ["SCHEMA"])

    def test_r16_letter_suffix(self):
        self.assertEqual(codes(doc([item(23).replace("23.", "23b.")])), ["LETTER_SUFFIX"])

    def test_r17_markers(self):
        valid = doc()
        legacy = LEGACY_MARKER.format(21)
        for broken in (valid.replace(TOP_MARKER, ""), valid.replace(legacy, ""),
                       valid.replace(TOP_MARKER, TOP_MARKER + "\n" + TOP_MARKER),
                       valid.replace(legacy, legacy + "\n" + legacy),
                       EARLY + legacy + "\n" + TOP_MARKER + "\n" + LATE,
                       doc(cutover="x"), doc(cutover=20)):
            with self.subTest(text=broken):
                self.assertIn("MARKER", codes(broken))

    def test_r18_exhaustive_transition_matrix(self):
        def transition(number, to):
            fields = ({"supersedes": ["21"]} if to == "SUPERSEDED"
                      else {"sets": [change(21, to, EXPIRY)]})
            return item(number, status="CLOSED", issued_epoch_s=EXPIRY, **fields)

        for start, legal in items.LEGAL.items():
            initial = start if start in items.INITIAL else "ISSUED"
            # The transition matrix tests legality at the expiry boundary.
            # A fixture that reaches ARMED must do so before that boundary.
            history = [item(21, status=initial, expires_epoch_s=None if initial == "CLOSED" else EXPIRY)]
            if start == "ARMED":
                history.insert(0, item(22, status="CLOSED", sets=[change(21, "ARMED")]))
            elif start != initial:
                history.insert(0, transition(22, start))
            for target in items.LEGAL:
                with self.subTest(start=start, target=target):
                    attempt = transition(23, target)
                    if target == "DRAFT":
                        # DRAFT is impossible to encode as an action. Exercise
                        # the replay guard directly, using a parsed typed item.
                        parsed = items.parse(doc([attempt, *history]))
                        errors = []
                        items._replay(parsed, list(parsed.items), errors)
                        self.assertEqual([e.code for e in errors], ["ILLEGAL_TRANSITION"])
                        self.assertEqual(items.validate(parsed)[0].code, "SCHEMA")
                    elif start == "ISSUED" and target == "ARMED":
                        self.assertEqual(codes(doc([item(23, sets=[change(21, target)]), *history])), [])
                    else:
                        self.assertEqual(codes(doc([attempt, *history])), [] if target in legal else ["ILLEGAL_TRANSITION"])

    def test_r19_supersedes_typed_legacy_missing_and_terminal(self):
        for target, expected in (("21", []), ("19", []), ("999", ["DANGLING_REF"])):
            parsed = items.parse(doc([item(23, supersedes=[target]), item(21)]))
            self.assertEqual([e.code for e in items.validate(parsed)], expected)
            if not expected:
                recorded = items.replay(parsed)
                self.assertEqual(recorded[21], "SUPERSEDED" if target == "21" else "ISSUED")
                self.assertNotIn(19, recorded)
        self.assertEqual(codes(doc([item(23, supersedes=["21"]), item(22, sets=[change(21, "VOID")]),
                                    item(21)])), ["ILLEGAL_TRANSITION"])

    def test_r20_set_targets(self):
        for target, code in ((19, "LEGACY_TARGET"), (22, "FORWARD_REF"), (23, "FORWARD_REF"),
                             (999, "DANGLING_REF")):
            with self.subTest(target=target):
                self.assertEqual(codes(doc([item(23), item(22, sets=[change(target, "VOID")]),
                                            item(21)])), [code])

    def test_r21_arm_expiry_boundary(self):
        for at, expected in ((EXPIRY - 1, []), (EXPIRY, ["ARM_AFTER_EXPIRY"])):
            self.assertEqual(codes(doc([item(22, issued_epoch_s=EXPIRY, sets=[change(21, "ARMED", at)]),
                                        item(21, expires_epoch_s=EXPIRY)])), expected)

    def test_r22_expire_needs_reached_expiry(self):
        for expiry in (None, EXPIRY):
            self.assertEqual(codes(doc([item(22, issued_epoch_s=EXPIRY, sets=[change(21, "EXPIRED", EXPIRY - 1)]),
                                        item(21, expires_epoch_s=expiry)])), ["EARLY_EXPIRY"])

    def test_r23_change_time_bounds(self):
        for issued, at, prior in ((EXPIRY, ISSUED - 1, []), (EXPIRY, ISSUED, [change(21, "ARMED", ISSUED + 1)]),
                                  (ISSUED, EXPIRY, [])):
            transition = "CLOSED" if prior else "ARMED"
            self.assertEqual(codes(doc([item(22, issued_epoch_s=issued, sets=[*prior, change(21, transition, at)]),
                                        item(21)])), ["TIME_ORDER"])
        self.assertEqual(codes(doc([item(22, issued_epoch_s=ISSUED - 1, supersedes=["21"]), item(21)])), ["TIME_ORDER"])

    def test_r24_derivation_and_cli(self):
        text = doc([item(26, status="CLOSED", sets=[change(22, "ARMED")], supersedes=["21"]),
                    item(24, expires_epoch_s=EXPIRY), item(23, status="DRAFT", expires_epoch_s=EXPIRY),
                    item(22, expires_epoch_s=EXPIRY), item(21)])
        parsed = items.parse(text)
        self.assertEqual(items.derive(parsed, EXPIRY - 1), items.replay(parsed))
        self.assertEqual(items.derive(parsed, EXPIRY), {21: "SUPERSEDED", 22: "ARMED", 23: "EXPIRED",
                                                       24: "EXPIRED", 26: "CLOSED"})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "RUN_STATE.md"
            path.write_text(text, encoding="utf-8")

            def cli(command, *args):
                return items.main([command, "--run-state", str(path), *args])

            output, errors = StringIO(), StringIO()
            with redirect_stdout(output), redirect_stderr(errors):
                self.assertEqual(cli("check"), 0)
                self.assertEqual(cli("status", "--as-of-epoch", str(EXPIRY)), 0)
                path.write_text(doc([item(22), item(22)]), encoding="utf-8")
                self.assertEqual(cli("check"), 2)
            self.assertEqual(output.getvalue().splitlines(), [
                "26 CLOSED owner=lead expires=none", f"24 EXPIRED owner=lead expires={EXPIRY}",
                f"23 EXPIRED owner=lead expires={EXPIRY}", f"22 ARMED owner=lead expires={EXPIRY}",
                "21 SUPERSEDED owner=lead expires=none superseded_by=26",
            ])
            self.assertRegex(errors.getvalue(), r"^RUN_STATE line \d+: DUPLICATE_NUMBER: .+")

    def test_r25_live_repository(self):
        self.assertEqual(items.main(["check"]), 0)

    def test_check_refuses_typed_item_hidden_by_its_own_closing_fence(self):
        hidden = doc([item(405, status="CLOSED", body="```\nunterminated"), item(404)], cutover=404)
        expected_line = hidden.splitlines().index("404. **Item 404**") + 1
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "RUN_STATE.md"
            path.write_text(hidden, encoding="utf-8")
            errors = StringIO()
            with redirect_stderr(errors):
                self.assertEqual(items.main(["check", "--run-state", str(path)]), 2)
            self.assertIn(f"RUN_STATE line {expected_line}: HIDDEN_ITEM:", errors.getvalue())
        with self.assertRaisesRegex(gen_current.PointerError, "HIDDEN_ITEM"):
            gen_current.render(hidden)
        unclosed = hidden.replace("```\nunterminated", "~~~\nunterminated")
        self.assertIn("UNCLOSED_FENCE", codes(unclosed))

        for opener, closer in (("````markdown", "````"), ("~~~markdown", "~~~")):
            with self.subTest(opener=opener):
                example = f"{opener}\n{item(404)}{closer}"
                valid = doc([item(405, status="CLOSED", body=example), item(404)], cutover=404)
                parsed = items.parse(valid)
                self.assertEqual(items.validate(parsed), [])
                self.assertEqual([entry.number for entry in parsed.items], [405, 404])

    def test_r26_schema_matches_runtime_enums_and_epoch_bounds(self):
        schema = json.loads((gen_current.ROOT / "docs/process/run_state_item.schema.json").read_text())
        properties = schema["properties"]
        self.assertEqual(tuple(properties["owner"]["enum"]), items.OWNERS)
        self.assertEqual(tuple(properties["status"]["enum"]), items.INITIAL)
        self.assertEqual(tuple(properties["sets"]["items"]["properties"]["status"]["enum"]), items.SETTABLE)
        epoch = schema["$defs"]["epoch"]
        self.assertEqual((epoch["minimum"], epoch["maximum"]), (gen_current.MIN_EPOCH, gen_current.MAX_EPOCH))


class RunStateShowTests(unittest.TestCase):
    GATES = "## Active Global Work-Selection Gates\n\nA global constraint applies."
    CARD = "## ACTIVE_STOP_CARD\n\nStatus: ACTIVE — [card](docs/stop_cards/x.md).\n\n" + GATES
    REGION = f"{gen_state.RS_BEGIN}\n{CARD}\n\n## Restart By Machine-State Lane\n\n{gen_state.RS_END}\n"
    NESTED = "Before the list.\n1. **First step.** Do this.\n2. **Second step.** Then this."

    def run_show(self, text, *args):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "RUN_STATE.md"
            path.write_text(text, encoding="utf-8")
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = run_state_show.main([*args, "--run-state", str(path)])
        return code, out.getvalue(), err.getvalue()

    def typed_doc(self):
        return doc([item(22, supersedes=["21"]), item(21, body=self.NESTED, pointer=POINTER)]) + self.REGION

    def test_default_prints_stop_card_then_highest_item(self):
        code, out, _ = self.run_show(self.typed_doc())
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith(self.CARD + "\n\n[run_state_show] item 22 typed status=ISSUED lines="))
        self.assertTrue(out.endswith("\n" + item(22, supersedes=["21"]).rstrip("\n") + "\n"))

    def test_typed_item_keeps_a_numbered_list_in_its_body(self):
        code, out, _ = self.run_show(self.typed_doc(), "21")
        self.assertEqual(code, 0)
        self.assertIn("item 21 typed status=SUPERSEDED superseded_by=22 ", out)
        self.assertTrue(out.endswith("\n" + item(21, body=self.NESTED, pointer=POINTER).rstrip("\n") + "\n"))

    def test_head_stops_after_the_header(self):
        code, out, _ = self.run_show(self.typed_doc(), "21", "--head")
        self.assertEqual(code, 0)
        self.assertIn("(head only)\n", out)
        self.assertTrue(out.endswith("\n" + item(21, pointer=POINTER).rstrip("\n") + "\n"))
        trailing = self.typed_doc().replace(self.NESTED, "```pointer\nextra: ignored\n```")
        code, shorter, _ = self.run_show(trailing, "21", "--head")
        self.assertEqual(code, 0)
        self.assertTrue(shorter.endswith("\n" + item(21, pointer=POINTER).rstrip("\n") + "\n"))

    def test_legacy_item_says_where_it_was_cut(self):
        code, out, _ = self.run_show(self.typed_doc(), "20")
        self.assertEqual(code, 0)
        self.assertIn("item 20 legacy status=none (prose, end not marked; cut at heading 19) ", out)
        self.assertTrue(out.endswith("\n20. **Legacy twenty**\n"))
        _, out, _ = self.run_show(self.typed_doc(), "12")
        self.assertIn("cut at the typed region) ", out)
        self.assertTrue(out.endswith("\n12. **Old twelve**\n"))

    def test_highest_legacy_item_without_a_typed_region(self):
        code, out, _ = self.run_show(LEGACY + self.REGION)
        self.assertEqual(code, 0)
        self.assertIn("] item 20 legacy ", out)
        code, out, _ = self.run_show(LEGACY + self.REGION, "18")
        self.assertEqual(code, 0)
        self.assertIn("cut at the generated region)", out)
        self.assertTrue(out.endswith("\n18. **Legacy eighteen**\n"))

    def test_absent_and_ambiguous_numbers_have_their_own_codes(self):
        # A list number inside a typed item names a line of that item, never an item.
        text = self.typed_doc().replace("1. **Desks**", "18. **Desks**").replace("2. **Notes**\n", "")
        for wanted, code, detail in (("2", 3, "no item 2"), ("99", 3, "no item 99"),
                                     ("18", 4, "ambiguous: legacy headings on lines ")):
            with self.subTest(wanted=wanted):
                got, out, err = self.run_show(text, wanted)
                self.assertEqual(got, code)
                self.assertIn(detail, err)
                self.assertEqual(out, self.CARD + "\n\n")

    def test_malformed_state_or_stop_card_prints_no_item(self):
        good = self.typed_doc()
        cases = (good.replace('"owner": "lead"', '"owner": "nobody"', 1), good.replace(self.REGION, ""),
                 good.replace("Status: ACTIVE", "ACTIVE"), good + self.REGION,
                 good.replace("Status: ACTIVE", "Status: MAYBE"),
                 good.replace("[card](docs/stop_cards/x.md).", " "),
                 good.replace(self.GATES, ""), good.replace("A global constraint applies.", " "),
                 good.replace(self.GATES, self.GATES + "\n" + self.GATES),
                 good.replace(self.REGION, "    " + self.REGION),
                 good.replace(self.REGION, "\n```md\n" + self.REGION + "```\n"))
        for text in cases:
            with self.subTest(tail=text[-60:]):
                code, out, err = self.run_show(text)
                self.assertEqual(code, 2)
                self.assertTrue(err)
                self.assertNotIn("[run_state_show]", out)

    def test_live_highest_item_matches_the_file(self):
        text = (gen_current.ROOT / "RUN_STATE.md").read_text(encoding="utf-8")
        kernel, _ = gen_state.load_kernel(str(gen_current.ROOT / gen_state.KERNEL_REL))
        card = run_state_show.stop_card(text, "RUN_STATE.md")
        self.assertIn("\n".join(gen_state._render_global_gates(kernel)), card)
        self.assertEqual(card, run_state_show.stop_card(gen_state.render_run_state(kernel), "generated"))
        shown = run_state_show.show(text, None, ISSUED).partition("\n")[2]
        parsed = items.parse(text)
        self.assertTrue(shown.startswith(parsed.items[0].heading + "\n"))
        self.assertIn("\n" + shown + "\n", text)
        self.assertIn(items.canonical(parsed.items[0].header), shown)


PACKET_SCRIPT = gen_current.ROOT / "scripts/render_item_packet.py"
DEADLINE = "2026-12-06T22:37:10-08:00"
COUNTED_DEADLINE = "2026-12-07T13:47:10-08:00"
N1_QUEUE_EXPIRY = "2026-12-10T11:00:00-08:00"
N1_CONDITIONS = [
    "predecessor_checked", "predecessor_go", "freeze_ok", "freeze_before_t0",
    "queue_date", "no_newer_hold",
]


class RenderItemPacketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.repo = Path(scratch.name)
        init_git_fixture(cls.repo, "-q", "--object-format=sha1")
        cls.git("config", "user.name", "Synthetic fixture")
        cls.git("config", "user.email", "fixture@example.invalid")
        cls.git("config", "core.hooksPath", "/dev/null")
        cls.git("config", "commit.gpgsign", "false")

        cls.n1_sources = {}
        queue_spans = []
        for span, earliest in (("n1-edge-smoke", "2026-12-05"),
                               ("n1-edge-s3", "2026-12-07"), ("n1-edge-s4", "2026-12-07")):
            cls.n1_sources[span] = {
                "kit": cls.source(f"kits-a/{span}-{{sha}}.json", span.encode()),
            }
            kit = cls.n1_sources[span]["kit"]
            queue_spans.append({"span_id": span, "not_before": earliest,
                                "kit": {**kit, "path": PurePosixPath(kit["path"]).name}})
        cls.shared = {
            "kit_index": cls.source("kits-a.index.json", b"synthetic kit index\n"),
            "queue": cls.queue_source(queue_spans),
        }
        cls.original_launcher = cls.source("scripts/cadence_legs_runner.py", b"# Synthetic original launcher\n")
        cls.pack = cls.source("configs/campaigns/bytes-s11-p1/plan_tree.json", b"synthetic plan\n")
        cls.git("add", ".")
        cls.git("commit", "-qm", "Synthetic Git sources")
        cls.source_commit = cls.git("rev-parse", "HEAD")

        # After this commit the pack is missing and the kit index is a symlink.
        cls.changed_queue = cls.source(cls.shared["queue"]["path"],
                                       json.dumps({"spans": queue_spans, "expires_at": N1_QUEUE_EXPIRY},
                                                  indent=2).encode())
        cls.changed_kit = cls.source(cls.n1_sources["n1-edge-s3"]["kit"]["path"], b"changed kit\n")
        cls.replacement_launcher = cls.source("scripts/cadence_legs_runner.py", b"# Synthetic replacement launcher\n")
        other_kit = cls.source("kits-a/n1-edge-s3-{sha}.json", b"separate generator run\n")
        other_kit["path"] = PurePosixPath(other_kit["path"]).name
        cls.other_queue = cls.queue_source([
            {**row, "kit": other_kit} if row["span_id"] == "n1-edge-s3" else row for row in queue_spans
        ])
        cls.early_queue = cls.queue_source(queue_spans, "2026-12-07T11:00:00-08:00")
        cls.boundary_queue = cls.queue_source(queue_spans, "2026-12-07T13:30:00-08:00")
        cls.invalid_expiry_queue = cls.queue_source(queue_spans, "2026-12-07T16:00:00")
        cls.duplicate_span_queue = cls.queue_source([*queue_spans, queue_spans[1]])
        (cls.repo / cls.pack["path"]).unlink()
        index = cls.repo / cls.shared["kit_index"]["path"]
        index.unlink()
        index.symlink_to("synthetic-target")
        cls.git("add", "-A")
        cls.git("commit", "-qm", "Synthetic replacement sources")
        cls.next_commit = cls.git("rev-parse", "HEAD")

    @classmethod
    def git(cls, *args):
        return subprocess.check_output(["git", *args], cwd=cls.repo, text=True).strip()

    @classmethod
    def source(cls, pattern, raw):
        digest = sha256(raw).hexdigest()
        path = pattern.format(sha=digest)
        target = cls.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        return {"path": path, "sha256": digest}

    @classmethod
    def queue_source(cls, spans, expires_at=N1_QUEUE_EXPIRY):
        return cls.source("kits-a/queue-{sha}.json",
                          json.dumps({"spans": spans, "expires_at": expires_at}).encode())

    def n1(self, span="n1-edge-smoke"):
        deadline = DEADLINE if span == "n1-edge-smoke" else COUNTED_DEADLINE
        return {
            "campaign": "n1-edge-v1",
            "span": span,
            "pin": self.source_commit,
            "digests": {role: entry.copy()
                        for role, entry in (self.shared | self.n1_sources[span]).items()},
            "band": "afternoon",
            "kind": "arm",
            "action": "issue",
            "predecessor_item": "768",
            "continue_predicates": (
                ["predecessor_checked", "no_newer_hold"] if span == "n1-edge-smoke" else N1_CONDITIONS.copy()
            ),
            "refusal_keys": ["digest_mismatch", "n1_stop"],
            "arm_by": deadline,
            "pointer": {"wait": "none", "deadline": deadline},
        }

    def bytes_pack(self):
        return {
            "campaign": "bytes-oos",
            "span": "bytes-s11-p1",
            "pin": self.source_commit,
            "digests": {"pack_plan": self.pack.copy()},
            "band": "n1_safe_gap",
            "kind": "arm",
            "action": "issue",
            "predecessor_item": "774",
            "continue_predicates": ["predecessor_checked", "pack_order", "n1_gap"],
            "refusal_keys": ["digest_mismatch", "pack_refused"],
            "arm_by": DEADLINE,
            "pointer": {"wait": "none", "deadline": DEADLINE},
        }

    def cli(self, packet, mode="issue"):
        return subprocess.run(
            [sys.executable, "-B", str(PACKET_SCRIPT), mode],
            cwd=gen_current.ROOT if mode == "replay-754" else self.repo,
            input=json.dumps(packet), capture_output=True, text=True,
        )

    def accepted(self, packet, mode="issue"):
        result = self.cli(packet, mode)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def refused(self, packet, reason, mode="issue"):
        result = self.cli(packet, mode)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertRegex(result.stderr, r"\AREFUSED [^\n]+\n\Z")
        self.assertIn(reason, result.stderr)

    def test_refused_helper_rejects_crashes_with_matching_text(self):
        traceback = 'Traceback (most recent call last):\n    deadline = pointer["deadline"]\nKeyError: \'deadline\'\n'
        for status in (1, 2):
            with self.subTest(status=status), mock.patch.object(
                self, "cli", return_value=subprocess.CompletedProcess([], status, "", traceback)
            ):
                with self.assertRaises(AssertionError):
                    self.refused({}, "pointer")

    def test_754_renders_from_the_pinned_public_attestation(self):
        packet = self.accepted({"runtime_sha256": renderer.HISTORICAL_SHA256}, "replay-754")
        self.assertIn("Historical replay of item 754", packet["heading"])
        self.assertIn("capture-free", packet["body"])
        self.assertIn(renderer.HISTORICAL_COMMIT, packet["body"])
        self.assertIn(renderer.HISTORICAL_SHA256, packet["body"])
        self.assertNotIn("deadline:", packet["pointer"])
        self.assertEqual(packet["supersedes"], ["751"])

    def test_751_abbreviation_and_full_length_transcription_error_refuse(self):
        digest = renderer.HISTORICAL_SHA256
        for shortened in ("69548008...232", digest[:63], digest[:8]):
            with self.subTest(digest=shortened):
                self.refused({"runtime_sha256": shortened}, "full SHA-256", "replay-754")
        self.refused({"runtime_sha256": digest[:-1] + "d"}, "SHA-256 mismatch", "replay-754")

    def test_short_hex_issue_digests_refuse(self):
        for packet, role in ((self.bytes_pack(), "pack_plan"), (self.n1(), "kit_index")):
            with self.subTest(role=role):
                packet["digests"][role]["sha256"] = packet["digests"][role]["sha256"][:63]
                self.refused(packet, f"invalid full SHA-256 for {role}")

    def test_764_to_769_reissue_requires_explicit_supersession(self):
        packet = self.n1()
        packet["action"] = "reissue"
        self.refused(packet, "re-issue must name a superseded item")
        packet["supersedes"] = []
        self.refused(packet, "re-issue must name a superseded item")
        packet["supersedes"] = ["764"]
        rendered = self.accepted(packet)
        self.assertIn("re-issued", rendered["heading"])
        self.assertIn("Supersedes item 764.", rendered["body"])
        self.assertEqual(rendered["supersedes"], ["764"])

    def test_arm_deadline_refuses_one_second_off_or_either_field_alone(self):
        for arm_by, deadline, reason in (
            (DEADLINE, "2026-12-06T22:37:11-08:00", "pointer deadline differs from arm_by"),
            (DEADLINE, None, "supplied together"),
            (None, DEADLINE, "supplied together"),
            (None, None, "require arm_by and pointer deadline"),
        ):
            with self.subTest(arm_by=arm_by, deadline=deadline):
                packet = self.n1()
                if arm_by is None:
                    del packet["arm_by"]
                if deadline is not None:
                    packet["pointer"]["deadline"] = deadline
                else:
                    del packet["pointer"]["deadline"]
                self.refused(packet, reason)

    def test_equal_instants_with_different_offsets_pass_the_pointer_parser(self):
        packet = self.n1()
        packet["pointer"]["deadline"] = "2026-12-07T06:37:10Z"
        rendered = self.accepted(packet)
        item = render_item(
            769, rendered["heading"], header(769, owner=rendered["owner"]),
            rendered["body"], rendered["pointer"],
        )
        current = json.loads(gen_current.render(doc([item + "\n\n"], cutover=769)))
        self.assertEqual(current["source_item"], "769")
        self.assertIsNone(current["armed"])
        self.assertEqual(current["wait"]["deadline_epoch_s"], 1796625430)
        self.assertIn(f"Arm by `{DEADLINE}`.", rendered["body"])

    def test_capture_free_may_omit_both_times_and_cannot_declare_an_arm(self):
        packet = self.bytes_pack()
        packet["kind"] = "capture_free"
        del packet["arm_by"]
        del packet["pointer"]["deadline"]
        rendered = self.accepted(packet)
        self.assertIn("authorizes no arm", rendered["body"])
        self.assertNotIn("deadline:", rendered["pointer"])
        self.refused({**packet, "arm_by": DEADLINE}, "supplied together")
        self.refused({**packet, "pointer": {"wait": "none", "deadline": DEADLINE}}, "supplied together")
        self.refused({**packet, "pointer": {"wait": "none", "armed": "synthetic"}},
                     "pointer has missing or unrecognized fields")
        self.refused({**packet, "pointer": {"wait": "result_json_exists"}}, "pointer wait")
        n1 = {**self.n1(), "refusal_keys": ["preflight_unspent"]}
        self.accepted(n1)
        self.refused({**n1, "kind": "capture_free"}, "refusal key")

    def test_git_digests_use_each_named_commit_even_if_the_checkout_differs(self):
        packet = self.n1()
        packet["pin"] = self.next_commit
        for entry in packet["digests"].values():
            entry["commit"] = self.source_commit
        rendered = self.accepted(packet)
        self.assertIn(f"Execution pin `{self.next_commit}`", rendered["body"])
        self.assertIn(f"`{self.source_commit}:{self.shared['queue']['path']}`", rendered["body"])

    def test_execution_source_overrides_must_also_match_the_pin(self):
        packet = self.n1()
        packet["pin"] = self.next_commit
        for entry in packet["digests"].values():
            entry["commit"] = self.source_commit
        packet["digests"]["launcher"] = {**self.original_launcher, "commit": self.source_commit}
        path = self.original_launcher["path"]
        self.refused(packet, f"SHA-256 mismatch for launcher at {self.next_commit}:{path}")

        packet["digests"]["launcher"] = self.replacement_launcher.copy()
        rendered = self.accepted(packet)
        self.assertIn(f"`{self.next_commit}:{path}`", rendered["body"])

    def test_n1_queue_must_name_the_verified_kit_for_both_packet_kinds(self):
        packet = self.n1("n1-edge-s3")
        packet["digests"]["queue"] = {**self.other_queue, "commit": self.next_commit}
        self.refused(packet, "queue kit differs from the verified kit")
        packet["kind"] = "capture_free"
        del packet["arm_by"]
        del packet["pointer"]["deadline"]
        self.refused(packet, "queue kit differs from the verified kit")

        packet["digests"]["queue"] = {**self.duplicate_span_queue, "commit": self.next_commit}
        self.refused(packet, "queue must name exactly one row")

    def test_n1_arm_queue_expiry_is_inclusive_and_requires_an_offset(self):
        packet = self.n1("n1-edge-s3")
        packet["digests"]["queue"] = {**self.early_queue, "commit": self.next_commit}
        self.refused(packet, "arm_by is after the verified N1 queue expiry")
        packet["digests"]["queue"] = {**self.invalid_expiry_queue, "commit": self.next_commit}
        self.refused(packet, "invalid verified N1 queue expires_at")

        packet["digests"]["queue"] = {**self.boundary_queue, "commit": self.next_commit}
        packet["arm_by"] = packet["pointer"]["deadline"] = "2026-12-07T13:30:01-08:00"
        self.refused(packet, "arm_by is after the verified N1 queue expiry")
        packet["arm_by"] = packet["pointer"]["deadline"] = "2026-12-07T21:30:00Z"
        self.accepted(packet)

    def test_movable_hex_branch_is_neither_an_execution_nor_a_source_commit(self):
        branch = "a" * 64
        self.git("branch", branch, self.source_commit)
        issue = self.n1()
        source = self.n1()
        source["digests"]["kit"]["commit"] = branch
        for entry in issue["digests"].values():
            entry["commit"] = self.source_commit
        issue["pin"] = branch

        for revision in (self.source_commit, self.next_commit):
            self.git("branch", "-f", branch, revision)
            self.assertEqual(self.git("rev-parse", branch), revision)
            for field, packet in (("pin", issue), ("source commit", source)):
                with self.subTest(revision=revision, field=field):
                    self.refused(packet, "exact full Git commit ID")

    def test_changed_content_cannot_keep_its_original_filename_digest(self):
        for role, changed in (("queue", self.changed_queue), ("kit", self.changed_kit)):
            with self.subTest(role=role):
                packet = self.n1("n1-edge-s3")
                original = packet["digests"][role]
                self.assertEqual(original["path"], changed["path"])
                packet["digests"][role] = {**changed, "commit": self.next_commit}
                self.refused(packet, f"{role} filename SHA-256 differs")
                packet["digests"][role] = {**original, "commit": self.next_commit}
                self.refused(packet, f"SHA-256 mismatch for {role}")

    def test_counted_span_deadline_checks_band_cutoff_and_queue_date(self):
        for deadline, reason in ((DEADLINE, "outside the N1 afternoon band"),
                                 ("2026-12-07T13:47:11-08:00", "outside the N1 afternoon band"),
                                 ("2026-12-06T13:47:10-08:00", "earlier than the queue date")):
            with self.subTest(deadline=deadline):
                packet = self.n1("n1-edge-s3")
                packet["arm_by"] = packet["pointer"]["deadline"] = deadline
                self.refused(packet, reason)

        packet = self.n1("n1-edge-s4")
        packet["arm_by"] = packet["pointer"]["deadline"] = "2026-12-07T21:47:10Z"
        self.accepted(packet)

    def test_n1_operational_band_boundaries(self):
        for span, band, day, outside, boundary in (
            ("n1-edge-smoke", "afternoon", "2026-12-06", "22:37:11", "22:37:10"),
            ("n1-edge-s3", "afternoon", "2026-12-07", "13:14:59", "13:15:00"),
            ("n1-edge-s3", "morning", "2026-12-07", "02:34:59", "02:35:00"),
            ("n1-edge-s3", "morning", "2026-12-07", "10:40:01", "10:40:00"),
        ):
            with self.subTest(span=span, band=band, outside=outside):
                packet = {**self.n1(span), "band": band}
                packet["arm_by"] = packet["pointer"]["deadline"] = f"{day}T{outside}-08:00"
                self.refused(packet, f"outside the N1 {band} band")
                packet["arm_by"] = packet["pointer"]["deadline"] = f"{day}T{boundary}-08:00"
                self.accepted(packet)

    def test_bytes_arm_deadline_precedes_the_exclusive_t0_cutoff(self):
        packet = self.bytes_pack()
        for deadline in ("2026-12-12T00:00:00Z", "2026-12-11T16:00:01-08:00"):
            with self.subTest(deadline=deadline):
                packet["arm_by"] = packet["pointer"]["deadline"] = deadline
                self.refused(packet, "arm_by must precede the exclusive BYTES T0 cutoff")
        packet["arm_by"] = packet["pointer"]["deadline"] = "2026-12-11T15:59:59-08:00"
        self.accepted(packet)

    def test_bytes_and_smoke_require_each_ruling_predicate(self):
        for packet, predicate in ((self.bytes_pack(), "n1_gap"),
                                  (self.bytes_pack(), "pack_order"),
                                  (self.n1(), "no_newer_hold")):
            with self.subTest(predicate=predicate):
                packet["continue_predicates"].remove(predicate)
                self.refused(packet, f"missing continue predicates {predicate}")

    def test_missing_bytes_mismatch_and_symlink_each_refuse(self):
        packet = self.bytes_pack()
        packet["pin"] = self.next_commit
        self.refused(packet, "missing regular Git source")
        packet["pin"] = self.source_commit
        packet["digests"]["pack_plan"]["sha256"] = "0" * 64
        self.refused(packet, "SHA-256 mismatch")
        packet = self.n1()
        packet["pin"] = self.next_commit
        self.refused(packet, "missing regular Git source")

    def test_allowlist_refuses_unknown_fields_names_sources_and_historical_fallback(self):
        packet = self.bytes_pack()
        self.refused({**packet, "registration_value": "synthetic"}, "unrecognized fields")
        self.refused({**packet, "continue_predicates": ["invented_condition"]}, "continue predicate")
        self.refused({**packet, "refusal_keys": ["invented_refusal"]}, "refusal key")
        self.refused({**packet, "digests": {}}, "digests has missing or unrecognized fields")
        packet["digests"]["pack_plan"]["path"] = "RUN_STATE.md"
        self.refused(packet, "allowlisted path")
        self.refused({"runtime_sha256": renderer.HISTORICAL_SHA256},
                     "packet has missing or unrecognized fields")

    def test_supersession_and_refusal_keys_reject_invalid_forms(self):
        for overrides, reason in (
            ({"supersedes": ["764"]}, "supersedes requires action reissue"),
            ({"action": "reissue", "supersedes": ["764", "764"]}, "supersedes must name unique items"),
            ({"action": "reissue", "supersedes": ["x"]}, "invalid superseded item number"),
            ({"refusal_keys": []}, "refusal_keys must name at least one refusal"),
        ):
            with self.subTest(overrides=overrides):
                self.refused({**self.n1(), **overrides}, reason)

        packet = self.n1("n1-edge-s3")
        packet["digests"]["kit"]["path"] = "other/" + PurePosixPath(packet["digests"]["kit"]["path"]).name
        self.refused(packet, "invalid allowlisted path for kit")

    def test_historical_replay_requires_attestation_in_item_753(self):
        digest = renderer.HISTORICAL_SHA256
        text = f"752. **Attestation elsewhere**\n`K/before.runtime.txt` hashes to `{digest}`\n"
        with mock.patch.object(renderer, "_blob", return_value=text.encode()):
            with self.assertRaisesRegex(ValueError, "missing runtime attestation"):
                renderer.replay_754({"runtime_sha256": digest})

    def test_packet_checks_the_generated_pointer_before_returning(self):
        with mock.patch.object(gen_current, "render", side_effect=gen_current.PointerError("invalid test pointer")):
            with self.assertRaisesRegex(gen_current.PointerError, "invalid test pointer"):
                renderer._packet("Test", ["Body"], "Check", "Hold", [])

    def test_s3_s4_and_bytes_handoff_render_their_required_conditions(self):
        for span, predecessor in (("n1-edge-s3", "781"), ("n1-edge-s4", "782")):
            with self.subTest(span=span):
                packet = self.n1(span)
                packet["predecessor_item"] = predecessor
                rendered = self.accepted(packet)
                self.assertIn(span, rendered["heading"])
                self.assertIn(f"item {predecessor}", rendered["heading"])
                self.assertIn("The predecessor has a recorded GO.", rendered["body"])
                self.assertIn("FREEZE_OK", rendered["body"])
                self.assertIn(f"cq-{span}-a1.arm.txt", rendered["pointer"])
                self.refused({**packet, "continue_predicates": ["predecessor_checked"]},
                             "missing continue predicates")
        rendered = self.accepted(self.bytes_pack())
        self.assertIn("bytes-s11-p1", rendered["heading"])
        self.assertIn("at least 60 minutes before", rendered["body"])
        self.assertIn("after NO-GO or N1_STOP reserves no gap.", rendered["body"])
        self.assertIn("with pass 1 before pass 2", rendered["body"])


if __name__ == "__main__":
    unittest.main()
