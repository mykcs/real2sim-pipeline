#!/usr/bin/env python3
"""Code-driven workflow tools: status, blind->measured reflect, Isaac evidence sanitizer, scorecard sync."""
from __future__ import annotations

import argparse
import json
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from r2s_kit.contract import METHOD_KEYS
from evidence_binding import snapshot, receipt_status, PHYSICS_TEST_IDS
from quality_review import check_quality_review

CASCADE_HINTS = {
    "height_z_m": "检查：立柱重叠量、摇把/横梁净空、桌面碰撞顶面 z、质心 Z、俯视/特写相机高度",
    "length_x_m": "检查：左右立柱中心距、横梁与联动杆长度、桌面悬挑与摇把探出量",
    "depth_y_m": "检查：T 型地脚长度、侧托臂长度、脚垫 Y 偏移",
    "tabletop_thickness_m": "检查：桌面碰撞盒厚度、桌底横梁与托臂起始 Z",
    "sliding_mu": "检查：MJCF geom friction、USD PhysicsMaterialAPI 静态/动摩擦、RL DR 区间",
}


def _strip_private(obj: Any) -> Any:
    drop_keys = {"cuda_uuid", "cuda_visible_devices", "active_gpu_setting", "hostname", "host", "node"}
    if isinstance(obj, dict):
        return {k: _strip_private(v) for k, v in obj.items() if k not in drop_keys}
    if isinstance(obj, list):
        return [_strip_private(v) for v in obj]
    if isinstance(obj, str):
        s = re.sub(r"/(?:Users|home)/[^\s\"']+", "<redacted-home>", obj)
        s = re.sub(r"/(?:private/)?tmp/[^\s\"']+", "<redacted-tmp>", s)
        s = re.sub(r"/data[0-9]+/[^\s\"']+", "<redacted-data>", s)
        s = re.sub(r"[A-Za-z]:\\Users\\[^\s\"']+", "<redacted-home>", s)
        return s
    return obj


