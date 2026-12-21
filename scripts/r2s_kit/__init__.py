"""Reusable Real-to-Sim parametric geometry & multi-engine export toolkit (pure stdlib + NumPy)."""
from __future__ import annotations

from .contract import (
    ASSET_MODES,
    ASSET_ROLES,
    BUNDLE_RECOMMENDED_MAX_MB,
    CREATION_MODES,
    METHOD_KEYS,
    SOURCE_TAGS,
    TRACKS,
    USD_PREFLIGHT,
    CollisionPrim,
    JointDef,
    MaterialDef,
    MeshPart,
    PhysicsMaterialDef,
    RigidBodyDef,
    sanitize_prim_name,
)

_EXPORTER_NAMES = {
    "PUBLIC_API",
    "export_glb",
    "export_mujoco",
    "export_usda",
    "generate_matte_png",
    "make_box",
    "make_capsule",
    "make_cylinder",
    "make_prism_xz",
    "make_rounded_rect_prism",
    "make_sphere",
    "render_mujoco_studio",
    "write_binary_stl",
    "write_png_rgb",
}


def __getattr__(name: str):
    if name in _EXPORTER_NAMES:
        from . import exporters
        return getattr(exporters, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "ASSET_MODES", "ASSET_ROLES", "BUNDLE_RECOMMENDED_MAX_MB", "CREATION_MODES", "METHOD_KEYS", "PUBLIC_API",
    "SOURCE_TAGS", "TRACKS", "USD_PREFLIGHT",
    "CollisionPrim", "JointDef", "MaterialDef", "MeshPart", "PhysicsMaterialDef", "RigidBodyDef",
    "sanitize_prim_name", "export_glb", "export_mujoco", "export_usda",
    "generate_matte_png", "make_box", "make_capsule", "make_cylinder", "make_prism_xz",
    "make_rounded_rect_prism", "make_sphere", "render_mujoco_studio", "write_binary_stl", "write_png_rgb",
]
