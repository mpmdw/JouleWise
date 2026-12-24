"""Synthetic saved-prefix projections using only ephemeral config files."""

import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import FrozenInstanceError
from pathlib import Path

from joulewise import cache_size
from joulewise.authentication_io import V2AuthenticationReadSession, recording_authentication_reads


CARRIER = "llama.cpp-seq-v4"
FULL = "full_attention"
LINEAR = "linear_attention"


def qwen3():
    return {
        "model_type": "qwen3",
        "architectures": ["Qwen3ForCausalLM"],
        "num_hidden_layers": 36,
        "num_attention_heads": 32,
        "num_key_value_heads": 8,
        "hidden_size": 2560,  # hidden_size / heads would give the wrong width.
        "head_dim": 128,
        "use_sliding_window": False,
        "sliding_window": None,
        "max_window_layers": 36,
    }


def qwen35():
    return {
        "model_type": "qwen3_5",
        "architectures": ["Qwen3_5ForConditionalGeneration"],
        "vision_config": {"num_heads": 16, "hidden_size": 1024},
        "text_config": {
            "model_type": "qwen3_5_text",
            "num_hidden_layers": 32,
            "num_attention_heads": 16,
            "num_key_value_heads": 4,
            "head_dim": 256,
            "hidden_size": 2560,
            "full_attention_interval": 4,
            "layer_types": [LINEAR, LINEAR, LINEAR, FULL] * 8,
            "linear_conv_kernel_dim": 4,
            "linear_num_key_heads": 16,
            "linear_num_value_heads": 32,
            "linear_key_head_dim": 128,
            "linear_value_head_dim": 128,
            "mtp_num_hidden_layers": 1,
            "mamba_ssm_dtype": "float32",
        },
    }


