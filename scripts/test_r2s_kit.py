#!/usr/bin/env python3
"""Automated regression suite for real-to-sim-asset Skill v2.1.

All temporary test artifacts are written strictly inside /tmp (never mutates repo).
Runs 7 regression gates:
  T1: sync_skill_contract.py --check (byte-exact lock + <=200 prose / <=450 total)
  T2: Lifting-desk backward compatibility (static_support + sag preflight + snapshot-blind/reflect/sync)
  T3: Dynamic compliant box (dynamic_prop + mj_solref + freejoint / PhysicsRigidBodyAPI)
  T4: Free-spinning roller & cross-engine collision override (passive_free + sphere/cylinder/capsule)
  T5: Full-repo privacy & desensitization scan
  T6: v2.1 policy gates (<=100 MB soft WARN, >=6-char method rationale, ai_imagination_synthetic, verify_asset.py)
  T7: P2 -> P3 micro-interaction calibration tool (tilt, slide, roller, squeeze, spec/scorecard update)

When numpy / mujoco are installed locally (e.g. via uv), T2/T3/T4 automatically execute
full exporters.py generation AND live MuJoCo 500 Hz physics gates. When numpy / mujoco are
absent (e.g. minimal cloud sandbox), T1–T5 still execute pure-stdlib contract, preflight,
workflow, and privacy checks and honestly report solver probes as SKIPPED (never fabricated).
"""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from check_usd_physics_preflight import check_usda
from r2s_kit.contract import (
    ASSET_MODES,
    ASSET_ROLES,
    BUNDLE_RECOMMENDED_MAX_MB,
    CREATION_MODES,
    CollisionPrim,
    JointDef,
    MaterialDef,
    PhysicsMaterialDef,
    RigidBodyDef,
)

HAS_NUMPY = importlib.util.find_spec("numpy") is not None
HAS_MUJOCO = importlib.util.find_spec("mujoco") is not None
HAS_USDCHECKER = shutil.which("usdchecker") is not None


def _run(cmd: List[str], expect_ok: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if expect_ok and proc.returncode != 0:
        raise AssertionError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stdout}\n{proc.stderr}")
    return proc


def test_1_contract_sync() -> str:
    proc = _run([sys.executable, str(ROOT / "scripts/sync_skill_contract.py"), "--check"])
    out = proc.stdout.strip()
    assert "SYNC_SKILL_CONTRACT_PASS" in out, f"Unexpected sync output: {out}"
    return out


