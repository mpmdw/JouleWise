"""Digest-pin census: locating, resolving and classifying hard-coded SHA-256 pins (lane L7)."""

from __future__ import annotations

import ast
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import digest_pin_census as census
from tests.git_fixture import init_git_fixture

ROOT = Path(__file__).resolve().parents[1]


def sha(raw: bytes | str) -> str:
    return hashlib.sha256(raw.encode("utf-8") if isinstance(raw, str) else raw).hexdigest()


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


RAW_CAPTURE_DIGEST = sha("raw powermetrics bytes that were never committed")
SYNTHETIC_DIGEST = sha("an inline synthetic test value")
REDUCE_SOURCE = "def reduce(samples):\n    return sum(samples)\n"
BATTERY_SOURCE = "LIMIT_MA = 200\n\n\ndef parse(raw):\n    return raw.strip()\n"


def build_tree(root: Path) -> dict[str, str]:
    """A miniature repository whose pins mirror the real kinds; returns digests by name."""

    run = json_bytes({"model": "qwen3-1p7b", "tokens": 512})
    prompt = json_bytes({"prompt": "Why is the sky blue?"})
    plan = json_bytes({
        "members": [{"config": "run_01.json", "config_sha256": sha(run)}],
        "prompt_pin_sha256": sha(prompt),
    })
    acceptance = json_bytes({"estimator_code_sha256": sha(REDUCE_SOURCE),
                             "raw_capture_sha256": RAW_CAPTURE_DIGEST})
    files: dict[str, bytes] = {
        "joulewise/reduce.py": REDUCE_SOURCE.encode(),
        "joulewise/battery_float.py": BATTERY_SOURCE.encode(),
        "joulewise/paper_validator.py": b"def validate(value):\n    return value\n",
        "configs/campaigns/packx/generate_configs.py": b"print('pack generator')\n",
        "configs/campaigns/packx/run_01.json": run,
        "configs/campaigns/packx/prompt_pin.json": prompt,
        "configs/campaigns/packx/plan_tree.json": plan,
        "configs/calibration/acceptance.json": acceptance,
        "configs/calibration/ledger_head.json": json_bytes({"acceptance_sha256": sha(acceptance)}),
        "tests/test_example.py": (
            f'PLAN_TREE_SHA256 = "{sha(plan)}"\n'
            f'LIMIT_MA_SOURCE_SHA256 = "{sha("LIMIT_MA = 200")}"\n'
            f'PLACEHOLDER = "{"a" * 64}"\n'
            f'SYNTHETIC = "{SYNTHETIC_DIGEST}"\n'
        ).encode(),
        "tests/fixtures/example/record.json": json_bytes({"config_sha256": sha(run)}),
        "tests/test_night_gate.py": f'RULED = {{"{SYNTHETIC_DIGEST}": "x"}}\n'.encode(),
    }
    for relative, raw in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    init_git_fixture(root, "-q")
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    return {"run": sha(run), "prompt": sha(prompt), "plan": sha(plan), "acceptance": sha(acceptance)}


def rows_by_path(registry: dict) -> dict[str, list[tuple[str, str, str | None]]]:
    targets = registry["targets"]
    return {entry["path"]: [(pointer, family, None if index is None else targets[index])
                            for pointer, family, index in entry["rows"]]
            for entry in registry["files"]}


