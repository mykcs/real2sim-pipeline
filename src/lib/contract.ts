/** Typed API & data contracts for Real-to-Sim Asset Skill v2.0 (Code IS the Spec). */

export const CREATION_MODES = [
  "blind_video_inference",
  "forensic_catalog_anchored",
  "field_measured",
  "partner_spec_driven",
] as const;

export const SOURCE_TAGS = ["measured", "provided", "estimated", "assumed"] as const;

export const TRACKS = ["blind_then_reflect", "direct_with_dims", "blind_only"] as const;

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
  max_gravity_sag_m: 0.001, // (upper_mass + 2.2) * 9.81 / stiffness <= 1.0 mm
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

export interface CollisionPrim {
  name: string;
  body: string;
  shape: "box" | "cylinder";
  pos: Vec3;
  size: [number, number, number] | [number, number]; // box: (hx, hy, hz); cylinder: (radius, half_height)
  axis?: "X" | "Y" | "Z";
  physics_material?: string;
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
}

export interface RigidBodyDef {
  name: string;
  origin: Vec3;
  mass_kg: number;
  com_local: Vec3;
  diag_inertia: Vec3;
  parent?: string | null;
}

export interface JointDef {
  name: string;
  joint_type: "fixed" | "prismatic" | "revolute";
  body0: string | null;
  body1: string;
  axis?: "X" | "Y" | "Z";
  local_pos0?: Vec3;
  local_pos1?: Vec3;
  limits?: [number, number] | null;
  usd_stiffness?: number;
  usd_damping?: number;
  mj_damping?: number;
  mj_armature?: number;
  mj_frictionloss?: number;
  coupled_to?: string | null;
  coupling_polycoef?: [number, number, number, number, number] | null;
}