def test_2_desk_backward_compat(tmp: Path) -> str:
    # Verify exact v2.0 positional & keyword field compatibility
    c = CollisionPrim("col_top", "lift_assembly", "box", (0.0, 0.0, 0.869), (0.60, 0.30, 0.011), physics_material="TopPhys")
    assert c.axis == "Z" and c.engine_override is None
    j = JointDef("lift_slide", "prismatic", "base_assembly", "lift_assembly", axis="Z", limits=(-0.18, 0.27))
    assert j.mode == "self_locking" and j.usd_stiffness == 1_000_000.0 and j.mj_frictionloss == 2000.0

    ver = tmp / "mini-desk-001" / "versions" / "v0.1"
    (ver / "source").mkdir(parents=True)
    (ver / "evidence").mkdir(parents=True)
    spec_p = ver / "source/spec.json"
    spec_p.write_text(
        json.dumps(
            {
                "dimensions": {"overall": {"height_z_m": {"value": 0.80}}},
                "mass_inertia": {"body_masses_kg": {"base_assembly": 10.0, "lift_assembly": 16.0}},
                "friction": {"sliding_mu": {"value": 0.45}},
            }
        ),
        encoding="utf-8",
    )

    # Test snapshot-blind protection + reflect + sync + delivery card
    _run([sys.executable, str(ROOT / "scripts/workflow_tools.py"), "snapshot-blind", "--spec", str(spec_p)])
    assert (ver / "source/spec_blind.json").exists()
    dup = _run([sys.executable, str(ROOT / "scripts/workflow_tools.py"), "snapshot-blind", "--spec", str(spec_p)], expect_ok=False)
    assert dup.returncode != 0, "snapshot-blind must refuse overwrite without --force"
    _run([sys.executable, str(ROOT / "scripts/workflow_tools.py"), "snapshot-blind", "--spec", str(spec_p), "--force"])

    # Update measured height and run reflect + sync + render_delivery_card
    spec_p.write_text(
        json.dumps(
            {
                "dimensions": {"overall": {"height_z_m": {"value": 0.88}}},
                "mass_inertia": {"body_masses_kg": {"base_assembly": 10.0, "lift_assembly": 16.0}},
                "friction": {"sliding_mu": {"value": 0.45}},
            }
        ),
        encoding="utf-8",
    )
    sc_p = ver / "provenance_scorecard.json"
    shutil.copy2(ROOT / "assets/provenance_scorecard.template.json", sc_p)
    _run(
        [
            sys.executable,
            str(ROOT / "scripts/workflow_tools.py"),
            "reflect",
            "--old-spec",
            str(ver / "source/spec_blind.json"),
            "--new-spec",
            str(spec_p),
            "--scorecard",
            str(sc_p),
        ]
    )
    _run([sys.executable, str(ROOT / "scripts/workflow_tools.py"), "sync", "--version-dir", str(ver)])
    _run([sys.executable, str(ROOT / "scripts/render_delivery_card.py"), "--scorecard", str(sc_p), "--output", str(ver / "DELIVERY_CARD.md")])

    usd_p = ver / "models/usd/mini_desk.usda"
    if HAS_NUMPY:
        from r2s_kit import export_glb, export_mujoco, export_usda, generate_matte_png, make_box

        png = generate_matte_png(ver / "models/usd/textures/top.png", size=64)
        mats = [MaterialDef("top_mat", (0.93, 0.93, 0.92), 0.45, 0.0, "textures/top.png")]
        pmats = [PhysicsMaterialDef("TopPhys", 0.45, 0.45, 0.05)]
        vis = [
            make_box("base_leg", "base_assembly", "top_mat", 0.06, 0.06, 0.50, 0.0, 0.0, 0.25),
            make_box("top_board", "lift_assembly", "top_mat", 1.20, 0.60, 0.022, 0.0, 0.0, 0.869),
        ]
        cols = [
            CollisionPrim("col_base", "base_assembly", "box", (0.0, 0.0, 0.25), (0.03, 0.03, 0.25), physics_material="TopPhys"),
            c,
        ]
        bodies = [
            RigidBodyDef("base_assembly", (0.0, 0.0, 0.0), 10.0, (0.0, 0.0, 0.25), (0.5, 0.5, 0.5)),
            RigidBodyDef("lift_assembly", (0.0, 0.0, 0.0), 16.0, (0.0, 0.0, 0.80), (0.8, 2.0, 2.0), parent="base_assembly"),
        ]
        joints = [JointDef("base_fix", "fixed", None, "base_assembly"), j]
        export_usda(usd_p, "MiniDesk", vis, cols, mats, pmats, articulated=True, bodies=bodies, joints=joints)
        mj_p = export_mujoco(ver / "models/mujoco", "mini_desk", vis, cols, mats, bodies, joints, sliding_mu=0.45, articulated=True)
        export_glb(ver / "models/glb/mini_desk.glb", vis, mats, {"top_mat": png})
    else:
        usd_p.parent.mkdir(parents=True, exist_ok=True)
        usd_p.write_text(
            '#usda 1.0\n(\n    defaultPrim = "MiniDesk"\n    metersPerUnit = 1\n    upAxis = "Z"\n)\n'
            'def Xform "MiniDesk" (\n    prepend apiSchemas = ["PhysicsArticulationRootAPI"]\n)\n{\n'
            '    def Scope "PhysicsMaterials" {\n'
            '        def Material "TopPhys" ( prepend apiSchemas = ["PhysicsMaterialAPI"] ) {\n'
            '            float physics:staticFriction = 0.450\n'
            '            float physics:dynamicFriction = 0.450\n'
            '            float physics:restitution = 0.050\n'
            '        }\n    }\n'
            '    def Cube "col_top" ( prepend apiSchemas = ["PhysicsCollisionAPI", "MaterialBindingAPI"] ) {\n'
            '        rel material:binding:physics = </MiniDesk/PhysicsMaterials/TopPhys>\n'
            '    }\n'
            '    def PhysicsPrismaticJoint "lift_slide" ( prepend apiSchemas = ["PhysicsDriveAPI:linear"] ) {\n'
            '        uniform token physics:axis = "Z"\n'
            '        float drive:linear:physics:stiffness = 1000000.0\n'
            '    }\n}\n',
            encoding="utf-8",
        )
        mj_p = None

    errs = check_usda(usd_p, spec_p, None, mode="static_support")
    assert not errs, f"Desk preflight failed: {errs}"

    # Negative gravity-sag test
    bad_usd = tmp / "bad_desk_sag.usda"
    bad_usd.write_text(usd_p.read_text(encoding="utf-8").replace("1000000.0", "50000.0"), encoding="utf-8")
    bad_errs = check_usda(bad_usd, spec_p, None, mode="static_support")
    assert any("GRAVITY_SAG_FAIL" in e for e in bad_errs), f"Expected GRAVITY_SAG_FAIL, got {bad_errs}"

    if HAS_NUMPY and HAS_MUJOCO and mj_p is not None:
        gate_out = ver / "evidence/physics_selfcheck.json"
        _run([sys.executable, str(ROOT / "scripts/run_physics_gate.py"), "--mjcf", str(mj_p), "--mode", "static_support", "--output", str(gate_out)])
        rep = json.loads(gate_out.read_text(encoding="utf-8"))
        assert rep["overall_status"] == "PASS", f"Desk MuJoCo gate failed: {rep}"
        return "PASS (exporters + preflight + MuJoCo static_support gate)"
    return "PASS (contract + preflight + workflow; MuJoCo/NumPy NOT_RUN in this env)"


