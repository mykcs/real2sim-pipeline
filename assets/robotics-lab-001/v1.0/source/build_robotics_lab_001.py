#!/usr/bin/env python3
"""Parametric CAD builder for robotics-lab-001 (v0.1, S1 draft).

Anchored on user-provided 1.00 m x 1.00 m speckled black rubber floor tiles (3x3 grid).
Exports OpenUSD (.usda + procedural PNG textures), MuJoCo (.xml + STLs), GLB, and 4 studio renders.
Adapted mechanically to the local scripts/r2s_kit/exporters.py primitive signatures.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

VER_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[4]
for _p in (REPO_ROOT / "scripts", REPO_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from r2s_kit.contract import (  # noqa: E402
    CollisionPrim,
    MaterialDef,
    MeshPart,
    PhysicsMaterialDef,
    RigidBodyDef,
)
from r2s_kit.exporters import (  # noqa: E402
    export_glb,
    export_mujoco,
    export_usda,
    generate_matte_png,
    make_box,
    make_cylinder,
    make_rounded_rect_prism,
    render_mujoco_studio,
    write_png_rgb,
)


def _ks_val(spec: dict, name: str, default: float) -> float:
    for item in spec["dimensions"]["key_surfaces"]:
        if item["name"] == name:
            return float(item["value_m"])
    return default


def _make_microcement_png(path: Path, size: int = 512) -> bytes:
    """Procedural dark grey Venetian-plaster / microcement wall texture."""
    rng = np.random.default_rng(42)
    coarse = rng.normal(0.0, 1.0, (16, 16))
    mid = rng.normal(0.0, 1.0, (64, 64))
    fine = rng.normal(0.0, 1.0, (size, size))

    def _upsample(grid: np.ndarray, out_n: int) -> np.ndarray:
        n = grid.shape[0]
        coords = np.linspace(0, n - 1, out_n)
        i0 = np.floor(coords).astype(int)
        i1 = np.clip(i0 + 1, 0, n - 1)
        f = coords - i0
        tmp = grid[i0, :] * (1.0 - f[:, None]) + grid[i1, :] * f[:, None]
        return tmp[:, i0] * (1.0 - f[None, :]) + tmp[:, i1] * f[None, :]

    field = 14.0 * _upsample(coarse, size) + 7.5 * _upsample(mid, size) + 2.5 * fine
    base = np.zeros((size, size, 3), dtype=np.float32)
    base[..., 0] = 112.0 + field
    base[..., 1] = 114.0 + field
    base[..., 2] = 117.0 + field * 1.02
    rgb = np.clip(base, 62, 168).astype(np.uint8)
    write_png_rgb(path, rgb)
    return path.read_bytes()


def _make_speckled_rubber_png(path: Path, size: int = 512) -> bytes:
    """Procedural dark EPDM gym rubber mat texture with fine light speckles."""
    rng = np.random.default_rng(108)
    rgb = np.empty((size, size, 3), dtype=np.uint8)
    noise = rng.integers(-4, 5, size=(size, size), dtype=np.int16)
    rgb[..., 0] = np.clip(34 + noise, 24, 48).astype(np.uint8)
    rgb[..., 1] = np.clip(36 + noise, 26, 50).astype(np.uint8)
    rgb[..., 2] = np.clip(38 + noise, 28, 52).astype(np.uint8)
    mask = rng.random((size, size)) < 0.018
    speck = rng.integers(155, 225, size=(size, size), dtype=np.uint8)
    for c in range(3):
        rgb[..., c] = np.where(mask, speck, rgb[..., c])
    write_png_rgb(path, rgb)
    return path.read_bytes()


def _add_u_contour_strip(
    visuals: List[MeshPart],
    prefix: str,
    half_w: float,
    y_front: float,
    y_back: float,
    radius: float,
    thickness: float,
    height: float,
    z_center: float,
    material: str,
    body: str = "lab_base",
    n_arc: int = 10,
) -> None:
    """Emit a continuous U-shaped strip (left straight + BL arc + back straight + BR arc + right straight)."""
    cx_bl = -half_w + radius
    cx_br = half_w - radius
    cy_arc = y_back - radius
    side_len = max(0.05, cy_arc - y_front)
    back_len = max(0.05, cx_br - cx_bl)
    r_mid = radius + 0.5 * thickness

    visuals.append(
        make_box(
            f"{prefix}_left", body, material,
            thickness, side_len, height,
            -half_w - 0.5 * thickness, 0.5 * (y_front + cy_arc), z_center,
        )
    )
    visuals.append(
        make_box(
            f"{prefix}_right", body, material,
            thickness, side_len, height,
            half_w + 0.5 * thickness, 0.5 * (y_front + cy_arc), z_center,
        )
    )
    visuals.append(
        make_box(
            f"{prefix}_back", body, material,
            back_len, thickness, height,
            0.0, y_back + 0.5 * thickness, z_center,
        )
    )

    # Back-left quarter arc: pi -> pi/2
    for i in range(n_arc):
        a0 = math.pi - (math.pi * 0.5) * (i / n_arc)
        a1 = math.pi - (math.pi * 0.5) * ((i + 1) / n_arc)
        phi = 0.5 * (a0 + a1)
        seg_len = 2.0 * r_mid * math.sin(abs(a1 - a0) * 0.5) + 0.014
        x = cx_bl + r_mid * math.cos(phi)
        y = cy_arc + r_mid * math.sin(phi)
        visuals.append(
            make_box(
                f"{prefix}_bl_{i}", body, material,
                seg_len, thickness, height,
                x, y, z_center,
                rz=phi - math.pi * 0.5,
            )
        )

    # Back-right quarter arc: pi/2 -> 0
    for i in range(n_arc):
        a0 = math.pi * 0.5 - (math.pi * 0.5) * (i / n_arc)
        a1 = math.pi * 0.5 - (math.pi * 0.5) * ((i + 1) / n_arc)
        phi = 0.5 * (a0 + a1)
        seg_len = 2.0 * r_mid * math.sin(abs(a1 - a0) * 0.5) + 0.014
        x = cx_br + r_mid * math.cos(phi)
        y = cy_arc + r_mid * math.sin(phi)
        visuals.append(
            make_box(
                f"{prefix}_br_{i}", body, material,
                seg_len, thickness, height,
                x, y, z_center,
                rz=phi - math.pi * 0.5,
            )
        )


def _add_u_slab(
    visuals: List[MeshPart],
    prefix: str,
    half_w: float,
    y_front: float,
    y_back: float,
    radius: float,
    z_center: float,
    thickness: float,
    material: str,
    body: str = "lab_base",
) -> None:
    """Emit an exact U-shaped flat slab (floor or ceiling) matching the curved wall contour."""
    cx_bl = -half_w + radius
    cx_br = half_w - radius
    cy_arc = y_back - radius

    visuals.append(
        make_box(
            f"{prefix}_front_rect", body, material,
            2.0 * half_w, cy_arc - y_front, thickness,
            0.0, 0.5 * (y_front + cy_arc), z_center,
        )
    )
    visuals.append(
        make_box(
            f"{prefix}_back_rect", body, material,
            cx_br - cx_bl, radius, thickness,
            0.0, cy_arc + 0.5 * radius, z_center,
        )
    )
    visuals.append(
        make_cylinder(
            f"{prefix}_bl_disk", body, material,
            radius=radius, height=thickness,
            cx=cx_bl, cy=cy_arc, cz=z_center,
            axis="Z", segments=48,
        )
    )
    visuals.append(
        make_cylinder(
            f"{prefix}_br_disk", body, material,
            radius=radius, height=thickness,
            cx=cx_br, cy=cy_arc, cz=z_center,
            axis="Z", segments=48,
        )
    )


def main() -> None:
    spec_path = VER_DIR / "source" / "spec.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    # Core parametric dimensions (driven directly by spec.json for S2 linked updates)
    w_in = _ks_val(spec, "interior_clear_width_x", 3.86)
    d_in = _ks_val(spec, "interior_clear_depth_y", 4.85)
    h_ceil = _ks_val(spec, "interior_ceiling_height_z", 2.70)
    tile_sz = _ks_val(spec, "rubber_tile_edge_length", 1.00)
    mat_w = _ks_val(spec, "rubber_mat_zone_width_x", 3.00)
    mat_d = _ks_val(spec, "rubber_mat_zone_depth_y", 4.00)
    mat_t = _ks_val(spec, "rubber_mat_thickness", 0.020)
    nx = max(1, round(mat_w / tile_sz))
    ny = max(1, round(mat_d / tile_sz))

    subfloor_t = 0.005
    mat_top_z = subfloor_t + mat_t
    wall_t = 0.15
    ceil_t = 0.10
    half_w = 0.5 * w_in
    y_front = -0.5 * ny * tile_sz - 0.15
    y_back = y_front + d_in
    r_corner = min(1.05, half_w * 0.55)
    cx_bl, cx_br, cy_arc = -half_w + r_corner, half_w - r_corner, y_back - r_corner

    usd_dir = VER_DIR / "models" / "usd"
    tex_dir = usd_dir / "textures"
    mj_dir = VER_DIR / "models" / "mujoco"
    glb_dir = VER_DIR / "models" / "glb"
    renders_dir = VER_DIR / "renders"
    for d in (usd_dir, tex_dir, mj_dir, glb_dir, renders_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Procedural textures (<=512px PNG only, zero EXR)
    wall_png = _make_microcement_png(tex_dir / "microcement_wall.png", 512)
    rubber_png = _make_speckled_rubber_png(tex_dir / "rubber_mat_speckled.png", 512)
    grey_png = generate_matte_png(tex_dir / "grey_floor_matte.png", (118, 121, 124), size=256)

    png_by_mat: Dict[str, bytes] = {
        "MatWallMicrocement": wall_png,
        "MatRubberMat": rubber_png,
        "MatGreyFloor": grey_png,
    }

    materials: List[MaterialDef] = [
        MaterialDef("MatWallMicrocement", (0.44, 0.45, 0.46), 0.78, 0.0, "textures/microcement_wall.png"),
        MaterialDef("MatRubberMat", (0.14, 0.15, 0.16), 0.85, 0.0, "textures/rubber_mat_speckled.png"),
        MaterialDef("MatGreyFloor", (0.46, 0.47, 0.49), 0.62, 0.0, "textures/grey_floor_matte.png"),
        MaterialDef("MatCeilingWhite", (0.97, 0.97, 0.96), 0.55, 0.0),
        MaterialDef("MatLedStrip", (0.99, 0.99, 0.98), 0.15, 0.0),
        MaterialDef("MatBlackTrim", (0.08, 0.08, 0.09), 0.32, 0.1),
        MaterialDef("MatWhiteTrim", (0.88, 0.88, 0.87), 0.45, 0.0),
        MaterialDef("MatTapeOrange", (0.86, 0.28, 0.14), 0.55, 0.0),
        MaterialDef("MatTapeBlue", (0.22, 0.44, 0.78), 0.55, 0.0),
        MaterialDef("MatCardboard", (0.66, 0.52, 0.34), 0.82, 0.0),
        MaterialDef("MatExtinguisherRed", (0.76, 0.12, 0.11), 0.30, 0.2),
        MaterialDef("MatChairMesh", (0.14, 0.15, 0.16), 0.72, 0.05),
        MaterialDef("MatGreenCloth", (0.12, 0.76, 0.24), 0.85, 0.0),
        MaterialDef("MatDarkWood", (0.22, 0.17, 0.13), 0.55, 0.0),
        MaterialDef("MatStorageWhite", (0.87, 0.87, 0.85), 0.48, 0.0),
        MaterialDef("MatStorageBlue", (0.36, 0.42, 0.56), 0.75, 0.0),
    ]

    physics_materials: List[PhysicsMaterialDef] = [
        PhysicsMaterialDef("RubberMatPhysicsMaterial", 0.85, 0.75, 0.05),
        PhysicsMaterialDef("WallStructurePhysicsMaterial", 0.60, 0.50, 0.05),
    ]

    visuals: List[MeshPart] = []
    collisions: List[CollisionPrim] = []
    body = "lab_base"

    # 1. Subfloor & Ceiling U-slabs
    _add_u_slab(
        visuals, "subfloor", half_w + wall_t, y_front, y_back + wall_t,
        r_corner + wall_t, 0.5 * subfloor_t, subfloor_t, "MatGreyFloor", body,
    )
    _add_u_slab(
        visuals, "ceiling_slab", half_w + wall_t, y_front, y_back + wall_t,
        r_corner + wall_t, h_ceil + 0.5 * ceil_t, ceil_t, "MatCeilingWhite", body,
    )
    collisions.append(
        CollisionPrim(
            "col_subfloor", body, "box", (0.0, 0.5 * (y_front + y_back), 0.5 * subfloor_t),
            (half_w, 0.5 * d_in, 0.5 * subfloor_t),
            physics_material="WallStructurePhysicsMaterial",
        )
    )

    # 2. U-shaped curved microcement walls + baseboard + glossy black trim
    _add_u_contour_strip(
        visuals, "wall_main", half_w, y_front, y_back, r_corner,
        wall_t, h_ceil, 0.5 * h_ceil, "MatWallMicrocement", body, n_arc=24,
    )
    _add_u_contour_strip(
        visuals, "baseboard_white", half_w - 0.012, y_front, y_back - 0.012,
        r_corner - 0.012, 0.012, 0.09, subfloor_t + 0.045, "MatWhiteTrim", body, n_arc=24,
    )
    _add_u_contour_strip(
        visuals, "baseboard_black", half_w - 0.018, y_front, y_back - 0.018,
        r_corner - 0.018, 0.018, 0.032, subfloor_t + 0.106, "MatBlackTrim", body, n_arc=24,
    )

    # Wall collision primitives (straight boxes + smooth vertical cylinders along curved corners)
    side_len = cy_arc - y_front
    collisions.extend([
        CollisionPrim(
            "col_wall_left", body, "box", (-half_w - 0.5 * wall_t, 0.5 * (y_front + cy_arc), 0.5 * h_ceil),
            (0.5 * wall_t, 0.5 * side_len, 0.5 * h_ceil), physics_material="WallStructurePhysicsMaterial",
        ),
        CollisionPrim(
            "col_wall_right", body, "box", (half_w + 0.5 * wall_t, 0.5 * (y_front + cy_arc), 0.5 * h_ceil),
            (0.5 * wall_t, 0.5 * side_len, 0.5 * h_ceil), physics_material="WallStructurePhysicsMaterial",
        ),
        CollisionPrim(
            "col_wall_back", body, "box", (0.0, y_back + 0.5 * wall_t, 0.5 * h_ceil),
            (0.5 * (cx_br - cx_bl), 0.5 * wall_t, 0.5 * h_ceil), physics_material="WallStructurePhysicsMaterial",
        ),
    ])
    r_col = r_corner + 0.5 * wall_t
    for tag, cx_c, a_start, a_end in (("bl", cx_bl, math.pi, math.pi * 0.5), ("br", cx_br, math.pi * 0.5, 0.0)):
        for i in range(7):
            phi = a_start + (a_end - a_start) * ((i + 0.5) / 7.0)
            collisions.append(
                CollisionPrim(
                    f"col_wall_{tag}_{i}", body, "cylinder",
                    (cx_c + r_col * math.cos(phi), cy_arc + r_col * math.sin(phi), 0.5 * h_ceil),
                    (0.55 * wall_t, 0.5 * h_ceil), axis="Z",
                    physics_material="WallStructurePhysicsMaterial",
                )
            )

    # 3. Three concentric curved ceiling black channels + LED strips + central triangle panel
    for idx, offset in enumerate((0.22, 0.46, 0.70)):
        hw_o = half_w - offset
        yb_o = y_back - offset
        rc_o = max(0.25, r_corner - offset)
        _add_u_contour_strip(
            visuals, f"ceil_chan_{idx}", hw_o, y_front, yb_o, rc_o,
            0.095, 0.018, h_ceil - 0.009, "MatBlackTrim", body, n_arc=24,
        )
        _add_u_contour_strip(
            visuals, f"ceil_led_{idx}", hw_o - 0.024, y_front, yb_o - 0.024, max(0.22, rc_o - 0.024),
            0.046, 0.022, h_ceil - 0.011, "MatLedStrip", body, n_arc=24,
        )
    # Central ceiling triangular frame (3 sleek black bars)
    tri_pts = [(0.0, 0.65), (-0.75, -0.85), (0.75, -0.85)]
    for i in range(3):
        x0, y0 = tri_pts[i]
        x1, y1 = tri_pts[(i + 1) % 3]
        seg_l = math.hypot(x1 - x0, y1 - y0)
        visuals.append(
            make_box(
                f"ceil_tri_bar_{i}", body, "MatBlackTrim",
                seg_l, 0.032, 0.028,
                0.5 * (x0 + x1), 0.5 * (y0 + y1), h_ceil - 0.014,
                rz=math.atan2(y1 - y0, x1 - x0),
            )
        )

    # 4. 3x4 = 12 black rubber floor mats (1.00 m x 1.00 m each, 4 mm visual seam, single seamless collider)
    mat_center_y = 0.0
    mat_y0 = -0.5 * ny * tile_sz
    mat_x0 = -0.5 * nx * tile_sz
    for ix in range(nx):
        for iy in range(ny):
            tx = mat_x0 + (ix + 0.5) * tile_sz
            ty = mat_y0 + (iy + 0.5) * tile_sz
            visuals.append(
                make_box(
                    f"rubber_tile_{ix}_{iy}", body, "MatRubberMat",
                    tile_sz - 0.004, tile_sz - 0.004, mat_t,
                    tx, ty, subfloor_t + 0.5 * mat_t,
                )
            )
    collisions.append(
        CollisionPrim(
            "col_rubber_mat_grid", body, "box", (0.0, 0.0, subfloor_t + 0.5 * mat_t),
            (0.5 * nx * tile_sz, 0.5 * ny * tile_sz, 0.5 * mat_t),
            physics_material="RubberMatPhysicsMaterial",
        )
    )

    # Floor visual tape markers (orange center crack markers + blue back chevron arrows)
    for idx, (tx, ty, sx, sy, ang) in enumerate([
        (-0.02, 0.92, 0.04, 0.16, 0.32),
        (0.01, 0.36, 0.04, 0.24, -0.05),
        (-0.10, 0.06, 0.11, 0.04, 0.02),
        (0.11, 0.04, 0.11, 0.04, -0.04),
    ]):
        visuals.append(
            make_box(f"tape_orange_{idx}", body, "MatTapeOrange", sx, sy, 0.0015, tx, ty, mat_top_z + 0.0008, rz=ang)
        )
    for idx in range(4):
        bx = -0.28 + idx * 0.16
        by = 0.5 * ny * tile_sz + 0.14
        visuals.append(make_box(f"tape_blue_a_{idx}", body, "MatTapeBlue", 0.12, 0.03, 0.0015, bx, by + 0.04, subfloor_t + 0.001, rz=0.70))
        visuals.append(make_box(f"tape_blue_b_{idx}", body, "MatTapeBlue", 0.12, 0.03, 0.0015, bx, by - 0.04, subfloor_t + 0.001, rz=-0.70))

    # 6. Back dark rectangular table + 3 storage boxes (on back grey border)
    bt_x, bt_y, bt_w, bt_d, bt_h = -0.25, 2.34, 1.15, 0.44, 0.74
    visuals.append(make_box("back_table_top", body, "MatDarkWood", bt_w, bt_d, 0.025, bt_x, bt_y, subfloor_t + bt_h - 0.0125))
    for i, (dx, dy) in enumerate(((-0.52, -0.18), (0.52, -0.18), (-0.52, 0.18), (0.52, 0.18))):
        visuals.append(make_box(f"back_table_leg_{i}", body, "MatBlackTrim", 0.032, 0.032, bt_h - 0.025, bt_x + dx, bt_y + dy, subfloor_t + 0.5 * (bt_h - 0.025)))
    bt_z = subfloor_t + bt_h
    visuals.append(make_box("back_box_fabric_lo", body, "MatStorageBlue", 0.34, 0.28, 0.12, bt_x - 0.36, bt_y, bt_z + 0.06))
    visuals.append(make_box("back_box_fabric_hi", body, "MatStorageWhite", 0.34, 0.28, 0.13, bt_x - 0.36, bt_y, bt_z + 0.185))
    visuals.append(make_box("back_box_white", body, "MatStorageWhite", 0.24, 0.20, 0.11, bt_x, bt_y, bt_z + 0.055))
    visuals.append(make_box("back_box_cardboard", body, "MatCardboard", 0.30, 0.26, 0.24, bt_x + 0.35, bt_y, bt_z + 0.12))
    visuals.append(make_cylinder("back_cup_cream", body, "MatStorageWhite", 0.04, 0.22, bt_x + 0.02, bt_y + 0.06, bt_z + 0.11))
    collisions.append(CollisionPrim("col_back_table", body, "box", (bt_x, bt_y, subfloor_t + 0.5 * (bt_h + 0.25)), (0.5 * bt_w, 0.5 * bt_d, 0.5 * (bt_h + 0.25)), physics_material="WallStructurePhysicsMaterial"))

    # 7. Left-wall props: front tall box -> 2x GB 4351.1 MFZ/ABC4 extinguishers -> rear short box
    visuals.append(make_box("left_box_0", body, "MatCardboard", 0.34, 0.46, 0.40, -1.70, -0.10, subfloor_t + 0.20))
    collisions.append(CollisionPrim("col_left_box_0", body, "box", (-1.70, -0.10, subfloor_t + 0.20), (0.17, 0.23, 0.20), physics_material="WallStructurePhysicsMaterial"))
    for idx, (ex, ey) in enumerate(((-1.72, 0.38), (-1.69, 0.58))):
        visuals.append(make_cylinder(f"extinguisher_body_{idx}", body, "MatExtinguisherRed", 0.065, 0.396, ex, ey, subfloor_t + 0.198))
        visuals.append(make_cylinder(f"extinguisher_valve_{idx}", body, "MatBlackTrim", 0.022, 0.094, ex, ey, subfloor_t + 0.396 + 0.047))
        collisions.append(CollisionPrim(f"col_extinguisher_{idx}", body, "cylinder", (ex, ey, subfloor_t + 0.245), (0.068, 0.245), axis="Z", physics_material="WallStructurePhysicsMaterial"))
    visuals.append(make_box("left_box_1", body, "MatCardboard", 0.32, 0.30, 0.28, -1.69, 0.94, subfloor_t + 0.14))
    collisions.append(CollisionPrim("col_left_box_1", body, "box", (-1.69, 0.94, subfloor_t + 0.14), (0.16, 0.15, 0.14), physics_material="WallStructurePhysicsMaterial"))

    # 8. Right-back black mesh office chair with draped green cloth (5-star caster base, armrests, facing room center)
    ch_x, ch_y = 1.34, 1.05
    chair_rz = -0.60

    def _chair_local_to_world(lx: float, ly: float) -> Tuple[float, float]:
        return (
            ch_x + lx * math.cos(chair_rz) - ly * math.sin(chair_rz),
            ch_y + lx * math.sin(chair_rz) + ly * math.cos(chair_rz),
        )

    # 5-star spoked caster base
    visuals.append(make_cylinder("chair_base_hub", body, "MatBlackTrim", 0.045, 0.06, ch_x, ch_y, mat_top_z + 0.065))
    for i in range(5):
        ang = math.radians(72.0 * i)
        leg_x = ch_x + 0.5 * 0.27 * math.cos(ang)
        leg_y = ch_y + 0.5 * 0.27 * math.sin(ang)
        visuals.append(make_box(f"chair_base_leg_{i}", body, "MatBlackTrim", 0.27, 0.032, 0.025, leg_x, leg_y, mat_top_z + 0.055, rz=ang))
        cx_w = ch_x + 0.26 * math.cos(ang)
        cy_w = ch_y + 0.26 * math.sin(ang)
        visuals.append(make_cylinder(f"chair_caster_{i}", body, "MatBlackTrim", 0.022, 0.042, cx_w, cy_w, mat_top_z + 0.021, axis="Y"))
    # Gas-lift stem
    visuals.append(make_cylinder("chair_stem", body, "MatBlackTrim", 0.026, 0.34, ch_x, ch_y, mat_top_z + 0.25))
    # Seat pan
    visuals.append(make_box("chair_seat", body, "MatChairMesh", 0.48, 0.46, 0.055, ch_x, ch_y, mat_top_z + 0.45, rz=chair_rz))
    # Backrest placed cleanly behind the seat (local +Y = back direction)
    bx, by = _chair_local_to_world(0.0, 0.21)
    visuals.append(make_box("chair_back", body, "MatChairMesh", 0.45, 0.045, 0.48, bx, by, mat_top_z + 0.72, rz=chair_rz))
    # Rear spine bracket connecting seat to backrest
    sx_b, sy_b = _chair_local_to_world(0.0, 0.185)
    visuals.append(make_box("chair_back_spine", body, "MatBlackTrim", 0.09, 0.05, 0.16, sx_b, sy_b, mat_top_z + 0.42, rz=chair_rz))
    # Two T-armrests (vertical posts + top pads)
    for side, lx in (("left", -0.24), ("right", 0.24)):
        ax, ay = _chair_local_to_world(lx, 0.02)
        visuals.append(make_box(f"chair_arm_post_{side}", body, "MatBlackTrim", 0.03, 0.04, 0.21, ax, ay, mat_top_z + 0.56, rz=chair_rz))
        visuals.append(make_box(f"chair_arm_pad_{side}", body, "MatChairMesh", 0.06, 0.26, 0.025, ax, ay, mat_top_z + 0.67, rz=chair_rz))
    # Sleeker draped green cloth: thin seat layer + front folded overhang
    visuals.append(make_box("chair_green_cloth", body, "MatGreenCloth", 0.46, 0.44, 0.022, ch_x, ch_y, mat_top_z + 0.49, rz=chair_rz - 0.08))
    fx, fy = _chair_local_to_world(0.0, -0.23)
    visuals.append(make_box("chair_green_cloth_front", body, "MatGreenCloth", 0.42, 0.022, 0.16, fx, fy, mat_top_z + 0.42, rz=chair_rz - 0.05))
    collisions.append(CollisionPrim("col_office_chair", body, "cylinder", (ch_x, ch_y, mat_top_z + 0.49), (0.31, 0.49), axis="Z", physics_material="WallStructurePhysicsMaterial"))

    for idx, (by, mat_name) in enumerate(((0.20, "MatStorageWhite"), (-0.26, "MatStorageWhite"), (-0.72, "MatCardboard"))):
        visuals.append(make_box(f"right_bin_{idx}", body, mat_name, 0.32, 0.36, 0.24, 1.70, by, subfloor_t + 0.12))
        collisions.append(CollisionPrim(f"col_right_bin_{idx}", body, "box", (1.70, by, subfloor_t + 0.12), (0.16, 0.18, 0.12), physics_material="WallStructurePhysicsMaterial"))

    # 86-type dark grey wall outlet reference plates (GB 2099, center ~0.34 m above subfloor; visual only)
    visuals.extend([
        make_box("outlet_left_front", body, "MatBlackTrim", 0.012, 0.172, 0.086, -half_w + 0.006, -1.15, subfloor_t + 0.34),
        make_box("outlet_back_3gang", body, "MatBlackTrim", 0.258, 0.012, 0.086, 0.0, y_back - 0.006, subfloor_t + 0.34),
        make_box("outlet_right_chair", body, "MatBlackTrim", 0.012, 0.172, 0.086, half_w - 0.006, 0.95, subfloor_t + 0.34),
        make_box("outlet_right_bins", body, "MatBlackTrim", 0.012, 0.172, 0.086, half_w - 0.006, 0.10, subfloor_t + 0.34),
    ])

    bodies = [
        RigidBodyDef(
            name=body,
            origin=(0.0, 0.0, 0.0),
            mass_kg=float(spec["mass_inertia"]["mass_kg"]["value"]),
            com_local=(0.0, 0.0, 0.85),
            diag_inertia=tuple(float(v) for v in spec["mass_inertia"]["inertia_kg_m2"]["value"]),
            parent=None,
        )
    ]

    # Export USD, MuJoCo, GLB
    usd_path = usd_dir / "robotics_lab_001.usda"
    export_usda(
        out_path=usd_path,
        root_name="RoboticsLab001",
        visuals=visuals,
        collisions=collisions,
        materials=materials,
        physics_materials=physics_materials,
        articulated=False,
        bodies=bodies,
        joints=[],
        asset_mode="static_support",
    )
    xml_path = export_mujoco(
        mj_dir=mj_dir,
        model_name="robotics_lab_001",
        visuals=visuals,
        collisions=collisions,
        materials=materials,
        bodies=bodies,
        joints=[],
        sliding_mu=float(spec["friction"]["sliding_mu"]["value"]),
        articulated=False,
        physics_materials=physics_materials,
        asset_mode="static_support",
    )
    glb_path = glb_dir / "robotics_lab_001.glb"
    export_glb(
        out_path=glb_path,
        visuals=visuals,
        materials=materials,
        png_by_mat=png_by_mat,
    )

    # Render 4 studio preview views from open front (-Y) and below ceiling (Z < 2.70 m)
    cameras: Dict[str, Tuple[List[float], List[float], float]] = {
        "view_front_entrance": ([0.0, -4.35, 1.48], [0.0, 0.55, 1.15], 60.0),
        "view_left_three_quarter": ([-1.75, -3.35, 1.75], [0.35, 0.65, 0.90], 60.0),
        "view_right_three_quarter": ([1.75, -3.35, 1.75], [-0.35, 0.65, 0.90], 60.0),
        "view_floor_grid_high": ([0.0, -3.55, 2.38], [0.0, 0.25, 0.10], 66.0),
    }
    rendered = render_mujoco_studio(xml_path, renders_dir, cameras, width=1280, height=720)
    print(f"[OK] Exported USD={usd_path}, MJCF={xml_path}, GLB={glb_path}")
    print(f"[OK] Rendered {len(rendered)} studio previews: {[str(p) for p in rendered]}")


if __name__ == "__main__":
    main()
