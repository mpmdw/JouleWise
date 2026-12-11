"""Shared blinding policy for the drive and its child interpreter."""

import re


N1_REGISTRATION_SCHEMA = "docs/registrations/n1_edge_v1.schema.json"
N1_INPUTS = (
    "n1-edge-inputs.json",
    "configs/align/v4/r1_runtime.json",
    "configs/campaign_policies/quiet_mac_p2_b5.json",
    *(f"configs/campaigns/n1_edge_v1/{model}-{workload}.json"
      for model in ("qwen3-1p7b", "qwen3-8b") for workload in ("d42", "p2048")),
)
PROTECTED_COMPONENTS = frozenset({
    "custody", "energy", "key", "keys", "looks", "meter", "power", "registration",
    "protected", "restricted", "sealed", "threshold", "transcript", "withheld",
})


def protected_location(path):
    name = path.as_posix().lower()
    return (
        name.startswith(("/users/edr/night-", "/users/edr/campaign-out", "/volumes/jw-ext/bytes-release"))
        or bool(set(name.split("/")) & {"custody", "withheld", "sealed", "restricted"})
        or "/docs/bytes/stage1/" in f"/{name}"
        or "/docs/registrations/" in f"/{name}" and not name.endswith(".schema.json")
        or "/configs/campaigns/align_v4/registration/" in f"/{name}"
    )


def protected_label(path):
    words = re.split(r"[^a-z0-9]+", path.as_posix().lower())
    return any(word in PROTECTED_COMPONENTS or word.removesuffix("s") in PROTECTED_COMPONENTS for word in words)