class ProjectionTests(unittest.TestCase):
    def test_fixed_slope_and_file_endpoints(self):
        cases = (
            (qwen3(), 36, 0, 0, 0, 147_456, 18_729_844, 1_207_944_052),
            (qwen35(), 8, 24, 1, 52_690_944, 32_768, 56_856_860, 321_323_804),
        )
        for config, attention, recurrent, mtp, fixed, slope, short, long in cases:
            for positions, file_bytes in ((127, short), (8191, long)):
                with self.subTest(model=config["model_type"], positions=positions):
                    row = cache_size.project(config, positions, CARRIER)
                    self.assertEqual(row.attention_layers, attention)
                    self.assertEqual(row.recurrent_layers, recurrent)
                    self.assertEqual(row.mtp_layers_not_counted, mtp)
                    self.assertEqual(row.projected_fixed_bytes, fixed)
                    self.assertEqual(row.projected_bytes_per_position, slope)
                    self.assertEqual(row.projected_tensor_bytes, fixed + slope * positions)
                    self.assertEqual(row.projected_file_bytes, file_bytes)

    def test_width_alone_does_not_identify_a_saved_model(self):
        small = qwen35()["text_config"]
        large = dict(small, hidden_size=4096)
        for n in (1, 459, 460, 1023, 8191):
            left = cache_size.project(small, n, CARRIER)
            right = cache_size.project(large, n, CARRIER)
            self.assertEqual(left, right)
            self.assertEqual(right.projected_file_bytes, 52_691_768 + 32_796 * n)

    def test_larger_hybrid_config(self):
        text = qwen35()["text_config"]
        text.update(
            num_hidden_layers=64, layer_types=[LINEAR] * 3 + [FULL],
            linear_num_value_heads=48, num_attention_heads=24, num_key_value_heads=4,
        )
        text["layer_types"] *= 16
        row = cache_size.project(text, 127, CARRIER)
        # Each of 48 recurrent layers holds 3 x 10,240 history values and
        # 48 x 128 x 128 state values, each stored in four bytes.
        self.assertEqual(row.projected_fixed_bytes, 156_893_184)
        self.assertEqual(row.projected_tensor_bytes, 165_216_256)
        self.assertEqual(row.projected_file_bytes, 165_221_404)

    def test_non_default_hybrid_keeps_key_and_value_head_counts_distinct(self):
        text = qwen35()["text_config"]
        text.update(
            num_hidden_layers=2, layer_types=[LINEAR, FULL], full_attention_interval=2,
            linear_conv_kernel_dim=5, linear_num_key_heads=3, linear_num_value_heads=9,
            linear_key_head_dim=64, linear_value_head_dim=64, num_key_value_heads=2,
            head_dim=128, mtp_num_hidden_layers=0,
        )
        row = cache_size.project(text, 10, CARRIER)
        # 4 history rows of 960 F32 values plus 9 F32 squares of side 64.
        self.assertEqual(row.projected_fixed_bytes, 162_816)
        self.assertEqual(row.projected_bytes_per_position, 1024)
        self.assertEqual(row.projected_tensor_bytes, 173_056)
        self.assertEqual(row.projected_file_bytes, 173_440)

    def test_full_attention_without_carrier_projects_tensors_only(self):
        row = cache_size.project(dict(qwen3(), layer_types=[FULL] * 36), 2)
        self.assertIsNone(row.carrier)
        self.assertIsNone(row.projected_file_bytes)
        self.assertEqual(row.projected_tensor_bytes, 294_912)
        with self.assertRaises(FrozenInstanceError):
            row.positions = 7

    def test_api_rejects_invalid_positions_and_carrier(self):
        for count in (False, True, 0, -1, None, 1.0, "4", [], 2**32):
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, "positions"):
                cache_size.project(qwen3(), count, CARRIER)
        with self.assertRaisesRegex(ValueError, "carrier"):
            cache_size.project(qwen3(), 1, "unknown")
        with self.assertRaisesRegex(ValueError, "keys"):
            cache_size.project({**qwen3(), 5: "bad field"}, 1)

    def test_file_offset_limit_includes_record_overhead(self):
        # Exactly 2**32 tensor bytes per position. At this boundary only
        # the position records and headers take the file over the limit.
        wide = dict(qwen3(), num_hidden_layers=512, head_dim=2**18)
        n = 2**31 - 8
        self.assertLess(cache_size.project(wide, n).projected_tensor_bytes, 2**63)
        self.assertLess(cache_size.project(wide, n - 1, CARRIER).projected_file_bytes, 2**63)
        with self.assertRaisesRegex(ValueError, "file size"):
            cache_size.project(wide, n, CARRIER)

    def test_required_integer_fields_do_not_fall_back_or_coerce(self):
        common = ("num_hidden_layers", "num_attention_heads", "num_key_value_heads", "head_dim")
        hybrid = (
            "linear_conv_kernel_dim", "linear_num_key_heads", "linear_num_value_heads",
            "linear_key_head_dim", "linear_value_head_dim", "full_attention_interval",
        )
        for text, fields in ((qwen3(), common), (qwen35()["text_config"], common + hybrid)):
            for field in fields:
                missing = text.copy()
                del missing[field]
                with self.subTest(missing=field), self.assertRaisesRegex(ValueError, field):
                    cache_size.project(missing, 1, CARRIER)
                for bad in (0, -1, True, False, "1", 1.5, None, 2**32):
                    with self.subTest(field=field, bad=bad):
                        with self.assertRaisesRegex(ValueError, field):
                            cache_size.project({**text, field: bad}, 1, CARRIER)
        wrapped = qwen35()
        wrapped["head_dim"] = wrapped["text_config"].pop("head_dim")
        with self.assertRaisesRegex(ValueError, "head_dim"):
            cache_size.project(wrapped, 1, CARRIER)


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "config.json"

    @staticmethod
    def command(*args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                status = cache_size.main(list(args))
            except SystemExit as exc:  # argparse help, version and usage errors
                status = exc.code
        return status, out.getvalue(), err.getvalue()

    def invoke(self, content, *options):
        self.path.write_bytes(content.encode("utf-8"))
        return self.command(str(self.path), *options)

    def refuse(self, config, field, *args):
        options = args or ("--positions", "127", "--carrier", CARRIER)
        status, out, err = self.invoke(json.dumps(config), *options)
        self.assertEqual((status, out), (2, ""))
        self.assertIn("error:", err)
        self.assertIn(field, err)
        return err

    def test_hybrid_output(self):
        status, out, err = self.invoke(
            json.dumps(qwen35()), "--positions", "1023", "--carrier", CARRIER
        )
        self.assertEqual((status, err), (0, ""))
        self.assertEqual(
            out,
            "cache-size: model_type=qwen3_5_text carrier=llama.cpp-seq-v4 "
            "attention_layers=8 recurrent_layers=24 mtp_layers_not_counted=1 "
            "projected_fixed_bytes=52690944 projected_bytes_per_position=32768\n"
            "cache-size-total: positions=1023 projected_tensor_bytes=86212608 "
            "human=82.22 MiB projected_file_bytes=86242076\n",
        )

    def test_version_identifies_the_exact_writer(self):
        status, out, err = self.command("--version")
        self.assertEqual((status, err), (0, ""))
        self.assertIn("cache-size/v1", out)
        self.assertIn(CARRIER, out)
        self.assertIn("7b923e60af99239b876f33c192b736623ab573cf", out)

    def test_no_carrier_multiple_totals_in_input_order(self):
        status, out, err = self.invoke(json.dumps(qwen3()), "--positions", "2,1")
        self.assertEqual((status, err), (0, ""))
        header, two, one = out.splitlines()
        self.assertIn("carrier=none", header)
        self.assertIn("positions=2 projected_tensor_bytes=294912", two)
        self.assertIn("positions=1 projected_tensor_bytes=147456", one)
        self.assertEqual(out.count("projected_file_bytes=unknown"), 2)

    def test_real_input_keeps_the_same_bytes_across_read_modes(self):
        for config in (qwen3(), qwen35()):
            for newline in ("\n", "\r\n"):
                with self.subTest(model=config["model_type"], newline=newline):
                    raw = json.dumps(config, indent=2).replace("\n", newline).encode()
                    self.path.write_bytes(raw)
                    args = (str(self.path), "--positions", "127", "--carrier", CARRIER)
                    with recording_authentication_reads() as reads:
                        result = self.command(*args)
                    self.assertEqual((result[0], result[2]), (0, ""))
                    self.assertEqual(reads.unrepresented, [])
                    self.assertEqual(len(reads), 1)
                    self.assertEqual(reads[0].sha256, hashlib.sha256(raw).hexdigest())
                    with V2AuthenticationReadSession() as session:
                        self.assertEqual(self.command(*args), result)
                    record = session.records[str(self.path.resolve())]
                    self.assertEqual(record.sha256, reads[0].sha256)
                    self.assertEqual(record.read_count, 1)
                    self.assertTrue(record.strict_parse_succeeded)

    def test_real_reader_rejects_invalid_inputs_in_both_modes(self):
        tail = json.dumps(qwen3())[1:].encode()
        for bad in (
            b"\xff",
            b"{",
            b'{"model_type":"wrong",' + tail,
            b'{"extra":NaN,' + tail,
            b'{"extra":1e500,' + tail,
            b'{"extra":' + b"9" * 400 + b"," + tail,
            b'{"extra":[{"estimator_registration":{}}],' + tail,
        ):
            with self.subTest(prefix=bad[:25]):
                self.path.write_bytes(bad)
                args = (str(self.path), "--positions", "1")
                ordinary = self.command(*args)
                with V2AuthenticationReadSession():
                    guarded = self.command(*args)
                self.assertEqual(ordinary, guarded)
                self.assertEqual(ordinary[:2], (2, ""))
                self.assertIn("error:", ordinary[2])

    def test_missing_file_and_directory(self):
        for path in (self.path, self.path.parent):
            status, out, err = self.command(str(path), "--positions", "1")
            self.assertEqual((status, out), (2, ""))
            self.assertIn("error:", err)

    def test_bad_input_never_prints_partial_totals(self):
        for bad in ("", "0", "-1", "1,-1", "1,0", "1,", ",1", "1,,2", "1,2.5", "1_0", "2,x"):
            with self.subTest(positions=bad):
                self.refuse(qwen3(), "--positions", "--positions", bad)
        self.refuse(qwen3(), "--positions", "--carrier", CARRIER)
        self.refuse(qwen3(), "--positions", "--positions", "0", "--positions", "1")
        self.refuse(qwen3(), "--carrier", "--positions", "1", "--carrier", "mlx")
        self.refuse(qwen35(), "--carrier llama.cpp-seq-v4", "--positions", "10")
        self.refuse([], "object")
        huge = dict(qwen3(), num_hidden_layers=1, num_attention_heads=1,
                    num_key_value_heads=1, head_dim=2**30 + 2**29)
        self.refuse(huge, "file size", "--positions", "1,2147483647", "--carrier", CARRIER)

    def test_leading_zeroes_do_not_change_a_position_count(self):
        for value in ("0001", "00000000001"):
            self.assertEqual(
                self.invoke(json.dumps(qwen3()), "--positions", value),
                self.invoke(json.dumps(qwen3()), "--positions", "1"),
            )

    def test_older_model_guidance_is_for_tensors_only(self):
        for model in ("qwen2", "llama"):
            error = self.refuse(dict(qwen3(), model_type=model), "kv-size")
            self.assertIn("tensor estimates only", error)

    def test_converter_alias_cannot_replace_the_text_tower(self):
        alternate = dict(qwen35()["text_config"], num_key_value_heads=2)
        for field in ("llm_config", "lm_config", "thinker_config", "language_config", "lfm"):
            override = {"text_config": alternate} if field == "thinker_config" else alternate
            for cfg in (qwen3(), qwen35(), qwen35()["text_config"]):
                with self.subTest(model=cfg["model_type"], alias=field):
                    self.refuse({**cfg, field: override}, field)

    def test_position_list_allows_only_ascii_spacing(self):
        self.assertEqual(
            self.invoke(json.dumps(qwen3()), "--positions", " 127,\t129 "),
            self.invoke(json.dumps(qwen3()), "--positions", "127,129"),
        )
        for invalid in ("1,\u00a02", "\u30001", "1\u2009", "1,\uff12"):
            self.refuse(qwen3(), "--positions", "--positions", invalid)

    def test_unknown_or_ambiguous_layouts_are_refused(self):
        for model in (None, "qwen3_next", "qwen3_5_moe", []):
            with self.subTest(model=model):
                self.refuse(dict(qwen3(), model_type=model), "model_type")
        self.refuse({}, "model_type")
        self.refuse(dict(qwen35(), model_type="other"), "model_type")
        self.refuse(dict(qwen35(), text_config=qwen3()), "model_type")
        self.refuse(dict(qwen35(), text_config=None), "text_config")
        self.refuse(dict(qwen3(), text_config=qwen3()), "text_config")
        self.refuse(dict(qwen3(), architectures=["DifferentModel"]), "architectures")
        self.refuse(dict(qwen3(), linear_key_head_dim=128), "linear_key_head_dim")
        self.refuse(dict(qwen3(), num_kv_heads=1), "num_kv_heads")
        self.refuse(dict(qwen3(), n_kv_heads=1), "n_kv_heads")
        # The pinned converter reads n_layers before num_hidden_layers.
        self.refuse(dict(qwen3(), n_layers=24), "n_layers")
        self.refuse(dict(qwen3(), num_key_value_heads=3), "num_key_value_heads")
        self.refuse(dict(qwen3(), mtp_num_hidden_layers=1), "mtp_num_hidden_layers")
        self.refuse(dict(qwen3(), rope_scaling={"mrope_section": [1, 2, 3]}), "rope_scaling")
        self.refuse(dict(qwen3(), rope_parameters={"mrope_interleaved": True}), "rope_parameters")
        self.refuse(dict(qwen3(), rope_parameters={"rope_type": "default"}), "rope_parameters")
        self.assertEqual(
            cache_size.project(dict(qwen3(), rope_parameters=None), 127, CARRIER),
            cache_size.project(qwen3(), 127, CARRIER),
        )
        self.refuse(dict(qwen3(), num_key_value_heads=2**20, num_attention_heads=2**20,
                         head_dim=2**12), "head_dim")

    def test_unsupported_windows(self):
        for key, value in (("use_sliding_window", True), ("use_sliding_window", 0),
                           ("sliding_window", 512), ("sliding_window_pattern", [1, 0])):
            for config in (qwen3(), qwen35(), qwen35()["text_config"]):
                with self.subTest(key=key, model=config["model_type"]):
                    self.refuse({**config, key: value}, key)

    def test_layer_map_must_agree_at_every_position(self):
        text = qwen35()["text_config"]
        del text["layer_types"]
        self.refuse(text, "layer_types")
        for layers in (None, FULL, [], [FULL] * 32, [LINEAR] * 32, [{}] * 32,
                       [LINEAR] * 31 + ["other"], [FULL, LINEAR, LINEAR, LINEAR] * 8):
            with self.subTest(layers=layers):
                self.refuse(dict(text, layer_types=layers), "layer_types")
        self.refuse(
            dict(qwen35()["text_config"], full_attention_interval=2), "full_attention_interval"
        )
        for layers in (None, [FULL], [FULL] * 35 + [LINEAR], ["sliding_attention"] * 36):
            self.refuse(dict(qwen3(), layer_types=layers), "layer_types")
        bad = dict(qwen3(), layer_types=[LINEAR] * 36)
        _, _, err = self.invoke(json.dumps(bad), "--positions", "1")
        self.assertNotIn("full_attention_interval", err)

    def test_hybrid_rope_and_precision_fields_on_both_levels(self):
        for config in (qwen35(), qwen35()["text_config"]):
            self.refuse(dict(config, rope_scaling={"rope_type": "default"}), "rope_scaling")
            self.refuse(dict(config, mamba_ssm_dtype="float16"), "mamba_ssm_dtype")
            for params in (
                "bad", [], {"mrope_interleaved": False}, {"mrope_interleaved": 1},
                {"sliding_attention": {}}, {"rope_type": "unsupported"},
                {"rope_theta": "bad"}, {"partial_rotary_factor": False},
            ):
                with self.subTest(model=config["model_type"], params=params):
                    self.refuse(dict(config, rope_parameters=params), "rope_parameters")
            for sections in (None, "bad", [], [1], [0, 0, 0], [1, True, 2],
                             [11, 11, -1], [11, 11, 1.5], [11, 11, 10, 0, 0]):
                with self.subTest(model=config["model_type"], sections=sections):
                    bad = dict(config, rope_parameters={"mrope_section": sections})
                    self.refuse(bad, "mrope_section")
        wrapped = qwen35()
        del wrapped["text_config"]["mamba_ssm_dtype"]
        self.refuse(dict(wrapped, mamba_ssm_dtype="float16"), "mamba_ssm_dtype")

    def test_default_and_explicit_interleaved_sections_preserve_record_size(self):
        expected = cache_size.project(qwen35(), 127, CARRIER)
        # Conversion overlays the text tower onto the wrapper.
        wrapper = dict(qwen35(), num_hidden_layers=16, head_dim=128)
        self.assertEqual(cache_size.project(wrapper, 127, CARRIER), expected)
        for sections in ([11, 11, 10], [11, 11, 10, 0]):
            params = dict(mrope_section=sections, mrope_interleaved=True,
                          rope_type="default", partial_rotary_factor=0.25, rope_theta=10_000_000)
            config = qwen35()
            config["text_config"]["rope_parameters"] = params
            original = json.dumps(config)
            self.assertEqual(cache_size.project(config, 127, CARRIER), expected)
            self.assertEqual(json.dumps(config), original)

    def test_file_layer_limit_includes_mtp_but_mtp_has_no_prefix_rows(self):
        dense = dict(qwen3(), num_hidden_layers=512)
        self.assertEqual(cache_size.project(dense, 1, CARRIER).attention_layers, 512)
        dense["num_hidden_layers"] += 1
        self.refuse(dense, "num_hidden_layers")
        self.assertIsNone(cache_size.project(dense, 1).projected_file_bytes)
        text = qwen35()["text_config"]
        text.update(num_hidden_layers=508, mtp_num_hidden_layers=4)
        text["layer_types"] = ([LINEAR] * 3 + [FULL]) * 127
        total = cache_size.project(text, 1, CARRIER).projected_file_bytes
        no_mtp = dict(text, mtp_num_hidden_layers=0)
        self.assertEqual(total, cache_size.project(no_mtp, 1, CARRIER).projected_file_bytes)
        self.refuse(dict(text, mtp_num_hidden_layers=5), "mtp_num_hidden_layers")

    def test_hybrid_geometry_and_mtp(self):
        text = qwen35()["text_config"]
        for field, value in (("linear_num_value_heads", 7), ("linear_value_head_dim", 64),
                             ("linear_conv_kernel_dim", 1), ("mtp_num_hidden_layers", True),
                             ("mtp_num_hidden_layers", -1), ("mamba_ssm_dtype", "float16")):
            with self.subTest(field=field):
                self.refuse({**text, field: value}, field)
        self.refuse(dict(text, linear_num_value_heads=2**20), "row size")
        self.refuse(dict(text, mtp_num_hidden_layers=2**31 - 1), "mtp_num_hidden_layers")
        del text["mtp_num_hidden_layers"]
        self.refuse(text, "mtp_num_hidden_layers")


if __name__ == "__main__":
    unittest.main()