def test_3_dynamic_compliant_box(tmp: Path) -> str:
    assert "dynamic_prop" in ASSET_MODES
    pm = PhysicsMaterialDef(
        "FabricBoxPhys",
        static_friction=0.65,
        dynamic_friction=0.60,
        restitution=0.02,
        mj_solref=(0.04, 1.0),
        mj_solimp=(0.85, 0.95, 0.002),
        mj_condim=3,
    )
    assert pm.mj_solref == (0.04, 1.0) and pm.mj_solimp == (0.85, 0.95, 0.002)

    ver = tmp / "fabric-box-001" / "versions" / "v0.1"
    (ver / "source").mkdir(parents=True)
    spec_p = ver / "source/spec.json"
    spec_p.write_text(
        json.dumps(
            {
                "mass_inertia": {"mass_kg": {"value": 2.4}},
                "friction": {"sliding_mu": {"value": 0.60}},
            }
        ),
        encoding="utf-8",
    )

    usd_p = ver / "models/usd/fabric_box.usda"
    if HAS_NUMPY:
        from r2s_kit import export_mujoco, export_usda, make_box

        mats = [MaterialDef("fabric_mat", (0.72, 0.62, 0.48), 0.85, 0.0)]
        vis = [make_box("box_body", "box_root", "fabric_mat", 0.40, 0.30, 0.25, 0.0, 0.0, 0.125)]
        cols = [CollisionPrim("col_box", "box_root", "box", (0.0, 0.0, 0.125), (0.20, 0.15, 0.125), physics_material="FabricBoxPhys")]
        bodies = [RigidBodyDef("box_root", (0.0, 0.0, 0.0), 2.4, (0.0, 0.0, 0.125), (0.030, 0.044, 0.050))]
        export_usda(usd_p, "FabricBox", vis, cols, mats, [pm], articulated=False, bodies=bodies, asset_mode="dynamic_prop")
        mj_p = export_mujoco(
            ver / "models/mujoco",
            "fabric_box",
            vis,
            cols,
            mats,
            bodies,
            joints=[],
            sliding_mu=0.60,
            articulated=False,
            physics_materials=[pm],
            asset_mode="dynamic_prop",
        )
        usd_txt = usd_p.read_text(encoding="utf-8")
        mj_txt = mj_p.read_text(encoding="utf-8")
        assert '"PhysicsRigidBodyAPI"' in usd_txt and "float physics:mass = 2.400" in usd_txt
        assert "<freejoint" in mj_txt and 'solref="0.04 1"' in mj_txt and 'solimp="0.85 0.95 0.002"' in mj_txt
    else:
        usd_p.parent.mkdir(parents=True, exist_ok=True)
        usd_p.write_text(
            '#usda 1.0\n(\n    defaultPrim = "FabricBox"\n    metersPerUnit = 1\n    upAxis = "Z"\n)\n'
            'def Xform "FabricBox" ( prepend apiSchemas = ["PhysicsRigidBodyAPI", "PhysicsMassAPI"] ) {\n'
            '    float physics:mass = 2.400\n'
            '    float3 physics:diagonalInertia = (0.030, 0.044, 0.050)\n'
            '    quatf physics:principalAxes = (1.0, 0.0, 0.0, 0.0)\n'
            '    def Scope "PhysicsMaterials" {\n'
            '        def Material "FabricBoxPhys" ( prepend apiSchemas = ["PhysicsMaterialAPI"] ) {\n'
            '            float physics:staticFriction = 0.650\n'
            '            float physics:dynamicFriction = 0.600\n'
            '            float physics:restitution = 0.020\n'
            '        }\n    }\n'
            '    def Cube "col_box" ( prepend apiSchemas = ["PhysicsCollisionAPI", "MaterialBindingAPI"] ) {\n'
            '        rel material:binding:physics = </FabricBox/PhysicsMaterials/FabricBoxPhys>\n'
            '    }\n}\n',
            encoding="utf-8",
        )
        mj_p = None

    errs = check_usda(usd_p, spec_p, None, mode="dynamic_prop")
    assert not errs, f"Dynamic box preflight failed: {errs}"

    # Negative mass check for dynamic_prop
    bad_usd = tmp / "zero_mass_box.usda"
    bad_usd.write_text(usd_p.read_text(encoding="utf-8").replace("2.400", "0.000"), encoding="utf-8")
    bad_spec = tmp / "zero_mass_spec.json"
    bad_spec.write_text(json.dumps({"mass_inertia": {"mass_kg": {"value": 0.0}}, "friction": {"sliding_mu": {"value": 0.60}}}), encoding="utf-8")
    bad_errs = check_usda(bad_usd, bad_spec, None, mode="dynamic_prop")
    assert any("DYNAMIC_MASS_ERROR" in e for e in bad_errs), f"Expected DYNAMIC_MASS_ERROR, got {bad_errs}"

    if HAS_NUMPY and HAS_MUJOCO and mj_p is not None:
        gate_out = ver / "evidence/physics_selfcheck.json"
        _run([sys.executable, str(ROOT / "scripts/run_physics_gate.py"), "--mjcf", str(mj_p), "--mode", "dynamic_prop", "--output", str(gate_out)])
        rep = json.loads(gate_out.read_text(encoding="utf-8"))
        assert rep["overall_status"] == "PASS", f"Dynamic box MuJoCo gate failed: {rep}"
        return "PASS (exporters + preflight + MuJoCo dynamic_prop gate)"
    return "PASS (contract + preflight; MuJoCo/NumPy NOT_RUN in this env)"


