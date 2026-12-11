"""Build and independently check the compact Paper 1 BYTES table."""
from hashlib import sha256
import json

from scripts import bytes_fill as fill


MANIFEST = "registered-manifest.json"
COLUMNS = ("model", "role", "routed experts", "b (GB)", "R (GB)", *fill.BOUNDARIES)


def read_manifest(path, release, analysis):
    raw = fill.read_file(path)
    manifest = json.loads(raw)
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if (sha256(raw).hexdigest() != release["manifest_blob_sha256"]
            or sha256(canonical.encode()).hexdigest() != analysis["analysis_record"]["manifest_sha256"]):
        raise ValueError("manifest binding")
    # Preserve the decimal spelling of the two copied columns.
    return json.loads(raw, parse_float=str)["models"]


def source(file, field):
    return {"file": file, "field": field}


def cell(text, *sources):
    return {"text": text, "sources": sources}


def primary_records(analysis, name, predicate=lambda row: True):
    return [(i, r) for i, r in enumerate(analysis[name])
            if fill.group(r)[1:] == fill.PRIMARY and predicate(r)]


def analysis_rows(models, analysis, checked, slots):
    points = dict(((r["boundary"], r["model"]), (i, r))
                  for i, r in primary_records(analysis, "model_estimates"))
    words = dict(((r["boundary"], r["model"]), i)
                 for i, r in primary_records(analysis, "h1", lambda r: r["pass_id"] == "mean"))
    missing_fits = {r["boundary"]: i for i, r in primary_records(analysis, "unavailable",
                    lambda r: r["reason"] == fill.FIT_INCOMPLETE)}
    answers = {r["boundary"]: (i, r) for i, r in primary_records(analysis, "moe")}
    rows = []
    for i, model in enumerate(models):
        path = f"/models/{i}/"
        name = model["model"]
        label = fill.model_label(name)
        experts = (f"{model['experts_per_tok']} of {model['num_experts']}" if model["moe"] else "")
        expert_sources = [source(MANIFEST, path + field) for field in
                          (("experts_per_tok", "num_experts") if model["moe"] else ("moe",))]
        cells = {
            "model": cell(label, source(MANIFEST, path + "model")),
            "role": cell(model["role"], source(MANIFEST, path + "role")),
            "routed experts": cell(experts, *expert_sources),
            "b (GB)": cell(model["b_GB"], source(MANIFEST, path + "b_GB")),
            "R (GB)": cell(model["R_GB"], source(MANIFEST, path + "R_GB")),
        }
        for boundary in fill.BOUNDARIES:
            j, point = points[boundary, name]
            if point["role"] != model["role"] or point["moe"] != model["moe"]:
                raise ValueError("manifest roster")
            role = source("model_estimates.json", f"/{j}/role")
            if model["role"] == "fit":
                cells[boundary] = cell("", role)
            else:
                row = checked[boundary, label, "pass mean"]
                reason = row.get("reason")
                if boundary in missing_fits:
                    cells[boundary] = cell(reason.value, role, source(
                        "unavailable.json", f"/{missing_fits[boundary]}/reason"))
                else:
                    idx = words[boundary, name]
                    cells[boundary] = (cell("missing (" + reason.value + ")", role,
                                            source("h1.json", f"/{idx}/status"),
                                            source("h1.json", f"/{idx}/reason")) if reason
                                       else cell(row["word"].value, role, source("h1.json", f"/{idx}/word")))
        rows.append(cells)
    if set(points) != {(b, m["model"]) for b in fill.BOUNDARIES for m in models}:
        raise ValueError("manifest roster coverage")
    final = {field: cell("Active or resident" if field == "model" else "") for field in COLUMNS[:5]}
    for boundary, short in fill.BOUNDARIES.items():
        i, record = answers[boundary]
        refs = [source("moe.json", f"/{i}/answer")]
        if record["answer"] == "missing":
            refs.append(source("moe.json", f"/{i}/reason"))
            refs.extend(source("model_estimates.json", f"/{j}/{field}")
                        for (b, _), (j, point) in points.items() if b == boundary and point["moe"]
                        for field in ("moe", "status"))
        final[boundary] = cell(slots[f"P1-BY-AR-{short}"].removeprefix("`").removesuffix("`"), *refs)
    return [*rows, final]


def twin_rows(models, output):
    # The independent twin carries roles, words, answers and the two manifest
    # GB quantities. Its manifest projection omits the expert counts, so those
    # come from the bound manifest, keyed by the twin's verified model identity.
    by_name = {row["model"].lower(): row for row in models}
    roster = output["roster"]
    if len(by_name) != 10 or by_name.keys() != roster.keys() or by_name.keys() != output["manifest"].keys():
        raise ValueError("twin roster coverage")
    groups = {b: output["h1"][key]["passes_mean"] for b, key in fill.TWIN_BOUNDARIES.items()}
    rows = []
    for name, model in by_name.items():
        independent = output["manifest"][name]
        kind = roster[name]["kind"]
        if kind not in ("fit", "dense", "moe"):
            raise ValueError("twin roster kind")
        values = [fill.twin_model_label(independent["model"]), "fit" if kind == "fit" else "heldout",
                  f"{model['experts_per_tok']} of {model['num_experts']}" if kind == "moe" else "",
                  independent["b_GB"], independent["R_GB"]]
        for group in groups.values():
            if kind == "fit":
                values.append("")
            elif group["status"] == "refused_fit_set_incomplete":
                values.append("H1 requires complete fit cells")
            elif (word := group["models"].get(name)) is None:
                values.append("missing (" + group["active_or_resident"]["reason"] + ")")
            elif word.get("status") == "missing":
                values.append("missing (" + word["reason"] + ")")
            else:
                values.append(word["word"])
        rows.append(values)
    final = ["Active or resident", "", "", "", ""]
    for h1 in groups.values():
        active_resident = h1["active_or_resident"]
        answer = active_resident["answer"]
        if h1["status"] == "refused_fit_set_incomplete":
            answer = "no answer (H1 requires complete fit cells)"
        elif answer == "missing":
            answer = f"no answer ({len(active_resident['moe_models'])} of the three MoE models had a point)"
        final.append(answer)
    return [*rows, final]


def render(manifest, analysis, checked, slots, twin_raw):
    rows = analysis_rows(manifest, analysis, checked, slots)
    printed = [[str(row[name]["text"]) for name in COLUMNS] for row in rows]
    exact_twin = twin_rows(manifest, json.loads(twin_raw, parse_float=str))
    fields = [(r, name) for r, (left, right) in enumerate(zip(printed, exact_twin, strict=True))
              for name, a, b in zip(COLUMNS, left, right, strict=True) if a != str(b)]
    report = {"compared": len(rows) * len(COLUMNS), "differing": len(fields), "differing_cells": fields}
    lines = [fill.markdown_row(COLUMNS), fill.markdown_row(["---"] * len(COLUMNS)),
             *(fill.markdown_row(row) for row in printed)]
    return "\n".join(lines) + "\n", {"columns": COLUMNS, "rows": rows}, report
