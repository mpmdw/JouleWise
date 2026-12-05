#!/usr/bin/env python3
"""Build the two measured-trace panels for Paper 1 Figure 8 (RL-246 §7.5)."""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from html import escape
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from scripts import independent_recompute_b5 as b5, p1_explore as explore

CAPTION = ("One run per model, chosen by position before any trace was drawn. The figure shows how the records "
           "and the phase edges lie; it is not evidence that the assignment is right. "
           "(Appendix C, Phase attribution.)")
REFUSAL = "Figure 8 is unavailable because its inputs or output path did not match the requirements."


@dataclass(frozen=True)
class Choice:
    pack: str
    run_id: str
    position: int
    stream: str
    skipped: tuple[str, ...]
    exclusions_sha256: str

    @property
    def model(self):
        return b5.MODELS[self.pack]


def select_run(pack, archive, index_path):
    """Choose by registered roster position and recorded stream association alone."""
    cohorts, positions, digest = explore.primary_floor_cohorts(b5, archive, pack, ("prefill",))
    _, kept = cohorts["prefill"]
    index = explore.read_json(index_path)
    repeats = sorted(kept["repeat"], key=positions.__getitem__)
    for run_id in repeats:
        stream = index[run_id]
        if stream is not None and (not isinstance(stream, str) or not re.fullmatch(r"stream-\d+\.jsonl", stream)):
            raise ValueError("invalid meter stream association")
    for offset, run_id in enumerate(repeats):
        if index[run_id] is not None:
            return Choice(pack, run_id, positions[run_id], index[run_id], tuple(repeats[:offset]), digest)
    raise ValueError("no kept prefill repeat has a meter stream")


def meter_points(path, anchor, journal_path, phase_span, domain):
    """Place the original 50 Hz meter samples on the bundle's epoch clock."""
    flags = []
    reader = b5.Reader("", flags)
    stream = b5.MeterStream(path, reader)
    if flags or stream.header.get("rate_idx") != 2 or len(stream.times) < 2:
        raise ValueError("need a valid 50 Hz meter stream")
    lower = explore.number(anchor["wall_minus_monotonic_lower_s"], "wall offset lower bound")
    upper = explore.number(anchor["wall_minus_monotonic_upper_s"], "wall offset upper bound")
    if upper < lower:
        raise ValueError("wall-to-monotonic bounds are reversed")
    wall = (lower + upper) / 2
    journal = reader.lines(journal_path, "clock journal") if journal_path is not None else []
    origin = phase_span[0]
    origin_mono = (origin - wall) * 1e9
    offset, _ = stream.offset(origin_mono + (phase_span[1] - origin) * 5e8, journal, path.name)
    if offset is None or any(row["code"] != "meter_offset_from_journal" for row in flags):
        raise ValueError("meter stream lacks clock alignment")
    # Subtract the monotonic origin before rescaling to keep epoch rounding
    # out of the plotted sample positions. The rail and edge times use it too.
    times = [(time_ns - offset - origin_mono) / 1e9 for time_ns in stream.times]
    if (any(a >= b for a, b in zip(times, times[1:])) or times[0] > 0 or times[-1] < phase_span[1] - origin):
        raise ValueError("meter does not cover the selected phase edges")
    points = [(time, explore.number(power, "meter power")) for time, power in zip(times, stream.powers)
              if domain[0] <= time <= domain[1]]
    if len(points) < 2:
        raise ValueError("missing meter samples in the plotted interval")
    return points


@dataclass(frozen=True)
class Panel:
    choice: Choice
    epoch_origin: float
    rails: list[tuple[float, float, float]]
    meter: list[tuple[float, float]]
    phases: dict[str, tuple[float, float]]
    g: float
    m: float


def load_panel(choice, runs, meter_dir, journal_path, b_op):
    run = runs / choice.run_id
    metadata = explore.read_json(run / "metadata.json")
    if (metadata["run_id"] != choice.run_id or metadata["model"]["name"] != choice.model
            or metadata["workload_provenance"]["prompt"]["realized_token_count"] != 2048):
        raise ValueError("bundle identity or prompt does not match the selected repeat")
    anchor = metadata["uncertainty_evidence"]["clock_anchor"]
    if anchor["status"] != "bounded":
        raise ValueError("selected repeat needs a bounded clock anchor")
    span = explore.number(anchor["wall_minus_monotonic_span_s"], "run clock span", nonnegative=True)
    g = explore.number(b_op + span, "phase edge half-width", nonnegative=True)
    m = explore.number(anchor["effective_clock_anchor_bound_s"], "anchor half-width", nonnegative=True)

    prefill = explore.phase_edges(run, "prefill")
    decode = explore.phase_edges(run, "decode")
    if prefill[1] > decode[0]:
        raise ValueError("prefill and decode markers are reversed or overlap")
    records = b5.csv_records((run / "power_trace.csv").read_bytes())
    origin = prefill[0]
    if (records[0][1] != explore.number(anchor["first_sample_end_point_epoch_s"], "first record endpoint")
            or any(right[0] < left[1] - math.ulp(left[1]) for left, right in zip(records, records[1:]))
            or origin < records[0][0] or decode[1] > records[-1][1]):
        raise ValueError("phase edges or clock anchor do not match rail record spans")
    rails = [(start - origin, end - origin, power) for start, end, power in records]
    phases = {"Prefill": (0.0, prefill[1] - origin), "Decode": (decode[0] - origin, decode[1] - origin)}
    meter = meter_points(meter_dir / choice.stream, anchor, journal_path, (origin, decode[1]),
                         (rails[0][0], rails[-1][1]))
    return Panel(choice, origin, rails, meter, phases, g, m)


