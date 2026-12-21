#!/usr/bin/env python3
"""Typed API & data contracts for Real-to-Sim Asset Skill v2.0 (Code IS the Spec)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

CREATION_MODES = (
    "blind_video_inference",
    "forensic_catalog_anchored",
    "field_measured",
    "partner_spec_driven",
)

SOURCE_TAGS = ("measured", "provided", "estimated", "assumed")

TRACKS = ("blind_then_reflect", "direct_with_dims", "blind_only")

# All 11 technology methods MUST be explicitly reported (adopted | not_adopted | not_applicable)
METHOD_KEYS: Tuple[Tuple[str, str], ...] = (
    ("video_frame_extraction", "视频抽帧解析"),
    ("forensic_model_or_standard_part_inference", "侦探级型号/标准件反推"),
    ("geometry_pure_python_cad", "几何建模后端：纯 Python 参数化 CAD"),
    ("geometry_sculta", "几何建模后端：Sculta（Rust 无头 B-rep / GLB）"),
    ("geometry_headless_blender", "几何建模后端：Headless Blender（bpy）"),
    ("geometry_3d_scan_or_3dgs", "几何建模后端：3D 扫描 / 3DGS"),
    ("surface_pbr_texture", "表面 PBR 纹理"),
    ("analytic_collision_separation", "解析碰撞分离"),
    ("compliant_deformable_contact_approximation", "柔顺 / 易形变接触近似"),
    ("mujoco_physics_gate", "MuJoCo 确定性物理体检（必考）"),
    ("isaac_native_physx", "Isaac Sim 原生 PhysX 体检（必考）"),
)

# Static preflight thresholds enforced BEFORE uploading to GPU server
USD_PREFLIGHT = {
    "max_gravity_sag_m": 0.001,   # (upper_mass + 2.2) * 9.81 / stiffness <= 1.0 mm
    "test_load_kg": 2.2,
    "gravity_mps2": 9.81,
    "friction_tol": 0.005,
    "prim_name_regex": r"^[A-Za-z_][A-Za-z0-9_]*$",
}


def sanitize_prim_name(raw: str) -> str:
    """Convert arbitrary string into a guaranteed usdchecker-valid USD prim name."""
    s = raw.replace("-", "_m_").replace(".", "p")
    s = re.sub(r"[^A-Za-z0-9_]", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    if not s or s[0].isdigit():
        s = "p_" + s
    return s


@dataclass
class MeshPart:
    name: str
    body: str
    material: str
    positions: np.ndarray  # (N, 3) float32 world Z-up
    normals: np.ndarray    # (N, 3) float32
    uvs: np.ndarray        # (N, 2) float32
    indices: np.ndarray    # (M,) uint32 CCW outward


@dataclass
class CollisionPrim:
    name: str
    body: str
    shape: str                               # "box" | "cylinder"
    pos: Tuple[float, float, float]          # world Z-up center
    size: Tuple[float, ...]                  # box: (hx, hy, hz); cylinder: (radius, half_height)
    axis: str = "Z"                          # for cylinder: "X" | "Y" | "Z"
    physics_material: str = "DefaultPhysicsMaterial"


@dataclass
class MaterialDef:
    name: str
    base_color_rgb: Tuple[float, float, float]
    roughness: float = 0.45
    metallic: float = 0.0
    texture_rel: Optional[str] = None        # relative path from .usda, e.g. "textures/top.png"


@dataclass
class PhysicsMaterialDef:
    name: str
    static_friction: float
    dynamic_friction: float
    restitution: float = 0.05


@dataclass
class RigidBodyDef:
    name: str
    origin: Tuple[float, float, float]       # world Z-up body frame origin
    mass_kg: float
    com_local: Tuple[float, float, float]
    diag_inertia: Tuple[float, float, float]
    parent: Optional[str] = None             # None means child of world/root


@dataclass
class JointDef:
    name: str
    joint_type: str                          # "fixed" | "prismatic" | "revolute"
    body0: Optional[str]                     # None for world-fixed joint
    body1: str
    axis: str = "Z"                          # "X" | "Y" | "Z"
    local_pos0: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    local_pos1: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    limits: Optional[Tuple[float, float]] = None  # meters for prismatic; radians for revolute
    usd_stiffness: float = 1_000_000.0       # prismatic default keeps sag < 0.2 mm
    usd_damping: float = 12_000.0
    mj_damping: float = 500.0
    mj_armature: float = 50.0
    mj_frictionloss: float = 2000.0
    coupled_to: Optional[str] = None         # optional MJCF equality coupling target joint
    coupling_polycoef: Optional[Tuple[float, float, float, float, float]] = None