class LiteralLocationTests(unittest.TestCase):
    def test_json_pointers_cover_values_keys_and_lists(self) -> None:
        digest = sha("x")
        raw = json.dumps({"a": [{"b": digest}], digest: 1, "c/d": f"sha256:{digest}"}).encode()
        found = {(item.pointer, item.value) for item in census.literals_in("configs/x.json", raw)}
        self.assertEqual(found, {("/a/0/b", digest), (f"/{digest}#key", digest), ("/c~1d", digest)})

    def test_longer_hex_runs_and_uppercase_are_not_sha256_literals(self) -> None:
        raw = ("x = '" + "ab" * 64 + "'\ny = '" + "AB" * 32 + "'\n").encode()
        self.assertEqual(census.literals_in("tests/test_x.py", raw), [])

    def test_python_literals_carry_line_and_enclosing_binding(self) -> None:
        digest = sha("y")
        raw = f'import os\n\nPINS = {{\n    "k": "{digest}",\n}}\n\n\ndef f():\n    return "{digest}"\n'.encode()
        found = [(item.pointer, item.context) for item in census.literals_in("tests/test_x.py", raw)]
        self.assertEqual(found, [("#L4", "PINS"), ("#L9", "f")])

    def test_jsonl_rows_get_line_and_pointer(self) -> None:
        digest = sha("z")
        raw = (json.dumps({"a": 1}) + "\n" + json.dumps({"row": {"sha256": digest}}) + "\n").encode()
        found = [item.pointer for item in census.literals_in("tests/fixtures/x.jsonl", raw)]
        self.assertEqual(found, ["#L2/row/sha256"])


