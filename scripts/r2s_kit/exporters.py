#!/usr/bin/env python3
"""Battle-tested pure-Python + NumPy geometry builders and USD / MuJoCo / GLB exporters."""
from __future__ import annotations

import json
import math
import struct
import zlib
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .contract import (
    CollisionPrim,
    JointDef,
    MaterialDef,
    MeshPart,
    PhysicsMaterialDef,
    RigidBodyDef,
    sanitize_prim_name,
)

PUBLIC_API: Tuple[str, ...] = (
    "write_png_rgb",
    "generate_matte_png",
    "make_box",
    "make_cylinder",
    "make_sphere",
    "make_capsule",
    "make_rounded_rect_prism",
    "make_prism_xz",
    "write_binary_stl",
    "export_usda",
    "export_mujoco",
    "export_glb",
    "render_mujoco_studio",
)


# -----------------------------------------------------------------------------
# 1. PNG & Procedural Matte Texture
# -----------------------------------------------------------------------------

def write_png_rgb(path: Path, img: np.ndarray) -> bytes:
    """Write an (H,W,3) uint8 RGB NumPy array to a PNG file and return raw PNG bytes."""
    assert img.ndim == 3 and img.shape[2] == 3 and img.dtype == np.uint8
    h, w, _ = img.shape
    raw = b"".join(b"\x00" + img[y].tobytes() for y in range(h))
    comp = zlib.compress(raw, level=6)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", comp) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)
    return png


def generate_matte_png(path: Path, base_rgb: Tuple[int, int, int] = (239, 240, 236), size: int = 512, seed: int = 42) -> bytes:
    """Generate a deterministic procedural matte RGB PNG texture (<=1024 px, zero EXR)."""
    rng = np.random.default_rng(seed)
    img = np.empty((size, size, 3), dtype=np.float32)
    img[:, :, 0], img[:, :, 1], img[:, :, 2] = base_rgb
    img += rng.normal(0.0, 1.4, size=(size, size, 1)).astype(np.float32)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)
    img += (1.5 * np.sin(2.0 * math.pi * xx * 1.5) * np.cos(2.0 * math.pi * yy))[:, :, None]
    return write_png_rgb(path, np.clip(np.round(img), 0, 255).astype(np.uint8))


# -----------------------------------------------------------------------------
# 2. Verified Right-Handed CCW Outward Primitives (Z-up)
# -----------------------------------------------------------------------------

def _rot(pts: np.ndarray, rx: float = 0.0, ry: float = 0.0, rz: float = 0.0) -> np.ndarray:
    out = pts
    if rx:
        c, s = math.cos(rx), math.sin(rx)
        out = out @ np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=np.float32).T
    if ry:
        c, s = math.cos(ry), math.sin(ry)
        out = out @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float32).T
    if rz:
        c, s = math.cos(rz), math.sin(rz)
        out = out @ np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=np.float32).T
    return out


def make_box(
    name: str, body: str, mat: str, sx: float, sy: float, sz: float,
    cx: float, cy: float, cz: float, rx: float = 0.0, ry: float = 0.0, rz: float = 0.0,
) -> MeshPart:
    """Build Z-up CCW box mesh with FULL extents (sx, sy, sz) m centered at (cx, cy, cz) m."""
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    faces = [
        ([(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)], (0, 0, 1)),
        ([(-hx, hy, -hz), (hx, hy, -hz), (hx, -hy, -hz), (-hx, -hy, -hz)], (0, 0, -1)),
        ([(hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz), (hx, -hy, hz)], (1, 0, 0)),
        ([(-hx, hy, -hz), (-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz)], (-1, 0, 0)),
        ([(hx, hy, -hz), (-hx, hy, -hz), (-hx, hy, hz), (hx, hy, hz)], (0, 1, 0)),
        ([(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)], (0, -1, 0)),
    ]
    pos, nrm, uv, idx = [], [], [], []
    uv4 = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for verts, n in faces:
        b = len(pos)
        pos.extend(verts)
        nrm.extend([n] * 4)
        uv.extend(uv4)
        idx.extend([b, b + 1, b + 2, b, b + 2, b + 3])
    p = _rot(np.array(pos, np.float32), rx, ry, rz) + np.array([cx, cy, cz], np.float32)
    return MeshPart(sanitize_prim_name(name), body, mat, p, _rot(np.array(nrm, np.float32), rx, ry, rz), np.array(uv, np.float32), np.array(idx, np.uint32))


def make_cylinder(
    name: str, body: str, mat: str, radius: float, height: float,
    cx: float, cy: float, cz: float, axis: str = "Z", segments: int = 20,
    rib_count: int = 0, rib_amp: float = 0.0,
) -> MeshPart:
    """Build Z-up CCW cylinder mesh with radius & FULL height (m) along axis X|Y|Z."""
    hh = height * 0.5
    pos, nrm, uv, idx = [], [], [], []
    for i in range(segments + 1):
        u = i / float(segments)
        ang = 2.0 * math.pi * u
        r = radius + (rib_amp * math.cos(rib_count * ang) if rib_count > 0 else 0.0)
        ca, sa = math.cos(ang), math.sin(ang)
        pos.extend([(r * ca, r * sa, -hh), (r * ca, r * sa, hh)])
        nrm.extend([(ca, sa, 0.0), (ca, sa, 0.0)])
        uv.extend([(u, 0.0), (u, 1.0)])
    for i in range(segments):
        b0 = 2 * i
        idx.extend([b0, b0 + 2, b0 + 3, b0, b0 + 3, b0 + 1])
    for zv, nz, flip in [(hh, 1.0, False), (-hh, -1.0, True)]:
        ci = len(pos)
        pos.append((0.0, 0.0, zv))
        nrm.append((0.0, 0.0, nz))
        uv.append((0.5, 0.5))
        r0 = len(pos)
        for i in range(segments):
            ang = 2.0 * math.pi * i / float(segments)
            r = radius + (rib_amp * math.cos(rib_count * ang) if rib_count > 0 else 0.0)
            ca, sa = math.cos(ang), math.sin(ang)
            pos.append((r * ca, r * sa, zv))
            nrm.append((0.0, 0.0, nz))
            uv.append((0.5 + 0.5 * ca, 0.5 + 0.5 * sa))
        for i in range(segments):
            i0, i1 = r0 + i, r0 + ((i + 1) % segments)
            idx.extend([ci, i1, i0] if flip else [ci, i0, i1])
    p, nm = np.array(pos, np.float32), np.array(nrm, np.float32)
    if axis == "X":
        p, nm = p[:, [2, 0, 1]], nm[:, [2, 0, 1]]
    elif axis == "Y":
        p, nm = p[:, [1, 2, 0]], nm[:, [1, 2, 0]]
    p += np.array([cx, cy, cz], np.float32)
    return MeshPart(sanitize_prim_name(name), body, mat, p, nm, np.array(uv, np.float32), np.array(idx, np.uint32))


