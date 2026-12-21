/** Typed API & data contracts for Real-to-Sim Asset Skill v2.1 (Companion Web Mirror). */

export const CREATION_MODES = [
  "blind_video_inference",
  "forensic_catalog_anchored",
  "field_measured",
  "partner_spec_driven",
  "ai_imagination_synthetic",
] as const;

export const SOURCE_TAGS = ["measured", "provided", "estimated", "assumed"] as const;

export const TRACKS = ["blind_then_reflect", "direct_with_dims", "blind_only"] as const;

export const ASSET_MODES = ["static_support", "dynamic_prop"] as const;
export type AssetMode = (typeof ASSET_MODES)[number];

export const ASSET_ROLES = [
  "dynamic_prop",
  "static_support",
  "mechanism_without_hardware",
  "visual_context_prop",
] as const;
export type AssetRole = (typeof ASSET_ROLES)[number];

/** Recommended bundle size threshold (MB): soft WARN only, never hard FAIL */
export const BUNDLE_RECOMMENDED_MAX_MB = 100.0;

/** All 11 technology methods MUST be explicitly reported (adopted | not_adopted | not_applicable) */
export const METHOD_KEYS: ReadonlyArray<readonly [string, string]> = [
  ["video_frame_extraction", "视频抽帧解析"],
  ["forensic_model_or_standard_part_inference", "侦探级型号/标准件反推"],
  ["geometry_pure_python_cad", "几何建模后端：纯 Python 参数化 CAD"],
  ["geometry_sculta", "几何建模后端：Sculta（Rust 无头 B-rep / GLB）"],
  ["geometry_headless_blender", "几何建模后端：Headless Blender（bpy）"],
  ["geometry_3d_scan_or_3dgs", "几何建模后端：3D 扫描 / 3DGS"],
  ["surface_pbr_texture", "表面 PBR 纹理"],
  ["analytic_collision_separation", "解析碰撞分离"],
  ["compliant_deformable_contact_approximation", "柔顺 / 易形变接触近似"],
  ["mujoco_physics_gate", "MuJoCo 确定性物理体检（必考）"],
  ["isaac_native_physx", "Isaac Sim 原生 PhysX 体检（必考）"],
];

/** Static preflight thresholds enforced BEFORE uploading to GPU server */
export const USD_PREFLIGHT = {
  max_gravity_sag_m: 0.001, // (upper_mass + 2.2) * 9.81 / stiffness <= 1.0 mm (vertical driven prismatic only)
  test_load_kg: 2.2,
  gravity_mps2: 9.81,
  friction_tol: 0.005,
  prim_name_regex: /^[A-Za-z_][A-Za-z0-9_]*$/,
} as const;

/** Convert arbitrary string into a guaranteed usdchecker-valid USD prim name. */
export function sanitizePrimName(raw: string): string {
  let s = raw.replaceAll("-", "_m_").replaceAll(".", "p");
  s = s.replace(/[^A-Za-z0-9_]/g, "_");
  s = s.replace(/_+/g, "_").replace(/^_+|_+$/g, "");
  if (!s || /^[0-9]/.test(s)) {
    s = "p_" + s;
  }
  return s;
}

export type Vec3 = [number, number, number];
export type Vec2 = [number, number];

export interface MeshPart {
  name: string;
  body: string;
  material: string;
  positions: Float32Array; // (N * 3) world Z-up
  normals: Float32Array;   // (N * 3)
  uvs: Float32Array;       // (N * 2)
  indices: Uint32Array;    // (M) CCW outward
}

/**
 * Unambiguous meter-unit collision primitive convention (v2.1):
 * - "box": full extents (lx, ly, lz) in meters
 * - "cylinder": (radius, height, 0.0) along axis
 * - "sphere": (radius, 0.0, 0.0)
 * - "capsule": (radius, cylinder_length, 0.0) along axis (total length = cylinder_length + 2 * radius)
 */
export interface CollisionPrim {
  name: string;
  body: string;
  shape: "box" | "cylinder" | "sphere" | "capsule";
  pos: Vec3;
  size: Vec3;
  axis?: "X" | "Y" | "Z";
  physics_material?: string;
  engine_override?: "mujoco_only" | "usd_only" | null;
}

export interface MaterialDef {
  name: string;
  base_color_rgb: Vec3;
  roughness?: number;
  metallic?: number;
  texture_rel?: string | null;
}

export interface PhysicsMaterialDef {
  name: string;
  static_friction: number;
  dynamic_friction: number;
  restitution?: number;
  mj_solref?: [number, number] | null;
  mj_solimp?: [number, number, number] | null;
  mj_condim?: number;
  mj_rolling_friction?: number;
}

export interface RigidBodyDef {
  name: string;
  origin: Vec3;
  mass_kg: number;
  com_local: Vec3;
  diag_inertia: Vec3;
  parent?: string | null;
}

export type JointMode = "self_locking" | "driven" | "passive_free";

export interface JointDef {
  name: string;
  joint_type: "fixed" | "prismatic" | "revolute";
  body0: string | null;
  body1: string;
  axis?: "X" | "Y" | "Z";
  local_pos0?: Vec3;
  local_pos1?: Vec3;
  limits?: [number, number] | null;
  mode?: JointMode;
  usd_stiffness?: number;
  usd_damping?: number;
  usd_max_force?: number;
  mj_damping?: number;
  mj_armature?: number;
  mj_frictionloss?: number;
  coupled_to?: string | null;
  coupling_polycoef?: [number, number, number, number, number] | null;
}

/** Factory matching Python JointDef.passive_free(...) for free hinges and flow-rack rollers. */
export function createPassiveFreeJoint(params: {
  name: string;
  joint_type: "prismatic" | "revolute";
  parent_body: string;
  child_body: string;
  axis: "X" | "Y" | "Z";
  pos: Vec3;
  limits?: [number, number] | null;
  mj_damping?: number;
  usd_damping?: number;
}): JointDef {
  return {
    name: params.name,
    joint_type: params.joint_type,
    body0: params.parent_body,
    body1: params.child_body,
    axis: params.axis,
    local_pos0: params.pos,
    local_pos1: [0, 0, 0],
    limits: params.limits ?? null,
    mode: "passive_free",
    mj_damping: params.mj_damping ?? 1e-4,
    mj_frictionloss: 0.0,
    mj_armature: 0.0,
    usd_stiffness: 0.0,
    usd_damping: params.usd_damping ?? 1e-4,
    usd_max_force: 0.0,
  };
}
