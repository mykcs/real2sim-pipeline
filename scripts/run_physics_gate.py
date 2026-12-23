#!/usr/bin/env python3
"""Deterministic MuJoCo 85-90 point physics self-check for Real-to-Sim assets.

Runs headless at dt = 0.002 s (500 Hz) in-memory test wrappers around the
original MJCF (the source MJCF file is never modified):
  - static_support: T1 rest stability, T2 top-load stability
  - dynamic_prop:   T1 rest, T2 drop impact, T3 lateral push (mu_eff), T4 two-box stack

Isaac Sim native PhysX is never run here and is always reported as NOT_RUN.

Exit code: 0 when overall status is PASS, 1 when any test FAILs, 2 on invalid
input or missing MuJoCo dependency.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from evidence_binding import snapshot

DT = 0.002
GRAVITY = 9.81
SCHEMA_VERSION = "1.0"
TOOL_NAME = "run_physics_gate.py"

FLOOR_GEOM_NAME = "gate_floor"
TEST_BOX_BODY = "gate_test_box"
TEST_BOX_FREE = "gate_test_box_free"
TEST_BOX_GEOM = "gate_test_box_geom"
TEST_BOX_HALF = (0.15, 0.125, 0.125)  # 0.30 x 0.25 x 0.25 m
TEST_BOX_FRICTION = "0.8 0.005 0.0001"
FLOOR_FRICTION = "0.9 0.005 0.0001"

try:
    import mujoco
    import numpy as np
except Exception as exc:  # pragma: no cover - environment guard
    print(
        json.dumps(
            {
                "schema_version": SCHEMA_VERSION,
                "tool": TOOL_NAME,
                "status": "ERROR",
                "error": f"failed to import mujoco/numpy: {exc}",
                "isaac_native_physx": "NOT_RUN",
            },
            ensure_ascii=False,
        ),
        file=sys.stderr,
    )
    raise SystemExit(2)


# ---------------------------------------------------------------------------
# Scene assembly (in-memory only; source MJCF is read-only)
# ---------------------------------------------------------------------------


def _dir_base(base_dir: Path, relative_dir: str | None) -> Path:
    if not relative_dir:
        return base_dir
    p = Path(relative_dir)
    return p if p.is_absolute() else (base_dir / p)


def _absolutize_model_file(model_el: ET.Element, base_dir: Path) -> None:
    """Resolve an <asset><model file="..."> reference against the outer MJCF dir.

    MuJoCo resolves a relative <model file> against the XML file that declares it
    (not against compiler assetdir/meshdir), then resolves the referenced
    submodel's own mesh/texture/include paths relative to that submodel's file.
    Because build_scene_xml compiles an in-memory XML string, only the outer
    model reference has to be absolutized here.
    """
    raw = model_el.get("file")
    model_name = model_el.get("name", "<unnamed>")
    if not raw:
        raise ValueError(f'MJCF <model name="{model_name}"> is missing required "file" attribute')
    resolved = Path(raw) if os.path.isabs(raw) else (base_dir / raw)
    resolved = resolved.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(
            f'MJCF <model name="{model_name}"> references missing model file '
            f'"{raw}" (resolved: {resolved})'
        )
    model_el.set("file", str(resolved))


def _absolutize_asset(asset_el: ET.Element, base_dir: Path, meshdir, texturedir, assetdir) -> None:
    for child in list(asset_el):
        if child.tag in ("mesh", "hfield", "skin"):
            f = child.get("file")
            if f and not os.path.isabs(f):
                base = _dir_base(base_dir, meshdir or assetdir)
                child.set("file", str((base / f).resolve()))
        elif child.tag == "texture":
            f = child.get("file")
            if f and not os.path.isabs(f) and not f.startswith("builtin"):
                base = _dir_base(base_dir, texturedir or assetdir)
                child.set("file", str((base / f).resolve()))
        elif child.tag == "include":
            f = child.get("file")
            if f and not os.path.isabs(f):
                child.set("file", str((base_dir / f).resolve()))
        elif child.tag == "model":
            _absolutize_model_file(child, base_dir)


def _absolutize_includes(el: ET.Element, base_dir: Path) -> None:
    for node in el.iter():
        if node.tag == "include":
            f = node.get("file")
            if f and not os.path.isabs(f):
                node.set("file", str((base_dir / f).resolve()))


def _free_joint_nodes(el: ET.Element):
    for node in el.iter():
        if node.tag == "freejoint" or (node.tag == "joint" and node.get("type") == "free"):
            yield node


def _has_free_joint(elements: list[ET.Element]) -> bool:
    return any(any(True for _ in _free_joint_nodes(el)) for el in elements)


def _assign_free_names(elements: list[ET.Element], prefix: str) -> None:
    index = 0
    for el in elements:
        for node in _free_joint_nodes(el):
            if not node.get("name"):
                node.set("name", f"{prefix}_{index}")
            index += 1


def _rename_names(el: ET.Element, suffix: str) -> None:
    for node in el.iter():
        name = node.get("name")
        if name:
            node.set("name", name + suffix)


def _make_wrapper(content: list[ET.Element], body_name: str, free_name: str) -> ET.Element:
    wrapper = ET.Element("body", {"name": body_name, "pos": "0 0 0"})
    ET.SubElement(wrapper, "freejoint", {"name": free_name})
    for child in content:
        wrapper.append(copy.deepcopy(child))
    return wrapper


def build_scene_xml(
    mjcf_path: Path,
    *,
    mode: str,
    add_test_box: dict | None = None,
    duplicate_asset: bool = False,
) -> str:
    """Compose a standardized in-memory MuJoCo scene around the asset MJCF."""
    mjcf_path = Path(mjcf_path).resolve()
    base_dir = mjcf_path.parent
    tree = ET.parse(mjcf_path)
    orig_root = tree.getroot()
    if orig_root.tag != "mujoco":
        raise ValueError(f"expected <mujoco> root in MJCF, got <{orig_root.tag}>")

    orig_compiler = orig_root.find("compiler")
    meshdir = orig_compiler.get("meshdir") if orig_compiler is not None else None
    texturedir = orig_compiler.get("texturedir") if orig_compiler is not None else None
    assetdir = orig_compiler.get("assetdir") if orig_compiler is not None else None

    orig_option = orig_root.find("option")
    option_attrs = dict(orig_option.attrib) if orig_option is not None else {}
    option_attrs["timestep"] = format(DT, ".17g")
    option_attrs["gravity"] = "0 0 -9.81"
    option_el = ET.Element("option", option_attrs)

    compiler_el = None
    if orig_compiler is not None:
        filtered = {
            k: v
            for k, v in orig_compiler.attrib.items()
            if k not in ("meshdir", "texturedir", "assetdir")
        }
        if filtered:
            compiler_el = ET.Element("compiler", filtered)

    orig_worldbody = orig_root.find("worldbody")
    if orig_worldbody is None:
        raise ValueError("MJCF has no <worldbody>")

    has_plane = any(g.get("type") == "plane" for g in orig_root.iter("geom"))
    world_extras: list[ET.Element] = []
    asset_content: list[ET.Element] = []
    for child in list(orig_worldbody):
        if child.tag == "geom" and child.get("type") == "plane":
            world_extras.append(copy.deepcopy(child))
        elif child.tag in ("light", "camera"):
            world_extras.append(copy.deepcopy(child))
        else:
            asset_content.append(copy.deepcopy(child))

    if not any(el.tag == "geom" and el.get("type") == "plane" for el in world_extras) and not has_plane:
        world_extras.insert(
            0,
            ET.Element(
                "geom",
                {
                    "name": FLOOR_GEOM_NAME,
                    "type": "plane",
                    "size": "4 4 0.05",
                    "pos": "0 0 0",
                    "friction": FLOOR_FRICTION,
                    "rgba": "0.55 0.57 0.60 1.0",
                },
            ),
        )

    scene = ET.Element("mujoco", {"model": "physics_gate_scene"})
    if compiler_el is not None:
        scene.append(compiler_el)

    # Build the new worldbody content
    new_wb = ET.Element("worldbody")
    for extra in world_extras:
        new_wb.append(extra)

    if mode == "static_support":
        for el in asset_content:
            new_wb.append(el)
        if duplicate_asset:
            raise ValueError("duplicate_asset is only supported for dynamic_prop")
    elif mode == "dynamic_prop":
        if _has_free_joint(asset_content):
            _assign_free_names(asset_content, "gate_asset_free")
            if duplicate_asset:
                clone_els = []
                for el in asset_content:
                    cloned = copy.deepcopy(el)
                    _rename_names(cloned, "__inst2")
                    clone_els.append(cloned)
                for el in asset_content:
                    new_wb.append(el)
                for el in clone_els:
                    new_wb.append(el)
            else:
                for el in asset_content:
                    new_wb.append(el)
        else:
            wrapper = _make_wrapper(asset_content, "gate_asset_root", "gate_asset_free")
            new_wb.append(wrapper)
            if duplicate_asset:
                cloned_wrapper = copy.deepcopy(wrapper)
                _rename_names(cloned_wrapper, "__inst2")
                new_wb.append(cloned_wrapper)
    else:
        raise ValueError(f"unknown mode: {mode}")

    if add_test_box is not None:
        box_body = ET.SubElement(new_wb, "body", {"name": TEST_BOX_BODY, "pos": "0 0 0"})
        ET.SubElement(box_body, "freejoint", {"name": TEST_BOX_FREE})
        half = add_test_box.get("half", TEST_BOX_HALF)
        ET.SubElement(
            box_body,
            "geom",
            {
                "name": TEST_BOX_GEOM,
                "type": "box",
                "size": " ".join(format(float(v), ".17g") for v in half),
                "mass": format(float(add_test_box.get("mass", 2.2)), ".17g"),
                "friction": TEST_BOX_FRICTION,
                "rgba": "0.80 0.32 0.24 1.0",
            },
        )

    seen_compiler = False
    seen_option = False
    seen_worldbody = False
    for child in list(orig_root):
        tag = child.tag
        if tag == "compiler":
            seen_compiler = True
            # compiler_el already appended if non-empty
        elif tag == "option":
            if not seen_option:
                scene.append(option_el)
                seen_option = True
        elif tag == "asset":
            asset_copy = ET.Element("asset")
            for sub in list(child):
                sub_copy = copy.deepcopy(sub)
                _absolutize_includes(sub_copy, base_dir)
                asset_copy.append(sub_copy)
            _absolutize_asset(asset_copy, base_dir, meshdir, texturedir, assetdir)
            scene.append(asset_copy)
        elif tag == "worldbody":
            scene.append(new_wb)
            seen_worldbody = True
        else:
            other = copy.deepcopy(child)
            _absolutize_includes(other, base_dir)
            scene.append(other)

    if not seen_option:
        insert_at = 1 if (compiler_el is not None and len(scene) > 0 and scene[0].tag == "compiler") else 0
        scene.insert(insert_at, option_el)
    if not seen_worldbody:
        scene.append(new_wb)

    return ET.tostring(scene, encoding="unicode")


# ---------------------------------------------------------------------------
# MuJoCo helpers
# ---------------------------------------------------------------------------


def _is_plane(model, gi: int) -> bool:
    return int(model.geom_type[gi]) == int(mujoco.mjtGeom.mjGEOM_PLANE)


def _geom_world_aabb(model, data, gi: int):
    center_local = model.geom_aabb[gi, :3]
    half_local = model.geom_aabb[gi, 3:6]
    rot = data.geom_xmat[gi].reshape(3, 3)
    center = data.geom_xpos[gi] + rot @ center_local
    half = np.abs(rot) @ half_local
    return center - half, center + half


def _aabb_for_geoms(model, data, geom_ids: list[int]):
    lo = np.full(3, np.inf)
    hi = np.full(3, -np.inf)
    for gi in geom_ids:
        if _is_plane(model, gi):
            continue
        g_lo, g_hi = _geom_world_aabb(model, data, gi)
        lo = np.minimum(lo, g_lo)
        hi = np.maximum(hi, g_hi)
    return lo, hi


def _all_free_joints(model) -> list[dict]:
    out = []
    for jid in range(model.njnt):
        if int(model.jnt_type[jid]) != int(mujoco.mjtJoint.mjJNT_FREE):
            continue
        body_id = int(model.jnt_bodyid[jid])
        out.append(
            {
                "jid": jid,
                "name": mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_JOINT, jid) or f"free_{jid}",
                "qposadr": int(model.jnt_qposadr[jid]),
                "dofadr": int(model.jnt_dofadr[jid]),
                "bodyid": body_id,
                "rootid": int(model.body_rootid[body_id]),
            }
        )
    return out


def _find_joint(model, name: str) -> dict:
    jid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, name)
    if jid < 0:
        raise ValueError(f"joint not found: {name}")
    body_id = int(model.jnt_bodyid[jid])
    return {
        "jid": int(jid),
        "name": name,
        "qposadr": int(model.jnt_qposadr[jid]),
        "dofadr": int(model.jnt_dofadr[jid]),
        "bodyid": body_id,
        "rootid": int(model.body_rootid[body_id]),
    }


def _geoms_for_root_ids(model, root_ids: set[int]) -> list[int]:
    geoms = []
    for gi in range(model.ngeom):
        if _is_plane(model, gi):
            continue
        body = int(model.geom_bodyid[gi])
        if int(model.body_rootid[body]) in root_ids:
            geoms.append(gi)
    return geoms


def _new_data(model):
    data = mujoco.MjData(model)
    mujoco.mj_resetData(model, data)
    return data


def _forward(model, data) -> None:
    mujoco.mj_forward(model, data)


def _step(model, data) -> None:
    mujoco.mj_step(model, data)
    mujoco.mj_kinematics(model, data)


def _state_ok(data) -> bool:
    try:
        return bool(
            np.isfinite(data.qpos).all()
            and np.isfinite(data.qvel).all()
            and np.isfinite(data.xpos).all()
        )
    except Exception:
        return False


def _state_diverged(data) -> bool:
    if not _state_ok(data):
        return True
    lim_pos = 1e3
    lim_vel = 1e3
    if data.qpos.size and float(np.max(np.abs(data.qpos))) > lim_pos:
        return True
    if data.qvel.size and float(np.max(np.abs(data.qvel))) > lim_vel:
        return True
    return False


def _num(value):
    """JSON-safe float (None for NaN/inf)."""
    if value is None:
        return None
    try:
        v = float(value)
    except Exception:
        return None
    return v if math.isfinite(v) else None


def _sanitize(obj):
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    if isinstance(obj, tuple):
        return [_sanitize(v) for v in obj]
    if isinstance(obj, (np.floating, np.integer)):
        return _sanitize(obj.item())
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    return obj


def _pose_bottom_at(
    model,
    data,
    primary_free: dict,
    geom_ids: list[int],
    *,
    target_bottom_z: float,
    target_center_xy: tuple[float, float],
) -> tuple[float, float]:
    """Translate the free-joint asset so its geom AABB bottom sits at target_bottom_z."""
    data.qpos[:] = model.qpos0[:]
    _forward(model, data)
    lo, hi = _aabb_for_geoms(model, data, geom_ids)
    center_xy = 0.5 * (lo[:2] + hi[:2])
    delta = np.array(
        [
            target_center_xy[0] - center_xy[0],
            target_center_xy[1] - center_xy[1],
            target_bottom_z - lo[2],
        ]
    )
    q = primary_free["qposadr"]
    data.qpos[q : q + 3] = data.qpos[q : q + 3] + delta
    _forward(model, data)
    return float(lo[2]), float(hi[2])


def _set_test_box_pose(data, box_free: dict, center_xyz: tuple[float, float, float]) -> None:
    q = box_free["qposadr"]
    data.qpos[q : q + 3] = np.array(center_xyz, dtype=float)
    data.qpos[q + 3 : q + 7] = np.array([1.0, 0.0, 0.0, 0.0])


def _quat_tilt_deg(q_from, q_to) -> float:
    a = np.asarray(q_from, dtype=float)
    b = np.asarray(q_to, dtype=float)
    a = a / max(np.linalg.norm(a), 1e-12)
    b = b / max(np.linalg.norm(b), 1e-12)
    dot = min(1.0, max(-1.0, abs(float(np.dot(a, b)))))
    return math.degrees(2.0 * math.acos(dot))


# ---------------------------------------------------------------------------
# Test modes
# ---------------------------------------------------------------------------


def _static_support_tests(
    mjcf_path: Path,
    *,
    top_load_kg: float,
    support_z_override: float | None,
) -> dict:
    # ---- T1_rest_3s ----
    xml_t1 = build_scene_xml(mjcf_path, mode="static_support")
    model = mujoco.MjModel.from_xml_string(xml_t1)
    data = _new_data(model)
    _forward(model, data)

    asset_geoms = [gi for gi in range(model.ngeom) if not _is_plane(model, gi)]
    if not asset_geoms:
        raise ValueError("no non-plane asset geoms found in MJCF")
    lo0, hi0 = _aabb_for_geoms(model, data, asset_geoms)

    non_free_joints = [
        jid for jid in range(model.njnt) if int(model.jnt_type[jid]) != int(mujoco.mjtJoint.mjJNT_FREE)
    ]
    free_joints = _all_free_joints(model)

    steps_t1 = int(round(3.0 / DT))
    index_2s = int(round(2.0 / DT))
    finite_t1 = True
    diverged_t1 = False
    joint_drift_max = 0.0
    joint_drift_detail: dict[str, dict] = {}
    q_at_2s = None
    free_pos_at_2s = None
    free_drift_max = 0.0
    if free_joints:
        free_pos_at_2s = data.xpos[free_joints[0]["bodyid"]].copy()

    for step in range(steps_t1):
        _step(model, data)
        if not _state_ok(data):
            finite_t1 = False
            diverged_t1 = True
            break
        if _state_diverged(data):
            diverged_t1 = True
            break
        if step + 1 == index_2s:
            q_at_2s = data.qpos.copy()
            if free_joints:
                free_pos_at_2s = data.xpos[free_joints[0]["bodyid"]].copy()
        if step + 1 >= index_2s and q_at_2s is not None:
            for jid in non_free_joints:
                qa = int(model.jnt_qposadr[jid])
                # Determine width from joint type: slide 1, hinge 1, ball 3
                jtype = int(model.jnt_type[jid])
                width = 3 if jtype == int(mujoco.mjtJoint.mjJNT_BALL) else 1
                drift = float(np.max(np.abs(data.qpos[qa : qa + width] - q_at_2s[qa : qa + width])))
                jname = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_JOINT, jid) or f"joint_{jid}"
                prev = joint_drift_detail.get(jname, {"type": jtype, "drift": 0.0})
                if drift > prev["drift"]:
                    prev["drift"] = drift
                    joint_drift_detail[jname] = prev
                joint_drift_max = max(joint_drift_max, drift)
            if free_joints:
                fpos = data.xpos[free_joints[0]["bodyid"]]
                free_drift_max = max(free_drift_max, float(np.linalg.norm(fpos - free_pos_at_2s)))

    movable_joint_ok = True
    if finite_t1 and not diverged_t1:
        for jid in non_free_joints:
            jname = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_JOINT, jid) or f"joint_{jid}"
            jtype = int(model.jnt_type[jid])
            limit = 0.005 if jtype == int(mujoco.mjtJoint.mjJNT_SLIDE) else 0.05
            drift = joint_drift_detail.get(jname, {}).get("drift", 0.0)
            if drift > limit:
                movable_joint_ok = False
        if free_drift_max > 0.005:
            movable_joint_ok = False
    t1_checks = {
        "finite": finite_t1,
        "not_diverged": not diverged_t1,
        "movable_joints_no_drift": movable_joint_ok,
    }
    t1_status = "PASS" if all(t1_checks.values()) else "FAIL"
    t1 = {
        "status": t1_status,
        "checks": t1_checks,
        "thresholds": {
            "duration_s": 3.0,
            "measure_window_last_1s": True,
            "slide_joint_drift_m": 0.005,
            "hinge_or_ball_joint_drift_rad": 0.05,
            "free_body_drift_m": 0.005,
        },
        "metrics": {
            "steps": steps_t1,
            "dt_s": DT,
            "finite": finite_t1,
            "diverged": diverged_t1,
            "movable_joint_count": len(non_free_joints),
            "max_movable_joint_drift": _num(joint_drift_max),
            "joint_drift_detail": joint_drift_detail,
            "max_free_body_drift_m": _num(free_drift_max),
        },
    }

    # ---- T2_top_load_stability ----
    xml_t2 = build_scene_xml(
        mjcf_path,
        mode="static_support",
        add_test_box={"mass": top_load_kg, "half": TEST_BOX_HALF},
    )
    model2 = mujoco.MjModel.from_xml_string(xml_t2)
    data2 = _new_data(model2)
    box_free = _find_joint(model2, TEST_BOX_FREE)
    box_geoms = _geoms_for_root_ids(model2, {box_free["rootid"]})
    if not box_geoms:
        raise ValueError("failed to locate test box geoms in static_support scene")
    asset_geoms2 = [
        gi
        for gi in range(model2.ngeom)
        if not _is_plane(model2, gi) and int(model2.body_rootid[int(model2.geom_bodyid[gi])]) != box_free["rootid"]
    ]
    _forward(model2, data2)
    asset_lo, asset_hi = _aabb_for_geoms(model2, data2, asset_geoms2)
    support_z = float(support_z_override) if support_z_override is not None else float(asset_hi[2])

    # XY center of top-support geoms (world AABB within 3 cm of support_z), fallback overall center
    top_lo = np.full(3, np.inf)
    top_hi = np.full(3, -np.inf)
    found_top = False
    for gi in asset_geoms2:
        g_lo, g_hi = _geom_world_aabb(model2, data2, gi)
        if abs(float(g_hi[2]) - support_z) <= 0.03:
            found_top = True
            top_lo = np.minimum(top_lo, g_lo)
            top_hi = np.maximum(top_hi, g_hi)
    if found_top:
        support_xy = (0.5 * (top_lo[:2] + top_hi[:2]))
    else:
        support_xy = 0.5 * (asset_lo[:2] + asset_hi[:2])

    initial_bottom = support_z + 0.02
    box_half_z = float(TEST_BOX_HALF[2])
    _set_test_box_pose(
        data2,
        box_free,
        (float(support_xy[0]), float(support_xy[1]), initial_bottom + box_half_z),
    )
    _forward(model2, data2)
    box_lo0, _ = _aabb_for_geoms(model2, data2, box_geoms)
    initial_bottom_actual = float(box_lo0[2])

    steps_t2 = int(round(3.0 / DT))
    finite_t2 = True
    diverged_t2 = False
    xy_ref = data2.xpos[box_free["bodyid"]][:2].copy()
    z_samples: list[float] = []
    max_xy_drift = 0.0
    max_ang_speed = 0.0
    for step in range(steps_t2):
        _step(model2, data2)
        if not _state_ok(data2):
            finite_t2 = False
            diverged_t2 = True
            break
        if _state_diverged(data2):
            diverged_t2 = True
            break
        if step + 1 >= index_2s:
            body_pos = data2.xpos[box_free["bodyid"]]
            xy_drift = float(np.linalg.norm(body_pos[:2] - xy_ref))
            max_xy_drift = max(max_xy_drift, xy_drift)
            z_samples.append(float(body_pos[2]))
            ang_speed = float(np.linalg.norm(data2.qvel[box_free["dofadr"] + 3 : box_free["dofadr"] + 6]))
            max_ang_speed = max(max_ang_speed, ang_speed)

    final_box_lo, final_box_hi = _aabb_for_geoms(model2, data2, box_geoms) if finite_t2 else (None, None)
    final_bottom = _num(final_box_lo[2]) if final_box_lo is not None else None
    rest_error = (final_bottom - support_z) if final_bottom is not None else None
    z_jitter = (max(z_samples) - min(z_samples)) if z_samples else None
    t2_checks = {
        "finite": finite_t2,
        "not_diverged": not diverged_t2,
        "box_rests_on_support": (
            final_bottom is not None
            and (support_z - 0.01) <= final_bottom <= (support_z + 0.03)
        ),
        "box_did_not_penetrate_or_fall_through": final_bottom is not None and final_bottom >= support_z - 0.05,
        "xy_drift_last_1s_lt_5mm": _num(max_xy_drift) is not None and max_xy_drift < 0.005,
        "z_jitter_last_1s_lt_1mm": z_jitter is not None and z_jitter < 0.001,
        "angular_speed_last_1s_lt_0p1": max_ang_speed < 0.1,
    }
    t2_status = "PASS" if all(t2_checks.values()) else "FAIL"
    t2 = {
        "status": t2_status,
        "checks": t2_checks,
        "thresholds": {
            "duration_s": 3.0,
            "measure_window_last_1s": True,
            "drop_gap_above_support_m": 0.02,
            "rest_band_m": [-0.01, 0.03],
            "max_xy_drift_last_1s_m": 0.005,
            "max_z_jitter_last_1s_m": 0.001,
            "max_angular_speed_last_1s_rad_s": 0.1,
        },
        "metrics": {
            "steps": steps_t2,
            "dt_s": DT,
            "test_box_size_m": [2 * TEST_BOX_HALF[0], 2 * TEST_BOX_HALF[1], 2 * TEST_BOX_HALF[2]],
            "top_load_kg": top_load_kg,
            "support_z_m": _num(support_z),
            "support_xy_m": [float(support_xy[0]), float(support_xy[1])],
            "initial_box_bottom_z_m": _num(initial_bottom_actual),
            "final_box_bottom_z_m": final_bottom,
            "final_box_top_z_m": _num(final_box_hi[2]) if final_box_hi is not None else None,
            "rest_bottom_error_m": _num(rest_error),
            "xy_drift_last_1s_m": _num(max_xy_drift),
            "z_jitter_last_1s_m": _num(z_jitter),
            "max_angular_speed_last_1s_rad_s": _num(max_ang_speed),
            "finite": finite_t2,
            "diverged": diverged_t2,
        },
    }

    return {
        "asset_aabb_min_m": [float(v) for v in lo0],
        "asset_aabb_max_m": [float(v) for v in hi0],
        "support_z_m": _num(support_z),
        "tests": {"T1_rest_3s": t1, "T2_top_load_stability": t2},
    }


def _collect_asset_instance_info(model):
    """Identify asset instances (excluding the gate test box) by free joints."""
    free_joints = _all_free_joints(model)
    test_box_free = None
    asset_frees = []
    for fj in free_joints:
        if fj["name"] == TEST_BOX_FREE:
            test_box_free = fj
        else:
            asset_frees.append(fj)
    if not asset_frees:
        raise ValueError("dynamic_prop scene has no asset free joint")
    inst2 = [fj for fj in asset_frees if fj["name"].endswith("__inst2")]
    inst1 = [fj for fj in asset_frees if not fj["name"].endswith("__inst2")]
    if not inst1:
        inst1 = inst2
        inst2 = []
    inst1_roots = {fj["rootid"] for fj in inst1}
    inst2_roots = {fj["rootid"] for fj in inst2}
    return {
        "primary_free": inst1[0],
        "instance1_free": inst1,
        "instance2_free": inst2,
        "instance1_roots": inst1_roots,
        "instance2_roots": inst2_roots,
        "test_box_free": test_box_free,
        "instance1_geoms": _geoms_for_root_ids(model, inst1_roots),
        "instance2_geoms": _geoms_for_root_ids(model, inst2_roots),
    }


def _dynamic_prop_tests(
    mjcf_path: Path,
    *,
    drop_height: float,
    push_vel: float,
) -> dict:
    # ---- T1_rest_3s ----
    xml_t1 = build_scene_xml(mjcf_path, mode="dynamic_prop")
    model = mujoco.MjModel.from_xml_string(xml_t1)
    data = _new_data(model)
    info = _collect_asset_instance_info(model)
    free = info["primary_free"]
    geom_ids = info["instance1_geoms"]
    if not geom_ids:
        raise ValueError("no asset geoms found for dynamic prop")
    ground_z = 0.0
    _pose_bottom_at(
        model,
        data,
        free,
        geom_ids,
        target_bottom_z=ground_z + 0.005,
        target_center_xy=(0.0, 0.0),
    )
    lo0, hi0 = _aabb_for_geoms(model, data, geom_ids)

    steps_t1 = int(round(3.0 / DT))
    index_2s = int(round(2.0 / DT))
    finite_t1 = True
    diverged_t1 = False
    xy_ref = data.xpos[free["bodyid"]][:2].copy()
    max_xy_drift = 0.0
    z_samples: list[float] = []
    max_ang_speed = 0.0
    for step in range(steps_t1):
        _step(model, data)
        if not _state_ok(data):
            finite_t1 = False
            diverged_t1 = True
            break
        if _state_diverged(data):
            diverged_t1 = True
            break
        if step + 1 >= index_2s:
            pos = data.xpos[free["bodyid"]]
            max_xy_drift = max(max_xy_drift, float(np.linalg.norm(pos[:2] - xy_ref)))
            z_samples.append(float(pos[2]))
            ang = float(np.linalg.norm(data.qvel[free["dofadr"] + 3 : free["dofadr"] + 6]))
            max_ang_speed = max(max_ang_speed, ang)
    lo_f, hi_f = _aabb_for_geoms(model, data, geom_ids) if finite_t1 else (None, None)
    final_bottom = _num(lo_f[2]) if lo_f is not None else None
    z_jitter = (max(z_samples) - min(z_samples)) if z_samples else None
    t1_checks = {
        "finite": finite_t1,
        "not_diverged": not diverged_t1,
        "xy_drift_last_1s_lt_1mm": _num(max_xy_drift) is not None and max_xy_drift < 0.001,
        "z_jitter_last_1s_lt_0p5mm": z_jitter is not None and z_jitter < 0.0005,
        "angular_speed_last_1s_lt_0p05": max_ang_speed < 0.05,
        "rests_near_ground": final_bottom is not None and -0.01 <= final_bottom <= 0.02,
    }
    t1 = {
        "status": "PASS" if all(t1_checks.values()) else "FAIL",
        "checks": t1_checks,
        "thresholds": {
            "duration_s": 3.0,
            "measure_window_last_1s": True,
            "initial_bottom_above_ground_m": 0.005,
            "max_xy_drift_last_1s_m": 0.001,
            "max_z_jitter_last_1s_m": 0.0005,
            "max_angular_speed_last_1s_rad_s": 0.05,
        },
        "metrics": {
            "steps": steps_t1,
            "dt_s": DT,
            "initial_bottom_z_m": _num(lo0[2]),
            "final_bottom_z_m": final_bottom,
            "xy_drift_last_1s_m": _num(max_xy_drift),
            "z_jitter_last_1s_m": _num(z_jitter),
            "max_angular_speed_last_1s_rad_s": _num(max_ang_speed),
            "finite": finite_t1,
            "diverged": diverged_t1,
        },
    }

    # ---- T2_drop_impact ----
    xml_t2 = build_scene_xml(mjcf_path, mode="dynamic_prop")
    model2 = mujoco.MjModel.from_xml_string(xml_t2)
    data2 = _new_data(model2)
    info2 = _collect_asset_instance_info(model2)
    free2 = info2["primary_free"]
    geom_ids2 = info2["instance1_geoms"]
    _pose_bottom_at(
        model2,
        data2,
        free2,
        geom_ids2,
        target_bottom_z=ground_z + drop_height,
        target_center_xy=(0.0, 0.0),
    )
    init_lo, _ = _aabb_for_geoms(model2, data2, geom_ids2)
    init_pos = data2.xpos[free2["bodyid"]].copy()
    q_init = data2.qpos[free2["qposadr"] + 3 : free2["qposadr"] + 7].copy()

    steps_t2 = int(round(2.5 / DT))
    finite_t2 = True
    diverged_t2 = False
    min_bottom_seen = float(init_lo[2])
    for step in range(steps_t2):
        _step(model2, data2)
        if not _state_ok(data2):
            finite_t2 = False
            diverged_t2 = True
            break
        if _state_diverged(data2):
            diverged_t2 = True
            break
        lo_s, _ = _aabb_for_geoms(model2, data2, geom_ids2)
        min_bottom_seen = min(min_bottom_seen, float(lo_s[2]))
    if finite_t2 and not diverged_t2:
        final_lo, _ = _aabb_for_geoms(model2, data2, geom_ids2)
        final_bottom = _num(final_lo[2])
        final_speed = float(np.linalg.norm(data2.qvel[free2["dofadr"] : free2["dofadr"] + 3]))
        final_ang = float(np.linalg.norm(data2.qvel[free2["dofadr"] + 3 : free2["dofadr"] + 6]))
        q_final = data2.qpos[free2["qposadr"] + 3 : free2["qposadr"] + 7].copy()
        tilt_deg = _quat_tilt_deg(q_init, q_final)
        xy_disp = float(np.linalg.norm(data2.xpos[free2["bodyid"]][:2] - init_pos[:2]))
    else:
        final_bottom = None
        final_speed = None
        final_ang = None
        tilt_deg = None
        xy_disp = None
    t2_checks = {
        "finite": finite_t2,
        "not_diverged": not diverged_t2,
        "no_ground_penetration_gt_2cm": min_bottom_seen >= ground_z - 0.02,
        "final_bottom_on_ground": final_bottom is not None and -0.015 <= final_bottom <= 0.03,
        "final_linear_speed_lt_0p05": final_speed is not None and final_speed < 0.05,
        "final_angular_speed_lt_0p1": final_ang is not None and final_ang < 0.1,
        "final_tilt_lt_5deg": tilt_deg is not None and tilt_deg < 5.0,
        "not_blown_away_xy_lt_0p1m": xy_disp is not None and xy_disp < 0.1,
    }
    t2 = {
        "status": "PASS" if all(t2_checks.values()) else "FAIL",
        "checks": t2_checks,
        "thresholds": {
            "duration_s": 2.5,
            "drop_height_m": drop_height,
            "max_ground_penetration_m": 0.02,
            "final_bottom_band_m": [-0.015, 0.03],
            "final_linear_speed_m_s": 0.05,
            "final_angular_speed_rad_s": 0.1,
            "final_tilt_deg": 5.0,
            "max_xy_displacement_m": 0.1,
        },
        "metrics": {
            "steps": steps_t2,
            "dt_s": DT,
            "initial_bottom_z_m": _num(init_lo[2]),
            "min_bottom_z_seen_m": _num(min_bottom_seen),
            "final_bottom_z_m": final_bottom,
            "final_linear_speed_m_s": _num(final_speed),
            "final_angular_speed_rad_s": _num(final_ang),
            "final_tilt_deg": _num(tilt_deg),
            "final_xy_displacement_m": _num(xy_disp),
            "finite": finite_t2,
            "diverged": diverged_t2,
        },
    }

    # ---- T3_lateral_push ----
    xml_t3 = build_scene_xml(mjcf_path, mode="dynamic_prop")
    model3 = mujoco.MjModel.from_xml_string(xml_t3)
    data3 = _new_data(model3)
    info3 = _collect_asset_instance_info(model3)
    free3 = info3["primary_free"]
    geom_ids3 = info3["instance1_geoms"]
    _pose_bottom_at(
        model3,
        data3,
        free3,
        geom_ids3,
        target_bottom_z=ground_z + 0.002,
        target_center_xy=(0.0, 0.0),
    )
    # settle to rest
    settle_limit = int(round(2.0 / DT))
    quiet_streak = 0
    settled = False
    settle_steps = 0
    for step in range(settle_limit):
        _step(model3, data3)
        settle_steps = step + 1
        if not _state_ok(data3):
            break
        speed = float(np.linalg.norm(data3.qvel[free3["dofadr"] : free3["dofadr"] + 6]))
        quiet_streak = quiet_streak + 1 if speed < 1e-3 else 0
        if quiet_streak >= 25:
            settled = True
            break
    settle_speed = _num(np.linalg.norm(data3.qvel[free3["dofadr"] : free3["dofadr"] + 6]))
    # release horizontal initial velocity from rest
    data3.qvel[free3["dofadr"] : free3["dofadr"] + 6] = 0.0
    data3.qvel[free3["dofadr"]] = push_vel
    start_xy = data3.xpos[free3["bodyid"]][:2].copy()
    max_steps = int(round(3.0 / DT))
    finite_t3 = _state_ok(data3)
    diverged_t3 = False
    stopped = False
    stop_streak = 0
    stop_time_s = None
    for step in range(max_steps):
        _step(model3, data3)
        if not _state_ok(data3):
            finite_t3 = False
            diverged_t3 = True
            break
        if _state_diverged(data3):
            diverged_t3 = True
            break
        v = float(np.linalg.norm(data3.qvel[free3["dofadr"] : free3["dofadr"] + 3]))
        if v < 0.01 and step > 10:
            stop_streak += 1
            if stop_streak >= 25:
                stopped = True
                stop_time_s = (step + 1) * DT
                break
        else:
            stop_streak = 0
    final_xy = data3.xpos[free3["bodyid"]][:2].copy()
    slide_distance = float(np.linalg.norm(final_xy - start_xy))
    final_speed_t3 = float(np.linalg.norm(data3.qvel[free3["dofadr"] : free3["dofadr"] + 3]))
    mu_eff = (
        float(push_vel * push_vel / (2.0 * GRAVITY * slide_distance))
        if slide_distance > 1e-6
        else None
    )
    t3_checks = {
        "finite": finite_t3,
        "not_diverged": not diverged_t3,
        "settled_before_push": settled,
        "stopped_within_3s": stopped,
        "final_speed_lt_0p02": final_speed_t3 < 0.02,
        "mu_eff_in_range_0p05_to_2p0": mu_eff is not None and 0.05 <= mu_eff <= 2.0,
    }
    t3 = {
        "status": "PASS" if all(t3_checks.values()) else "FAIL",
        "checks": t3_checks,
        "thresholds": {
            "settle_max_duration_s": 2.0,
            "settle_speed_threshold_m_s": 1e-3,
            "push_velocity_m_s": push_vel,
            "stop_speed_threshold_m_s": 0.01,
            "max_sim_duration_s": 3.0,
            "mu_eff_range": [0.05, 2.0],
        },
        "metrics": {
            "settle_steps": settle_steps,
            "settled_before_push": settled,
            "settle_speed_m_s": settle_speed,
            "push_vel_m_s": push_vel,
            "stop_time_s": _num(stop_time_s) if stop_time_s is not None else None,
            "slide_distance_m": _num(slide_distance),
            "final_linear_speed_m_s": _num(final_speed_t3),
            "mu_eff": _num(mu_eff),
            "mu_eff_formula": "v0^2 / (2 * g * dist)",
            "finite": finite_t3,
            "diverged": diverged_t3,
        },
    }

    # ---- T4_two_box_stack ----
    xml_t4 = build_scene_xml(mjcf_path, mode="dynamic_prop", duplicate_asset=True)
    model4 = mujoco.MjModel.from_xml_string(xml_t4)
    data4 = _new_data(model4)
    info4 = _collect_asset_instance_info(model4)
    free_lower = info4["primary_free"]
    if not info4["instance2_free"]:
        raise ValueError("failed to identify second stacked asset instance")
    free_upper = info4["instance2_free"][0]
    geom_lower = info4["instance1_geoms"]
    geom_upper = info4["instance2_geoms"]
    if not geom_lower or not geom_upper:
        raise ValueError("failed to identify stacked instance geoms")

    # Reference AABBs at qpos0
    data4.qpos[:] = model4.qpos0[:]
    _forward(model4, data4)
    lo_l0, hi_l0 = _aabb_for_geoms(model4, data4, geom_lower)
    lo_u0, hi_u0 = _aabb_for_geoms(model4, data4, geom_upper)
    height = float(max(hi_l0[2] - lo_l0[2], hi_u0[2] - lo_u0[2]))
    lower_target_bottom = ground_z + 0.002
    upper_target_bottom = lower_target_bottom + height + 0.002

    def _place(data_obj, free_obj, lo_ref, hi_ref, target_bottom, target_xy):
        center_xy = 0.5 * (lo_ref[:2] + hi_ref[:2])
        delta = np.array(
            [
                target_xy[0] - center_xy[0],
                target_xy[1] - center_xy[1],
                target_bottom - lo_ref[2],
            ]
        )
        q = free_obj["qposadr"]
        data_obj.qpos[q : q + 3] = model4.qpos0[q : q + 3] + delta

    _place(data4, free_lower, lo_l0, hi_l0, lower_target_bottom, (0.0, 0.0))
    _place(data4, free_upper, lo_u0, hi_u0, upper_target_bottom, (0.0, 0.0))
    _forward(model4, data4)
    init_lo_l, init_hi_l = _aabb_for_geoms(model4, data4, geom_lower)
    init_lo_u, init_hi_u = _aabb_for_geoms(model4, data4, geom_upper)
    init_upper_xy = data4.xpos[free_upper["bodyid"]][:2].copy()
    init_lower_xy = data4.xpos[free_lower["bodyid"]][:2].copy()

    steps_t4 = int(round(3.0 / DT))
    finite_t4 = True
    diverged_t4 = False
    xy_ref_upper = data4.xpos[free_upper["bodyid"]][:2].copy()
    max_upper_xy_drift = 0.0
    upper_z_samples: list[float] = []
    max_upper_ang = 0.0
    for step in range(steps_t4):
        _step(model4, data4)
        if not _state_ok(data4):
            finite_t4 = False
            diverged_t4 = True
            break
        if _state_diverged(data4):
            diverged_t4 = True
            break
        if step + 1 >= index_2s:
            upos = data4.xpos[free_upper["bodyid"]]
            max_upper_xy_drift = max(
                max_upper_xy_drift, float(np.linalg.norm(upos[:2] - xy_ref_upper))
            )
            upper_z_samples.append(float(upos[2]))
            ang = float(np.linalg.norm(data4.qvel[free_upper["dofadr"] + 3 : free_upper["dofadr"] + 6]))
            max_upper_ang = max(max_upper_ang, ang)
    if finite_t4 and not diverged_t4:
        lo_l, hi_l = _aabb_for_geoms(model4, data4, geom_lower)
        lo_u, hi_u = _aabb_for_geoms(model4, data4, geom_upper)
        lower_bottom = _num(lo_l[2])
        lower_top = _num(hi_l[2])
        upper_bottom = _num(lo_u[2])
        upper_top = _num(hi_u[2])
        gap = (upper_bottom - lower_top) if (upper_bottom is not None and lower_top is not None) else None
        penetration = max(0.0, -gap) if gap is not None else None
        upper_final_speed = float(np.linalg.norm(data4.qvel[free_upper["dofadr"] : free_upper["dofadr"] + 3]))
        upper_final_ang = float(np.linalg.norm(data4.qvel[free_upper["dofadr"] + 3 : free_upper["dofadr"] + 6]))
        upper_xy_disp = float(np.linalg.norm(data4.xpos[free_upper["bodyid"]][:2] - init_upper_xy))
        lower_xy_disp = float(np.linalg.norm(data4.xpos[free_lower["bodyid"]][:2] - init_lower_xy))
    else:
        lower_bottom = lower_top = upper_bottom = upper_top = gap = penetration = None
        upper_final_speed = upper_final_ang = upper_xy_disp = lower_xy_disp = None
    z_jitter_t4 = (max(upper_z_samples) - min(upper_z_samples)) if upper_z_samples else None
    t4_checks = {
        "finite": finite_t4,
        "not_diverged": not diverged_t4,
        "no_gross_interpenetration_gt_1cm": penetration is not None and penetration <= 0.01,
        "upper_rests_on_lower": gap is not None and -0.01 <= gap <= 0.02,
        "lower_on_ground": lower_bottom is not None and abs(lower_bottom - ground_z) <= 0.02,
        "upper_xy_drift_last_1s_lt_5mm": _num(max_upper_xy_drift) is not None and max_upper_xy_drift < 0.005,
        "upper_z_jitter_last_1s_lt_2mm": z_jitter_t4 is not None and z_jitter_t4 < 0.002,
        "upper_angular_speed_last_1s_lt_0p1": max_upper_ang < 0.1,
        "upper_not_blown_away": upper_xy_disp is not None and upper_xy_disp < 0.05,
        "lower_not_blown_away": lower_xy_disp is not None and lower_xy_disp < 0.05,
        "upper_final_speed_lt_0p05": upper_final_speed is not None and upper_final_speed < 0.05,
        "upper_final_angular_speed_lt_0p1": upper_final_ang is not None and upper_final_ang < 0.1,
    }
    t4 = {
        "status": "PASS" if all(t4_checks.values()) else "FAIL",
        "checks": t4_checks,
        "thresholds": {
            "duration_s": 3.0,
            "measure_window_last_1s": True,
            "instance_gap_m": 0.002,
            "max_interpenetration_m": 0.01,
            "rest_gap_band_m": [-0.01, 0.02],
            "max_upper_xy_drift_last_1s_m": 0.005,
            "max_upper_z_jitter_last_1s_m": 0.002,
            "max_upper_angular_speed_last_1s_rad_s": 0.1,
            "max_xy_displacement_m": 0.05,
            "final_linear_speed_m_s": 0.05,
            "final_angular_speed_rad_s": 0.1,
        },
        "metrics": {
            "steps": steps_t4,
            "dt_s": DT,
            "instance_height_m": _num(height),
            "initial_lower_bottom_z_m": _num(init_lo_l[2]),
            "initial_upper_bottom_z_m": _num(init_lo_u[2]),
            "lower_final_bottom_z_m": lower_bottom,
            "lower_final_top_z_m": lower_top,
            "upper_final_bottom_z_m": upper_bottom,
            "upper_final_top_z_m": upper_top,
            "rest_gap_m": _num(gap),
            "interpenetration_m": _num(penetration),
            "upper_xy_drift_last_1s_m": _num(max_upper_xy_drift),
            "upper_z_jitter_last_1s_m": _num(z_jitter_t4),
            "upper_max_angular_speed_last_1s_rad_s": _num(max_upper_ang),
            "upper_xy_displacement_m": _num(upper_xy_disp),
            "lower_xy_displacement_m": _num(lower_xy_disp),
            "upper_final_linear_speed_m_s": _num(upper_final_speed),
            "upper_final_angular_speed_rad_s": _num(upper_final_ang),
            "finite": finite_t4,
            "diverged": diverged_t4,
        },
    }

    return {
        "asset_aabb_min_m": [float(v) for v in lo0],
        "asset_aabb_max_m": [float(v) for v in hi0],
        "tests": {
            "T1_rest_3s": t1,
            "T2_drop_impact": t2,
            "T3_lateral_push": t3,
            "T4_two_box_stack": t4,
        },
    }


def run_gate(args) -> dict:
    mjcf_path = Path(args.mjcf)
    if args.mode == "static_support":
        result = _static_support_tests(
            mjcf_path,
            top_load_kg=float(args.top_load_kg),
            support_z_override=args.support_z,
        )
    else:
        result = _dynamic_prop_tests(
            mjcf_path,
            drop_height=float(args.drop_height),
            push_vel=float(args.push_vel),
        )
    tests = result["tests"]
    overall = "PASS" if all(t["status"] == "PASS" for t in tests.values()) else "FAIL"
    report = {
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL_NAME,
        "mjcf_file": mjcf_path.name,
        "mode": args.mode,
        "dt_s": DT,
        "mujoco_version": mujoco.__version__,
        "parameters": {
            "top_load_kg": float(args.top_load_kg),
            "drop_height_m": float(args.drop_height),
            "push_vel_m_s": float(args.push_vel),
            "support_z_m": args.support_z,
        },
        "asset_aabb_min_m": result.get("asset_aabb_min_m"),
        "asset_aabb_max_m": result.get("asset_aabb_max_m"),
        "tests": tests,
        "overall_status": overall,
        "isaac_native_physx": "NOT_RUN",
        "notes": [
            "本脚本只运行 MuJoCo CPU 物理体检；未在 Isaac Sim 中运行原生 PhysX。",
            "Isaac 原生 PhysX 状态必须如实保留为 NOT_RUN，严禁标为 PASS。",
            "原始 MJCF 文件未修改，所有测试场景仅在内存中组装。",
        ],
    }
    if args.mode == "static_support" and result.get("support_z_m") is not None:
        report["support_z_m"] = result["support_z_m"]
    return _sanitize(report)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run deterministic MuJoCo physics gate (500 Hz) for a Real-to-Sim asset MJCF."
    )
    parser.add_argument("--mjcf", required=True, help="Path to the asset MJCF (.xml) file")
    parser.add_argument(
        "--mode",
        required=True,
        choices=["static_support", "dynamic_prop"],
        help="Physics gate mode",
    )
    parser.add_argument("--version-dir", type=Path, help="Bind standalone inputs before/after physics run")
    parser.add_argument("--output", "--out", required=True, help="Path to write physics_selfcheck.json")
    parser.add_argument("--top-load-kg", type=float, default=2.2, help="Static support test box mass in kg")
    parser.add_argument("--drop-height", type=float, default=0.15, help="Dynamic drop height in m")
    parser.add_argument("--push-vel", type=float, default=0.65, help="Lateral push initial velocity in m/s")
    parser.add_argument(
        "--support-z",
        type=float,
        default=None,
        help="Optional support surface top z in m; defaults to model geom AABB top",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    mjcf_path = Path(args.mjcf)
    if not mjcf_path.exists() or not mjcf_path.is_file():
        print(f"ERROR: --mjcf file not found: {args.mjcf}", file=sys.stderr)
        return 2
    if args.top_load_kg <= 0:
        print("ERROR: --top-load-kg must be positive", file=sys.stderr)
        return 2
    if args.drop_height < 0:
        print("ERROR: --drop-height must be non-negative", file=sys.stderr)
        return 2
    if args.push_vel <= 0:
        print("ERROR: --push-vel must be positive", file=sys.stderr)
        return 2
    try:
        before = snapshot(args.version_dir) if args.version_dir else None
        if before is not None and mjcf_path.resolve().relative_to(args.version_dir.resolve()).as_posix() not in before:
            raise ValueError("MJCF entry is not within bound models tree")
        report = run_gate(args)
        if before is not None:
            if before != snapshot(args.version_dir):
                raise ValueError("model inputs changed during run")
            report["input_binding"] = {"engine": "mujoco", "model_sha256": before}
    except Exception as exc:
        print(f"ERROR: physics gate failed to run: {exc}", file=sys.stderr)
        return 2
    text = json.dumps(report, ensure_ascii=False, indent=2)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if report["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
