"""N1-only dispatch through the stock MLX workload implementation."""

from __future__ import annotations

from hashlib import sha256
import importlib
import json
import sys

from joulewise.adapters import resolve_transport
from joulewise.adapters.mlx_runtime import MlxRuntimeAdapter, _module_or_distribution_version
from joulewise.adapters.n1_powermetrics import N1PowermetricsAdapter
from joulewise.adapters.n1_timing import ARMS, SynchronizedSampler, start_phase, witness
from joulewise.interfaces import RuntimeEvent


class _GenerationSubmissions:
    """Observe submissions at the pinned generator's MLX entry points."""

    def __init__(self, generation, timing, clock):
        self.mx = generation.mx
        self.prompt_step = getattr(getattr(generation, "generate_step", None), "__code__", None)
        self.timing = timing
        self.clock = clock
        self.count = 0

    def __getattr__(self, name):
        return getattr(self.mx, name)

    def eval(self, *graphs):
        # Pinned generate_step evaluates one list of cache states per prompt
        # chunk. The explicit final-prompt eval uses the original mx below.
        prompt_chunk = (len(graphs) == 1 and isinstance(graphs[0], list)
                        and sys._getframe(1).f_code is self.prompt_step)
        if not prompt_chunk and "prefill_complete" not in self.timing:
            self.count += 1
        return self.mx.eval(*graphs)

    def async_eval(self, *graphs):
        if "prefill_complete" not in self.timing:
            self.count += 1
        result = self.mx.async_eval(*graphs)
        if "decode_submit" in self.timing and "decode_submitted" not in self.timing:
            self.timing["decode_submitted"] = witness("decode_submitted", self.clock.stamp())
        return result


class N1MlxAdapter(MlxRuntimeAdapter):
    """Use the existing prompt, sampler and stream with N1 timing witnesses."""

    def __init__(self, clock, edge, telemetry, expected_prompt_tokens):
        super().__init__(clock)
        self.edge = edge
        self.telemetry = telemetry
        self.expected_prompt_tokens = expected_prompt_tokens
        self.timing = {}
        self.generation_sampler = None
        self.submissions = None

    def _generate(self, *args, **kwargs):
        if self.telemetry.reference is None or _module_or_distribution_version(self._mlx_lm, "mlx-lm") != "0.31.3":
            raise ValueError("N1 requires a sampler phase reference and mlx-lm 0.31.3")
        self.timing.clear()
        if self.edge.arm == "native":
            record = super()._generate(*args, **kwargs)
        else:
            generation = importlib.import_module("mlx_lm.generate")
            submissions = _GenerationSubmissions(generation, self.timing, self._clock)
            self.submissions = generation.mx = submissions
            try:
                record = super()._generate(*args, **kwargs)
            finally:
                generation.mx = submissions.mx
                self.submissions = None
        ended = self._clock.stamp()
        if record.output_token_ids:
            tokens = json.dumps(record.output_token_ids, separators=(",", ":")).encode()
            self._add_witness(witness(
                "decode_end", ended, output_tokens=len(record.output_token_ids),
                token_ids_sha256=sha256(tokens).hexdigest(),
            ))
        record.events.extend(self.timing.values())
        record.events.sort(key=lambda event: event.timestamp_s)
        return record

    def _prompt_for_workload(self, config):
        prompt, token_ids, text = super()._prompt_for_workload(config)
        if len(token_ids) != self.expected_prompt_tokens:
            raise ValueError("N1 rendered prompt token count differs from its workload")
        return prompt, token_ids, text

    def _prepare_generation_sampler(self):
        sampler, provenance = super()._sampler_for_generation()
        if self.edge.arm == "native":
            return sampler, provenance
        generation = importlib.import_module("mlx_lm.generate")
        return SynchronizedSampler(
            sampler, self.submissions.mx, generation.generation_stream, self._clock,
            ARMS[self.edge.arm], self._add_witness, lambda: self.submissions.count,
        ), provenance

    def _sampler_for_generation(self):
        return self.generation_sampler

    def _add_witness(self, event):
        self.timing[event.phase] = event

    def _event(self, event_type, phase, message, metadata=None):
        if event_type == "phase_start" and phase == "prefill":
            self.generation_sampler = self._prepare_generation_sampler()
            start = start_phase(self._clock, self.edge, self.telemetry.reference)
            self._add_witness(start)
            return RuntimeEvent(start.timestamp_s, event_type, phase, message, metadata or {})
        physical = {("phase_end", "prefill"): ("prefill_complete", "device_sync"),
                    ("phase_start", "decode"): ("decode_submit", "device_submit")}
        if (event_type, phase) in physical:
            point, method = physical[event_type, phase]
            if self.edge.arm != "native" and point in self.timing:
                event = RuntimeEvent(
                    self.timing[point].timestamp_s, event_type, phase, message,
                    (metadata or {}) | {"phase_boundary_method": method},
                )
            else:
                event = super()._event(event_type, phase, message, metadata)
            if phase == "decode" or (phase == "prefill" and self.edge.arm != "native"):
                if "host_first_token" not in self.timing and "without emitted tokens" not in message:
                    self._add_witness(witness("host_first_token", self._clock.stamp()))
            return event
        return super()._event(event_type, phase, message, metadata)


class N1Registry:
    """One telemetry instance shared with the opt-in runtime for one request."""

    resolve_transport = staticmethod(resolve_transport)

    def __init__(self, clock, edge, expected_prompt_tokens, observed_origin):
        self.telemetry = N1PowermetricsAdapter(clock, observed_origin)
        self.runtime = N1MlxAdapter(clock, edge, self.telemetry, expected_prompt_tokens)

    def resolve_runtime(self, config, clock):
        return self.runtime, None

    def resolve_telemetry(self, config, clock):
        return self.telemetry, None
