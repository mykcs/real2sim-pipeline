#!/usr/bin/env python3
"""Deterministic P2 -> P3 controlled micro-interaction calibration tool (pure stdlib).

Inspired by CUE (Calibration Using Exploration) and low-cost Mini-SysID:
converts 3-5 controlled physical micro-experiments (ruler + 60fps phone video / incline board)
into calibrated physics parameters, narrowed RL DR ranges, structured evidence JSON
(`evidence/p3_calibration.json`), and optional updates to `source/spec.json` and
`provenance_scorecard.json`.

Subcommands:
  tilt    : Incline ramp slip-onset test -> static_friction (mu_s)
  slide   : Horizontal push-to-stop test -> dynamic_friction / sliding_mu (mu_d)
  roller  : Inclined flow-rack roll-down test -> equivalent rolling resistance (mj_rolling_friction)
  squeeze : Known-load wall compression test -> compliant contact advisory (mj_solref)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

G_MPS2 = 9.81
MIN_RECOMMENDED_TRIALS = 3
SCHEMA_VERSION = "1.0"
TOOL_NAME = "calibrate_p2_to_p3.py"


def _parse_float_list(raw: str, label: str) -> List[float]:
    vals: List[float] = []
    for tok in raw.split(","):
        s = tok.strip()
        if not s:
            continue
        try:
            v = float(s)
        except ValueError as exc:
            raise ValueError(f"{label} 包含非数字项: {s!r}") from exc
        if not math.isfinite(v):
            raise ValueError(f"{label} 包含非法非有限数值: {s!r}")
        vals.append(v)
    if not vals:
        raise ValueError(f"{label} 不能为空")
    return vals


def _parse_pairs(raw: str, label: str) -> List[Tuple[float, float]]:
    pairs: List[Tuple[float, float]] = []
    for tok in raw.split(","):
        s = tok.strip()
        if not s:
            continue
        if ":" not in s:
            raise ValueError(f"{label} 每组需用冒号分隔（如 0.42:0.55），实际为: {s!r}")
        a_s, b_s = s.split(":", 1)
        try:
            a, b = float(a_s.strip()), float(b_s.strip())
        except ValueError as exc:
            raise ValueError(f"{label} 包含非数字对: {s!r}") from exc
        if not (math.isfinite(a) and math.isfinite(b)) or a <= 0 or b <= 0:
            raise ValueError(f"{label} 两个数值必须为正有限数: {s!r}")
        pairs.append((a, b))
    if not pairs:
        raise ValueError(f"{label} 不能为空")
    return pairs


def _summarize(values: List[float]) -> Dict[str, float]:
    mean_v = statistics.fmean(values)
    median_v = statistics.median(values)
    stdev_v = statistics.stdev(values) if len(values) >= 2 else 0.0
    return {
        "n_trials": len(values),
        "mean": round(mean_v, 5),
        "median": round(median_v, 5),
        "stdev": round(stdev_v, 5),
        "min": round(min(values), 5),
        "max": round(max(values), 5),
    }


def _narrow_dr(median_v: float, stdev_v: float, margin_pct: float = 0.15, floor: float = 0.05) -> List[float]:
    pad = max(median_v * margin_pct, stdev_v * 1.5, 0.02)
    lo = max(floor, median_v - pad)
    hi = max(lo + 0.02, median_v + pad)
    return [round(lo, 4), round(hi, 4)]


def compute_tilt(args: argparse.Namespace) -> Dict[str, Any]:
    trials: List[Dict[str, float]] = []
    mu_vals: List[float] = []

    if args.angles_deg:
        angles = _parse_float_list(args.angles_deg, "--angles-deg")
        for deg in angles:
            if not (0.5 <= deg < 85.0):
                raise ValueError(f"起滑倾角需在 (0.5, 85) 度之间，收到: {deg}")
            mu = math.tan(math.radians(deg))
            mu_vals.append(mu)
            trials.append({"angle_deg": round(deg, 3), "mu_s": round(mu, 5)})
    elif args.heights:
        if args.ramp_length is None or args.ramp_length <= 0:
            raise ValueError("使用 --heights 时必须提供正数 --ramp-length（斜板长度，单位米）")
        heights = _parse_float_list(args.heights, "--heights")
        L = float(args.ramp_length)
        for h in heights:
            if h <= 0 or h >= L:
                raise ValueError(f"抬起高度 h={h} 必须满足 0 < h < ramp_length ({L})")
            horiz = math.sqrt(L * L - h * h)
            mu = h / horiz
            deg = math.degrees(math.atan(mu))
            mu_vals.append(mu)
            trials.append({"height_m": round(h, 4), "ramp_length_m": round(L, 4), "angle_deg": round(deg, 3), "mu_s": round(mu, 5)})
    else:
        raise ValueError("tilt 子命令必须提供 --heights + --ramp-length，或 --angles-deg")

    stats = _summarize(mu_vals)
    dr = _narrow_dr(stats["median"], stats["stdev"], margin_pct=0.15, floor=0.05)
    return {
        "experiment_type": "tilt_static_friction",
        "contact_pair": args.contact_pair,
        "parameter": "static_friction",
        "unit": "dimensionless",
        "formula": "mu_s = tan(theta) = h / sqrt(L^2 - h^2)",
        "trials": trials,
        "summary": stats,
        "recommended_value": round(stats["median"], 4),
        "recommended_dr_range": dr,
        "spec_target": "friction.static_mu",
        "honest_scope_note": f"仅标定接触对 [{args.contact_pair}] 的静摩擦，不代表未实测接触对。",
    }


def compute_slide(args: argparse.Namespace) -> Dict[str, Any]:
    trials: List[Dict[str, float]] = []
    mu_vals: List[float] = []

    if args.pairs:
        pairs = _parse_pairs(args.pairs, "--pairs (dist_m:time_s)")
        for dist_m, time_s in pairs:
            acc = (2.0 * dist_m) / (time_s * time_s)
            mu = acc / G_MPS2
            mu_vals.append(mu)
            trials.append({"dist_m": round(dist_m, 4), "time_s": round(time_s, 4), "decel_mps2": round(acc, 4), "mu_d": round(mu, 5)})
        formula = "a = 2*d / t^2; mu_d = a / g"
    elif args.vel_pairs:
        pairs = _parse_pairs(args.vel_pairs, "--vel-pairs (v0_mps:dist_m)")
        for v0, dist_m in pairs:
            acc = (v0 * v0) / (2.0 * dist_m)
            mu = acc / G_MPS2
            mu_vals.append(mu)
            trials.append({"v0_mps": round(v0, 4), "dist_m": round(dist_m, 4), "decel_mps2": round(acc, 4), "mu_d": round(mu, 5)})
        formula = "mu_d = v0^2 / (2*g*d)"
    else:
        raise ValueError("slide 子命令必须提供 --pairs (dist_m:time_s) 或 --vel-pairs (v0_mps:dist_m)")

    stats = _summarize(mu_vals)
    dr = _narrow_dr(stats["median"], stats["stdev"], margin_pct=0.15, floor=0.05)
    return {
        "experiment_type": "slide_dynamic_friction",
        "contact_pair": args.contact_pair,
        "parameter": "sliding_mu",
        "unit": "dimensionless",
        "formula": formula,
        "trials": trials,
        "summary": stats,
        "recommended_value": round(stats["median"], 4),
        "recommended_dr_range": dr,
        "spec_target": "friction.sliding_mu",
        "honest_scope_note": f"仅标定接触对 [{args.contact_pair}] 的滑动动摩擦（匀减速近似），不代表未实测接触对。",
    }


def compute_roller(args: argparse.Namespace) -> Dict[str, Any]:
    if not (0.5 <= args.angle_deg < 45.0):
        raise ValueError(f"流利条倾角 --angle-deg 需在 [0.5, 45) 度之间，收到: {args.angle_deg}")
    pairs = _parse_pairs(args.pairs, "--pairs (dist_m:time_s)")
    rad = math.radians(args.angle_deg)
    tan_a = math.tan(rad)
    cos_a = math.cos(rad)

    trials: List[Dict[str, float]] = []
    mu_vals: List[float] = []
    warnings: List[str] = []

    for dist_m, time_s in pairs:
        acc = (2.0 * dist_m) / (time_s * time_s)
        raw_mu = tan_a - acc / (G_MPS2 * cos_a)
        if raw_mu < 0.0:
            warnings.append(f"试验 (d={dist_m}, t={time_s}) 算得负滚动阻力 {raw_mu:.5f}（可能存在初速度或倾角测量偏小），已截断为 0.0005")
        clamped = max(0.0005, raw_mu)
        mu_vals.append(clamped)
        trials.append({
            "dist_m": round(dist_m, 4),
            "time_s": round(time_s, 4),
            "accel_mps2": round(acc, 4),
            "mu_roll_raw": round(raw_mu, 5),
            "mu_roll": round(clamped, 5),
        })

    stats = _summarize(mu_vals)
    dr = _narrow_dr(stats["median"], stats["stdev"], margin_pct=0.25, floor=0.0005)
    return {
        "experiment_type": "roller_rolling_resistance",
        "contact_pair": args.contact_pair,
        "parameter": "mj_rolling_friction",
        "unit": "dimensionless",
        "angle_deg": round(args.angle_deg, 3),
        "formula": "a = 2*d / t^2; mu_roll = tan(alpha) - a / (g*cos(alpha))",
        "trials": trials,
        "summary": stats,
        "recommended_value": round(stats["median"], 5),
        "recommended_dr_range": dr,
        "spec_target": "friction.rolling_mu",
        "warnings": warnings,
        "honest_scope_note": f"仅标定 [{args.contact_pair}] 在 {args.angle_deg:.1f}° 倾角下的等效滚动阻力，未拆分单颗滚轮轴承阻尼。",
    }


def compute_squeeze(args: argparse.Namespace) -> Dict[str, Any]:
    if args.load_kg <= 0 or args.box_mass_kg <= 0:
        raise ValueError("--load-kg 与 --box-mass-kg 必须为正数")
    deflections = _parse_float_list(args.deflections_mm, "--deflections-mm")
    trials: List[Dict[str, float]] = []
    tau_vals: List[float] = []
    k_vals: List[float] = []

    for dx_mm in deflections:
        if dx_mm <= 0:
            raise ValueError(f"凹陷量必须为正数（mm），收到: {dx_mm}")
        dx_m = dx_mm / 1000.0
        stiffness = (args.load_kg * G_MPS2) / dx_m
        tau_raw = math.sqrt(args.box_mass_kg / stiffness)
        tau_clamped = min(0.06, max(0.015, tau_raw))
        k_vals.append(stiffness)
        tau_vals.append(tau_clamped)
        trials.append({
            "load_kg": round(args.load_kg, 4),
            "deflection_mm": round(dx_mm, 3),
            "stiffness_npm": round(stiffness, 2),
            "tau_raw_s": round(tau_raw, 5),
            "solref_timeconst_s": round(tau_clamped, 4),
        })

    tau_stats = _summarize(tau_vals)
    k_stats = _summarize(k_vals)
    dr = _narrow_dr(tau_stats["median"], tau_stats["stdev"], margin_pct=0.20, floor=0.015)
    dr[1] = min(0.08, dr[1])
    return {
        "experiment_type": "compliant_wall_squeeze",
        "contact_pair": args.contact_pair,
        "parameter": "mj_solref_timeconst",
        "unit": "s",
        "formula": "k = m_load * g / dx; tau = clamp(sqrt(m_box / k), 0.015, 0.060)",
        "trials": trials,
        "summary": tau_stats,
        "stiffness_npm_summary": k_stats,
        "recommended_value": round(tau_stats["median"], 4),
        "recommended_mj_solref": [round(tau_stats["median"], 4), 1.0],
        "recommended_dr_range": dr,
        "spec_target": "compliance.mj_solref_timeconst_s",
        "honest_scope_note": f"仅标定 [{args.contact_pair}] 小形变柔顺刚体代理（mj_solref），不是大形变布料/FEM 仿真。",
    }


def _apply_to_spec(spec_path: Path, exp: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    target = exp["spec_target"]
    section_key, field_key = target.split(".", 1)
    section = spec.setdefault(section_key, {})
    if not isinstance(section, dict):
        raise ValueError(f"spec.json 中的 {section_key} 不是对象，无法回填")

    old_entry = section.get(field_key)
    old_val: Optional[float] = None
    if isinstance(old_entry, dict) and isinstance(old_entry.get("value"), (int, float)):
        old_val = float(old_entry["value"])

    new_val = float(exp["recommended_value"])
    note = (
        f"P3 微交互实测标定（{exp['experiment_type']}，接触对={exp['contact_pair']}，"
        f"n={exp['summary']['n_trials']}，中位数={new_val}，标准差={exp['summary']['stdev']}）"
    )
    if old_val is not None and old_val != 0:
        delta_pct = round(((old_val - new_val) / new_val) * 100.0, 2)
        note += f"；较原 P2 先验 {old_val} 偏差 {delta_pct:+.2f}%。"
    else:
        delta_pct = None

    section[field_key] = {
        "value": new_val,
        "source": "measured",
        "note": note,
    }
    if exp["experiment_type"] == "compliant_wall_squeeze":
        section["mj_solref"] = {
            "value": exp["recommended_mj_solref"],
            "source": "measured",
            "note": note,
        }

    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"old_p2_value": old_val, "new_p3_value": new_val, "delta_pct_vs_p2": delta_pct}


def _append_scorecard_delta(
    scorecard_path: Path,
    exp: Dict[str, Any],
    delta_info: Optional[Dict[str, Any]],
    evidence_rel: str = "evidence/p3_calibration.json",
) -> None:
    sc = json.loads(scorecard_path.read_text(encoding="utf-8"))
    if delta_info and delta_info.get("old_p2_value") is not None:
        old_v = float(delta_info["old_p2_value"])
        new_v = float(delta_info["new_p3_value"])
        if new_v != 0:
            ledger = sc.setdefault("delta_ledger", [])
            if isinstance(ledger, list):
                metric = exp["parameter"]
                ledger = [row for row in ledger if not (isinstance(row, dict) and row.get("metric") == metric and row.get("reference_label") == "P3 微交互实测")]
                ledger.append({
                    "item": f"{metric}（{exp['contact_pair']}）",
                    "metric": metric,
                    "unit": exp["unit"],
                    "baseline_label": "P2 先验设定",
                    "baseline_value": old_v,
                    "reference_label": "P3 微交互实测",
                    "reference_value": new_v,
                    "note": f"通过 {exp['experiment_type']}（n={exp['summary']['n_trials']}）标定并收窄 DR 至 {exp['recommended_dr_range']}。",
                })
                sc["delta_ledger"] = ledger

    p3 = sc.get("p3_calibration") if isinstance(sc.get("p3_calibration"), dict) else {}
    pairs = list(p3.get("calibrated_pairs") or [])
    if exp["contact_pair"] not in pairs:
        pairs.append(exp["contact_pair"])
    sc["p3_calibration"] = {
        "status": "completed",
        "evidence_path": evidence_rel,
        "calibrated_pairs": pairs,
        "note": f"已通过受控微交互标定接触对（{', '.join(pairs)}），对应参数 source 已升为 measured；未实测接触对继续保留宽 DR。",
    }
    scorecard_path.write_text(json.dumps(sc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _write_evidence(out_path: Path, exp: Dict[str, Any], delta_info: Optional[Dict[str, Any]]) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    record = dict(exp)
    record["recorded_at"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if delta_info:
        record["p2_to_p3_comparison"] = delta_info

    if out_path.exists():
        doc = json.loads(out_path.read_text(encoding="utf-8"))
        exps = doc.get("experiments", [])
        if not isinstance(exps, list):
            exps = []
        # Deduplicate by (experiment_type, contact_pair) so re-runs stay clean
        exps = [
            e for e in exps
            if not (isinstance(e, dict) and e.get("experiment_type") == record["experiment_type"] and e.get("contact_pair") == record["contact_pair"])
        ]
        exps.append(record)
        doc["experiments"] = exps
        doc["updated_at"] = record["recorded_at"]
    else:
        doc = {
            "schema_version": SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "protocol": "references/p2-to-p3-calibration.md",
            "updated_at": record["recorded_at"],
            "experiments": [record],
        }
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _add_common_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--contact-pair", required=True, help="明确标明被测接触对（如 'cardboard_box vs tabletop'）")
    p.add_argument("--output", help="输出脱敏证据 JSON（推荐 <ver>/evidence/p3_calibration.json）")
    p.add_argument("--apply-spec", help="可选：回填标定值到 <ver>/source/spec.json 并将 source 升级为 measured")
    p.add_argument("--scorecard", help="可选：将 P2 先验 vs P3 实测偏差写入 <ver>/provenance_scorecard.json 的 delta_ledger")
    p.add_argument("--allow-fewer-trials", action="store_true", help="允许少于 3 次重复试验（仅调试用，正式升 P3 建议 >= 3 次）")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="P2 -> P3 受控微交互动力学标定计算器（Mini-SysID / CUE-Lite）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_tilt = sub.add_parser("tilt", help="斜面起滑法：标定静摩擦 static_friction")
    p_tilt.add_argument("--ramp-length", type=float, help="斜板总长（米），与 --heights 配对")
    p_tilt.add_argument("--heights", help="逗号分隔的起滑抬起高度（米），如 0.28,0.30,0.29")
    p_tilt.add_argument("--angles-deg", help="逗号分隔的起滑倾角（度），如 26.5,27.0,26.0")
    _add_common_args(p_tilt)

    p_slide = sub.add_parser("slide", help="轻推滑停法：标定动摩擦 sliding_mu")
    p_slide.add_argument("--pairs", help="逗号分隔的 滑行距离(m):滑停时间(s)，如 0.42:0.55,0.45:0.57,0.40:0.54")
    p_slide.add_argument("--vel-pairs", help="逗号分隔的 脱手初速(m/s):滑行距离(m)，如 1.2:0.15,1.15:0.14,1.25:0.16")
    _add_common_args(p_slide)

    p_roller = sub.add_parser("roller", help="流利条倾角滑落法：标定等效滚动阻力 mj_rolling_friction")
    p_roller.add_argument("--angle-deg", type=float, required=True, help="流利条倾角（度），如 4.0")
    p_roller.add_argument("--pairs", required=True, help="逗号分隔的 下滑距离(m):下滑时间(s)，如 0.80:1.25,0.80:1.22,0.80:1.28")
    _add_common_args(p_roller)

    p_squeeze = sub.add_parser("squeeze", help="软箱侧壁轻压法：标定柔顺代理 mj_solref")
    p_squeeze.add_argument("--load-kg", type=float, required=True, help="压载质量（kg），如 1.5")
    p_squeeze.add_argument("--box-mass-kg", type=float, required=True, help="箱体质量（kg），如 1.2")
    p_squeeze.add_argument("--deflections-mm", required=True, help="逗号分隔的侧壁稳态凹陷量（mm），如 6.0,6.5,5.8")
    _add_common_args(p_squeeze)

    args = ap.parse_args(argv)
    try:
        if args.cmd == "tilt":
            exp = compute_tilt(args)
        elif args.cmd == "slide":
            exp = compute_slide(args)
        elif args.cmd == "roller":
            exp = compute_roller(args)
        else:
            exp = compute_squeeze(args)
    except ValueError as exc:
        print(f"CALIBRATE_ERROR: {exc}", file=sys.stderr)
        return 2

    n_trials = int(exp["summary"]["n_trials"])
    if n_trials < MIN_RECOMMENDED_TRIALS and not args.allow_fewer_trials:
        print(
            f"CALIBRATE_ERROR: 正式 P2->P3 标定至少需要 {MIN_RECOMMENDED_TRIALS} 次重复试验（当前仅 {n_trials} 次）；"
            "若仅临时试算请加 --allow-fewer-trials。",
            file=sys.stderr,
        )
        return 2

    delta_info = None
    if args.apply_spec:
        delta_info = _apply_to_spec(Path(args.apply_spec), exp)
    if args.scorecard:
        _append_scorecard_delta(Path(args.scorecard), exp, delta_info)
    if args.output:
        _write_evidence(Path(args.output), exp, delta_info)

    print(
        f"P3_CALIBRATION_OK [{exp['experiment_type']}] 接触对={exp['contact_pair']} | "
        f"{exp['parameter']}={exp['recommended_value']} ({exp['unit']}, n={n_trials}, sd={exp['summary']['stdev']}) | "
        f"建议收窄 DR={exp['recommended_dr_range']}"
    )
    if delta_info and delta_info.get("old_p2_value") is not None:
        print(f"  ↳ 已回填 spec.json (source=measured)：旧 P2={delta_info['old_p2_value']} → 新 P3={delta_info['new_p3_value']} ({delta_info['delta_pct_vs_p2']:+.2f}%)")
    if args.output:
        print(f"  ↳ 标定证据已写入：{args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