def fallback_note(choices):
    lines = [f"{choice.model} used {choice.run_id} because the earlier kept {'repeat' if len(choice.skipped) == 1 else 'repeats'} "
             f"{', '.join(choice.skipped)} had no meter stream." for choice in choices if choice.skipped]
    return " ".join(lines)


def render(panels, caption):
    left, right = 78, 742
    x_min = min(min(panel.rails[0][0], -panel.g, -panel.m) for panel in panels)
    x_max = max(max(panel.rails[-1][1], panel.phases["Decode"][1] + max(panel.g, panel.m)) for panel in panels)

    def x(time):
        return left + (right - left) * (time - x_min) / (x_max - x_min)

    elements = [f'''<svg xmlns="http://www.w3.org/2000/svg" width="820" height="660" viewBox="0 0 820 660"
  role="img" aria-labelledby="title caption">
  <title id="title">Figure 8. Measured rail and DC-input traces</title>
  <desc id="caption">{escape(caption)}</desc>
  <style>
    text {{ font: 13px sans-serif; fill: #242935; }}
    .model {{ font-weight: bold; font-size: 16px; }}
    .axis {{ fill: none; stroke: #555d69; stroke-width: 1; }}
    .grid {{ stroke: #d9dee5; stroke-width: 1; }}
    .rail {{ fill: none; stroke: #174d84; stroke-width: 1.6; }}
    .meter {{ fill: #a44324; }}
    .edge {{ stroke: #343943; stroke-dasharray: 4 3; }}
    .g {{ fill: #b9a7d4; fill-opacity: .55; }}
    .m {{ fill: none; stroke: #432875; stroke-width: 1.2; }}
  </style>
  <rect width="820" height="660" fill="white"/>
  <path class="rail" d="M78 27H100"/><text x="106" y="31">SoC rails</text>
  <circle class="meter" cx="238" cy="27" r="2"/><text x="249" y="31">DC input (50 Hz)</text>
  <path class="edge" d="M405 27H430"/><text x="438" y="31">Phase edge</text>
  <rect class="g" x="546" y="20" width="20" height="12"/><text x="572" y="31">±g</text>
  <path class="m" d="M627 22V31H647V22"/><text x="653" y="31">±m</text>''']

    for index, panel in enumerate(panels):
        top, bottom = 100 + index * 278, 288 + index * 278
        rail_max = max(value for _, _, value in panel.rails) or 1.0
        meter_min = min(0.0, min(value for _, value in panel.meter))
        meter_max = max(0.0, max(value for _, value in panel.meter))
        if meter_max == meter_min:
            meter_max = meter_min + 1.0

        def y(power, low, high):
            return bottom - (bottom - top) * (power - low) / (high - low)

        elements.append(f'<text class="model" x="{left}" y="{top - 47}">{escape(panel.choice.model)}</text>')
        elements.append(f'<text x="{left}" y="{top - 25}">SoC rails (W)</text>'
                        f'<text x="{right}" y="{top - 25}" text-anchor="end">DC input (W)</text>')
        for tick in range(5):
            fraction = tick / 4
            yy = bottom - (bottom - top) * fraction
            elements.append(f'<path class="grid" d="M{left} {yy:.3f}H{right}"/>'
                            f'<text x="{left - 8}" y="{yy + 4:.3f}" text-anchor="end">{rail_max * fraction:.4g}</text>'
                            f'<text x="{right + 8}" y="{yy + 4:.3f}">'
                            f'{meter_min + (meter_max - meter_min) * fraction:.4g}</text>')
        for name, (on, off) in panel.phases.items():
            elements.append(f'<text x="{x((on + off) / 2):.3f}" y="{top - 7}" text-anchor="middle">{name}</text>')
        edges = sorted({edge for limits in panel.phases.values() for edge in limits})
        for edge in edges:
            elements.append(f'<rect class="g" x="{x(edge - panel.g):.5f}" y="{top}" '
                            f'width="{x(edge + panel.g) - x(edge - panel.g):.5f}" height="{bottom - top}"/>')
        moves = []
        previous_end = None
        for start, end, power in panel.rails:
            yy = y(power, 0, rail_max)
            # Record placement rounds in epoch seconds, before we subtract
            # the panel origin. Allow one ulp at that original scale.
            if previous_end is not None and abs(start - previous_end) <= math.ulp(panel.epoch_origin + previous_end):
                moves.append(f'V{yy:.3f}H{x(end):.5f}')
            else:
                moves.append(f'M{x(start):.5f} {yy:.3f}H{x(end):.5f}')
            previous_end = end
        elements.append(f'<path class="rail" d="{" ".join(moves)}"/>')
        elements.extend(f'<circle class="meter" cx="{x(time):.5f}" cy="{y(power, meter_min, meter_max):.3f}" r="1.35"/>'
                        for time, power in panel.meter)
        for edge in edges:
            elements.append(f'<path class="edge" d="M{x(edge):.5f} {top}V{bottom}"/>'
                            f'<path class="m" d="M{x(edge - panel.m):.5f} {bottom + 4}v8'
                            f'H{x(edge + panel.m):.5f}v-8"/>')
        elements.append(f'<path class="axis" d="M{left} {top}V{bottom}H{right}V{top}"/>')
        for tick in range(6):
            time = x_min + (x_max - x_min) * tick / 5
            xx = x(time)
            elements.append(f'<path class="axis" d="M{xx:.3f} {bottom + 15}v4"/>'
                            f'<text x="{xx:.3f}" y="{bottom + 37}" text-anchor="middle">{time:.4g}</text>')
    elements.append('<text x="410" y="631" text-anchor="middle">Time since prefill start (s)</text>\n</svg>')
    return "\n".join(elements) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for pack in ("alpha", "beta"):
        parser.add_argument(f"--{pack}", type=Path, required=True, help="analysed primary floor archive")
        parser.add_argument(f"--{pack}-meter-index", type=Path, required=True, help="JSON of run ID to stream name or null")
        parser.add_argument(f"--{pack}-runs", type=Path, help="override ARCHIVE/sources/claim-runs")
        parser.add_argument(f"--{pack}-meter-dir", type=Path, help="directory of released session meter streams")
        parser.add_argument(f"--{pack}-clock-journal", type=Path, help="released session clock journal, if needed for RAW offset")
    parser.add_argument("--recompute", type=Path, help="registered Block 5 JSON with the operative bounds (required to render)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--select-only", action="store_true", help="print selected runs using only metadata")
    mode.add_argument("--out", type=Path, help="new SVG file")
    args = parser.parse_args(argv)
    try:
        choices = [select_run(pack.upper(), getattr(args, pack), getattr(args, f"{pack}_meter_index"))
                   for pack in ("alpha", "beta")]
        caption = " ".join(filter(None, (CAPTION, fallback_note(choices))))
        if not args.select_only:
            if args.recompute is None:
                raise ValueError("rendering requires the registered Block 5 recompute")
            recompute = explore.read_json(args.recompute)
            if recompute["schema"] != b5.SCHEMA or recompute["mode"] != "REGISTERED":
                raise ValueError("need the registered Block 5 recompute")
            bounds = {}
            for choice in choices:
                source = recompute["inputs"][choice.pack]
                if source["claim_usable"] is not True or source["exclusions_sha256"] != choice.exclusions_sha256:
                    raise ValueError("registered exclusions digest differs from the recompute")
                bounds[choice.pack] = explore.number(recompute["windows"][choice.pack]["b_op_s"],
                                                     "session operative bound", nonnegative=True)
            panels = []
            for choice in choices:
                pack = choice.pack.lower()
                runs = getattr(args, f"{pack}_runs") or getattr(args, pack) / "sources/claim-runs"
                meter_dir = getattr(args, f"{pack}_meter_dir")
                if meter_dir is None:
                    raise ValueError("specify both released meter directories")
                panels.append(load_panel(choice, runs, meter_dir, getattr(args, f"{pack}_clock_journal"),
                                         bounds[choice.pack]))
            explore.write_new_outputs((args.out, render(panels, caption)))
    except (OSError, KeyError, TypeError, ValueError, ArithmeticError, AttributeError, csv.Error):
        print(REFUSAL)
        return 2
    for choice in choices:
        print(f"{choice.model}: {choice.run_id} (position {choice.position}, {choice.stream})")
    if not args.select_only:
        print(caption)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
