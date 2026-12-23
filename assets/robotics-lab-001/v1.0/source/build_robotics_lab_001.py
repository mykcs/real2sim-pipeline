#!/usr/bin/env python3
"""Parametric CAD builder for robotics-lab-001 @ v1.0 (relative lighting calibration).

Single consolidated v1.0 architectural shell: omits the baked-in 3x4 black rubber floor
tiles and mat-resting office chair so the reserved 3.00 m x 4.00 m center bay is clear for
World-layer composition of 12 x floor-mat-001 (1.00 m x 1.00 m) plus white-crank-desk-001.
Retains the grey subfloor, 24-segment U-shaped curved microcement walls, 4 concentric ceiling
LED rings centered in black channels, solid glowing triangular ceiling lightbox, interior
ceiling fill lights, and all grey-border props. Exports OpenUSD (.usda + PNG textures),
MuJoCo (.xml + STLs), GLB, and 4 studio renders into this candidate version directory.
"""

from __future__ import annotations

import json
import math
import re
import struct
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

import os

VER_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[4]
_REPO_TOP = VER_DIR.parents[4]
_R2S_CANDIDATES = [
    Path(os.environ["R2S_PIPELINE_ROOT"]) if os.environ.get("R2S_PIPELINE_ROOT") else None,
    _REPO_TOP / "real2sim-pipeline",
    REPO_ROOT,
]
for _p in reversed([*([c / "scripts" for c in _R2S_CANDIDATES if c is not None]), REPO_ROOT / "scripts"]):
    if _p.is_dir() and str(_p) not in sys.path:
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


def _make_triangular_prism(
    name: str,
    body: str,
    material: str,
    tri_pts: List[Tuple[float, float]],
    z_bottom: float,
    z_top: float,
) -> MeshPart:
    """Build a flat-shaded solid triangular prism (CCW outward faces)."""
    verts: List[Tuple[float, float, float]] = []
    norms: List[Tuple[float, float, float]] = []
    uvs: List[Tuple[float, float]] = []
    indices: List[int] = []

    def add_face(points: List[Tuple[float, float, float]], normal: Tuple[float, float, float], face_uvs: List[Tuple[float, float]]) -> None:
        base = len(verts)
        for pt, uv in zip(points, face_uvs):
            verts.append(pt)
            norms.append(normal)
            uvs.append(uv)
        indices.extend([base, base + 1, base + 2])

    top = [(x, y, z_top) for x, y in tri_pts]
    bot = [(x, y, z_bottom) for x, y in tri_pts]
    add_face([top[0], top[1], top[2]], (0.0, 0.0, 1.0), [(0.5, 1.0), (0.0, 0.0), (1.0, 0.0)])
    add_face([bot[0], bot[2], bot[1]], (0.0, 0.0, -1.0), [(0.5, 1.0), (1.0, 0.0), (0.0, 0.0)])
    for i in range(3):
        j = (i + 1) % 3
        a, b = bot[i], bot[j]
        t_b, t_a = top[j], top[i]
        dx = tri_pts[j][0] - tri_pts[i][0]
        dy = tri_pts[j][1] - tri_pts[i][1]
        n_len = math.hypot(dx, dy) or 1.0
        n = (dy / n_len, -dx / n_len, 0.0)
        add_face([a, b, t_b], n, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)])
        add_face([a, t_b, t_a], n, [(0.0, 0.0), (1.0, 1.0), (0.0, 1.0)])

    return MeshPart(
        name=name,
        body=body,
        material=material,
        positions=np.asarray(verts, dtype=np.float32),
        normals=np.asarray(norms, dtype=np.float32),
        uvs=np.asarray(uvs, dtype=np.float32),
        indices=np.asarray(indices, dtype=np.uint32),
    )