def cmd_reflect(old_spec_p: Path, new_spec_p: Path, scorecard_p: Path | None) -> None:
    old_s = json.loads(old_spec_p.read_text(encoding="utf-8"))
    new_s = json.loads(new_spec_p.read_text(encoding="utf-8"))
    ledger = []
    cascades = []

    def _as_group(g: Any) -> Dict[str, Any]:
        if isinstance(g, dict):
            return g
        if isinstance(g, list):
            out: Dict[str, Any] = {}
            for item in g:
                if isinstance(item, dict) and item.get("name"):
                    out[str(item["name"])] = {
                        "value": item.get("value_m"),
                        "source": item.get("source"),
                        "note": item.get("note"),
                    }
            return out
        return {}

    def compare_group(group: str, old_g: Dict[str, Any], new_g: Dict[str, Any]) -> None:
        old_g, new_g = _as_group(old_g), _as_group(new_g)
        for k, nv in new_g.items():
            ov = old_g.get(k)
            if isinstance(ov, dict) and isinstance(nv, dict) and isinstance(ov.get("value"), (int, float)) and isinstance(nv.get("value"), (int, float)):
                bv, rv = float(ov["value"]), float(nv["value"])
                if rv == 0:
                    continue
                pct = (bv - rv) / rv * 100.0
                flag = "FLAG(>5%)" if abs(pct) > 5.0 else "OK"
                print(f"[{flag}] {group}.{k}: blind={bv} -> true={rv} ({pct:+.2f}%)")
                if abs(pct) > 1e-6 and k in CASCADE_HINTS:
                    cascades.append(f"- {k} ({pct:+.1f}%): {CASCADE_HINTS[k]}")
                ledger.append({
                    "item": k, "metric": k, "unit": "m" if k.endswith("_m") else "unit",
                    "baseline_label": "blind_draft", "baseline_value": bv,
                    "reference_label": "measured_or_updated", "reference_value": rv,
                    "note": f"自动反思核算：偏差 {pct:+.2f}%（{'需联动复核' if abs(pct) > 5.0 else '误差在 5% 内'}）",
                })

    compare_group("overall", old_s.get("dimensions", {}).get("overall", {}), new_s.get("dimensions", {}).get("overall", {}))
    compare_group("key_surfaces", old_s.get("dimensions", {}).get("key_surfaces", {}), new_s.get("dimensions", {}).get("key_surfaces", {}))

    if cascades:
        print("\n=== 连锁影响检查清单（Cascade Impact）===")
        print("\n".join(cascades))

    if scorecard_p and scorecard_p.exists() and ledger:
        sc = json.loads(scorecard_p.read_text(encoding="utf-8"))
        sc["delta_ledger"] = ledger
        scorecard_p.write_text(json.dumps(sc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\nUPDATED_DELTA_LEDGER: {scorecard_p}")


def cmd_sanitize_isaac(static_p: Path, art_p: Path, out_p: Path) -> None:
    st = _strip_private(json.loads(static_p.read_text(encoding="utf-8")))
    ar = _strip_private(json.loads(art_p.read_text(encoding="utf-8")))
    overall = "PASS" if st.get("status") == "PASS" and ar.get("status") == "PASS" else "FAIL"
    combined = {
        "schema": "r2s-native-physx-gate-combined/v1",
        "asset_id": ar.get("asset_id", st.get("asset_id", "")),
        "version": ar.get("version", st.get("version", "")),
        "overall_status": overall,
        "runtime": ar.get("runtime", {}),
        "static": st,
        "articulated": ar,
    }
    binding = st.get("input_binding")
    if isinstance(binding, dict) and binding == ar.get("input_binding") and binding.get("engine") == "isaac":
        combined["input_binding"] = binding
    elif overall == "PASS":
        combined["overall_status"] = "HOLD"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(combined, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"SANITIZED_ISAAC_EVIDENCE: {out_p} (overall={combined['overall_status']})")


def cmd_run_bound(version: Path, raw: Path, command: list[str]) -> int:
    """Adapt the existing native static gate CLI; no new physics tests."""
    version, raw = version.resolve(), raw.resolve()
    before = snapshot(version)
    if raw.exists() or not command:
        raise ValueError("fresh output path and native gate command required")
    def arg(flag):
        return command[command.index(flag) + 1] if command.count(flag) == 1 else None
    if not arg("--out") or Path(arg("--out")).resolve() != raw:
        raise ValueError("native gate --out must match fresh --raw path")
    if not arg("--run-id") or "--strict-support" not in command:
        raise ValueError("native gate requires explicit --run-id and --strict-support")
    entries = []
    for flag in ("--static-usd", "--articulated-usd"):
        if arg(flag):
            rel = Path(arg(flag)).resolve().relative_to(version).as_posix()
            if rel not in before or not rel.endswith(".usda"):
                raise ValueError("native USD entry not bound")
            entries.append(rel)
    if not arg("--static-usd") or set(entries) != {p for p in before if p.startswith(("models/usd/", "models/isaac/")) and p.endswith(".usda") and p.count("/") == 2}:
        raise ValueError("native CLI must cover all standalone top-level USD entries; use consumer gate for other layouts")
    result = subprocess.run(command, check=False)
    if result.returncode or not raw.is_file():
        return result.returncode or 2
    if before != snapshot(version):
        raise ValueError("model inputs changed during native gate")
    data = json.loads(raw.read_text())
    variants = data.get("isaac_physx", {})
    runtime = data.get("runtime", {})
    expected = {"static", "articulated"} if arg("--articulated-usd") else {"static"}
    if data.get("run_id") != arg("--run-id") or set(variants) != expected or not all(isinstance(v, dict) and v.get("status") == "PASS" for v in variants.values()) or runtime.get("isaacsim_version") in (None, "", "unknown"):
        raise ValueError("native receipt does not establish expected variants and runtime")
    receipt = {
        "schema": "r2s-native-physx-gate-combined/v1", "overall_status": "PASS", "mode": "static_support",
        "runtime": runtime, "run_id": data.get("run_id"), "raw_sha256": hashlib.sha256(raw.read_bytes()).hexdigest(), **variants,
        "input_binding": {"engine": "isaac", "model_sha256": before},
    }
    out = version / "evidence/isaac_physx_selfcheck.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(_strip_private(receipt), ensure_ascii=False, indent=2) + "\n")
    return 0


def cmd_sync(ver_dir: Path, skip_mujoco: bool = False) -> None:
    sc_p = ver_dir / "provenance_scorecard.json"
    sc = json.loads(sc_p.read_text(encoding="utf-8"))

    # Enforce all 11 technology disclosure methods are present with substantive rationale (>= 6 chars)
    m_map = {m.get("key"): m for m in sc.get("methods", [])}
    missing = [k for k, _ in METHOD_KEYS if k not in m_map or len(str(m_map[k].get("note", "")).strip()) < 6]
    if missing:
        print(f"SYNC_ERROR: methods[] missing or too-short (<6 chars) rationale note for: {missing}")
        sys.exit(1)

    audit_p = ver_dir / "evidence" / "audit_bundle.json"
    if audit_p.exists():
        mb = json.loads(audit_p.read_text(encoding="utf-8")).get("summary", {}).get("total_mb")
        if isinstance(mb, (int, float)):
            sc["asset"]["bundle_size_mb"] = round(float(mb), 4)

    pg = sc["physics_gate"]
    mj_p = ver_dir / "evidence" / "physics_selfcheck.json"
    mj_status = "NOT_RUN" if skip_mujoco else receipt_status(ver_dir, mj_p.name, "mujoco")
    isaac_status = receipt_status(ver_dir, "isaac_physx_selfcheck.json", "isaac")
    if mj_status in {"PASS", "FAIL"}:
        mj = json.loads(mj_p.read_text(encoding="utf-8"))
        pg["mujoco_version"] = str(mj.get("mujoco_version", "NOT_RUN"))
        pg["mode"] = str(mj.get("mode", "static_support"))
        pg["dt_s"] = float(mj.get("dt_s", 0.002))
        raw_t = mj.get("tests", {})
        pg["tests"] = [
            {"test_id": tid, "status": str(td.get("status", "NOT_RUN")), "summary": str(td.get("summary") or f"{tid}: {td.get('status')}"), "metrics": td.get("metrics", {})}
            for tid, td in raw_t.items()
        ]
    else:
        pg["mujoco_version"] = "NOT_RUN"
        pg["tests"] = [
            {"test_id": tid, "status": mj_status, "summary": "Current input has no accepted MuJoCo evidence.", "metrics": {}}
            for tid in PHYSICS_TEST_IDS[pg["mode"]]
        ]
    if isaac_status == "PASS":
        native = json.loads((ver_dir / "evidence/isaac_physx_selfcheck.json").read_text())
        if native.get("mode") != pg["mode"]:
            isaac_status = "HOLD"
    pg["overall_status"] = mj_status
    pg["isaac_native_physx"] = isaac_status
    pg["isaac_evidence"] = "evidence/isaac_physx_selfcheck.json" if isaac_status == "PASS" else ""
    for key, status in (("mujoco_physics_gate", mj_status), ("isaac_native_physx", isaac_status)):
        m_map[key]["status"] = "adopted" if status in {"PASS", "FAIL"} else "not_adopted"
        m_map[key]["note"] = f"Current evidence status: {status}."
    manifest_p = ver_dir / "manifest.json"
    manifest = json.loads(manifest_p.read_text()) if manifest_p.exists() else {}
    if sc["asset"].get("version_tag") == "stable" or manifest.get("version_tag") == "stable":
        if (mj_status, isaac_status) != ("PASS", "PASS"):
            raise ValueError("stable requires current bound dual-engine PASS; historical asset is unchanged")
        check_quality_review(ver_dir)  # sync mutates a release; read-only historical status remains available

    # Epistemic check: no PASS test may mention NOT_RUN
    for t in pg.get("tests", []):
        if t.get("status") == "PASS":
            for bad in ("NOT_RUN", "NOT RUN", "未运行"):
                if bad in str(t.get("summary", "")):
                    print(f"SYNC_ERROR: PASS test '{t.get('test_id')}' contains '{bad}'")
                    sys.exit(1)

    # Auto-sync optional P2 -> P3 micro-interaction calibration hook
    p3_p = ver_dir / "evidence" / "p3_calibration.json"
    existing_p3 = sc.get("p3_calibration") if isinstance(sc.get("p3_calibration"), dict) else {}
    if p3_p.exists():
        p3_doc = json.loads(p3_p.read_text(encoding="utf-8"))
        exps = p3_doc.get("experiments", []) if isinstance(p3_doc, dict) else []
        pairs = list(dict.fromkeys(str(e.get("contact_pair", "")).strip() for e in exps if isinstance(e, dict) and str(e.get("contact_pair", "")).strip()))
        sc["p3_calibration"] = {
            "status": "completed" if exps else existing_p3.get("status", "not_needed_yet"),
            "evidence_path": "evidence/p3_calibration.json" if exps else "",
            "calibrated_pairs": pairs,
            "note": (
                f"已完成 {len(exps)} 项受控微交互标定（接触对：{', '.join(pairs) if pairs else '见证据文件'}）；"
                "已实测接触对可收窄 DR，未实测接触对继续保留宽 DR。"
            ) if exps else existing_p3.get("note", "证据文件暂无实验记录。"),
        }
    else:
        cur_status = existing_p3.get("status", "not_needed_yet")
        if cur_status not in ("not_needed_yet", "recommended"):
            cur_status = "not_needed_yet"
        sc["p3_calibration"] = {
            "status": cur_status,
            "evidence_path": "",
            "calibrated_pairs": [],
            "note": existing_p3.get("note") or (
                "默认 P2（先验 + 宽 DR）即可进仿真训练；仅当真机出现打滑、滑距差 >30%、流利条卡顿或软箱漏抓时，"
                "再按 references/p2-to-p3-calibration.md 运行 scripts/calibrate_p2_to_p3.py 升级 P3。"
            ),
        }

    sc_p.write_text(json.dumps(sc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"SYNC_OK: {sc_p}")
    cmd_status(ver_dir)


def cmd_status(ver_dir: Path) -> None:
    sc = json.loads((ver_dir / "provenance_scorecard.json").read_text(encoding="utf-8"))
    pg = sc.get("physics_gate", {})
    mj_s, is_s = pg.get("overall_status", "NOT_RUN"), pg.get("isaac_native_physx", "NOT_RUN")
    if mj_s == "PASS" and receipt_status(ver_dir, "physics_selfcheck.json", "mujoco", pg.get("mode")) != "PASS":
        mj_s = "HOLD"
    if is_s == "PASS" and receipt_status(ver_dir, "isaac_physx_selfcheck.json", "isaac", pg.get("mode")) != "PASS":
        is_s = "HOLD"
    if mj_s == "PASS" and is_s == "PASS":
        badge = "✅ 双引擎全通关完工（MuJoCo + 原生 Isaac Sim PhysX 双 PASS）"
    elif mj_s == "PASS":
        badge = "⚠️ 尚未完工（半成品草稿）：本地 MuJoCo 已过，缺必考项 Isaac Sim 原生 PhysX 测试"
    else:
        badge = "🔴 未通过物理门禁（待修复）"
    print(f"STATUS [{sc['asset']['asset_id']} {sc['asset']['version']}]: {badge}")
    p3 = sc.get("p3_calibration") if isinstance(sc.get("p3_calibration"), dict) else {}
    p3_st = p3.get("status", "not_needed_yet")
    if p3_st == "completed":
        print(f"P3_HOOK: ✅ 已接入 P2→P3 微标定证据（{p3.get('evidence_path', '')}）")
    elif p3_st == "recommended":
        print("P3_HOOK: 🔧 建议做 P2→P3 微标定（运行 scripts/calibrate_p2_to_p3.py）")
    else:
        print("P3_HOOK: ⏭️ 默认先用 P2 + 宽 DR 进训练；真机如出现接触失配再按 references/p2-to-p3-calibration.md 标定")


def cmd_snapshot_blind(spec_p: Path, force: bool = False) -> None:
    if not spec_p.exists():
        print(f"SNAPSHOT_ERROR: spec file not found: {spec_p}", file=sys.stderr)
        sys.exit(1)
    dst = spec_p.parent / "spec_blind.json"
    if dst.exists() and not force:
        print(f"SNAPSHOT_ERROR: {dst} already exists (pass --force to overwrite blind baseline)", file=sys.stderr)
        sys.exit(1)
    shutil.copy2(spec_p, dst)
    print(f"SNAPSHOT_BLIND_OK: {dst}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Real-to-Sim v2.1 workflow tools")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_snap = sub.add_parser("snapshot-blind")
    p_snap.add_argument("--spec", type=Path, required=True)
    p_snap.add_argument("--force", action="store_true")

    p_ref = sub.add_parser("reflect")
    p_ref.add_argument("--old-spec", type=Path, required=True)
    p_ref.add_argument("--new-spec", type=Path, required=True)
    p_ref.add_argument("--scorecard", type=Path, default=None)

    p_san = sub.add_parser("sanitize-isaac")
    p_san.add_argument("--static", type=Path, required=True)
    p_san.add_argument("--articulated", type=Path, required=True)
    p_san.add_argument("--output", "--out", type=Path, required=True)

    p_sync = sub.add_parser("sync")
    p_sync.add_argument("--version-dir", type=Path, required=True)
    p_sync.add_argument("--skip-mujoco", action="store_true")
    p_bound = sub.add_parser("run-bound", help="Run native standalone gate with fresh raw receipt and pre/post model hashes")
    p_bound.add_argument("--version-dir", type=Path, required=True)
    p_bound.add_argument("--raw", type=Path, required=True)
    p_bound.add_argument("command", nargs=argparse.REMAINDER)

    p_quality = sub.add_parser("quality-check", help="Validate quality decision for new/revised Asset or World release")
    p_quality.add_argument("--version-dir", type=Path, required=True)

    p_st = sub.add_parser("status")
    p_st.add_argument("--version-dir", type=Path, required=True)

    args = ap.parse_args()
    if args.cmd == "snapshot-blind":
        cmd_snapshot_blind(args.spec.resolve(), force=args.force)
    elif args.cmd == "reflect":
        cmd_reflect(args.old_spec, args.new_spec, args.scorecard)
    elif args.cmd == "sanitize-isaac":
        cmd_sanitize_isaac(args.static, args.articulated, args.output)
    elif args.cmd == "sync":
        cmd_sync(args.version_dir.resolve(), args.skip_mujoco)
    elif args.cmd == "run-bound":
        command = args.command[1:] if args.command[:1] == ["--"] else args.command
        sys.exit(cmd_run_bound(args.version_dir.resolve(), args.raw.resolve(), command))
    elif args.cmd == "quality-check":
        try:
            check_quality_review(args.version_dir)
        except (ValueError, OSError, TypeError, OverflowError) as exc:
            print(f"QUALITY_HOLD: {exc}", file=sys.stderr)
            sys.exit(1)
        print("QUALITY_DECISION_PASS (decision/evidence only; native gates remain required)")
    elif args.cmd == "status":
        cmd_status(args.version_dir.resolve())


if __name__ == "__main__":
    main()