def test_4_free_roller_and_cross_engine_override(tmp: Path) -> str:
    j_roller = JointDef.passive_free("roller_spin", "revolute", "rack_frame", "roller_01", axis="Y", limits=None)
    assert j_roller.mode == "passive_free" and j_roller.usd_stiffness == 0.0 and j_roller.mj_frictionloss == 0.0 and j_roller.limits is None

    c_mj = CollisionPrim("col_roller_mj", "roller_01", "sphere", (0.0, 0.0, 0.50), (0.025,), physics_material="RollerPhys", engine_override="mujoco_only")
    c_usd = CollisionPrim("col_roller_usd", "roller_01", "cylinder", (0.0, 0.0, 0.50), (0.025, 0.15), axis="Y", physics_material="RollerPhys", engine_override="usd_only")
    c_cap = CollisionPrim("col_rail_cap", "rack_frame", "capsule", (0.0, 0.0, 0.45), (0.015, 0.20), axis="X", physics_material="RollerPhys")
    assert c_mj.engine_override == "mujoco_only" and c_usd.engine_override == "usd_only" and c_cap.shape == "capsule"

    ver = tmp / "flow-roller-001" / "versions" / "v0.1"
    (ver / "source").mkdir(parents=True)
    spec_p = ver / "source/spec.json"
    spec_p.write_text(json.dumps({"friction": {"sliding_mu": {"value": 0.35}}}), encoding="utf-8")
    usd_p = ver / "models/usd/flow_roller.usda"

    if HAS_NUMPY:
        from r2s_kit import export_mujoco, export_usda, make_box, make_capsule, make_cylinder, make_sphere

        mats = [MaterialDef("steel", (0.65, 0.67, 0.70), 0.35, 0.8)]
        pmats = [PhysicsMaterialDef("RollerPhys", 0.38, 0.35, 0.05, mj_condim=6, mj_rolling_friction=0.002)]
        vis = [
            make_box("frame_bar", "rack_frame", "steel", 0.40, 0.40, 0.04, 0.0, 0.0, 0.42),
            make_capsule("rail_cap", "rack_frame", "steel", 0.015, 0.40, 0.0, 0.0, 0.45, axis="X"),
            make_cylinder("roller_drum", "roller_01", "steel", 0.025, 0.30, 0.0, 0.0, 0.50, axis="Y"),
            make_sphere("roller_cap", "roller_01", "steel", 0.012, 0.0, 0.15, 0.50),
        ]
        cols = [
            CollisionPrim("col_frame", "rack_frame", "box", (0.0, 0.0, 0.42), (0.20, 0.20, 0.02), physics_material="RollerPhys"),
            c_cap,
            c_mj,
            c_usd,
        ]
        bodies = [
            RigidBodyDef("rack_frame", (0.0, 0.0, 0.0), 12.0, (0.0, 0.0, 0.42), (0.4, 0.4, 0.4)),
            RigidBodyDef("roller_01", (0.0, 0.0, 0.50), 0.45, (0.0, 0.0, 0.0), (0.005, 0.001, 0.005), parent="rack_frame"),
        ]
        joints = [JointDef("frame_fix", "fixed", None, "rack_frame"), j_roller]

        export_usda(usd_p, "FlowRoller", vis, cols, mats, pmats, articulated=True, bodies=bodies, joints=joints)
        mj_p = export_mujoco(ver / "models/mujoco", "flow_roller", vis, cols, mats, bodies, joints, sliding_mu=0.35, articulated=True, physics_materials=pmats)

        usd_txt = usd_p.read_text(encoding="utf-8")
        mj_txt = mj_p.read_text(encoding="utf-8")
        assert 'def Cylinder "col_roller_usd"' in usd_txt and 'def Capsule "col_rail_cap"' in usd_txt
        assert "col_roller_mj" not in usd_txt, "mujoco_only collision leaked into USD"
        assert "PhysicsDriveAPI:angular" not in usd_txt, "passive_free joint must not emit PhysicsDriveAPI:angular"
        assert 'type="sphere"' in mj_txt and 'type="capsule"' in mj_txt and 'condim="6"' in mj_txt
        assert "col_roller_usd" not in mj_txt, "usd_only collision leaked into MJCF"
        assert 'limited="false"' in mj_txt and "solreffriction" not in mj_txt
    else:
        usd_p.parent.mkdir(parents=True, exist_ok=True)
        usd_p.write_text(
            '#usda 1.0\n(\n    defaultPrim = "FlowRoller"\n    metersPerUnit = 1\n    upAxis = "Z"\n)\n'
            'def Xform "FlowRoller" ( prepend apiSchemas = ["PhysicsArticulationRootAPI"] ) {\n'
            '    def Scope "PhysicsMaterials" {\n'
            '        def Material "RollerPhys" ( prepend apiSchemas = ["PhysicsMaterialAPI"] ) {\n'
            '            float physics:staticFriction = 0.380\n'
            '            float physics:dynamicFriction = 0.350\n'
            '            float physics:restitution = 0.050\n'
            '        }\n    }\n'
            '    def Cylinder "col_roller_usd" ( prepend apiSchemas = ["PhysicsCollisionAPI", "MaterialBindingAPI"] ) {\n'
            '        rel material:binding:physics = </FlowRoller/PhysicsMaterials/RollerPhys>\n'
            '    }\n'
            '    def Capsule "col_rail_cap" ( prepend apiSchemas = ["PhysicsCollisionAPI", "MaterialBindingAPI"] ) {\n'
            '        rel material:binding:physics = </FlowRoller/PhysicsMaterials/RollerPhys>\n'
            '    }\n'
            '    def PhysicsRevoluteJoint "roller_spin" {\n'
            '        uniform token physics:axis = "Y"\n'
            '    }\n}\n',
            encoding="utf-8",
        )
        mj_p = None

    errs = check_usda(usd_p, spec_p, None, mode="static_support")
    assert not errs, f"Free roller preflight failed: {errs}"

    if HAS_NUMPY and HAS_MUJOCO and mj_p is not None:
        import mujoco
        import numpy as np

        m = mujoco.MjModel.from_xml_path(str(mj_p))
        d = mujoco.MjData(m)
        for _ in range(200):
            mujoco.mj_step(m, d)
        assert np.all(np.isfinite(d.qpos)) and np.all(np.isfinite(d.qvel)), "Non-finite state in roller simulation"
        return "PASS (exporters + preflight + MuJoCo 200-step spin smoke)"
    return "PASS (contract + preflight; MuJoCo/NumPy NOT_RUN in this env)"


