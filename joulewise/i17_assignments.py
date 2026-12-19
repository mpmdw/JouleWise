"""Authenticate the frozen I17 offline assignments. No I/O or release authority."""

from hashlib import sha256
import json


_PLAN = "idle-plan.json"
_POLICY = "configs/campaign_policies/quiet_mac_p2_b5.json"
_PLAN_SHA = "edfca7f30973b213d7a762f2a0f234b4833a3396d7883b4efd84cdac96d67696"
_POLICY_SHA = "ba0f7b7f1538fe87f6281362efbba4b05f7dff74b4bfd78e84c98b9e8859bc60"


def _require(ok: bool) -> None:
    if not ok:
        raise ValueError("i17_packet") from None


def _order_bytes(session: int, rows: list[dict]) -> bytes:
    manifest = {
        "schema_version": "joulewise.order_manifest.v1",
        "draft_status": "offline_only",
        "manifest_id": f"idle1217-s{session}",
        "planned_n_bundles": 16,
        "executed_order": [
            {k: v for k, v in row.items() if k != "session"} for row in rows
        ],
    }
    return (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()


def verify_packet(
    files: dict[str, bytes],
) -> tuple[tuple[int, int, int, int, str, int, str, str, str], ...]:
    """Require all 70 raw files. The caller must bind a unique, stable snapshot."""
    _require(type(files) is dict and len(files) == 70)
    # Copy only validated entries. Rebuilding a sparse dict can call
    # equality on arbitrary colliding keys even when the dict is exact.
    snapshot = {}
    for key, value in files.items():
        _require(type(key) is str and len(key) <= 128)
        _require(type(value) is bytes and len(value) <= 32768)
        snapshot[key] = value
    _require(len(snapshot) == 70)

    # Only the exact authenticated plan is ever parsed. Its digest commits the
    # assignments, config digests, policy pin, seed and offline-only status.
    plan = snapshot.pop(_PLAN, b"")
    _require(sha256(plan).hexdigest() == _PLAN_SHA)
    _require(sha256(snapshot.pop(_POLICY, b"")).hexdigest() == _POLICY_SHA)
    assignments = json.loads(plan)["assignments"]
    out = []
    for session in range(1, 5):
        folder = f"idle/s{session}"
        rows = assignments[16 * (session - 1):16 * session]
        order = snapshot.pop(f"{folder}/order_manifest.json", None)
        _require(order == _order_bytes(session, rows))
        for row in rows:
            name = f"{folder}/{row['config']}"
            digest = sha256(snapshot.pop(name, b"")).hexdigest()
            _require(digest == row["config_sha256"])
            out.append((
                session, row["index"], row["block_index"], row["position_in_block"],
                row["workload"], row["records"], row["run_id"], name, digest,
            ))
    _require(len(out) == 64 and not snapshot)
    return tuple(out)
