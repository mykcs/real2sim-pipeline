#!/usr/bin/env python3
"""One-command local verification harness for Real-to-Sim Asset Skill v2.1.

Runs all 5 local S3_VERIFY gates in strict order so agents and students never
miss a step or mistype CLI flags:
  1. check_usd_physics_preflight.py (--mode)
  2. run_physics_gate.py (--mode, 500 Hz MuJoCo)
  3. audit_asset_bundle.py (reports total_mb; recommended <= 100 MB soft WARN)
  4. workflow_tools.py sync (enforces all 11 technology rationale entries)
  5. render_delivery_card.py (renders DELIVERY_CARD.md)

Never fabricates Isaac Sim PhysX results; unexecuted GPU checks remain NOT_RUN.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

SCRIPTS_DIR = Path(__file__).resolve().parent


def _find_first(base: Path, patterns: List[str]) -> Optional[Path]:
    for pat in patterns:
        hits = sorted(base.glob(pat))
        if hits:
            return hits[0]
    return None


def _run_step(title: str, cmd: List[str]) -> bool:
    print(f"\n==> [{title}] {' '.join(cmd)}")
    proc = subprocess.run(cmd)
    if proc.returncode != 0:
        print(f"FAIL [{title}] (exit={proc.returncode})", file=sys.stderr)
        return False
    print(f"PASS [{title}]")
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="One-command S3_VERIFY local harness (v2.1)")
    ap.add_argument("--version-dir", type=Path, required=True, help="Asset version directory (e.g. .../versions/v0.1)")
    ap.add_argument("--mode", choices=["static_support", "dynamic_prop"], required=True, help="Physics verification mode")
    ap.add_argument("--usd", type=Path, default=None, help="Optional explicit USD path (auto-detected if omitted)")
    ap.add_argument("--mjcf", type=Path, default=None, help="Optional explicit MJCF path (auto-detected if omitted)")
    ap.add_argument("--max-mb", type=float, default=100.0, help="Recommended bundle size in MB (soft WARN only, default 100.0)")
    ap.add_argument("--support-z", type=float, default=None, help="Optional support surface top z in m passed through to run_physics_gate.py")
    ap.add_argument("--skip-mujoco", action="store_true", help="Skip MuJoCo probe ONLY when debugging preflight/audit without mujoco installed")
    args = ap.parse_args(argv)

    ver = args.version_dir.resolve()
    if not ver.exists() or not ver.is_dir():
        print(f"ERROR: --version-dir not found: {ver}", file=sys.stderr)
        return 2

    usd_p = args.usd.resolve() if args.usd else _find_first(ver, ["models/usd/*.usda", "models/isaac/*.usda", "models/**/*.usd*"])
    mj_p = args.mjcf.resolve() if args.mjcf else _find_first(ver, ["models/mujoco/*.xml", "models/**/*.xml"])
    spec_p = ver / "source" / "spec.json"
    builder_p = _find_first(ver, ["source/build_*.py", "source/*.py"])
    scorecard_p = ver / "provenance_scorecard.json"

    if not usd_p:
        print(f"ERROR: no .usda/.usd file found under {ver}/models/", file=sys.stderr)
        return 2
    if not args.skip_mujoco and not mj_p:
        print(f"ERROR: no MuJoCo .xml file found under {ver}/models/", file=sys.stderr)
        return 2
    if not scorecard_p.exists():
        print(f"ERROR: provenance_scorecard.json not found in {ver}", file=sys.stderr)
        return 2

    py = sys.executable

    # 1. OpenUSD physics preflight
    pre_cmd = [py, str(SCRIPTS_DIR / "check_usd_physics_preflight.py"), "--usd", str(usd_p), "--mode", args.mode]
    if spec_p.exists():
        pre_cmd += ["--spec", str(spec_p)]
    if builder_p:
        pre_cmd += ["--builder", str(builder_p)]
    if not _run_step("1/5 OpenUSD 物理预检", pre_cmd):
        return 1

    # 2. MuJoCo 500 Hz deterministic physics gate
    if args.skip_mujoco:
        print("\n==> [2/5 MuJoCo 物理体检] SKIPPED (--skip-mujoco; MuJoCo 结果保持 NOT_RUN)")
    else:
        mj_cmd = [
            py,
            str(SCRIPTS_DIR / "run_physics_gate.py"),
            "--mjcf",
            str(mj_p),
            "--mode",
            args.mode,
            "--output",
            str(ver / "evidence" / "physics_selfcheck.json"),
            "--version-dir", str(ver),
        ]
        if args.support_z is not None:
            mj_cmd += ["--support-z", str(args.support_z)]
        if not _run_step("2/5 MuJoCo 500 Hz 物理体检", mj_cmd):
            return 1

    # 3. Bundle audit (reports total_mb; recommended <= 100 MB soft WARN)
    audit_cmd = [
        py,
        str(SCRIPTS_DIR / "audit_asset_bundle.py"),
        "--asset-dir",
        str(ver),
        "--max-mb",
        str(args.max_mb),
        "--output",
        str(ver / "evidence" / "audit_bundle.json"),
    ]
    if not _run_step("3/5 资产包合规与隐私审计", audit_cmd):
        return 1

    # 4. Sync scorecard & verify all 11 technology rationale entries
    sync_cmd = [py, str(SCRIPTS_DIR / "workflow_tools.py"), "sync", "--version-dir", str(ver)]
    if args.skip_mujoco:
        sync_cmd += ["--skip-mujoco"]
    if not _run_step("4/5 Scorecard 同步与 11 项技术披露校验", sync_cmd):
        return 1

    # 5. Render Chinese delivery card
    card_cmd = [
        py,
        str(SCRIPTS_DIR / "render_delivery_card.py"),
        "--scorecard",
        str(scorecard_p),
        "--output",
        str(ver / "DELIVERY_CARD.md"),
    ]
    if not _run_step("5/5 渲染交付体检卡 DELIVERY_CARD.md", card_cmd):
        return 1

    print("\n============================================================")
    print(f"LOCAL_VERIFY_PASS: {ver}")
    print("提示：如尚未在 GPU 服务器运行原生 Isaac Sim PhysX，体检卡会如实标为半成品草稿；")
    print("      数据采集同学可直接将本版本包交由 GPU 负责同学补跑最后一关，不必焦虑。")
    p3_ev = ver / "evidence" / "p3_calibration.json"
    if p3_ev.exists():
        print(f"P2→P3 口子：✅ 已检测到真机微标定证据 {p3_ev.name} 并自动同步至体检卡。")
    else:
        print("P2→P3 口子：⏭️ 默认先用 P2 + 宽 DR 进训练；如后续真机出现打滑/滑距误差/滚轮卡顿，")
        print("            再按 references/p2-to-p3-calibration.md 运行 scripts/calibrate_p2_to_p3.py 升 P3。")
    print("============================================================")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
