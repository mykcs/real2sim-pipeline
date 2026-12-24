"""Validate the bounded quality decision for a NEW or REVISED release.

This is a decision/evidence gate, not a scientific oracle or native engine gate.
Existing frozen releases are not migrated. The consumer's physical/image/input
binding and package checks remain required.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from evidence_binding import local_model_hashes

RECEIPT = "evidence/quality_review.json"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def check_quality_review(version_dir: Path) -> None:
    root = version_dir.resolve()
    path = root / RECEIPT
    require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root), f"missing {RECEIPT} for new/revised release")
    data = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(data, dict) and data.get("schema") == "r2s-quality-review/v1", "invalid quality review schema")
    for key in ("goal", "budget_reason", "stop_explanation"):
        require(nonempty(data.get(key)), f"missing {key}")
    budget, trials = data.get("max_trials"), data.get("trials_run")
    require(type(budget) is int and type(trials) is int and 0 <= trials <= budget,
            "invalid or exceeded predeclared trial budget")

    require(data.get("model_sha256") == local_model_hashes(root), "selected model input hash mismatch")

    refs = data.get("evidence")
    require(isinstance(refs, dict) and refs, "missing evidence references")
    for rel, digest in refs.items():
        p = Path(rel)
        require(not p.is_absolute() and ".." not in p.parts and p.as_posix() == rel and rel != RECEIPT,
                f"unsafe or self-referential evidence: {rel}")
        f = root / p
        require(f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(root),
                f"missing/outside evidence: {rel}")
        require(hashlib.sha256(f.read_bytes()).hexdigest() == digest, f"evidence hash mismatch: {rel}")

    metrics = data.get("metrics")
    require(isinstance(metrics, list) and metrics, "declare at least one task-relevant measurable metric")
    names = set()
    targets_met = True
    for m in metrics:
        require(isinstance(m, dict) and nonempty(m.get("name")) and nonempty(m.get("unit")), "invalid metric identity")
        name = m["name"]
        require(name not in names, f"duplicate metric: {name}")
        names.add(name)
        require(nonempty(m.get("threshold_reason")), f"{name}: explain acceptance and target source (including equality)")
        require(m.get("direction") in ("min", "max"), f"{name}: direction must be min or max")
        require(all(number(m.get(k)) for k in ("baseline", "selected", "acceptance", "target")),
                f"{name}: finite numeric baseline, selected, acceptance and target required")
        require(m.get("evidence") in refs, f"{name}: missing measured evidence reference")
        sign = 1 if m["direction"] == "min" else -1
        base, selected, limit, target = (sign * m[k] for k in ("baseline", "selected", "acceptance", "target"))
        require(target <= limit, f"{name}: optimization target weaker than acceptance")
        require(selected <= limit, f"{name}: selected result fails acceptance")
        require(selected <= base or nonempty(m.get("tradeoff")), f"{name}: unexplained regression")
        targets_met = targets_met and selected <= target

    opportunities = data.get("opportunities")
    require(isinstance(opportunities, list) and opportunities, "assess at least one concrete improvement opportunity")
    tested = 0
    for o in opportunities:
        require(isinstance(o, dict) and nonempty(o.get("action")) and nonempty(o.get("reason")),
                "opportunity requires action and reason")
        decision = o.get("decision")
        require(decision in ("tested", "not_worthwhile", "blocked"), "unresolved improvement opportunity")
        require(o.get("evidence") in refs, "opportunity lacks evidence reference")
        tested += decision == "tested"
    require(tested <= trials, "tested opportunities exceed recorded trials")

    stop = data.get("stop_reason")
    require(stop in ("target_met", "diminishing_returns", "tradeoff", "budget_exhausted", "blocked"),
            "invalid stop reason; merely passing acceptance is not enough")
    require(stop != "target_met" or targets_met, "optimization target not met")
    require(stop != "budget_exhausted" or trials == budget, "trial budget is not exhausted")
    require(stop != "blocked" or any(o["decision"] == "blocked" for o in opportunities),
            "blocked stop must identify a blocked opportunity")