def test_5_repo_privacy_scan() -> str:
    # Build patterns from concatenated fragments so this scanner never embeds literal secrets/paths
    rules: List[Tuple[str, re.Pattern[str]]] = [
        ("macos_home_path", re.compile("/" + "Users" + "/[A-Za-z0-9_.-]+")),
        ("linux_home_path", re.compile("/" + "home" + "/[A-Za-z0-9_.-]+")),
        ("private_tmp_path", re.compile("/" + "private" + "/" + "tmp" + "/")),
        ("win_home_path", re.compile(re.escape("C:" + "\\" + "Users" + "\\"))),
        ("external_hf_host", re.compile(re.escape("hugging" + "face.co"), re.IGNORECASE)),
        ("secret_prefix", re.compile(r"(?<![A-Za-z0-9])(?:" + re.escape("hf" + "_") + "|" + re.escape("ghp" + "_") + "|" + re.escape("sk" + "-") + r")[A-Za-z0-9_-]{6,}")),
        ("private_repo_ref", re.compile(re.escape("eden-sim-assets" + "-self"), re.IGNORECASE)),
    ]
    targets: List[Path] = []
    for rel in ("SKILL.md", "README.md", "AGENTS.md", "隐私与权限.md"):
        p = ROOT / rel
        if p.exists():
            targets.append(p)
    for folder in ("scripts", "assets", "references", "evals"):
        d = ROOT / folder
        if d.exists():
            for p in sorted(d.rglob("*")):
                if p.is_file() and p.suffix in {".py", ".md", ".json", ".yaml", ".yml"} and "__pycache__" not in p.parts:
                    targets.append(p)

    hits: List[str] = []
    for p in targets:
        text = p.read_text(encoding="utf-8", errors="ignore")
        rel_p = p.relative_to(ROOT).as_posix()
        for rname, pat in rules:
            for m in pat.finditer(text):
                hits.append(f"{rel_p}: [{rname}] matched '{m.group(0)}'")
    assert not hits, "Privacy scan failed:\n" + "\n".join(hits)
    return f"PASS (scanned {len(targets)} public skill files, 0 leaks)"