def _postprocess_usd(usd_path: Path, root_name: str = "RoboticsLab001") -> None:
    """Author MatLedStrip emission and 4 UsdLux.RectLight lights deterministically.

    Three lights point down; one upward-facing area light approximates bounce.
    """
    text = usd_path.read_text(encoding="utf-8")
    led_pat = re.compile(
        r'(def Material "MatLedStrip"\n\s*\{.*?def Shader "PreviewSurface"\n\s*\{.*?)(\n\s*token outputs:surface)',
        re.S,
    )
    new_text, n = led_pat.subn(
        r'\1\n                color3f inputs:emissiveColor = (0.8514, 0.8514, 0.8428)\2',
        text,
        count=1,
    )
    if n != 1:
        raise RuntimeError("MatLedStrip PreviewSurface block not found in USD")
    lights = """    def Scope "Lights"
    {
        def RectLight "TriPanelLight"
        {
            bool inputs:normalize = true
            float inputs:width = 1.1000
            float inputs:height = 1.1000
            color3f inputs:color = (0.9850, 1.0000, 0.9400)
            float inputs:intensity = 21000.0
            double3 xformOp:translate = (0.0000, -0.2800, 2.6600)
            uniform token[] xformOpOrder = ["xformOp:translate"]
        }
        def RectLight "BackArcLight"
        {
            bool inputs:normalize = true
            float inputs:width = 2.6000
            float inputs:height = 0.5000
            color3f inputs:color = (0.9850, 1.0000, 0.9400)
            float inputs:intensity = 20000.0
            double3 xformOp:translate = (0.0000, 1.5000, 2.6600)
            uniform token[] xformOpOrder = ["xformOp:translate"]
        }
        def RectLight "FrontBayLight"
        {
            bool inputs:normalize = true
            float inputs:width = 2.6000
            float inputs:height = 0.5000
            color3f inputs:color = (0.9850, 1.0000, 0.9400)
            float inputs:intensity = 16000.0
            double3 xformOp:translate = (0.0000, -1.3500, 2.6600)
            uniform token[] xformOpOrder = ["xformOp:translate"]
        }
        def RectLight "CeilingBounceLight"
        {
            bool inputs:normalize = true
            float inputs:width = 1.7000
            float inputs:height = 1.3000
            color3f inputs:color = (0.9850, 1.0000, 0.9400)
            float inputs:intensity = 6500.0
            double3 xformOp:translate = (0.0000, -0.1500, 0.2000)
            float xformOp:rotateX = 180
            uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateX"]
        }
    }
"""
    stripped = new_text.rstrip()
    if not stripped.endswith("\n}"):
        raise RuntimeError("Unexpected USD root closing brace layout")
    new_text = stripped[:-2] + "\n" + lights + "}\n"
    usd_path.write_text(new_text, encoding="utf-8")


def _postprocess_mujoco(xml_path: Path) -> None:
    """Add MatLedStrip emission and 5 soft directional interior fill lights to MJCF.

    MuJoCo 4.2 OpenGL ignores light intensity and emits no diffuse for downward spots on
    the ceiling, whereas castshadow=false directional lights give even, band-free fill.
    """
    text = xml_path.read_text(encoding="utf-8")
    text2, n = re.subn(
        r'(<material name="MatLedStrip"[^>]*?)\s*emission="[^"]*"([^>]*?)(/>)',
        r'\1 emission="0.49"\3',
        text,
        count=1,
    )
    if n != 1:
        text2, n = re.subn(
            r'(<material name="MatLedStrip"[^>]*?)(/>)',
            r'\1 emission="0.49"\2',
            text,
            count=1,
        )
    if n != 1:
        raise RuntimeError("MatLedStrip material line not found in MJCF")
    custom_names = "TopDown|WallLeft|WallRight|BackWallFill|CeilingBounce|TriPanelLight|BackArcLight|FrontBayLight"
    text2 = re.sub(rf'\s*<light name="(?:{custom_names})"[^>]*/>', "", text2)
    lights = (
        '    <light name="TopDown" pos="0 0.3 3.5" dir="0 0.15 -0.99" directional="true" intensity="1.0" diffuse="0.22307 0.22364 0.21238" ambient="0.06804 0.07028 0.07105" specular="0.01944 0.02008 0.0203" castshadow="false"/>\n'
        '    <light name="WallLeft" pos="3 -0.5 2.2" dir="-0.88 0.15 -0.45" directional="true" intensity="1.0" diffuse="0.34117 0.34156 0.32338" ambient="0.06804 0.07028 0.07105" specular="0.01944 0.02008 0.0203" castshadow="false"/>\n'
        '    <light name="WallRight" pos="-3 -0.5 2.2" dir="0.88 0.15 -0.45" directional="true" intensity="1.0" diffuse="0.34117 0.34156 0.32338" ambient="0.06804 0.07028 0.07105" specular="0.01944 0.02008 0.0203" castshadow="false"/>\n'
        '    <light name="BackWallFill" pos="0 -3 2.2" dir="0 0.88 -0.45" directional="true" intensity="1.0" diffuse="0.28868 0.29141 0.27679" ambient="0.06804 0.07028 0.07105" specular="0.01944 0.02008 0.0203" castshadow="false"/>\n'
        '    <light name="CeilingBounce" pos="0 0 0.4" dir="0.1 0.05 0.99" directional="true" intensity="1.0" diffuse="0.10000 0.10000 0.09750" ambient="0.00000 0.00000 0.00000" specular="0 0 0" castshadow="false"/>\n'
    )
    if "<worldbody>" not in text2:
        raise RuntimeError("MJCF worldbody not found")
    text2 = text2.replace("<worldbody>", "<worldbody>\n" + lights, 1)
    xml_path.write_text(text2, encoding="utf-8")