class ResolutionTests(unittest.TestCase):
    def test_every_method_round_trips_through_target_digest(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp") as temporary:
            root = Path(temporary)
            build_tree(root)
            files = census.tracked_files(root)
            index = census.build_index(root, files)
            seen_methods = set()
            for digest, targets in index.items():
                for target in targets:
                    seen_methods.add(target.method)
                    self.assertEqual(census.target_digest(root, target), digest, target)
            self.assertTrue({"file", "git_blob", "canonical_json", "canonical_json_nl", "py_def",
                             "py_segment"} <= seen_methods)
            # The decorator-inclusive form equals what inspect.getsource returns.
            self.assertIn(census.Target("joulewise/reduce.py::reduce", "py_def"), index[sha(REDUCE_SOURCE)])

    def test_missing_target_digest_is_none(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp") as temporary:
            self.assertIsNone(census.target_digest(Path(temporary), census.Target("gone.json", "file")))
            self.assertIsNone(census.target_digest(
                Path(temporary), census.Target("joulewise/x.py::missing", "py_def")))

    def test_nearest_target_wins_among_identical_files(self) -> None:
        targets = [census.Target("configs/campaigns/a/x.json", "file"),
                   census.Target("configs/campaigns/b/x.json", "file")]
        best = census._best_target(targets, "configs/campaigns/b/plan_tree.json")
        self.assertEqual(best.path, "configs/campaigns/b/x.json")
        self.assertIsNone(census._best_target([census.Target("tests/t.py", "file")], "tests/t.py"))


class SourceSegmentTests(unittest.TestCase):
    def segments(self, text: str) -> dict[str, str]:
        return {name: source for name, method, source in census.python_definitions(text) if method == "py_segment"}

    def test_segments_are_cut_at_parser_lines_and_utf8_columns(self) -> None:
        text = ("@decorate\r\n"
                "def f(x='\u00e9'):\r\n"
                "    return '\u2028\x0c\U0001f600'\r\n"
                "\x0c\n"
                "\u00e9 = '\u00e9\u00e9'; B = [\n"
                "    1,  # \x0b\x85\n"
                "    '\u00fc']; C: int = 3\n"
                "class K:\n"
                "    \u00f1 = 1\n"
                "    async def g(self): return '\u00e9'  # tail\n"
                "LAST = '\u00e9'")
        self.assertEqual(self.segments(text), {
            "f": "def f(x='\u00e9'):\r\n    return '\u2028\x0c\U0001f600'",
            "\u00e9": "\u00e9 = '\u00e9\u00e9'",
            "B": "B = [\n    1,  # \x0b\x85\n    '\u00fc']",
            "C": "C: int = 3",
            "K": "class K:\n    \u00f1 = 1\n    async def g(self): return '\u00e9'",
            "K.g": "async def g(self): return '\u00e9'",
            "LAST": "LAST = '\u00e9'",
        })

    def test_every_statement_matches_the_standard_library(self) -> None:
        body = "x = '\u00e9'; y = (1,{e}  2){e}\x0c{e}def f():{e}    z = '''\u2028{e}\x1c'''{e}    return z{e}"
        for name, ending in {"lf": "\n", "crlf": "\r\n", "cr": "\r"}.items():
            for tail in ("", "w = 1"):
                text = body.format(e=ending) + tail
                lines = census._PARSER_LINE.findall(text)
                nodes = [node for node in ast.walk(ast.parse(text)) if isinstance(node, ast.stmt)]
                self.assertGreaterEqual(len(nodes), 5)
                for node in nodes:
                    with self.subTest(ending=name, tail=tail, line=node.lineno):
                        self.assertEqual(census._source_segment(lines, node), ast.get_source_segment(text, node))

    def test_definition_lines_keep_their_recorded_splitlines_form(self) -> None:
        # Issued py_def digests were cut with str.splitlines, which also splits at a form feed.
        text = "A = 1\n\x0c\ndef f():\n    return 1\n"
        found = {method: source for name, method, source in census.python_definitions(text) if name == "f"}
        self.assertEqual(found, {"py_def": "\ndef f():\n", "py_segment": "def f():\n    return 1"})


class CommittedFilesTests(unittest.TestCase):
    """The batched reader answers exactly as one ``git show`` per file does."""

    FILES = {
        "plain.txt": b"plain\n",
        "empty": b"",
        "no newline": b"no final newline",
        "framing.bin": b"\n" + b"a" * 40 + b" blob 3\nabc\nx missing\n\0\xff\r\n",
        "large.bin": bytes(range(256)) * 2048,
        "d/\u00e9 x.json": b"{}\n",
        "d/x missing": b"named like an error\n",
        "d/line\nbreak": b"newline in the name\n",
        "d/return\r": b"carriage return in the name\n",
        "d/return": b"the name without it\n",
    }

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for path, raw in self.FILES.items():
            target = self.root / path
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(raw)
        (self.root / "link").symlink_to("plain.txt")
        init_git_fixture(self.root, "-q")
        self.git("add", ".")
        self.git("commit", "-qm", "files")
        self.commit = self.git("rev-parse", "HEAD").decode().strip()
        self.started: list[str] = []
        popen = subprocess.Popen

        def counted(argv, *args, **kwargs):
            self.started.append("cat-file" if "cat-file" in argv else argv[3])
            self.process = popen(argv, *args, **kwargs)
            return self.process

        patcher = patch.object(subprocess, "Popen", counted)
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, *argv: str) -> bytes:
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t",
                               "-c", "commit.gpgsign=false", *argv], check=True, capture_output=True).stdout

    def test_one_process_reads_every_framing(self) -> None:
        paths = [path for path in self.FILES if not set(path) & set("\r\n")]
        with census.CommittedFiles(self.root) as committed:
            self.assertEqual(self.started, [])
            for path in [*paths, *reversed(paths)]:
                self.assertEqual(committed.read(path, self.commit), self.FILES[path], path)
            self.assertEqual(committed.read("link", self.commit), b"plain.txt")
        self.assertEqual(self.started, ["cat-file"])
        self.assertIsNotNone(self.process.returncode)
        self.assertTrue(self.process.stdin.closed and self.process.stdout.closed)

    def test_every_other_request_gets_the_git_show_answer(self) -> None:
        requests = [("d/line\nbreak", self.commit), ("d/return\r", self.commit), ("gone", self.commit),
                    ("plain.txt/gone", self.commit), ("d", self.commit), ("plain.txt", self.commit[:12]),
                    ("plain.txt", "HEAD"), ("plain.txt", "0" * 40), ("plain.txt", None), ("gone", None)]
        self.git("update-ref", "refs/heads/-topic", self.commit)
        requests.append(("plain.txt", "-topic"))
        expected = [census._read_at(self.root, *request) for request in requests]
        self.assertEqual(expected[:4], [self.FILES["d/line\nbreak"], self.FILES["d/return\r"], None, None])
        self.assertIsNotNone(expected[4])  # git show lists a directory
        self.assertEqual(expected[5:], [b"plain\n", b"plain\n", None, b"plain\n", None, None])
        with census.CommittedFiles(self.root) as committed:
            for request, answer in zip(requests, expected):
                self.assertEqual(committed.read(*request), answer, request)
                self.assertEqual(committed.read("framing.bin", self.commit), self.FILES["framing.bin"], request)

    def test_a_missing_path_keeps_the_process_and_a_dead_one_is_replaced(self) -> None:
        with census.CommittedFiles(self.root) as committed:
            self.assertIsNone(committed.read("gone", self.commit))
            self.assertEqual(committed.read("plain.txt", self.commit), b"plain\n")
            self.assertEqual(self.started, ["cat-file", "show"])
            committed._process.kill()
            committed._process.wait()
            self.assertEqual(committed.read("plain.txt", self.commit), b"plain\n")
            self.assertEqual(committed.read("empty", self.commit), b"")
        self.assertEqual(self.started, ["cat-file", "show", "show", "cat-file"])

    def test_a_damaged_reply_does_not_consume_or_supply_another_reply(self) -> None:
        # A Git process can stay alive after sending a blob whose actual
        # contents are shorter or longer than its declared size.
        script = r"""
import sys
header = b"a" * 40 + b" blob 3\n"
tails = iter((b"foo\n"+header+b"old\n", b"fo\n", b"foo!"))
for line in sys.stdin.buffer:
    if line.startswith(b"?"):
        answer = line[:-1] + b" missing\n"
    elif line.endswith(b":plain.txt\n"):
        answer = header + next(tails)
    else:
        answer = header + b"new\n"
    sys.stdout.buffer.write(answer)
    sys.stdout.buffer.flush()
"""
        popen = subprocess.Popen

        def start(argv, **kwargs):
            if "cat-file" in argv:
                return popen([sys.executable, "-BIS", "-c", script], **kwargs)
            return popen(argv, **kwargs)

        with patch.object(subprocess, "Popen", start), census.CommittedFiles(self.root) as committed:
            for _ in range(3):
                self.assertEqual(committed.read("plain.txt", self.commit), b"plain\n")
                self.assertEqual(committed.read("next", self.commit), b"new")

    def test_no_more_batch_calls_after_a_stall(self) -> None:
        with census.CommittedFiles(self.root) as committed:
            with patch.object(committed, "_WAIT_SECONDS", 0):
                self.assertEqual(committed.read("plain.txt", self.commit), b"plain\n")
            self.assertEqual(committed.read("empty", self.commit), b"")
            self.assertEqual(self.started, ["cat-file", "show", "show"])

    def test_a_truncated_object_is_never_returned(self) -> None:
        identity = self.git("rev-parse", f"{self.commit}:large.bin").decode().strip()
        stored = self.root / ".git/objects" / identity[:2] / identity[2:]
        os.chmod(stored, 0o644)
        stored.write_bytes(stored.read_bytes()[:200])
        with census.CommittedFiles(self.root) as committed:
            self.assertIsNone(committed.read("large.bin", self.commit))
            self.assertEqual(committed.read("plain.txt", self.commit), b"plain\n")

    def test_an_interrupted_read_leaves_no_process_or_partial_answer(self) -> None:
        with census.CommittedFiles(self.root) as committed:
            committed.read("plain.txt", self.commit)
            # An interrupted read can leave Git blocked on a full output pipe.
            with (patch.object(committed, "_BLOB") as header,
                  patch.object(self.process, "kill", wraps=self.process.kill) as stop):
                header.fullmatch.side_effect = KeyboardInterrupt
                with self.assertRaises(KeyboardInterrupt):
                    committed.read("large.bin", self.commit)
                stop.assert_called_once()
            self.assertIsNotNone(self.process.returncode)
            self.assertEqual(committed.read("empty", self.commit), b"")
        with self.assertRaises(RuntimeError), census.CommittedFiles(self.root) as committed:
            committed.read("plain.txt", self.commit)
            raise RuntimeError
        self.assertIsNotNone(self.process.returncode)

    def test_an_index_at_a_commit_uses_one_process_and_ignores_later_edits(self) -> None:
        paths = census.files_at(self.root, self.commit)
        before = census.build_index(self.root, paths, self.commit)
        (self.root / "plain.txt").write_bytes(b"edited\n")
        self.started.clear()
        self.assertEqual(census.build_index(self.root, ["plain.txt", "large.bin", "no newline"], self.commit),
                         {digest: targets for digest, targets in before.items()
                          if targets[0].path in {"plain.txt", "large.bin", "no newline"}})
        self.assertEqual(self.started, ["cat-file"])
        target = census.Target("plain.txt", "file", self.commit)
        with census.CommittedFiles(self.root) as committed:
            self.assertEqual(census.target_digest(self.root, target, committed), sha(b"plain\n"))
            self.assertEqual(census.target_digest(self.root, census.Target("plain.txt", "file"), committed),
                             sha(b"edited\n"))
            self.assertIsNone(census.target_digest(self.root, census.Target("gone", "file", self.commit), committed))


