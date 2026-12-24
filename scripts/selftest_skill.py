#!/usr/bin/env python3
"""Self-test for real2sim-pipeline Skill v2.0: prevents template drift & validates exporters + preflight."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from r2s_kit import (
    CollisionPrim,
    JointDef,
    MaterialDef,
    PhysicsMaterialDef,
    RigidBodyDef,
    export_glb,
    export_mujoco,
    export_usda,
    generate_matte_png,
    make_box,
)
from check_usd_physics_preflight import check_usda
from workflow_tools import _strip_private


def run(cmd: list[str]) -> None:
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"CMD FAILED ({p.returncode}): {' '.join(cmd)}\n{p.stdout}\n{p.stderr}")


def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="r2s_selftest_"))
    try:
        # 1. Template MUST pass render_delivery_card.py (zero schema drift!)
        run([sys.executable, str(ROOT / "scripts/render_delivery_card.py"),
             "--scorecard", str(ROOT / "assets/provenance_scorecard.template.json"),
             "--output", str(tmp / "TEMPLATE_CARD.md")])

        # 2. Synthetic articulated mini-desk through r2s_kit -> preflight -> negative sag test
        ver = tmp / "mini-desk-001" / "versions" / "v0.1"
        (ver / "source").mkdir(parents=True)
        (ver / "evidence").mkdir(parents=True)
        spec = {
            "dimensions": {"overall": {"height_z_m": {"value": 0.88}}},
            "mass_inertia": {"body_masses_kg": {"base_assembly": 10.0, "lift_assembly": 16.0}},
            "friction": {"sliding_mu": {"value": 0.45}},
        }
        spec_p = ver / "source" / "spec.json"
        spec_p.write_text(json.dumps(spec), encoding="utf-8")

        png = generate_matte_png(ver / "models/usd/textures/top.png", size=128)
        mats = [MaterialDef("top_mat", (0.93, 0.93, 0.92), 0.45, 0.0, "textures/top.png")]
        pmats = [PhysicsMaterialDef("TopPhys", 0.45, 0.45, 0.05)]
        vis = [
            make_box("base_leg", "base_assembly", "top_mat", 0.06, 0.06, 0.50, 0.0, 0.0, 0.25),
            make_box("top_board", "lift_assembly", "top_mat", 1.20, 0.60, 0.022, 0.0, 0.0, 0.869),
        ]
        cols = [
            CollisionPrim("col_base", "base_assembly", "box", (0.0, 0.0, 0.25), (0.03, 0.03, 0.25), physics_material="TopPhys"),
            CollisionPrim("col_top", "lift_assembly", "box", (0.0, 0.0, 0.869), (0.60, 0.30, 0.011), physics_material="TopPhys"),
        ]
        bodies = [
            RigidBodyDef("base_assembly", (0.0, 0.0, 0.0), 10.0, (0.0, 0.0, 0.25), (0.5, 0.5, 0.5)),
            RigidBodyDef("lift_assembly", (0.0, 0.0, 0.0), 16.0, (0.0, 0.0, 0.80), (0.8, 2.0, 2.0), parent="base_assembly"),
        ]
        joints = [
            JointDef("base_fix", "fixed", None, "base_assembly"),
            JointDef("lift_slide", "prismatic", "base_assembly", "lift_assembly", axis="Z", limits=(-0.18, 0.27), usd_stiffness=1_000_000.0, usd_damping=12_000.0),
        ]

        usd_p = ver / "models/usd/mini_desk.usda"
        export_usda(usd_p, "MiniDesk", vis, cols, mats, pmats, articulated=True, bodies=bodies, joints=joints)
        export_mujoco(ver / "models/mujoco", "mini_desk", vis, cols, mats, bodies, joints, sliding_mu=0.45, articulated=True)
        export_glb(ver / "models/glb/mini_desk.glb", vis, mats, {"top_mat": png})

        errs = check_usda(usd_p, spec_p, None)
        assert not errs, f"Preflight unexpectedly failed: {errs}"

        private_sample = _strip_private({
            "a": "/" + "Users" + "/demo/x",
            "b": "/" + "home" + "/demo/y",
            "c": "/" + "private/" + "tmp/demo/z",
            "d": "/" + "data1/demo/w",
            "e": "/World/Desk/Collisions/col_top",
        })
        assert private_sample["a"] == "<redacted-home>" and private_sample["b"] == "<redacted-home>"
        assert private_sample["c"] == "<redacted-tmp>" and private_sample["d"] == "<redacted-data>"
        assert private_sample["e"] == "/World/Desk/Collisions/col_top"

        # 3. Negative test: weak stiffness 50,000 N/m MUST be caught locally!
        bad_usd = tmp / "bad_sag.usda"
        bad_usd.write_text(usd_p.read_text(encoding="utf-8").replace("1000000.0", "50000.0"), encoding="utf-8")
        bad_errs = check_usda(bad_usd, spec_p, None)
        assert any("GRAVITY_SAG_FAIL" in e for e in bad_errs), f"Expected GRAVITY_SAG_FAIL, got {bad_errs}"

        # 4. Test reflect + sync + status
        sc_p = ver / "provenance_scorecard.json"
        shutil.copy2(ROOT / "assets/provenance_scorecard.template.json", sc_p)
        old_spec = ver / "source/spec_blind.json"
        old_spec.write_text(json.dumps({"dimensions": {"overall": {"height_z_m": {"value": 0.80}}}}), encoding="utf-8")
        run([sys.executable, str(ROOT / "scripts/workflow_tools.py"), "reflect", "--old-spec", str(old_spec), "--new-spec", str(spec_p), "--scorecard", str(sc_p)])
        run([sys.executable, str(ROOT / "scripts/workflow_tools.py"), "sync", "--version-dir", str(ver)])

        run([sys.executable, str(ROOT / "scripts/test_compose_world.py")])
        run([sys.executable, str(ROOT / "scripts/test_evidence_binding.py")])
        run([sys.executable, str(ROOT / "scripts/test_quality_review.py")])
        print("SELFTEST_SKILL_V2_PASS")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
