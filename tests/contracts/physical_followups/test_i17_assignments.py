"""I17 offline contracts. All inputs reconstructed from public design sources."""

from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
import warnings
from unittest.mock import patch

from joulewise.adapters.powermetrics import PowermetricsTelemetryAdapter
from joulewise.schemas import BenchmarkConfig
from scripts import run_campaign


ROOT = Path(__file__).resolve().parents[3]
PLAN = "idle-plan.json"
POLICY = "configs/campaign_policies/quiet_mac_p2_b5.json"
DESIGN = ("DL CL BS AS", "AS BL CS DL", "BL DS AL CS", "CL AL DS BS")
WORKLOAD = {
    "A": "qwen3-1p7b/P2048", "B": "qwen3-1p7b/D42",
    "C": "qwen3-8b/P2048", "D": "qwen3-8b/D42",
}


def encode(document):
    return (json.dumps(document, sort_keys=True, indent=2) + "\n").encode()


def digest(raw):
    return sha256(raw).hexdigest()


def design_files():
    files = {POLICY: (ROOT / POLICY).read_bytes()}
    assignments = []
    for session, order in enumerate(DESIGN, 1):
        group = []
        folder = f"idle/s{session}"
        for block, (letter, arm) in enumerate(order.split(), 1):
            key = WORKLOAD[letter]
            template = key.lower().replace("/", "-") + ".json"
            raw = (ROOT / "configs/campaigns/n1_edge_v1" / template).read_bytes()
            counts = (576, 288, 288, 576) if arm == "L" else (288, 576, 576, 288)
            for position, count in enumerate(counts, 1):
                name = f"idle1217-s{session}-b{block}-p{position}"
                cfg = json.loads(raw)
                cfg["run_id"] = name
                cfg["sampling"]["idle_seconds"] = count / 10
                cfg["run_metadata"]["tags"] = [
                    "idle-followup-v1", "exploratory", f"session-{session}",
                    f"block-{block}", f"position-{position}",
                ]
                filename = name + ".json"
                body = files[f"{folder}/{filename}"] = encode(cfg)
                row = dict(
                    index=len(group) + 1, run_id=name, config=filename,
                    config_sha256=digest(body), block_index=block,
                    position_in_block=position, workload=key, records=count,
                )
                group.append(row)
                assignments.append(dict(session=session, **row))
        files[f"{folder}/order_manifest.json"] = encode(dict(
            schema_version="joulewise.order_manifest.v1", draft_status="offline_only",
            manifest_id=f"idle1217-s{session}", planned_n_bundles=16, executed_order=group,
        ))
    files[PLAN] = encode(dict(
        staged_only=True, seed="jw-idle-followup/2026-12-17/v1",
        policy=dict(path=POLICY, sha256=digest(files[POLICY])), assignments=assignments,
    ))
    return files


def check_packet(files):
    from joulewise.i17_assignments import verify_packet

    return verify_packet(files)


class PacketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = design_files()

    def reject(self, packet):
        with self.assertRaises(ValueError) as caught:
            check_packet(packet)
        self.assertEqual(caught.exception.args, ("i17_packet",))
        self.assertIsNone(caught.exception.__context__)

    def test_reconstruct_authority(self):
        self.assertEqual(len(self.files), 70)
        self.assertEqual(digest(self.files[PLAN]),
                         "edfca7f30973b213d7a762f2a0f234b4833a3396d7883b4efd84cdac96d67696")
        self.assertEqual(digest(self.files[POLICY]),
                         "ba0f7b7f1538fe87f6281362efbba4b05f7dff74b4bfd78e84c98b9e8859bc60")
        policy = json.loads(self.files[POLICY])
        self.assertEqual(policy["post_window_sampling_dwell_s"], 1.0)
        self.assertEqual(policy["idle_admission"],
                         dict(enabled=True, on_fail="abort", retry_attempts=1))

    def test_all_rows_immutable_and_match_runner(self):
        packet = dict(reversed(self.files.items()))
        items = check_packet(packet)
        self.assertEqual(packet, self.files)
        packet.clear()
        self.assertIs(type(items), tuple)
        self.assertEqual(len(items), 64)
        self.assertEqual(len({item[6] for item in items}), 64)
        # Only exercise the stateless timing methods. The normal adapter
        # constructor would read system metadata on this machine.
        adapter = object.__new__(PowermetricsTelemetryAdapter)
        for session in range(1, 5):
            folder = f"idle/s{session}"
            with tempfile.TemporaryDirectory() as tmp:
                for key, body in self.files.items():
                    if key.startswith(folder + "/"):
                        (Path(tmp) / Path(key).name).write_bytes(body)
                entries, issue = run_campaign.load_order_entries(Path(tmp))
                self.assertIsNone(issue)
                paths = sorted(Path(tmp).glob("idle*.json"), reverse=True)
                ordered = run_campaign.apply_order_manifest(paths, entries)
                self.assertEqual(len(ordered), 16)
                for index, (path, entry) in enumerate(zip(ordered, entries, strict=True), 1):
                    row = items[16 * (session - 1) + index - 1]
                    self.assertIs(type(row), tuple)
                    self.assertEqual(tuple(map(type, row)),
                                     (int, int, int, int, str, int, str, str, str))
                    self.assertIsNone(entry.role)
                    self.assertEqual(index, entry.index)
                    self.assertEqual(path.name, entry.config)
                    cfg = BenchmarkConfig.from_mapping(json.loads(path.read_bytes()))
                    self.assertFalse(cfg.config_warnings)
                    count = adapter._idle_count(cfg)
                    block = (index - 1) // 4 + 1
                    pos = (index - 1) % 4 + 1
                    self.assertEqual((block, pos), (entry.block_index, entry.position_in_block))
                    cell = DESIGN[session - 1].split()[block - 1]
                    self.assertEqual(count, 576 if (pos in (1, 4)) == (cell[1] == "L") else 288)
                    self.assertEqual((entry.run_id, entry.workload), (row[6], row[4]))
                    self.assertEqual(entry.to_log(), dict(
                        config=path.name, run_id=row[6], workload=row[4], index=index,
                        block_index=block, position_in_block=pos, model_tag=None, rep=None,
                    ))
                    self.assertEqual(row, (
                        session, index, block, pos, WORKLOAD[cell[0]], count, path.stem,
                        f"{folder}/{path.name}", digest(path.read_bytes()),
                    ))

    def test_every_file_required_with_exact_content_and_path(self):
        for key, raw in self.files.items():
            missing = self.files.copy()
            del missing[key]
            self.reject(missing)
            self.reject({**missing, "./" + key: raw})
            self.reject({**self.files, key: raw + b"\n"})
            if raw.endswith(b"\n"):
                self.reject({**self.files, key: raw[:-1]})
                self.reject({**self.files, key: raw[:-1] + b"\r\n"})
        self.reject({**self.files, "new": b""})
        alias = self.files.copy()
        alias["idle/s2/../s1/order_manifest.json"] = alias.pop("idle/s1/order_manifest.json")
        self.reject(alias)

    def test_no_coordinated_substitution(self):
        plan = json.loads(self.files[PLAN])
        manifest = "idle/s1/order_manifest.json"
        order = json.loads(self.files[manifest])
        key = "idle/s1/" + order["executed_order"][0]["config"]
        cfg = json.loads(self.files[key])
        cfg["sampling"]["idle_seconds"] = 28.8
        raw = encode(cfg)
        for row in (plan["assignments"][0], order["executed_order"][0]):
            row.update(records=288, config_sha256=digest(raw))
        self.reject({**self.files, key: raw, PLAN: encode(plan), manifest: encode(order)})

    def test_offline_order_and_raw_policy(self):
        key = "idle/s4/order_manifest.json"
        order = json.loads(self.files[key])
        for change in (dict(role="primary"), dict(index=True), dict(block_index=1.0)):
            altered = json.loads(self.files[key])
            altered["executed_order"][0].update(change)
            self.reject({**self.files, key: encode(altered)})
        self.reject({**self.files, key: encode(dict(order, draft_status="live"))})
        order["executed_order"].reverse()
        self.reject({**self.files, key: encode(order)})
        bad = self.files[PLAN].replace(b"{", b'{"staged_only":true,', 1)
        self.reject({**self.files, PLAN: bad})
        policy = json.loads(self.files[POLICY])
        policy["post_window_sampling_dwell_s"] = 30.0
        self.reject({**self.files, POLICY: encode(policy)})

    def test_exact_builtin_types_and_limits(self):
        class Foreign(dict):
            def items(self):
                raise AssertionError("unexpected mapping call")

        class Key(str):
            pass

        class Body(bytes):
            pass

        for obj in [None, [], Foreign(self.files), self.files.items()]:
            self.reject(obj)
        for obj in [0, True, b"x" * 32769, b"\xff", bytearray(self.files[PLAN]),
                    memoryview(self.files[PLAN]), Body(self.files[PLAN]), None]:
            self.reject({**self.files, PLAN: obj})
        for key in (Key(PLAN), b"plan", None, "\ud800", "k" * 129):
            packet = self.files.copy()
            packet[key] = packet.pop(PLAN)
            self.reject(packet)

    def test_never_compare_unvalidated_keys_on_sparse_input(self):
        class Unknown:
            ready = False

            def __hash__(self):
                return 1

            def __eq__(self, other):
                if self.ready:
                    raise AssertionError("comparison before type check")
                return self is other

        packet = {str(i): b"" for i in range(168)}
        left, right = Unknown(), Unknown()
        packet[left] = packet[right] = b""
        for i in range(100):
            del packet[str(i)]
        left.ready = right.ready = True
        self.assertEqual(len(packet), 70)
        self.reject(packet)

    def test_counts_and_bounds_precede_hashing(self):
        key = "idle/s4/order_manifest.json"
        remainder = self.files.copy()
        body = remainder.pop(key)
        with patch("joulewise.i17_assignments.sha256", side_effect=AssertionError("early hash")):
            self.reject(remainder)
            self.reject({**self.files, "extra": body})
            self.reject({**remainder, "a" * 129: body})
            self.reject({**self.files, key: b" " * 32769})
            self.reject({**self.files, key: bytearray(body)})

    def test_validation_finishes_before_hashing_even_for_equal_builtin_values(self):
        class Key(str):
            pass

        class Body(bytes):
            pass

        name = "idle/s4/order_manifest.json"
        rest = self.files.copy()
        value = rest.pop(name)
        for key, content in ((Key(name), value), (7, value), (name, Body(value))):
            packet = {**rest, key: content}
            with self.subTest(key=type(key), content=type(content)), patch(
                "joulewise.i17_assignments.sha256", side_effect=AssertionError("early hash")
            ) as hashed:
                self.reject(packet)
                hashed.assert_not_called()

    def test_sparse_text_subclass_refused_before_comparison(self):
        class Text(str):
            ready = False

            def __hash__(self):
                return 1

            def __eq__(self, other):
                if self.ready:
                    raise AssertionError("unexpected comparison")
                return self is other

        files = {str(i): b"" for i in range(168)}
        left, right = Text("left"), Text("right")
        files[left] = files[right] = b""
        for i in range(100):
            del files[str(i)]
        left.ready = right.ready = True
        self.assertEqual(len(files), 70)
        self.reject(files)

    def test_sparse_builtin_collision_never_compared_during_copy(self):
        # ASCII str and its bytes encode have the same hash in CPython.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", BytesWarning)
            files = {str(i): b"" for i in range(600)}
            files["same"] = files[b"same"] = b""
            for i in range(532):
                del files[str(i)]
        self.assertEqual(len(files), 70)
        with warnings.catch_warnings(), patch(
            "joulewise.i17_assignments.sha256", side_effect=AssertionError("early hash")
        ) as hashed:
            warnings.simplefilter("error", BytesWarning)
            self.reject(files)
            hashed.assert_not_called()

    def test_inclusive_shape_limits_reach_the_first_hash(self):
        # The shape is valid. The altered inventory must still fail authentication.
        files = self.files.copy()
        files.pop("idle/s4/order_manifest.json")
        files["k" * 128] = b"x" * 32768
        with patch("joulewise.i17_assignments.sha256", wraps=sha256) as hashed:
            self.reject(files)
            hashed.assert_called()
            self.assertEqual(hashed.call_args_list[0].args[0], files[PLAN])

    def test_wrong_count_stops_before_entry_inspection(self):
        def count_only(packet):
            self.assertIs(packet, wrong)
            return len(packet)

        short = self.files.copy()
        del short[PLAN]
        for wrong in (short, {**self.files, "one_more": b""}):
            with (self.subTest(count=len(wrong)),
                  patch("joulewise.i17_assignments.len", create=True, side_effect=count_only) as count,
                  patch("joulewise.i17_assignments.tuple", create=True,
                        side_effect=AssertionError("materialized before count"))):
                self.reject(wrong)
                count.assert_called_once_with(wrong)

    def test_both_pins_precede_parsing(self):
        with patch("joulewise.i17_assignments.json.loads", side_effect=AssertionError("early parse")):
            for key in PLAN, POLICY:
                self.reject({**self.files, key: self.files[key] + b" "})

    def test_refusal_suppresses_callers_active_exception(self):
        try:
            raise RuntimeError("private prior failure")
        except RuntimeError:
            with self.assertRaisesRegex(ValueError, "^i17_packet$") as raised:
                check_packet({})
        self.assertTrue(raised.exception.__suppress_context__)
