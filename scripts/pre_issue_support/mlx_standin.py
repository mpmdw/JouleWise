"""Probe harness: run mlx-lm 0.31.3's real generate_step / stream_generate source
with a fake mlx.core that records every eval / async_eval / synchronize and which
model step each submitted graph belongs to.

The drive supplies the hash-checked mlx-lm 0.31.3 generate.py.
"""
from __future__ import annotations

import ast
import contextlib
import functools
from dataclasses import dataclass
from typing import Any, Callable, Generator, List, Optional, Tuple, Union


class Log:
    def __init__(self, clock):
        self.clock = clock
        self.items = []

    def add(self, kind, **kw):
        stamp = self.clock.stamp()
        self.items.append({"kind": kind, "mono": stamp.monotonic_after_s, "epoch": stamp.epoch_s, **kw})


class Arr:
    """Lazy array node. `steps` = set of model-step indices in its graph."""

    def __init__(self, mx, steps=frozenset(), length=1, value=7, deps=()):
        self.mx = mx
        self.steps = frozenset(steps)
        self.length = length
        self.value = value
        self.deps = tuple(deps)
        self.evaluated = False

    def _graph(self):
        # Unevaluated subgraph only: evaluated nodes are materialized leaves.
        seen, out, stack = set(), [], [self]
        while stack:
            node = stack.pop()
            if id(node) in seen or node.evaluated:
                continue
            seen.add(id(node))
            out.append(node)
            stack.extend(node.deps)
        return out

    def _derive(self, *others, length=None):
        steps = set(self.steps)
        for other in others:
            if isinstance(other, Arr):
                steps |= other.steps
        return Arr(self.mx, steps, self.length if length is None else length, self.value,
                   deps=(self, *[o for o in others if isinstance(o, Arr)]))

    def __getitem__(self, key):
        if isinstance(key, slice):
            start, stop, _ = key.indices(self.length)
            return Arr(self.mx, self.steps, max(0, stop - start), self.value, deps=(self,))
        return self._derive()

    def __len__(self):
        return self.length

    @property
    def size(self):
        return self.length

    @property
    def nbytes(self):
        return 0

    def __sub__(self, other):
        return self._derive(other)

    def squeeze(self, *_):
        return self._derive()

    def item(self):
        if not self.evaluated:
            self.mx.eval(self)
        self.mx.log.add("item", steps=sorted(self.steps))
        if self.mx.advance is not None:
            self.mx.advance("item", sorted(self.steps))
        return self.value


class FakeMx:
    def __init__(self, log):
        self.log = log
        self.submitted_steps = set()
        self.advance = None
        self.metal = type("metal", (), {"is_available": staticmethod(lambda: False)})
        mx = self

        class ArrayType(Arr):
            def __init__(self, data):
                Arr.__init__(self, mx, length=len(data))

        self.array = ArrayType

    def _submit(self, kind, arrays):
        steps = set()
        for array in arrays:
            if isinstance(array, (list, tuple)):
                for a in array:
                    steps |= self._mark(a)
            elif isinstance(array, Arr):
                steps |= self._mark(array)
        new = sorted(steps - self.submitted_steps)
        self.submitted_steps |= steps
        self.log.add(kind, new_steps=new)
        if self.advance is not None:
            self.advance(kind, new)

    def _mark(self, array):
        steps = set()
        for node in array._graph():
            if not node.evaluated:
                steps |= set(node.steps)
                node.evaluated = True
        return steps

    def eval(self, *arrays):
        self._submit("eval", arrays)

    def async_eval(self, *arrays):
        self._submit("async_eval", arrays)

    def synchronize(self, stream=None):
        self.log.add("synchronize", stream=stream)
        if self.advance is not None:
            self.advance("synchronize", [])

    @contextlib.contextmanager
    def stream(self, _s):
        yield

    def argmax(self, x, axis=-1):
        return x._derive()

    def logsumexp(self, x, keepdims=False):
        return x._derive()

    def concat(self, arrays):
        return arrays[0]._derive(*arrays[1:])

    def clear_cache(self):
        pass


    def get_peak_memory(self):
        return 0


class FakeModel:
    def __init__(self, mx):
        self.mx = mx
        self.calls = 0

    def __call__(self, input_tokens, cache=None, input_embeddings=None):
        index = self.calls
        self.calls += 1
        self.mx.log.add("model_call_built", step=index, tokens=input_tokens.length)
        return input_tokens._derive() if False else Arr(self.mx, {index}, input_tokens.length, deps=(input_tokens,))


class FakeCacheEntry:
    def __init__(self, mx, model):
        self.mx = mx
        self.model = model

    @property
    def state(self):
        # Prompt chunk state belongs to the latest model call.
        return Arr(self.mx, {self.model.calls - 1})


class FakeDetok:
    last_segment = "x"

    def add_token(self, _t):
        pass

    def finalize(self):
        pass


class FakeTokenizerWrapper:
    def __init__(self, tok):
        self._tok = tok
        self.eos_token_ids = getattr(tok, "eos_token_ids", set())
        self.bos_token = None
        self.detokenizer = FakeDetok()

    def encode(self, text, add_special_tokens=True):
        return self._tok.encode(text, add_special_tokens=add_special_tokens)


def load_real(source, names=("generate_step", "stream_generate", "GenerationResponse")):
    tree = ast.parse(source.read_text())
    keep = [node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names]
    assert {n.name for n in keep} == set(names), [n.name for n in keep]
    return ast.Module(body=keep, type_ignores=[])


def namespace(source, clock):
    log = Log(clock)
    mx = FakeMx(log)
    model = FakeModel(mx)
    ns = {
        "mx": mx, "nn": type("nn", (), {"Module": object}), "functools": functools,
        "dataclass": dataclass, "Optional": Optional, "Callable": Callable, "List": List, "Any": Any,
        "Generator": Generator, "Tuple": Tuple, "Union": Union, "time": __import__("time"),
        "PreTrainedTokenizer": object, "TokenizerWrapper": FakeTokenizerWrapper,
        "generation_stream": "GEN_STREAM",
        "cache": type("cache", (), {"make_prompt_cache": staticmethod(
            lambda m, max_kv_size=None: [FakeCacheEntry(mx, m)])}),
        "maybe_quantize_kv_cache": lambda *a, **k: None,
        "does_model_support_input_embeddings": lambda m: False,
        "wired_limit": lambda m, s: contextlib.nullcontext(),
        "speculative_generate_step": None,
    }
    exec(compile(load_real(source), str(source), "exec"), ns)
    return ns, log, mx, model