def make_sphere(
    name: str, body: str, mat: str, radius: float,
    cx: float, cy: float, cz: float, rings: int = 12, segments: int = 20,
) -> MeshPart:
    """Build Z-up CCW UV-sphere mesh with radius (m) centered at (cx, cy, cz) m."""
    pos, nrm, uv, idx = [], [], [], []
    stride = segments + 1
    for i in range(rings + 1):
        v = i / float(rings)
        phi = math.pi * v
        sp, cp = math.sin(phi), math.cos(phi)
        for j in range(segments + 1):
            u = j / float(segments)
            th = 2.0 * math.pi * u
            ct, st = math.cos(th), math.sin(th)
            nx, ny, nz = sp * ct, sp * st, cp
            pos.append((radius * nx, radius * ny, radius * nz))
            nrm.append((nx, ny, nz))
            uv.append((u, 1.0 - v))
    for i in range(rings):
        for j in range(segments):
            a = i * stride + j
            b = (i + 1) * stride + j
            c = b + 1
            d = a + 1
            if i > 0:
                idx.extend([a, b, d])
            if i < rings - 1:
                idx.extend([b, c, d])
    p = np.array(pos, np.float32) + np.array([cx, cy, cz], np.float32)
    return MeshPart(sanitize_prim_name(name), body, mat, p, np.array(nrm, np.float32), np.array(uv, np.float32), np.array(idx, np.uint32))


def make_capsule(
    name: str, body: str, mat: str, radius: float, cylinder_length: float,
    cx: float, cy: float, cz: float, axis: str = "Z", rings: int = 8, segments: int = 20,
) -> MeshPart:
    """Build Z-up CCW capsule mesh with radius & FULL cylinder_length (m; total=cylinder_length+2*radius) along axis X|Y|Z."""
    half_cyl = cylinder_length * 0.5
    pos, nrm, uv, idx = [], [], [], []
    stride = segments + 1
    row_specs: List[Tuple[float, float]] = []
    for i in range(rings + 1):
        row_specs.append((0.5 * math.pi * (i / float(rings)), half_cyl))
    for i in range(rings + 1):
        row_specs.append((0.5 * math.pi + 0.5 * math.pi * (i / float(rings)), -half_cyl))
    total_rows = len(row_specs)
    for r_idx, (phi, z_off) in enumerate(row_specs):
        v = r_idx / float(max(total_rows - 1, 1))
        sp, cp = math.sin(phi), math.cos(phi)
        for j in range(segments + 1):
            u = j / float(segments)
            th = 2.0 * math.pi * u
            ct, st = math.cos(th), math.sin(th)
            nx, ny, nz = sp * ct, sp * st, cp
            pos.append((radius * nx, radius * ny, radius * nz + z_off))
            nrm.append((nx, ny, nz))
            uv.append((u, 1.0 - v))
    for i in range(total_rows - 1):
        for j in range(segments):
            a = i * stride + j
            b = (i + 1) * stride + j
            c = b + 1
            d = a + 1
            if i > 0:
                idx.extend([a, b, d])
            if i < total_rows - 2:
                idx.extend([b, c, d])
    p, nm = np.array(pos, np.float32), np.array(nrm, np.float32)
    if axis == "X":
        p, nm = p[:, [2, 0, 1]], nm[:, [2, 0, 1]]
    elif axis == "Y":
        p, nm = p[:, [1, 2, 0]], nm[:, [1, 2, 0]]
    p += np.array([cx, cy, cz], np.float32)
    return MeshPart(sanitize_prim_name(name), body, mat, p, nm, np.array(uv, np.float32), np.array(idx, np.uint32))


def make_rounded_rect_prism(
    name: str, body: str, mat: str, sx: float, sy: float, sz: float, radius: float,
    cx: float, cy: float, cz: float, corner_segs: int = 8, bevel: float = 0.0,
    split_top_mat: Optional[str] = None,
) -> List[MeshPart]:
    """Build Z-up rounded-rectangle prism with FULL extents (sx, sy, sz) & corner radius (m); optionally splits top material."""
    r = min(radius, sx * 0.495, sy * 0.495)
    hx, hy, hh = sx * 0.5 - r, sy * 0.5 - r, sz * 0.5
    bev = min(bevel, sz * 0.25, r * 0.4)
    corners = [(hx, hy, 0.0, math.pi * 0.5), (-hx, hy, math.pi * 0.5, math.pi), (-hx, -hy, math.pi, math.pi * 1.5), (hx, -hy, math.pi * 1.5, math.pi * 2.0)]

    def ring(rc: float):
        pts, nrms = [], []
        for ccx, ccy, a0, a1 in corners:
            for k in range(corner_segs + 1):
                a = a0 + (a1 - a0) * (k / float(corner_segs))
                ca, sa = math.cos(a), math.sin(a)
                pts.append((ccx + rc * ca, ccy + rc * sa))
                nrms.append((ca, sa))
        return pts, nrms

    op, on = ring(r)
    ip, _ = ring(max(r - bev, 1e-4))
    n = len(op)

    def cap(pts2d, zo: float, nz: float, flip: bool):
        p, nm, uv = [(cx, cy, cz + zo)], [(0.0, 0.0, nz)], [(0.5, 0.5)]
        for px, py in pts2d:
            p.append((cx + px, cy + py, cz + zo))
            nm.append((0.0, 0.0, nz))
            uv.append((px / sx + 0.5, py / sy + 0.5))
        ix = []
        for i in range(n):
            i0, i1 = 1 + i, 1 + ((i + 1) % n)
            ix.extend([0, i1, i0] if flip else [0, i0, i1])
        return np.array(p, np.float32), np.array(nm, np.float32), np.array(uv, np.float32), np.array(ix, np.uint32)

    def band(pb, pt, z0: float, z1: float, nzt: float):
        p, nm, uv, ix = [], [], [], []
        inv = 1.0 / math.hypot(1.0, nzt)
        for i in range(n):
            j = (i + 1) % n
            b = len(p)
            p.extend([(cx + pb[i][0], cy + pb[i][1], cz + z0), (cx + pb[j][0], cy + pb[j][1], cz + z0), (cx + pt[j][0], cy + pt[j][1], cz + z1), (cx + pt[i][0], cy + pt[i][1], cz + z1)])
            n0, n1 = (on[i][0] * inv, on[i][1] * inv, nzt * inv), (on[j][0] * inv, on[j][1] * inv, nzt * inv)
            nm.extend([n0, n1, n1, n0])
            u0, u1 = i / float(n), (i + 1) / float(n)
            uv.extend([(u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0)])
            ix.extend([b, b + 1, b + 2, b, b + 2, b + 3])
        return np.array(p, np.float32), np.array(nm, np.float32), np.array(uv, np.float32), np.array(ix, np.uint32)

    def merge(chunks):
        ps, ns, us, ixs, off = [], [], [], [], 0
        for cp, cn, cu, ci in chunks:
            ps.append(cp); ns.append(cn); us.append(cu); ixs.append(ci + off); off += len(cp)
        return np.vstack(ps), np.vstack(ns), np.vstack(us), np.concatenate(ixs)

    sides = [band(ip, op, -hh, -hh + bev, -1.0), band(op, op, -hh + bev, hh - bev, 0.0), band(op, ip, hh - bev, hh, 1.0)] if bev > 1e-6 else [band(op, op, -hh, hh, 0.0)]
    cpts = ip if bev > 1e-6 else op
    tc, bc = cap(cpts, hh, 1.0, False), cap(cpts, -hh, -1.0, True)
    base_name = sanitize_prim_name(name)
    if split_top_mat:
        return [MeshPart(f"{base_name}_top", body, split_top_mat, *tc), MeshPart(f"{base_name}_edge", body, mat, *merge(sides + [bc]))]
    return [MeshPart(base_name, body, mat, *merge(sides + [tc, bc]))]