class ClassificationTests(unittest.TestCase):
    def literal(self, path: str, value: str = SYNTHETIC_DIGEST, context: str = "x") -> census.Literal:
        return census.Literal(path, "#L1", value, 1, context)

    def test_kind_p_families(self) -> None:
        core = census.Target("joulewise/reduce.py", "file")
        cases = {
            ("configs/campaigns/p/run.json", None): "pack_config_bytes",
            ("configs/campaigns/p/registration_block5.md", None): "sealed_registration",
            ("configs/calibration/acceptance.json", None): "calibration_issued",
            ("configs/floor_mint/spec.json", None): "floor_artifact",
            ("configs/paper_supply/supply_map.json", None): "supply_map_production",
            ("configs/model_panels/panel.json", None): "issued_config",
            ("tests/test_x.py", core): "estimator_code",
            ("tests/test_x.py", census.Target("joulewise/battery_float.py::parse", "py_def")): "issued_code",
            ("tests/test_x.py", census.Target("configs/campaigns/p/plan_tree.json", "file")): "pinned_config_copy",
            ("tests/test_x.py", census.Target("docs/process_traces/x/capture.txt", "file")): "recorded_evidence",
        }
        for (path, target), family in cases.items():
            with self.subTest(path=path, target=target):
                self.assertEqual(census.classify(self.literal(path), target), family)
                self.assertEqual(census.FAMILIES[family]["kind"], "P")

    def test_kind_b_families(self) -> None:
        cases = {
            (self.literal("tests/test_x.py", "a" * 64), None): "placeholder",
            (self.literal("tests/fixtures/x/r.json"), census.Target("configs/campaigns/p/run.json", "file")):
                "fixture_content",
            (self.literal("tests/goldens/g.json"), None): "fixture_content",
            (self.literal("tests/test_x.py", context="EXPECTED_ROW"), None): "synthetic_literal",
            (self.literal("tests/test_x.py"), census.Target("joulewise/paper_validator.py::validate", "py_def")):
                "source_digest",
        }
        for (literal, target), family in cases.items():
            with self.subTest(literal=literal.path, target=target):
                self.assertEqual(census.classify(literal, target), family)
                self.assertEqual(census.FAMILIES[family]["kind"], "B")

    def test_unresolved_test_pin_with_number_context_stays_kind_p(self) -> None:
        literal = self.literal("tests/test_x.py", context="V3_REGISTRATION_SHA256")
        self.assertEqual(census.classify(literal, None), "historical_pin")

    def test_estimator_code_key_in_an_acceptance_is_kind_p_even_unresolved(self) -> None:
        literal = census.Literal("configs/calibration/a.json", "/estimator_code_sha256", SYNTHETIC_DIGEST, 1,
                                 "estimator_code_sha256")
        self.assertEqual(census.classify(literal, None), "estimator_code")

    def test_only_resolved_kind_p_outside_fixtures_is_checked(self) -> None:
        plan = "configs/campaigns/p/plan_tree.json"
        self.assertTrue(census.is_checked(plan, "pack_config_bytes", "configs/campaigns/p/run.json"))
        self.assertTrue(census.is_checked("configs/calibration/a.json", "estimator_code", "joulewise/reduce.py"))
        self.assertTrue(census.is_checked("tests/test_x.py", "recorded_evidence", "docs/process_traces/x.txt"))
        self.assertFalse(census.is_checked(plan, "pack_config_bytes", None))
        self.assertFalse(census.is_checked("tests/fixtures/x.json", "recorded_evidence", "docs/x.txt"))
        self.assertFalse(census.is_checked("tests/test_x.py", "synthetic_literal", "tests/x.json"))
        # A config's record of non-core code or archived documents is provenance of its era.
        self.assertFalse(census.is_checked(plan, "pack_config_bytes", "joulewise/__init__.py::x"))
        self.assertFalse(census.is_checked(plan, "pack_config_bytes", "docs/process_traces/runsheet.md"))