def _postprocess_glb(glb_path: Path) -> None:
    """Add glTF emissiveFactor to MatLedStrip while preserving the binary buffer chunk."""
    raw = glb_path.read_bytes()
    magic, version, _total = struct.unpack_from("<III", raw, 0)
    if magic != 0x46546C67 or version != 2:
        raise RuntimeError("Unexpected GLB header")
    jlen, jtype = struct.unpack_from("<II", raw, 12)
    if jtype != 0x4E4F534A:
        raise RuntimeError("Unexpected GLB JSON chunk")
    gltf = json.loads(raw[20:20 + jlen].decode("utf-8"))
    changed = 0
    for mat in gltf.get("materials", []):
        if mat.get("name") == "MatLedStrip":
            mat["emissiveFactor"] = [0.8514, 0.8514, 0.8428]
            changed += 1
    if changed != 1:
        raise RuntimeError(f"Expected one MatLedStrip material in GLB, found {changed}")
    jb = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(jb) % 4:
        jb += b" "
    rest = raw[20 + jlen:]
    total = 12 + 8 + len(jb) + len(rest)
    glb_path.write_bytes(
        struct.pack("<III", 0x46546C67, 2, total)
        + struct.pack("<II", len(jb), 0x4E4F534A)
        + jb
        + rest
    )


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
    nx = max(1, round(mat_w / tile_sz))
    ny = max(1, round(mat_d / tile_sz))

    subfloor_t = _ks_val(spec, "subfloor_top_z", 0.005)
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
    grey_png = generate_matte_png(tex_dir / "grey_floor_matte.png", (118, 121, 124), size=256)

    png_by_mat: Dict[str, bytes] = {
        "MatWallMicrocement": wall_png,
        "MatGreyFloor": grey_png,
    }

    materials: List[MaterialDef] = [
        MaterialDef("MatWallMicrocement", (0.44, 0.45, 0.46), 0.78, 0.0, "textures/microcement_wall.png"),
        MaterialDef("MatGreyFloor", (0.46, 0.47, 0.49), 0.62, 0.0, "textures/grey_floor_matte.png"),
        MaterialDef("MatCeilingWhite", (0.78, 0.78, 0.77), 0.50, 0.0),
        MaterialDef("MatLedStrip", (0.99, 0.99, 0.98), 0.15, 0.0),
        MaterialDef("MatBlackTrim", (0.08, 0.08, 0.09), 0.32, 0.1),
        MaterialDef("MatWhiteTrim", (0.88, 0.88, 0.87), 0.45, 0.0),
        MaterialDef("MatTapeBlue", (0.22, 0.44, 0.78), 0.55, 0.0),
        MaterialDef("MatCardboard", (0.66, 0.52, 0.34), 0.82, 0.0),
        MaterialDef("MatExtinguisherRed", (0.76, 0.12, 0.11), 0.30, 0.2),
        MaterialDef("MatDarkWood", (0.22, 0.17, 0.13), 0.55, 0.0),
        MaterialDef("MatStorageWhite", (0.87, 0.87, 0.85), 0.48, 0.0),
        MaterialDef("MatStorageBlue", (0.36, 0.42, 0.56), 0.75, 0.0),
    ]

    physics_materials: List[PhysicsMaterialDef] = [
        PhysicsMaterialDef("SubfloorPhysicsMaterial", 0.65, 0.55, 0.05),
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
            physics_material="SubfloorPhysicsMaterial",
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

    # 3. Four concentric curved ceiling black channels + centered emissive LED strips + solid glowing triangular lightbox
    for idx, offset in enumerate((0.18, 0.36, 0.54, 0.72)):
        hw_o = half_w - offset
        yb_o = y_back - offset
        rc_o = r_corner - offset
        _add_u_contour_strip(
            visuals, f"ceil_chan_{idx}", hw_o, y_front, yb_o, rc_o,
            0.105, 0.018, h_ceil - 0.009, "MatBlackTrim", body, n_arc=24,
        )
        # _add_u_contour_strip extends outward from the given contour; +0.0205 centers the
        # 0.064 m white LED strip inside the 0.105 m black channel (20.5 mm black margin each side).
        hw_led = hw_o + 0.0205
        yb_led = yb_o + 0.0205
        rc_led = rc_o + 0.0205
        _add_u_contour_strip(
            visuals, f"ceil_led_{idx}", hw_led, y_front, yb_led, rc_led,
            0.064, 0.022, h_ceil - 0.011, "MatLedStrip", body, n_arc=24,
        )
    # Central ceiling: solid glowing triangular diffuser panel + thin black perimeter frame
    tri_pts = [(0.0, 0.72), (-0.76, -0.78), (0.76, -0.78)]
    visuals.append(
        _make_triangular_prism(
            "ceil_tri_panel", body, "MatLedStrip", tri_pts,
            z_bottom=h_ceil - 0.020, z_top=h_ceil - 0.002,
        )
    )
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

    # 4. Reserved 3x4 mat bay (Scheme B): bake NO rubber tiles and NO mat collider here.
    #    Central 3.00 m x 4.00 m bay stays clear on the grey subfloor (top Z=0.005 m) so
    #    World-layer 12 x floor-mat-001 (each 1.00 x 1.00 x 0.020 m) composes with no overlap.
    #    Only the blue back chevron arrows remain on the grey border behind the mat bay.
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

    # 8. Right-wall storage bins (the mat-resting office chair is intentionally omitted
    #    and belongs in the World layer on top of floor-mat-001 to avoid 2 cm sink).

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
    _postprocess_usd(usd_path, root_name="RoboticsLab001")
    _postprocess_mujoco(xml_path)
    _postprocess_glb(glb_path)

    # Render 4 studio preview views from open front (-Y) and below ceiling (Z < 2.70 m)
    cameras: Dict[str, Tuple[List[float], List[float], float]] = {
        "view_front_entrance": ([0.0, -4.35, 1.48], [0.0, 0.55, 1.15], 60.0),
        "view_left_three_quarter": ([-1.75, -3.35, 1.75], [0.35, 0.65, 0.90], 60.0),
        "view_right_three_quarter": ([1.75, -3.35, 1.75], [-0.35, 0.65, 0.90], 60.0),
        "view_floor_grid_high": ([0.0, -3.55, 2.38], [0.0, 0.25, 0.10], 66.0),
    }
    print(f"[OK] Exported USD={usd_path}, MJCF={xml_path}, GLB={glb_path}")
    if os.environ.get("R2S_SKIP_RENDER") != "1":
        rendered = render_mujoco_studio(xml_path, renders_dir, cameras, width=1280, height=720)
        print(f"[OK] Rendered {len(rendered)} studio previews: {[str(p) for p in rendered]}")


if __name__ == "__main__":
    main()