def make_prism_xz(name: str, body: str, mat: str, poly_ccw: Sequence[Tuple[float, float]], width_y: float, cy: float) -> MeshPart:
    """Extrude a CCW XZ polygon along Y by FULL width_y (m) centered at cy (m)."""
    n = len(poly_ccw)
    y0, y1 = cy - width_y * 0.5, cy + width_y * 0.5
    cx, cz = sum(p[0] for p in poly_ccw) / n, sum(p[1] for p in poly_ccw) / n
    pos, nrm, uv, idx = [], [], [], []
    for yv, ny, flip in [(y0, -1.0, False), (y1, 1.0, True)]:
        c = len(pos)
        pos.append((cx, yv, cz)); nrm.append((0.0, ny, 0.0)); uv.append((0.5, 0.5))
        for px, pz in poly_ccw:
            pos.append((px, yv, pz)); nrm.append((0.0, ny, 0.0)); uv.append((0.5, 0.5))
        for i in range(n):
            i0, i1 = c + 1 + i, c + 1 + ((i + 1) % n)
            idx.extend([c, i1, i0] if flip else [c, i0, i1])
    for i in range(n):
        p0, p1 = poly_ccw[i], poly_ccw[(i + 1) % n]
        dx, dz = p1[0] - p0[0], p1[1] - p0[1]
        el = math.hypot(dx, dz) + 1e-9
        b = len(pos)
        pos.extend([(p0[0], y0, p0[1]), (p0[0], y1, p0[1]), (p1[0], y1, p1[1]), (p1[0], y0, p1[1])])
        nrm.extend([(dz / el, 0.0, -dx / el)] * 4)
        uv.extend([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
        idx.extend([b, b + 1, b + 2, b, b + 2, b + 3])
    return MeshPart(sanitize_prim_name(name), body, mat, np.array(pos, np.float32), np.array(nrm, np.float32), np.array(uv, np.float32), np.array(idx, np.uint32))


# -----------------------------------------------------------------------------
# 3. Binary STL, OpenUSD (.usda), MuJoCo (.xml), GLB (.glb) Exporters
# -----------------------------------------------------------------------------

def write_binary_stl(path: Path, parts: Sequence[MeshPart], origin: Tuple[float, float, float]) -> None:
    """Merge MeshParts relative to body origin (m) and write a binary STL mesh."""
    ox, oy, oz = origin
    tris = []
    for part in parts:
        p = part.positions - np.array([ox, oy, oz], np.float32)
        idx = part.indices.reshape(-1, 3)
        v0, v1, v2 = p[idx[:, 0]], p[idx[:, 1]], p[idx[:, 2]]
        fn = np.cross(v1 - v0, v2 - v0)
        fn /= np.linalg.norm(fn, axis=1, keepdims=True) + 1e-12
        for k in range(len(idx)):
            tris.append(struct.pack("<12fH", fn[k, 0], fn[k, 1], fn[k, 2], v0[k, 0], v0[k, 1], v0[k, 2], v1[k, 0], v1[k, 1], v1[k, 2], v2[k, 0], v2[k, 1], v2[k, 2], 0))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"r2s_kit binary visual STL".ljust(80, b"\x00") + struct.pack("<I", len(tris)) + b"".join(tris))


def _write_visual_obj(path: Path, parts: Sequence[MeshPart], origin: Tuple[float, float, float]) -> None:
    """Preserve source positions and UVs; OBJ is used only for non-contact visuals."""
    lines, offset = [], 1
    for part in parts:
        positions = part.positions - np.asarray(origin, dtype=np.float32)
        if len(part.uvs) != len(positions) or not np.isfinite(part.uvs).all():
            raise ValueError(f"Invalid UVs for textured visual {part.name}")
        lines.extend("v " + " ".join(format(float(x), ".9g") for x in row) for row in positions)
        lines.extend("vt " + " ".join(format(float(x), ".9g") for x in row) for row in part.uvs)
        for face in part.indices.reshape(-1, 3):
            lines.append("f " + " ".join(f"{int(i)+offset}/{int(i)+offset}" for i in face))
        offset += len(positions)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_usda(
    out_path: Path,
    root_name: str,
    visuals: Sequence[MeshPart],
    collisions: Sequence[CollisionPrim],
    materials: Sequence[MaterialDef],
    physics_materials: Sequence[PhysicsMaterialDef],
    articulated: bool,
    bodies: Sequence[RigidBodyDef] = (),
    joints: Sequence[JointDef] = (),
    asset_mode: str = "static_support",
) -> None:
    """Export OpenUSD (.usda): skips mujoco_only prims, omits DriveAPI on passive_free joints, and authors RigidBodyAPI/MassAPI on root when articulated=False and asset_mode='dynamic_prop'."""
    root = sanitize_prim_name(root_name)
    lines = ["#usda 1.0", "(", f'    defaultPrim = "{root}"', "    metersPerUnit = 1", '    upAxis = "Z"', ")", ""]
    if articulated:
        lines += [f'def Xform "{root}" (', '    prepend apiSchemas = ["PhysicsArticulationRootAPI"]', ")", "{"]
    elif asset_mode == "dynamic_prop":
        rb = bodies[0] if bodies else RigidBodyDef(root, (0.0, 0.0, 0.0), 1.0, (0.0, 0.0, 0.0), (0.05, 0.05, 0.05))
        lines += [
            f'def Xform "{root}" (', '    prepend apiSchemas = ["PhysicsRigidBodyAPI", "PhysicsMassAPI"]', ")", "{",
            f"    float physics:mass = {rb.mass_kg:.3f}",
            f"    point3f physics:centerOfMass = ({rb.com_local[0]:.4f}, {rb.com_local[1]:.4f}, {rb.com_local[2]:.4f})",
            f"    float3 physics:diagonalInertia = ({rb.diag_inertia[0]:.5f}, {rb.diag_inertia[1]:.5f}, {rb.diag_inertia[2]:.5f})",
            "    quatf physics:principalAxes = (1.0, 0.0, 0.0, 0.0)",
        ]
    else:
        lines += [f'def Xform "{root}"', "{"]

    # Visual Looks
    lines += ['    def Scope "Looks"', "    {"]
    for m in materials:
        mk = sanitize_prim_name(m.name)
        r, g, b = m.base_color_rgb
        lines += [
            f'        def Material "{mk}"', "        {",
            f'            token outputs:surface.connect = </{root}/Looks/{mk}/PreviewSurface.outputs:surface>',
            '            def Shader "PreviewSurface"', "            {",
            '                uniform token info:id = "UsdPreviewSurface"',
            f'                color3f inputs:diffuseColor.connect = </{root}/Looks/{mk}/DiffuseTexture.outputs:rgb>' if m.texture_rel else f"                color3f inputs:diffuseColor = ({r:.4f}, {g:.4f}, {b:.4f})",
            f"                float inputs:roughness = {m.roughness:.3f}",
            f"                float inputs:metallic = {m.metallic:.3f}",
            "                token outputs:surface", "            }",
        ]
        if m.texture_rel:
            lines += [
                '            def Shader "StReader"', "            {",
                '                uniform token info:id = "UsdPrimvarReader_float2"',
                '                string inputs:varname = "st"', "                float2 outputs:result", "            }",
                '            def Shader "DiffuseTexture"', "            {",
                '                uniform token info:id = "UsdUVTexture"',
                f"                asset inputs:file = @./{m.texture_rel}@",
                f"                float2 inputs:st.connect = </{root}/Looks/{mk}/StReader.outputs:result>",
                '                token inputs:wrapS = "clamp"', '                token inputs:wrapT = "clamp"',
                "                float3 outputs:rgb", "            }",
            ]
        lines.append("        }")
    lines += ["    }", ""]

    # PhysicsMaterials (always authored & bound)
    lines += ['    def Scope "PhysicsMaterials"', "    {"]
    for pm in physics_materials:
        pmk = sanitize_prim_name(pm.name)
        lines += [
            f'        def Material "{pmk}" (', '            prepend apiSchemas = ["PhysicsMaterialAPI"]', "        )", "        {",
            f"            float physics:staticFriction = {pm.static_friction:.3f}",
            f"            float physics:dynamicFriction = {pm.dynamic_friction:.3f}",
            f"            float physics:restitution = {pm.restitution:.3f}", "        }",
        ]
    lines += ["    }", ""]

    def f3(a): return ", ".join(f"({p[0]:.5f}, {p[1]:.5f}, {p[2]:.5f})" for p in a)
    def f2(a): return ", ".join(f"({p[0]:.4f}, {p[1]:.4f})" for p in a)

    def emit_mesh(p: MeshPart, orig: Tuple[float, float, float], ind: str):
        lp = p.positions - np.array(orig, np.float32)
        tc = len(p.indices) // 3
        lines.extend([
            f'{ind}def Mesh "{sanitize_prim_name(p.name)}" (', f'{ind}    prepend apiSchemas = ["MaterialBindingAPI"]', f"{ind})", f"{ind}{{",
            f"{ind}    rel material:binding = </{root}/Looks/{sanitize_prim_name(p.material)}>",
            f'{ind}    uniform token subdivisionScheme = "none"',
            f'{ind}    int[] faceVertexCounts = [{", ".join(["3"] * tc)}]',
            f'{ind}    int[] faceVertexIndices = [{", ".join(str(int(i)) for i in p.indices)}]',
            f"{ind}    point3f[] points = [{f3(lp)}]",
            f'{ind}    normal3f[] normals = [{f3(p.normals)}] (interpolation = "vertex")',
            f'{ind}    texCoord2f[] primvars:st = [{f2(p.uvs)}] (interpolation = "vertex")',
            f"{ind}}}",
        ])

    def emit_col(c: CollisionPrim, orig: Tuple[float, float, float], ind: str):
        if c.engine_override == "mujoco_only":
            return
        px, py, pz = c.pos[0] - orig[0], c.pos[1] - orig[1], c.pos[2] - orig[2]
        pmat = sanitize_prim_name(c.physics_material)
        cname = sanitize_prim_name(c.name)
        if c.shape == "box":
            hx, hy, hz = c.size[0], c.size[1], c.size[2]
            lines.extend([
                f'{ind}def Cube "{cname}" (', f'{ind}    prepend apiSchemas = ["PhysicsCollisionAPI", "MaterialBindingAPI"]', f"{ind})", f"{ind}{{",
                f"{ind}    rel material:binding:physics = </{root}/PhysicsMaterials/{pmat}>",
                f'{ind}    uniform token purpose = "guide"', f"{ind}    double size = 1.0",
                f"{ind}    double3 xformOp:translate = ({px:.6f}, {py:.6f}, {pz:.6f})",
                f"{ind}    float3 xformOp:scale = ({hx * 2:.6f}, {hy * 2:.6f}, {hz * 2:.6f})",
                f'{ind}    uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:scale"]', f"{ind}}}",
            ])
        elif c.shape == "sphere":
            rad = c.size[0]
            lines.extend([
                f'{ind}def Sphere "{cname}" (', f'{ind}    prepend apiSchemas = ["PhysicsCollisionAPI", "MaterialBindingAPI"]', f"{ind})", f"{ind}{{",
                f"{ind}    rel material:binding:physics = </{root}/PhysicsMaterials/{pmat}>",
                f'{ind}    uniform token purpose = "guide"', f"{ind}    double radius = {rad:.6f}",
                f"{ind}    double3 xformOp:translate = ({px:.6f}, {py:.6f}, {pz:.6f})",
                f'{ind}    uniform token[] xformOpOrder = ["xformOp:translate"]', f"{ind}}}",
            ])
        elif c.shape == "capsule":
            rad, half_cyl = c.size[0], c.size[1]
            lines.extend([
                f'{ind}def Capsule "{cname}" (', f'{ind}    prepend apiSchemas = ["PhysicsCollisionAPI", "MaterialBindingAPI"]', f"{ind})", f"{ind}{{",
                f"{ind}    rel material:binding:physics = </{root}/PhysicsMaterials/{pmat}>",
                f'{ind}    uniform token purpose = "guide"', f'{ind}    uniform token axis = "{c.axis}"',
                f"{ind}    double radius = {rad:.6f}", f"{ind}    double height = {half_cyl * 2:.6f}",
                f"{ind}    double3 xformOp:translate = ({px:.6f}, {py:.6f}, {pz:.6f})",
                f'{ind}    uniform token[] xformOpOrder = ["xformOp:translate"]', f"{ind}}}",
            ])
        else:
            rad, hh = c.size[0], c.size[1]
            lines.extend([
                f'{ind}def Cylinder "{cname}" (', f'{ind}    prepend apiSchemas = ["PhysicsCollisionAPI", "MaterialBindingAPI"]', f"{ind})", f"{ind}{{",
                f"{ind}    rel material:binding:physics = </{root}/PhysicsMaterials/{pmat}>",
                f'{ind}    uniform token purpose = "guide"', f'{ind}    uniform token axis = "{c.axis}"',
                f"{ind}    double radius = {rad:.6f}", f"{ind}    double height = {hh * 2:.6f}",
                f"{ind}    double3 xformOp:translate = ({px:.6f}, {py:.6f}, {pz:.6f})",
                f'{ind}    uniform token[] xformOpOrder = ["xformOp:translate"]', f"{ind}}}",
            ])

    if articulated:
        for b in bodies:
            bn = sanitize_prim_name(b.name)
            lines += [
                f'    def Xform "{bn}" (', '        prepend apiSchemas = ["PhysicsRigidBodyAPI", "PhysicsMassAPI"]', "    )", "    {",
                f"        float physics:mass = {b.mass_kg:.3f}",
                f"        point3f physics:centerOfMass = ({b.com_local[0]:.4f}, {b.com_local[1]:.4f}, {b.com_local[2]:.4f})",
                f"        float3 physics:diagonalInertia = ({b.diag_inertia[0]:.5f}, {b.diag_inertia[1]:.5f}, {b.diag_inertia[2]:.5f})",
                "        quatf physics:principalAxes = (1.0, 0.0, 0.0, 0.0)",
            ]
            if b.origin != (0.0, 0.0, 0.0):
                lines += [f"        double3 xformOp:translate = ({b.origin[0]:.6f}, {b.origin[1]:.6f}, {b.origin[2]:.6f})", '        uniform token[] xformOpOrder = ["xformOp:translate"]']
            lines += ['        def Scope "Visuals"', "        {"]
            for p in visuals:
                if p.body == b.name:
                    emit_mesh(p, b.origin, "            ")
            lines += ["        }", '        def Scope "Collisions"', "        {"]
            for c in collisions:
                if c.body == b.name:
                    emit_col(c, b.origin, "            ")
            lines += ["        }", "    }", ""]

        lines += ['    def Scope "Joints"', "    {"]
        for j in joints:
            jn = sanitize_prim_name(j.name)
            emit_drive = not (j.mode == "passive_free" and j.usd_stiffness <= 0.0)
            if j.joint_type == "fixed":
                lines += [f'        def PhysicsFixedJoint "{jn}"', "        {", f"            rel physics:body1 = </{root}/{sanitize_prim_name(j.body1)}>", "        }"]
            elif j.joint_type == "prismatic":
                if emit_drive:
                    lines += [f'        def PhysicsPrismaticJoint "{jn}" (', '            prepend apiSchemas = ["PhysicsDriveAPI:linear"]', "        )", "        {"]
                else:
                    lines += [f'        def PhysicsPrismaticJoint "{jn}"', "        {"]
                if j.body0 is not None:
                    lines.append(f"            rel physics:body0 = </{root}/{sanitize_prim_name(j.body0)}>")
                lines += [
                    f"            rel physics:body1 = </{root}/{sanitize_prim_name(j.body1)}>",
                    f'            uniform token physics:axis = "{j.axis}"',
                ]
                if j.limits is not None:
                    lines += [f"            float physics:lowerLimit = {j.limits[0]:.4f}", f"            float physics:upperLimit = {j.limits[1]:.4f}"]
                if emit_drive:
                    lines += [
                        '            uniform token drive:linear:physics:type = "force"',
                        "            float drive:linear:physics:targetPosition = 0.0",
                        f"            float drive:linear:physics:stiffness = {j.usd_stiffness:.1f}",
                        f"            float drive:linear:physics:damping = {j.usd_damping:.1f}",
                    ]
                    if j.usd_max_force > 0.0:
                        lines.append(f"            float drive:linear:physics:maxForce = {j.usd_max_force:.2f}")
                lines.append("        }")
            elif j.joint_type == "revolute":
                if emit_drive:
                    lines += [f'        def PhysicsRevoluteJoint "{jn}" (', '            prepend apiSchemas = ["PhysicsDriveAPI:angular"]', "        )", "        {"]
                else:
                    lines += [f'        def PhysicsRevoluteJoint "{jn}"', "        {"]
                if j.body0 is not None:
                    lines.append(f"            rel physics:body0 = </{root}/{sanitize_prim_name(j.body0)}>")
                lines += [
                    f"            rel physics:body1 = </{root}/{sanitize_prim_name(j.body1)}>",
                    f'            uniform token physics:axis = "{j.axis}"',
                    f"            point3f physics:localPos0 = ({j.local_pos0[0]:.6f}, {j.local_pos0[1]:.6f}, {j.local_pos0[2]:.6f})",
                    f"            point3f physics:localPos1 = ({j.local_pos1[0]:.6f}, {j.local_pos1[1]:.6f}, {j.local_pos1[2]:.6f})",
                ]
                if j.limits is not None:
                    lines += [f"            float physics:lowerLimit = {math.degrees(j.limits[0]):.2f}", f"            float physics:upperLimit = {math.degrees(j.limits[1]):.2f}"]
                if emit_drive:
                    lines += [
                        '            uniform token drive:angular:physics:type = "force"',
                        "            float drive:angular:physics:targetPosition = 0.0",
                        f"            float drive:angular:physics:stiffness = {j.usd_stiffness:.1f}",
                        f"            float drive:angular:physics:damping = {j.usd_damping:.1f}",
                    ]
                    if j.usd_max_force > 0.0:
                        lines.append(f"            float drive:angular:physics:maxForce = {j.usd_max_force:.2f}")
                lines.append("        }")
        lines.append("    }")
    else:
        lines += ['    def Scope "Visuals"', "    {"]
        for p in visuals:
            emit_mesh(p, (0.0, 0.0, 0.0), "        ")
        lines += ["    }", '    def Scope "Collisions"', "    {"]
        for c in collisions:
            emit_col(c, (0.0, 0.0, 0.0), "        ")
        lines += ["    }"]

    lines.append("}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_mujoco(
    mj_dir: Path,
    model_name: str,
    visuals: Sequence[MeshPart],
    collisions: Sequence[CollisionPrim],
    materials: Sequence[MaterialDef],
    bodies: Sequence[RigidBodyDef],
    joints: Sequence[JointDef],
    sliding_mu: float,
    articulated: bool = True,
    physics_materials: Sequence[PhysicsMaterialDef] = (),
    asset_mode: str = "static_support",
) -> Path:
    """Export MuJoCo MJCF: skips usd_only prims, overrides sliding_mu with per-geom PhysicsMaterialDef (solref/solimp/condim/rolling), and emits <freejoint/> when articulated=False and asset_mode='dynamic_prop'."""
    mesh_dir = mj_dir / "meshes"
    mesh_dir.mkdir(parents=True, exist_ok=True)
    orig_map = {b.name: b.origin for b in bodies}
    pmat_map = {pm.name: pm for pm in physics_materials}
    grouped: Dict[Tuple[str, str], List[MeshPart]] = {}
    for p in visuals:
        grouped.setdefault((p.body, p.material), []).append(p)
    textured = {m.name: m for m in materials if m.texture_rel}
    texture_paths = {}
    for name, material in textured.items():
        rel = Path(material.texture_rel)
        if rel.is_absolute() or ".." in rel.parts or rel.suffix.lower() != ".png":
            raise ValueError(f"Invalid package-relative PNG texture: {rel}")
        source = mj_dir.parent / "usd" / rel
        if not source.is_file():
            raise FileNotFoundError(f"Missing shared visual texture: {source}")
        target = mj_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        texture_paths[name] = rel.as_posix()
    mesh_entries = []
    for (bn, mat), parts in sorted(grouped.items()):
        mn = sanitize_prim_name(f"{bn}_{mat}")
        rel = f"meshes/{mn}.obj" if mat in textured else f"meshes/{mn}.stl"
        writer = _write_visual_obj if mat in textured else write_binary_stl
        writer(mj_dir / rel, parts, orig_map.get(bn, (0.0, 0.0, 0.0)))
        mesh_entries.append((mn, rel, bn, mat))

    quat = {"X": "0.7071068 0 0.7071068 0", "Y": "0.7071068 -0.7071068 0 0", "Z": "1 0 0 0"}
    axis_vec = {"X": "1 0 0", "Y": "0 1 0", "Z": "0 0 1"}
    joint_by_body1 = {j.body1: j for j in joints if j.joint_type in ("prismatic", "revolute")}
    children: Dict[Optional[str], List[RigidBodyDef]] = {}
    for b in bodies:
        children.setdefault(b.parent, []).append(b)

    lines = [
        f'<mujoco model="{sanitize_prim_name(model_name)}">',
        '  <compiler angle="radian" autolimits="true" meshdir="."/>',
        '  <option timestep="0.002" gravity="0 0 -9.81" integrator="implicitfast"/>',
        "  <default>",
        '    <default class="vis"><geom contype="0" conaffinity="0" group="0" mass="0"/></default>',
        f'    <default class="col"><geom contype="1" conaffinity="1" group="3" mass="0" friction="{sliding_mu:.3f} 0.005 0.0001" rgba="0.15 0.78 0.28 0.30"/></default>',
        "  </default>",
        "  <asset>",
    ]
    for m in materials:
        r, g, b = m.base_color_rgb
        if m.name in textured:
            mk = sanitize_prim_name(m.name)
            lines.append(f'    <texture name="{mk}Texture" type="2d" file="{texture_paths[m.name]}"/>')
            lines.append(f'    <material name="{mk}" texture="{mk}Texture" rgba="1 1 1 1" specular="{max(0.0, 1.0-m.roughness):.2f}" shininess="{max(0.0, 1.0-m.roughness):.2f}"/>')
        else:
            lines.append(f'    <material name="{sanitize_prim_name(m.name)}" rgba="{r:.3f} {g:.3f} {b:.3f} 1" specular="{max(0.15, 1.0 - m.roughness):.2f}" shininess="0.4"/>')
    for mn, rel, _, _ in mesh_entries:
        lines.append(f'    <mesh name="{mn}" file="{rel}" inertia="shell"/>')
    lines += ["  </asset>", "  <worldbody>"]

    def _pmat_attrs(c: CollisionPrim) -> str:
        pm = pmat_map.get(c.physics_material)
        if not pm:
            return ""
        parts: List[str] = []
        roll_mu = pm.mj_rolling_friction if pm.mj_rolling_friction > 0.0 else 0.0001
        if abs(pm.dynamic_friction - sliding_mu) > 1e-6 or pm.mj_rolling_friction > 0.0:
            parts.append(f'friction="{pm.dynamic_friction:.3f} 0.005 {roll_mu:.5g}"')
        if pm.mj_condim != 3:
            parts.append(f'condim="{pm.mj_condim}"')
        if pm.mj_solref is not None:
            parts.append(f'solref="{pm.mj_solref[0]:.4g} {pm.mj_solref[1]:.4g}"')
        if pm.mj_solimp is not None:
            parts.append(f'solimp="{pm.mj_solimp[0]:.4g} {pm.mj_solimp[1]:.4g} {pm.mj_solimp[2]:.4g}"')
        return (" " + " ".join(parts)) if parts else ""

    def emit_cols(bn: str, orig: Tuple[float, float, float], ind: str):
        for c in collisions:
            if c.body != bn or c.engine_override == "usd_only":
                continue
            px, py, pz = c.pos[0] - orig[0], c.pos[1] - orig[1], c.pos[2] - orig[2]
            extra = _pmat_attrs(c)
            cname = sanitize_prim_name(c.name)
            if c.shape == "box":
                hx, hy, hz = c.size[0], c.size[1], c.size[2]
                lines.append(f'{ind}<geom name="{cname}" class="col" type="box" pos="{px:.6f} {py:.6f} {pz:.6f}" size="{hx:.6f} {hy:.6f} {hz:.6f}"{extra}/>')
            elif c.shape == "sphere":
                rad = c.size[0]
                lines.append(f'{ind}<geom name="{cname}" class="col" type="sphere" pos="{px:.6f} {py:.6f} {pz:.6f}" size="{rad:.6f}"{extra}/>')
            elif c.shape == "capsule":
                rad, half_cyl = c.size[0], c.size[1]
                lines.append(f'{ind}<geom name="{cname}" class="col" type="capsule" pos="{px:.6f} {py:.6f} {pz:.6f}" quat="{quat[c.axis]}" size="{rad:.6f} {half_cyl:.6f}"{extra}/>')
            else:
                rad, hh = c.size[0], c.size[1]
                lines.append(f'{ind}<geom name="{cname}" class="col" type="cylinder" pos="{px:.6f} {py:.6f} {pz:.6f}" quat="{quat[c.axis]}" size="{rad:.6f} {hh:.6f}"{extra}/>')

    if articulated:
        def emit_body(b: RigidBodyDef, parent_orig: Tuple[float, float, float], depth: int):
            ind = "  " * depth
            rel_pos = tuple(b.origin[i] - parent_orig[i] for i in range(3))
            lines.append(f'{ind}<body name="{sanitize_prim_name(b.name)}" pos="{rel_pos[0]:.6f} {rel_pos[1]:.6f} {rel_pos[2]:.6f}">')
            lines.append(f'{ind}  <inertial pos="{b.com_local[0]:.4f} {b.com_local[1]:.4f} {b.com_local[2]:.4f}" mass="{b.mass_kg:.3f}" diaginertia="{b.diag_inertia[0]:.5f} {b.diag_inertia[1]:.5f} {b.diag_inertia[2]:.5f}"/>')
            j = joint_by_body1.get(b.name)
            if j:
                jtype = "slide" if j.joint_type == "prismatic" else "hinge"
                lim = f'limited="true" range="{j.limits[0]:.4f} {j.limits[1]:.4f}"' if j.limits is not None else 'limited="false"'
                if j.mode == "passive_free":
                    lines.append(f'{ind}  <joint name="{sanitize_prim_name(j.name)}" type="{jtype}" axis="{axis_vec[j.axis]}" {lim} damping="{j.mj_damping}" armature="{j.mj_armature}" frictionloss="{j.mj_frictionloss}"/>')
                else:
                    lines.append(f'{ind}  <joint name="{sanitize_prim_name(j.name)}" type="{jtype}" axis="{axis_vec[j.axis]}" {lim} damping="{j.mj_damping}" armature="{j.mj_armature}" frictionloss="{j.mj_frictionloss}" solreffriction="0.004 1" solimpfriction="0.995 0.999 0.001"/>')
            for mn, _, mb, mat in mesh_entries:
                if mb == b.name:
                    lines.append(f'{ind}  <geom name="vis_{mn}" class="vis" type="mesh" mesh="{mn}" material="{sanitize_prim_name(mat)}"/>')
            emit_cols(b.name, b.origin, ind + "  ")
            for ch in children.get(b.name, []):
                emit_body(ch, b.origin, depth + 1)
            lines.append(f"{ind}</body>")

        for root_b in children.get(None, []):
            emit_body(root_b, (0.0, 0.0, 0.0), 2)
        lines.append("  </worldbody>")
        if len(bodies) > 1:
            lines.append("  <contact>")
            for i in range(len(bodies)):
                for k in range(i + 1, len(bodies)):
                    lines.append(f'    <exclude body1="{sanitize_prim_name(bodies[i].name)}" body2="{sanitize_prim_name(bodies[k].name)}"/>')
            lines.append("  </contact>")
        eqs = [j for j in joints if j.coupled_to and j.coupling_polycoef]
        if eqs:
            lines.append("  <equality>")
            for j in eqs:
                pc = " ".join(f"{v:.6f}" for v in j.coupling_polycoef)
                lines.append(f'    <joint name="eq_{sanitize_prim_name(j.name)}" joint1="{sanitize_prim_name(j.name)}" joint2="{sanitize_prim_name(j.coupled_to)}" polycoef="{pc}" solref="0.02 1" solimp="0.95 0.99 0.001"/>')
            lines.append("  </equality>")
    elif asset_mode == "dynamic_prop":
        rb = bodies[0] if bodies else RigidBodyDef(sanitize_prim_name(model_name), (0.0, 0.0, 0.0), 1.0, (0.0, 0.0, 0.0), (0.05, 0.05, 0.05))
        bn = sanitize_prim_name(rb.name)
        lines.append(f'    <body name="{bn}" pos="{rb.origin[0]:.6f} {rb.origin[1]:.6f} {rb.origin[2]:.6f}">')
        lines.append(f'      <freejoint name="{bn}_free"/>')
        lines.append(f'      <inertial pos="{rb.com_local[0]:.4f} {rb.com_local[1]:.4f} {rb.com_local[2]:.4f}" mass="{rb.mass_kg:.3f}" diaginertia="{rb.diag_inertia[0]:.5f} {rb.diag_inertia[1]:.5f} {rb.diag_inertia[2]:.5f}"/>')
        for mn, _, mb, mat in mesh_entries:
            ox, oy, oz = orig_map.get(mb, (0.0, 0.0, 0.0))
            dx, dy, dz = ox - rb.origin[0], oy - rb.origin[1], oz - rb.origin[2]
            lines.append(f'      <geom name="vis_{mn}" class="vis" type="mesh" mesh="{mn}" material="{sanitize_prim_name(mat)}" pos="{dx:.6f} {dy:.6f} {dz:.6f}"/>')
        for b in bodies:
            emit_cols(b.name, rb.origin, "      ")
        lines += ["    </body>", "  </worldbody>"]
    else:
        tot_m = sum(b.mass_kg for b in bodies) or 10.0
        lines.append(f'    <body name="static_root" pos="0 0 0"><inertial pos="0 0 0.4" mass="{tot_m:.3f}" diaginertia="1 1 1"/>')
        for mn, _, bn, mat in mesh_entries:
            ox, oy, oz = orig_map.get(bn, (0.0, 0.0, 0.0))
            lines.append(f'      <geom name="vis_{mn}" class="vis" type="mesh" mesh="{mn}" material="{sanitize_prim_name(mat)}" pos="{ox:.6f} {oy:.6f} {oz:.6f}"/>')
        for b in bodies:
            emit_cols(b.name, (0.0, 0.0, 0.0), "      ")
        lines += ["    </body>", "  </worldbody>"]

    lines.append("</mujoco>")
    out = mj_dir / f"{sanitize_prim_name(model_name)}.xml"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def export_glb(out_path: Path, visuals: Sequence[MeshPart], materials: Sequence[MaterialDef], png_by_mat: Optional[Dict[str, bytes]] = None) -> None:
    """Export single-file Y-up right-handed glTF 2.0 (.glb) with optional embedded PNG textures."""
    png_by_mat = png_by_mat or {}
    mat_idx = {m.name: i for i, m in enumerate(materials)}
    buf, bvs, accs, imgs, texs = bytearray(), [], [], [], []

    def add_bv(raw: bytes, target: Optional[int] = None) -> int:
        while len(buf) % 4:
            buf.append(0)
        off = len(buf)
        buf.extend(raw)
        bv = {"buffer": 0, "byteOffset": off, "byteLength": len(raw)}
        if target is not None:
            bv["target"] = target
        bvs.append(bv)
        return len(bvs) - 1

    tex_idx_by_mat: Dict[str, int] = {}
    for mk, pb in png_by_mat.items():
        iv = add_bv(pb)
        imgs.append({"bufferView": iv, "mimeType": "image/png", "name": sanitize_prim_name(mk)})
        tex_idx_by_mat[mk] = len(texs)
        texs.append({"sampler": 0, "source": len(imgs) - 1})

    by_mat: Dict[str, List[MeshPart]] = {}
    for p in visuals:
        by_mat.setdefault(p.material, []).append(p)

    prims = []
    for m in materials:
        parts = by_mat.get(m.name, [])
        if not parts:
            continue
        ps, ns, us, ixs, off = [], [], [], [], 0
        for p in parts:
            # Z-up (x, y, z) -> Y-up glTF (x, z, -y) (det = +1)
            py = np.column_stack([p.positions[:, 0], p.positions[:, 2], -p.positions[:, 1]]).astype(np.float32)
            ny = np.column_stack([p.normals[:, 0], p.normals[:, 2], -p.normals[:, 1]]).astype(np.float32)
            ps.append(py); ns.append(ny); us.append(p.uvs.astype(np.float32)); ixs.append((p.indices + off).astype(np.uint32))
            off += len(py)
        P, N, U, I = np.vstack(ps), np.vstack(ns), np.vstack(us), np.concatenate(ixs)
        ap = len(accs); accs.append({"bufferView": add_bv(P.tobytes(), 34962), "componentType": 5126, "count": len(P), "type": "VEC3", "min": P.min(0).tolist(), "max": P.max(0).tolist()})
        an = len(accs); accs.append({"bufferView": add_bv(N.tobytes(), 34962), "componentType": 5126, "count": len(N), "type": "VEC3"})
        au = len(accs); accs.append({"bufferView": add_bv(U.tobytes(), 34962), "componentType": 5126, "count": len(U), "type": "VEC2"})
        ai = len(accs); accs.append({"bufferView": add_bv(I.tobytes(), 34963), "componentType": 5125, "count": len(I), "type": "SCALAR"})
        prims.append({"attributes": {"POSITION": ap, "NORMAL": an, "TEXCOORD_0": au}, "indices": ai, "material": mat_idx[m.name]})

    gltf_mats = []
    for m in materials:
        pbr: dict = {"metallicFactor": m.metallic, "roughnessFactor": m.roughness}
        if m.name in tex_idx_by_mat:
            pbr["baseColorTexture"] = {"index": tex_idx_by_mat[m.name]}
            pbr["baseColorFactor"] = [1.0, 1.0, 1.0, 1.0]
        else:
            pbr["baseColorFactor"] = [*m.base_color_rgb, 1.0]
        gltf_mats.append({"name": m.name, "pbrMetallicRoughness": pbr})

    while len(buf) % 4:
        buf.append(0)
    gltf: dict = {
        "asset": {"version": "2.0", "generator": "r2s_kit.exporters"},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": "AssetRoot", "mesh": 0}],
        "meshes": [{"name": "AssetMesh", "primitives": prims}],
        "materials": gltf_mats, "buffers": [{"byteLength": len(buf)}],
        "bufferViews": bvs, "accessors": accs,
    }
    if imgs:
        gltf["images"] = imgs
        gltf["textures"] = texs
        gltf["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]
    jb = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(jb) % 4:
        jb += b" "
    total = 12 + 8 + len(jb) + 8 + len(buf)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(struct.pack("<III", 0x46546C67, 2, total) + struct.pack("<II", len(jb), 0x4E4F534A) + jb + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf))


def render_mujoco_studio(
    xml_path: Path,
    out_dir: Path,
    cameras: Dict[str, Tuple[Sequence[float], Sequence[float], float]],
    width: int = 1280,
    height: int = 720,
) -> List[Path]:
    """Render clean studio-lit MuJoCo views with verified MjvCamera orientation & offscreen framebuffer."""
    import mujoco  # optional local runtime

    xml_text = xml_path.read_text(encoding="utf-8")
    vis_tag = f'<visual><global offwidth="{width}" offheight="{height}"/></visual>'
    studio_assets = (
        '<texture name="r2s_grid" type="2d" builtin="checker" width="512" height="512" rgb1="0.48 0.50 0.53" rgb2="0.45 0.47 0.50"/>'
        '<material name="r2s_grid_mat" texture="r2s_grid" texrepeat="36 36" specular="0.05" shininess="0.1" reflectance="0.0"/>'
        '<texture name="r2s_sky" type="skybox" builtin="gradient" width="64" height="256" rgb1="0.42 0.45 0.50" rgb2="0.28 0.31 0.36"/>'
    )
    studio_world = (
        '<light pos="2.5 -2.5 4.2" dir="-0.45 0.45 -0.78" diffuse="0.88 0.88 0.86" specular="0.35 0.35 0.35" castshadow="true"/>'
        '<light pos="-2.8 -1.8 2.6" dir="0.6 0.4 -0.6" diffuse="0.42 0.44 0.48" specular="0.15 0.15 0.15" castshadow="false"/>'
        '<geom name="r2s_floor" type="plane" size="12 12 0.05" material="r2s_grid_mat" contype="0" conaffinity="0"/>'
    )
    wrapped = xml_text.replace("<asset>", vis_tag + "\n<asset>\n" + studio_assets, 1)
    wrapped = wrapped.replace("<worldbody>", "<worldbody>\n" + studio_world, 1)
    wrapped = wrapped.replace('meshdir="."', f'meshdir="{xml_path.parent.as_posix()}"', 1)

    model = mujoco.MjModel.from_xml_string(wrapped)
    model.vis.headlight.ambient[:] = [0.28, 0.28, 0.30]
    model.vis.headlight.diffuse[:] = [0.35, 0.35, 0.35]
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)

    renderer = mujoco.Renderer(model, height=height, width=width)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for cname, (pos, tgt, fovy) in cameras.items():
        cam = mujoco.MjvCamera()
        cam.type = mujoco.mjtCamera.mjCAMERA_FREE
        d = np.array(tgt, dtype=float) - np.array(pos, dtype=float)
        dist = float(np.linalg.norm(d))
        cam.lookat[:] = tgt
        cam.distance = dist
        cam.azimuth = math.degrees(math.atan2(d[1], d[0]))
        cam.elevation = math.degrees(math.asin(max(-1.0, min(1.0, d[2] / dist))))
        model.vis.global_.fovy = fovy
        renderer.update_scene(data, camera=cam)
        dst = out_dir / f"{cname}.png"
        write_png_rgb(dst, renderer.render())
        written.append(dst)
    renderer.close()
    return written