class CensusTests(unittest.TestCase):
    def test_census_of_a_miniature_tree(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp") as temporary:
            root = Path(temporary)
            digests = build_tree(root)
            registry = census.census(root)
            rows = rows_by_path(registry)
            self.assertEqual(rows["configs/campaigns/packx/plan_tree.json"], [
                ("/members/0/config_sha256", "pack_config_bytes", "file:configs/campaigns/packx/run_01.json"),
                ("/prompt_pin_sha256", "pack_config_bytes", "file:configs/campaigns/packx/prompt_pin.json"),
            ])
            self.assertEqual(rows["configs/calibration/acceptance.json"], [
                ("/estimator_code_sha256", "estimator_code", "file:joulewise/reduce.py"),
                ("/raw_capture_sha256", "calibration_issued", None),
            ])
            self.assertEqual(rows["tests/test_example.py"], [
                ("#L1", "pinned_config_copy", "file:configs/campaigns/packx/plan_tree.json"),
                ("#L2", "issued_code", "py_segment:joulewise/battery_float.py::LIMIT_MA"),
                ("#L3", "placeholder", None),
                ("#L4", "synthetic_literal", None),
            ])
            self.assertEqual(rows["tests/fixtures/example/record.json"],
                             [("/config_sha256", "fixture_content", "file:configs/campaigns/packx/run_01.json")])
            entry = next(item for item in registry["files"] if item["path"] == "configs/campaigns/packx/plan_tree.json")
            self.assertEqual(entry["regenerators"], ["pack:packx"])
            summary = registry["summary"]
            self.assertEqual(summary["literals"], 11)
            self.assertEqual(summary["by_kind"], {"P": 7, "B": 4})
            self.assertEqual(summary["resolved_checked"], 6)
            # A Kind-B literal in another lane's file is a follow-up, never an edit.
            self.assertIn({"lane": "L2", "path": "tests/test_night_gate.py", "family": "synthetic_literal",
                           "count": 1}, registry["followups"])
            self.assertTrue(digests["plan"])

    def test_render_is_line_oriented_and_round_trips(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp") as temporary:
            root = Path(temporary)
            build_tree(root)
            registry = census.census(root)
            text = census.render(registry)
            self.assertEqual(json.loads(text), registry)
            self.assertIn('\n      ["#L1", "pinned_config_copy", ', text)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(census.main(["--write", "--root", str(root)]), 0)
            self.assertEqual(census.load_registry(root), registry)


class Block5EraScopeTests(unittest.TestCase):
    REGISTRATION = "configs/campaigns/v5_claim_25g83/registration_block5.md"

    def test_mixed_era_table_has_distinct_literal_locations_and_narrow_scopes(self) -> None:
        digest = sha("one digest appearing in both eras")
        text = (
            f"| sizing, pins, plan trees | at H_claim, after the erratum: `{digest}`. "
            f"At the first seal's H_claim: `{digest}` | recomputed: hashes |\n"
            f"| unrelated current input | `{digest}` |\n"
        )
        literals = census.literals_in(self.REGISTRATION, text.encode())
        self.assertEqual([item.pointer for item in literals], ["#L1:0", "#L1:1", "#L2"])
        rules = census.ERA_RECORDS[self.REGISTRATION]
        self.assertIs(census.era_spec(self.REGISTRATION, literals[0], text), rules[0])
        self.assertIs(census.era_spec(self.REGISTRATION, literals[1], text), rules[1])
        self.assertIsNone(census.era_spec(self.REGISTRATION, literals[2], text))

    def test_era_index_resolves_a_named_directory_and_basename(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp") as temporary:
            root = Path(temporary)
            digests = build_tree(root)
            subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t",
                            "-c", "commit.gpgsign=false", "commit", "-qm", "era"],
                           check=True, capture_output=True)
            commit = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
            index = census.era_index(root, commit, "`configs/campaigns/packx` has `plan_tree.json`")
            self.assertIn(census.Target("configs/campaigns/packx/plan_tree.json", "file", commit),
                          index[digests["plan"]])
            self.assertNotIn(digests["prompt"], index)
            self.assertEqual(census.era_index(root, commit, "`plan_tree.json` alone is ambiguous"), {})


class CommittedRegistryTests(unittest.TestCase):
    """Shape checks on configs/pins/registry.json; freshness is not required."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.registry = census.load_registry(ROOT)

    def test_schema_families_and_targets_are_consistent(self) -> None:
        registry = self.registry
        self.assertEqual(registry["schema"], census.SCHEMA)
        self.assertEqual(set(registry["families"]), set(census.FAMILIES))
        total = 0
        for entry in registry["files"]:
            self.assertTrue(entry["path"].startswith(census.SCOPE), entry["path"])
            for pointer, family, index in entry["rows"]:
                total += 1
                self.assertIn(family, census.FAMILIES)
                self.assertTrue(index is None or 0 <= index < len(registry["targets"]))
        self.assertEqual(total, registry["summary"]["literals"])
        self.assertEqual(sum(registry["summary"]["by_kind"].values()), total)

    def test_fixture_roles_left_the_supply_map(self) -> None:
        paths = {entry["path"] for entry in self.registry["files"]}
        self.assertNotIn("configs/paper_supply/supply_map.json", paths)

    def test_battery_float_freeze_is_kind_p_not_busywork(self) -> None:
        rows = rows_by_path(self.registry)["tests/test_battery_float.py"]
        frozen = [row for row in rows if row[2] and "joulewise/battery_float.py" in row[2]]
        self.assertEqual(len(frozen), 39)  # every FROZEN_FUNCTION_SOURCE_SHA256 entry resolves
        self.assertTrue(all(row[1] == "issued_code" for row in frozen))

    def test_core_source_pins_are_kind_p(self) -> None:
        rows = rows_by_path(self.registry)
        for path in ("tests/test_reduce.py", "tests/test_acc_25g83_rev5.py"):
            core = [row for row in rows[path] if row[2] and row[2].endswith("joulewise/reduce.py")]
            self.assertTrue(core and all(row[1] == "estimator_code" for row in core), path)

    def test_every_scoped_block5_literal_resolves_at_its_own_declared_commit(self) -> None:
        rows = rows_by_path(self.registry)
        committed = census.CommittedFiles(ROOT)
        self.addCleanup(committed.close)
        for path in (Block5EraScopeTests.REGISTRATION,
                     "configs/campaigns/v5_claim_25g83/sealed_inventory.json"):
            raw = (ROOT / path).read_bytes()
            text = raw.decode()
            recorded = {pointer: (family, key) for pointer, family, key in rows[path]}
            scoped = [literal for literal in census.literals_in(path, raw)
                      if census.in_era_scope(path, literal, text)]
            self.assertTrue(scoped, path)
            for literal in scoped:
                with self.subTest(path=path, pointer=literal.pointer):
                    family, key = recorded[literal.pointer]
                    self.assertIsNotNone(key)
                    target = census.parse_target_key(key)
                    self.assertEqual(target.commit, census.era_commit(ROOT, path, text, literal))
                    # Source files outside the measurement core retain their
                    # existing Kind-B classification; their era still resolves.
                    self.assertIn(family, census.FAMILIES)
                    self.assertEqual(census.target_digest(ROOT, target, committed), literal.value)

    def test_l2_ruled_registrations_table_is_a_named_followup(self) -> None:
        self.assertIn({"path": "joulewise/night_gate.py", "symbol": "RULED_REGISTRATIONS", "lane": "L2",
                       "note": census.EXTRA_FOLLOWUPS[0]["note"]}, self.registry["followups"])


if __name__ == "__main__":
    unittest.main()