def test_6_v21_policy_and_verify_harness(tmp: Path) -> str:
    # 1. Verify contract constants
    assert "ai_imagination_synthetic" in CREATION_MODES
    assert set(ASSET_ROLES) == {"dynamic_prop", "static_support", "mechanism_without_hardware", "visual_context_prop"}
    assert BUNDLE_RECOMMENDED_MAX_MB == 100.0

    # 2. Build a minimal valid synthetic asset version directory in /tmp
    ver = tmp / "parcel-dispenser-001" / "versions" / "v0.1"
    for sub in ("source", "models/usd", "models/mujoco", "models/glb", "previews", "evidence"):
        (ver / sub).mkdir(parents=True, exist_ok=True)
    (ver / "README.md").write_text("# parcel-dispenser-001 v0.1\n", encoding="utf-8")
    (ver / "manifest.json").write_text(json.dumps({"asset_id": "parcel-dispenser-001", "version": "v0.1"}), encoding="utf-8")
    (ver / "source/build_dispenser.py").write_text("# parametric builder\n", encoding="utf-8")
    (ver / "source/spec.json").write_text(
        json.dumps({"friction": {"sliding_mu": {"value": 0.45}}, "mass_inertia": {"body_masses_kg": {"base": 30.0}}}),
        encoding="utf-8",
    )
    (ver / "models/usd/dispenser.usda").write_text(
        '#usda 1.0\n(\n    defaultPrim = "ParcelDispenser"\n    metersPerUnit = 1\n    upAxis = "Z"\n)\n'
        'def Xform "ParcelDispenser" {\n'
        '    def Scope "PhysicsMaterials" {\n'
        '        def Material "FramePhys" ( prepend apiSchemas = ["PhysicsMaterialAPI"] ) {\n'
        '            float physics:staticFriction = 0.450\n'
        '            float physics:dynamicFriction = 0.450\n'
        '            float physics:restitution = 0.050\n'
        '        }\n    }\n'
        '    def Cube "col_base" ( prepend apiSchemas = ["PhysicsCollisionAPI", "MaterialBindingAPI"] ) {\n'
        '        rel material:binding:physics = </ParcelDispenser/PhysicsMaterials/FramePhys>\n'
        '    }\n}\n',
        encoding="utf-8",
    )
    (ver / "models/mujoco/dispenser.xml").write_text('<mujoco model="dispenser"><worldbody/></mujoco>\n', encoding="utf-8")
    (ver / "models/glb/dispenser.glb").write_bytes(b"glTF" + b"\x00" * 64)
    (ver / "previews/front.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)

    # 3. Audit with tiny --max-mb 0.0001 MUST return PASS (exit 0) with soft WARN (not hard FAIL)
    audit_out = ver / "evidence/bundle_audit.json"
    _run(
        [
            sys.executable,
            str(ROOT / "scripts/audit_asset_bundle.py"),
            "--asset-dir",
            str(ver),
            "--max-mb",
            "0.0001",
            "--output",
            str(audit_out),
        ]
    )
    audit_rep = json.loads(audit_out.read_text(encoding="utf-8"))
    assert audit_rep["status"] == "PASS", f"Over-recommendation size must be soft WARN, not FAIL: {audit_rep}"
    assert audit_rep["checks"]["total_size"]["status"] == "WARN"
    assert any(f["code"] == "total_size_exceeds_recommendation" and f["level"] == "WARN" for f in audit_rep["findings"])

    # 4. Scorecard with ai_imagination_synthetic validates cleanly; lazy <6-char note fails sync
    sc_data = json.loads((ROOT / "assets/provenance_scorecard.template.json").read_text(encoding="utf-8"))
    sc_data["asset"]["asset_id"] = "parcel-dispenser-001"
    sc_data["asset"]["source_class"] = "imagination"
    sc_data["asset"]["creation_mode"] = "ai_imagination_synthetic"
    sc_p = ver / "provenance_scorecard.json"
    sc_p.write_text(json.dumps(sc_data, ensure_ascii=False, indent=2), encoding="utf-8")
    _run([sys.executable, str(ROOT / "scripts/render_delivery_card.py"), "--scorecard", str(sc_p), "--validate-only"])

    # Test <6-char lazy rationale rejection
    lazy_sc = json.loads(json.dumps(sc_data))
    lazy_sc["methods"][0]["note"] = "未用"
    sc_p.write_text(json.dumps(lazy_sc, ensure_ascii=False, indent=2), encoding="utf-8")
    lazy_proc = _run([sys.executable, str(ROOT / "scripts/workflow_tools.py"), "sync", "--version-dir", str(ver)], expect_ok=False)
    assert lazy_proc.returncode != 0, "workflow_tools sync must reject <6-char method rationale"

    # Restore valid scorecard and run one-command verify_asset.py --skip-mujoco
    sc_p.write_text(json.dumps(sc_data, ensure_ascii=False, indent=2), encoding="utf-8")
    _run([sys.executable, str(ROOT / "scripts/verify_asset.py"), "--help"])
    _run(
        [
            sys.executable,
            str(ROOT / "scripts/verify_asset.py"),
            "--version-dir",
            str(ver),
            "--mode",
            "static_support",
            "--skip-mujoco",
        ]
    )
    assert (ver / "DELIVERY_CARD.md").exists(), "verify_asset.py did not render DELIVERY_CARD.md"
    return "PASS (<=100 MB soft WARN, >=6-char rationale gate, ai_imagination_synthetic, verify_asset.py)"


def test_7_p2_to_p3_calibration(tmp: Path) -> str:
    ver = tmp / "p3-box-001" / "versions" / "v0.3"
    (ver / "source").mkdir(parents=True)
    (ver / "evidence").mkdir(parents=True)
    spec_p = ver / "source/spec.json"
    spec_p.write_text(
        json.dumps(
            {
                "friction": {
                    "static_mu": {"value": 0.65, "source": "assumed", "note": "P2 prior"},
                    "sliding_mu": {"value": 0.60, "source": "assumed", "note": "P2 prior"},
                }
            }
        ),
        encoding="utf-8",
    )
    sc_p = ver / "provenance_scorecard.json"
    shutil.copy2(ROOT / "assets/provenance_scorecard.template.json", sc_p)
    ev_p = ver / "evidence/p3_calibration.json"
    cal = str(ROOT / "scripts/calibrate_p2_to_p3.py")

    # Reject fewer than 3 trials unless --allow-fewer-trials is passed
    too_few = _run(
        [sys.executable, cal, "tilt", "--contact-pair", "box vs table", "--angles-deg", "25.0,26.0"],
        expect_ok=False,
    )
    assert too_few.returncode != 0, "calibrate_p2_to_p3 must reject <3 trials by default"

    # Run all 4 micro-experiments into a single evidence JSON + spec + scorecard
    _run(
        [
            sys.executable, cal, "tilt",
            "--contact-pair", "cardboard_box vs tabletop",
            "--ramp-length", "0.60",
            "--heights", "0.28,0.30,0.29,0.31",
            "--output", str(ev_p),
            "--apply-spec", str(spec_p),
            "--scorecard", str(sc_p),
        ]
    )
    _run(
        [
            sys.executable, cal, "slide",
            "--contact-pair", "cardboard_box vs tabletop",
            "--pairs", "0.42:0.55,0.45:0.57,0.40:0.54",
            "--output", str(ev_p),
            "--apply-spec", str(spec_p),
            "--scorecard", str(sc_p),
        ]
    )
    _run(
        [
            sys.executable, cal, "roller",
            "--contact-pair", "cardboard_box vs flow_rack_rollers",
            "--angle-deg", "4.0",
            "--pairs", "0.80:1.25,0.80:1.22,0.80:1.28",
            "--output", str(ev_p),
            "--apply-spec", str(spec_p),
        ]
    )
    _run(
        [
            sys.executable, cal, "squeeze",
            "--contact-pair", "fabric_box_sidewall vs gripper_pad",
            "--load-kg", "1.5",
            "--box-mass-kg", "1.2",
            "--deflections-mm", "6.0,6.5,5.8",
            "--output", str(ev_p),
            "--apply-spec", str(spec_p),
        ]
    )

    ev = json.loads(ev_p.read_text(encoding="utf-8"))
    assert len(ev["experiments"]) == 4, f"Expected 4 merged calibration records, got {len(ev['experiments'])}"
    spec = json.loads(spec_p.read_text(encoding="utf-8"))
    assert spec["friction"]["static_mu"]["source"] == "measured"
    assert spec["friction"]["sliding_mu"]["source"] == "measured"
    assert spec["friction"]["rolling_mu"]["source"] == "measured"
    assert spec["compliance"]["mj_solref"]["source"] == "measured"
    # Verify workflow_tools sync auto-populates p3_calibration hook & renders into DELIVERY_CARD.md
    _run([sys.executable, str(ROOT / "scripts/workflow_tools.py"), "sync", "--version-dir", str(ver)])
    synced_sc = json.loads(sc_p.read_text(encoding="utf-8"))
    assert synced_sc["p3_calibration"]["status"] == "completed"
    assert synced_sc["p3_calibration"]["evidence_path"] == "evidence/p3_calibration.json"
    assert len(synced_sc["p3_calibration"]["calibrated_pairs"]) == 3
    card_p = ver / "DELIVERY_CARD.md"
    _run([sys.executable, str(ROOT / "scripts/render_delivery_card.py"), "--scorecard", str(sc_p), "--output", str(card_p)])
    card_txt = card_p.read_text(encoding="utf-8")
    assert "可选 P2 → P3 真机微标定预留口子" in card_txt and "已完成 P2 → P3 受控微交互标定" in card_txt

    # Anti-fake-P3 guard: status=completed without evidence_path MUST fail validation
    fake_sc = json.loads(json.dumps(synced_sc))
    fake_sc["p3_calibration"]["evidence_path"] = ""
    fake_p = tmp / "fake_p3_scorecard.json"
    fake_p.write_text(json.dumps(fake_sc, ensure_ascii=False, indent=2), encoding="utf-8")
    fake_proc = _run([sys.executable, str(ROOT / "scripts/render_delivery_card.py"), "--scorecard", str(fake_p), "--validate-only"], expect_ok=False)
    assert fake_proc.returncode != 0, "render_delivery_card must reject fake P3 without evidence_path"
    return "PASS (tilt + slide + roller + squeeze, >=3-trial guard, sync hook & anti-fake-P3 guard)"


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="r2s_v21_test_"))
    try:
        print(f"ENV: python={sys.version.split()[0]}, numpy={HAS_NUMPY}, mujoco={HAS_MUJOCO}, usdchecker={HAS_USDCHECKER}")
        results = [
            ("T1_skill_contract_sync", test_1_contract_sync()),
            ("T2_desk_backward_compat", test_2_desk_backward_compat(tmp)),
            ("T3_dynamic_compliant_box", test_3_dynamic_compliant_box(tmp)),
            ("T4_free_roller_and_override", test_4_free_roller_and_cross_engine_override(tmp)),
            ("T5_repo_privacy_scan", test_5_repo_privacy_scan()),
            ("T6_v21_policy_and_verify_harness", test_6_v21_policy_and_verify_harness(tmp)),
            ("T7_p2_to_p3_calibration", test_7_p2_to_p3_calibration(tmp)),
        ]
        for tid, msg in results:
            print(f"[OK] {tid}: {msg}")
        print("TEST_R2S_KIT_V21_ALL_PASS")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
