---
name: real-to-sim-asset
description: Build physics-reliable (G2/P2) Real-to-Sim digital twin assets (OpenUSD + MuJoCo + GLB + transparent delivery card) from capture videos, with single-file Cloud Brain entry, guided blind-then-reflect workflow, and mandatory dual-engine verification (MuJoCo + native Isaac Sim PhysX).
---

# Real-to-Sim Asset Skill (v2.1 · `/no-prose`)

Cloud Brain Entry (SINGLE FILE): **read ONLY this `SKILL.md`**.
All typed contracts, `exporters.py` `PUBLIC_API` signatures, and compact JSON schemas are embedded in the auto-synced fenced block at the bottom of this file via `scripts/sync_skill_contract.py` — no second URL is required. All quality rules are enforced by scripts, not prose.

## 1. Guided 5-Step Workflow (`S0 → S4`)

Always announce the current step in plain language before acting. Never overwhelm non-expert users with jargon.

- **`S0_INTAKE` (Ask for Video, Asset Identity, Track & Mode)**
  - If no video is provided yet, ask in one plain sentence: *"请先发给我物体的环拍视频！"*
  - Once video is received, concisely confirm **two items**:
    1. **新建还是升级既有资产**：确认是全新物理对象（分配新 ID `lowercase-kebab-001`），还是升级仓库已有旧资产（请提供既有资产 ID，如 `cardboard-box-001`；同物体递增版本 `v0.2`，严禁覆盖 `v0.1`）。
    2. **工作路径（Track）与资产物理模式（Mode）**：
       - **Track 1 (`blind_then_reflect`, default for benchmarking)**：先纯凭视频盲推初版 → 出初版多视角预览图 → 再核对实测尺寸并联动修正。
       - **Track 2 (`direct_with_dims`)**：视频与实测尺寸一起提供，一步直出。
       - **Track 3 (`blind_only`)**：暂无实测尺寸，诚实标注 `blind_video_inference` + 宽 RL DR 区间。
       - **资产模式 (`ASSET_MODES`)**：`static_support`（桌/货架/笼车等承重支撑体）vs `dynamic_prop`（瓦楞纸箱/框架布箱等可搬运动态物体）。

- **`S1_DRAFT` (Video Forensics + Minimal Code Generation + Preview Gate)**
  - Write `source/spec.json` (every dimension/mass/friction tagged `measured|provided|estimated|assumed`; unverified load capacity e.g. `50-60 kg` MUST be tagged `assumed` + `"未验证假设"`).
  - **Track 1 盲猜基线必存**：必须同时落盘一份只读盲猜基线 `source/spec_blind.json`（或由本地执行 `python3 scripts/workflow_tools.py snapshot-blind --spec <ver>/source/spec.json`），防止 `S2_REFLECT` 丢基线。
  - Write `source/build_<asset>.py` (~100–150 lines) importing `scripts/r2s_kit/exporters.py` (`PUBLIC_API` listed in §4). Do NOT overwrite existing repo-level `manifest.json` during geometry rebuilds.
  - **v2.1 通用物理建模规则（消除升降桌过拟合）**：
    - **自由被动关节**（笼车门铰链、流利条滚轮）：使用 `JointDef.passive_free(...)`（无高刚度驱动、不焊死；滚轮无限旋转传 `limits=None`）。
    - **跨引擎碰撞差异**（如流利条滚轮在 MuJoCo 用 `sphere`、OpenUSD 用 `cylinder`）：通过 `CollisionPrim.engine_override`（`"mujoco_only"` / `"usd_only"`）精确声明，并在 `DELIVERY_CARD.md` 如实披露。
    - **柔顺 / 易形变布箱**（框架布箱等 `dynamic_prop`）：通过 `PhysicsMaterialDef(mj_solref=..., mj_solimp=...)` 配合 RL DR 区间实现柔顺刚体代理，并在交付卡诚实披露非大形变布料仿真。
  - Write `provenance_scorecard.json` matching `assets/provenance_scorecard.template.json` (ALL 11 `methods[]` with explicit adopted/skipped reasons — enforced by `workflow_tools.py sync`).
  - **Explicit user report + mandatory `HANDOFF_TO_LOCAL` preview gate**: state current step, summarize methods adopted vs skipped, list top 3–5 dimensions to measure, and **end `S1_DRAFT` with a `HANDOFF_TO_LOCAL` block** instructing the local agent to run `build_<asset>.py` + `render_mujoco_studio` in `/tmp/` sandbox. **Inspect draft multi-view preview renders BEFORE advancing** (Track 1 → `S2_REFLECT`; Track 2 `direct_with_dims` & Track 3 `blind_only` skip `S2_REFLECT` → `S3_VERIFY`).

- **`S2_REFLECT` (Measurement Reveal & Cascade Correction — Track 1 Only)**
  - Only after inspecting S1 draft preview renders, remind the user: *"初版模型和预览图已出，现在可以把真实测量尺寸发给我了，我来核算猜错多少并联动修正。"*
  - Run:
    ```bash
    python3 scripts/workflow_tools.py reflect \
      --old-spec <ver>/source/spec_blind.json \
      --new-spec <ver>/source/spec.json \
      --scorecard <ver>/provenance_scorecard.json
    ```
  - Apply cascade fixes (support height, overlap, joint limits, COM, camera targets), rebuild via `HANDOFF_TO_LOCAL`, and **re-render + inspect updated preview renders before entering `S3_VERIFY`**.

- **`S3_VERIFY` (Mandatory Dual-Engine Physics Gates + Dual-Mode Commands)**
  - **Both MuJoCo AND Native Isaac Sim PhysX are MANDATORY** for graduation. Select `<mode>` ∈ `{static_support, dynamic_prop}`:
    - **`--mode static_support`**（桌/架/笼车）：静置 3 s 漂移 + `2.2 kg` 顶载稳定；预检仅对带驱动/自锁的竖直 `prismatic` 关节做重力下沉（`≤ 1.0 mm`）检查，放行无驱动的 `passive_free` 自由铰链/滚轮。
    - **`--mode dynamic_prop`**（纸箱/框架布箱）：静置 3 s + `0.15 m` 自由跌落稳停 + 侧推滑停 + 双箱堆叠；预检校核 `mass > 0`、合法 Prim 名、有效碰撞体与摩擦一致性。
  - Path convention: v2.1 assets output OpenUSD to `<ver>/models/usd/<name>.usda` (legacy `<ver>/models/isaac/<name>.usda` remains 100% compatible with preflight & bundle audit).
  - Local sandbox execution (local agent auto-fixes mechanical venv/compiler errors up to 3 retries):
    1. `python3 scripts/check_usd_physics_preflight.py --usd <ver>/models/usd/<name>.usda --spec <ver>/source/spec.json --builder <ver>/source/build_<name>.py --mode <mode>`
    2. `python3 scripts/run_physics_gate.py --mjcf <ver>/models/mujoco/<name>.xml --mode <mode> --output <ver>/evidence/physics_selfcheck.json`
    3. `python3 scripts/audit_asset_bundle.py --asset-dir <ver> --output <ver>/evidence/audit_bundle.json`
    4. `python3 scripts/workflow_tools.py sync --version-dir <ver>`
    5. `python3 scripts/render_delivery_card.py --scorecard <ver>/provenance_scorecard.json --output <ver>/DELIVERY_CARD.md`
  - **Two-tier graduation & GPU Isaac Sim PhysX handoff**:
    - MuJoCo PASS + Isaac `NOT_RUN` → local preview ONLY; delivery card stamps **`⚠️ 尚未完工（半成品草稿）：缺必考项 Isaac Sim 原生 PhysX 测试`**.
    - GPU server runs native Isaac Sim PhysX verification (`dt=0.002 s`, `1500` steps, `UsdPhysicsMaterial` parity; `--mode static_support` checks static + articulated with `2.2 kg` top load, `--mode dynamic_prop` checks `0.15 m` drop settle + lateral push slide-stop) and emits JSON report(s), then sanitize & re-sync:
      ```bash
      python3 scripts/workflow_tools.py sanitize-isaac \
        --static <isaac_static.json> \
        --articulated <isaac_articulated.json> \
        --output <ver>/evidence/isaac_physx_selfcheck.json
      python3 scripts/workflow_tools.py sync --version-dir <ver>
      python3 scripts/render_delivery_card.py --scorecard <ver>/provenance_scorecard.json --output <ver>/DELIVERY_CARD.md
      ```
      *(For non-articulated `dynamic_prop`, pass the single dynamic PhysX report to both `--static` and `--articulated`.)* Both PASS → stamps **`✅ 双引擎全通关完工`**.

- **`S4_DELIVER` (30-Second Human Review, Repo Landing & Contract Sync)**
  - Present 3–4 multi-view renders + `DELIVERY_CARD.md`.
  - After human approval, land verified bundle into target asset repo (never mutate archived versions, never commit raw videos / `.exr` / personal paths / private tokens, total bundle `<= 10 MB`).
  - **Skill 仓库维护铁律**：任何改动 `scripts/r2s_kit/` 或 `assets/*.template.json` 后，必须运行 `python3 scripts/sync_skill_contract.py --write` 并通过 `python3 scripts/sync_skill_contract.py --check`（校验围栏区逐字节一致、围栏外正文 `<= 200` 行且全文件 `<= 450` 行）。

## 2. Split-Brain Handoff Rule (Cloud Brain ↔ Local Executor)

When Cloud Brain has no local shell:
- Cloud Brain MUST end every execution turn with a single copy-pasteable `HANDOFF_TO_LOCAL` block + at most 4 image paths to return.
- Cloud Brain MUST NEVER fabricate physics results; unexecuted checks remain `NOT_RUN`.
- Local Executor handles mechanical fixes (venv/`uv` selection, `py_compile`, file copying) autonomously and returns concise JSON/logs + renders.

## 3. References
- `references/gp-standards-and-gates.md` (G0–G3 / P0–P3 definitions)
- `references/friction-and-dr-priors.md` (material friction & RL DR intervals)
- `references/tech-radar.md` (modeling backends & trade-offs)

## 4. Embedded v2.1 Contract & Exporter Signatures (Auto-Synced)

<!-- BEGIN:AUTO_CONTRACT -->
> Auto-generated by `python3 scripts/sync_skill_contract.py --write`. Do not edit manually; verify with `--check`.

### 4.1 Core Constants (`scripts/r2s_kit/contract.py`)
```python
CREATION_MODES = ('blind_video_inference', 'forensic_catalog_anchored', 'field_measured', 'partner_spec_driven')
TRACKS = ('blind_then_reflect', 'direct_with_dims', 'blind_only')
ASSET_MODES = ('static_support', 'dynamic_prop')
SOURCE_TAGS = ('measured', 'provided', 'estimated', 'assumed')
USD_PREFLIGHT = {'max_gravity_sag_m': 0.001, 'test_load_kg': 2.2, 'gravity_mps2': 9.81, 'friction_tol': 0.005, 'prim_name_regex': '^[A-Za-z_][A-Za-z0-9_]*$'}
METHOD_KEYS_11 = ('video_frame_extraction', 'forensic_model_or_standard_part_inference', 'geometry_pure_python_cad', 'geometry_sculta', 'geometry_headless_blender', 'geometry_3d_scan_or_3dgs', 'surface_pbr_texture', 'analytic_collision_separation', 'compliant_deformable_contact_approximation', 'mujoco_physics_gate', 'isaac_native_physx')
```

### 4.2 All 6 Dataclasses (`scripts/r2s_kit/contract.py`)
```python
@dataclass
class MeshPart:
    name: str
    body: str
    material: str
    positions: np.ndarray  # (N, 3) float32 world Z-up (meters)
    normals: np.ndarray    # (N, 3) float32
    uvs: np.ndarray        # (N, 2) float32
    indices: np.ndarray    # (M,) uint32 CCW outward

@dataclass
class CollisionPrim:
    name: str
    body: str
    shape: Literal["box", "cylinder", "sphere", "capsule"]
    pos: Tuple[float, float, float]          # world Z-up center (meters)
    size: Tuple[float, ...]                  # half-extents (m): box=(hx,hy,hz); cylinder=(r,half_h); sphere=(r,); capsule=(r,half_cyl_len) [total=2*half_cyl_len+2*r]
    axis: str = "Z"                          # for cylinder/capsule: "X" | "Y" | "Z"
    physics_material: str = "DefaultPhysicsMaterial"
    engine_override: Optional[Literal["mujoco_only", "usd_only"]] = None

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
    mj_solref: Optional[Tuple[float, float]] = None          # e.g. (0.04, 1.0) for compliant fabric box
    mj_solimp: Optional[Tuple[float, float, float]] = None   # e.g. (0.85, 0.95, 0.002)
    mj_condim: int = 3                                       # 3=sliding+torsion; set 4/6 for rolling resistance
    mj_rolling_friction: float = 0.0                         # MuJoCo 3rd friction entry when > 0

@dataclass
class RigidBodyDef:
    name: str
    origin: Tuple[float, float, float]       # world Z-up body frame origin (meters)
    mass_kg: float
    com_local: Tuple[float, float, float]
    diag_inertia: Tuple[float, float, float]
    parent: Optional[str] = None             # None means child of world/root

@dataclass
class JointDef:
    name: str
    joint_type: Literal["fixed", "prismatic", "revolute"]
    body0: Optional[str]                     # None for world-fixed joint
    body1: str
    axis: str = "Z"                          # "X" | "Y" | "Z"
    local_pos0: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    local_pos1: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    limits: Optional[Tuple[float, float]] = None  # meters (prismatic) or radians (revolute); None => unlimited
    usd_stiffness: float = 1_000_000.0       # prismatic self-locking default keeps sag < 0.2 mm
    usd_damping: float = 12_000.0
    mj_damping: float = 500.0
    mj_armature: float = 50.0
    mj_frictionloss: float = 2000.0
    coupled_to: Optional[str] = None         # optional MJCF equality coupling target joint
    coupling_polycoef: Optional[Tuple[float, float, float, float, float]] = None
    mode: Literal["self_locking", "driven", "passive_free"] = "self_locking"
    usd_max_force: float = 0.0               # > 0 writes drive:*:physics:maxForce in OpenUSD
    # Factory: JointDef.passive_free(name: str, joint_type: Literal['prismatic', 'revolute'], body0: Optional[str], body1: str, axis: str = 'Z', local_pos0: Tuple[float, float, float] = (0.0, 0.0, 0.0), local_pos1: Tuple[float, float, float] = (0.0, 0.0, 0.0), limits: Optional[Tuple[float, float]] = None, mj_damping: float = 0.0001, usd_damping: float = 0.0001) -> 'JointDef'
    #   Build an unactuated free joint (e.g. cage door hinge or unlimited flow-rack roller).
```

### 4.3 Exporter `PUBLIC_API` Signatures (`scripts/r2s_kit/exporters.py`)
```python
write_png_rgb(path: Path, img: np.ndarray) -> bytes  # Write an (H,W,3) uint8 RGB NumPy array to a PNG file and return raw PNG bytes.
generate_matte_png(path: Path, base_rgb: Tuple[int, int, int] = (239, 240, 236), size: int = 512, seed: int = 42) -> bytes  # Generate a deterministic procedural matte RGB PNG texture (<=1024 px, zero EXR).
make_box(name: str, body: str, mat: str, sx: float, sy: float, sz: float, cx: float, cy: float, cz: float, rx: float = 0.0, ry: float = 0.0, rz: float = 0.0) -> MeshPart  # Build Z-up CCW box mesh with FULL extents (sx, sy, sz) m centered at (cx, cy, cz) m.
make_cylinder(name: str, body: str, mat: str, radius: float, height: float, cx: float, cy: float, cz: float, axis: str = 'Z', segments: int = 20, rib_count: int = 0, rib_amp: float = 0.0) -> MeshPart  # Build Z-up CCW cylinder mesh with radius & FULL height (m) along axis X|Y|Z.
make_sphere(name: str, body: str, mat: str, radius: float, cx: float, cy: float, cz: float, rings: int = 12, segments: int = 20) -> MeshPart  # Build Z-up CCW UV-sphere mesh with radius (m) centered at (cx, cy, cz) m.
make_capsule(name: str, body: str, mat: str, radius: float, cylinder_length: float, cx: float, cy: float, cz: float, axis: str = 'Z', rings: int = 8, segments: int = 20) -> MeshPart  # Build Z-up CCW capsule mesh with radius & FULL cylinder_length (m; total=cylinder_length+2*radius) along axis X|Y|Z.
make_rounded_rect_prism(name: str, body: str, mat: str, sx: float, sy: float, sz: float, radius: float, cx: float, cy: float, cz: float, corner_segs: int = 8, bevel: float = 0.0, split_top_mat: Optional[str] = None) -> List[MeshPart]  # Build Z-up rounded-rectangle prism with FULL extents (sx, sy, sz) & corner radius (m); optionally splits top material.
make_prism_xz(name: str, body: str, mat: str, poly_ccw: Sequence[Tuple[float, float]], width_y: float, cy: float) -> MeshPart  # Extrude a CCW XZ polygon along Y by FULL width_y (m) centered at cy (m).
write_binary_stl(path: Path, parts: Sequence[MeshPart], origin: Tuple[float, float, float]) -> None  # Merge MeshParts relative to body origin (m) and write a binary STL mesh.
export_usda(out_path: Path, root_name: str, visuals: Sequence[MeshPart], collisions: Sequence[CollisionPrim], materials: Sequence[MaterialDef], physics_materials: Sequence[PhysicsMaterialDef], articulated: bool, bodies: Sequence[RigidBodyDef] = (), joints: Sequence[JointDef] = (), asset_mode: str = 'static_support') -> None  # Export OpenUSD (.usda): skips mujoco_only prims, omits DriveAPI on passive_free joints, and authors RigidBodyAPI/MassAPI on root when articulated=False and asset_mode='dynamic_prop'.
export_mujoco(mj_dir: Path, model_name: str, visuals: Sequence[MeshPart], collisions: Sequence[CollisionPrim], materials: Sequence[MaterialDef], bodies: Sequence[RigidBodyDef], joints: Sequence[JointDef], sliding_mu: float, articulated: bool = True, physics_materials: Sequence[PhysicsMaterialDef] = (), asset_mode: str = 'static_support') -> Path  # Export MuJoCo MJCF: skips usd_only prims, overrides sliding_mu with per-geom PhysicsMaterialDef (solref/solimp/condim/rolling), and emits <freejoint/> when articulated=False and asset_mode='dynamic_prop'.
export_glb(out_path: Path, visuals: Sequence[MeshPart], materials: Sequence[MaterialDef], png_by_mat: Optional[Dict[str, bytes]] = None) -> None  # Export single-file Y-up right-handed glTF 2.0 (.glb) with optional embedded PNG textures.
render_mujoco_studio(xml_path: Path, out_dir: Path, cameras: Dict[str, Tuple[Sequence[float], Sequence[float], float]], width: int = 1280, height: int = 720) -> List[Path]  # Render clean studio-lit MuJoCo views with verified MjvCamera orientation & offscreen framebuffer.
```

### 4.4 Compact JSON Schemas (`assets/spec.template.json` & `assets/provenance_scorecard.template.json`)
```yaml
# source/spec.json (every scalar carries {value, source in SOURCE_TAGS, note})
schema_version: <str>
asset_id: <str>
version: <str>
creation_mode: <str>  # CREATION_MODES
source_class: <str>  # real|incidental|imagination|unknown
coordinate_system: {handedness: <str>, up_axis: <str>, units: <str>, origin: <str>}
dimensions:
  overall: {length_x_m: <float> {value, source, note}, depth_y_m: <float> {value, source, note}, height_z_m: <float> {value, source, note}}
  key_surfaces[]: {name: <str>, value_m: <float>, source: <str>, note: <str>}
mass_inertia: {mass_kg: <float> {value, source, note}, load_design_kg: <str> {value, source, note}, inertia_kg_m2: <list[float]> {value, source, note}}
friction: {sliding_mu: <float> {value, source, note}, restitution: <float> {value, source, note}}
rl_domain_randomization: {friction: [min, max] {range, source, note}, size_scale: [min, max] {range, source, note}, mass_scale: [min, max] {range, source, note}}
joints_or_compliance:
  movable_joints[]:
    name: <str>
    type: <str>
    range_rad: [<float>]
    source: <str>
    note: <str>
  deformable:
    is_deformable: <bool>
    approach: <str>
    contact_model:
      solref: [<float>]
      solimp: [<float>]
      source: <str>
      note: <str>
notes: [<str>]

# provenance_scorecard.json (methods[] MUST cover all 11 METHOD_KEYS_11)
schema_version: <str>
asset:
  asset_id: <str>
  label: <str>
  version: <str>
  source_class: <str>
  creation_mode: <str>
  creation_mode_note: <str>
  geometry_grade: <str>
  physics_grade: <str>
  version_tag: <str>
  bundle_size_mb: <float>
  produced_at: <str>
methods[]: {key: <str>, name: <str>, status: <str>, note: <str>}  # 11 required keys; status in adopted|not_adopted|not_applicable
external_inputs:  # training_critical[>=5], non_training_details[>=3]
  training_critical[]: {key: <str>, item: <str>, status: <str>, source: <str>, note: <str>}
  non_training_details[]: {key: <str>, item: <str>, status: <str>, source: <str>, note: <str>}
delta_ledger[]: {item: <str>, metric: <str>, unit: <str>, baseline_label: <str>, baseline_value: <float>, reference_label: <str>, reference_value: <float>, note: <str>}
delta_flag_threshold_pct: <float>
physics_gate:  # mode in ASSET_MODES; isaac_native_physx=NOT_RUN until GPU PhysX
  mujoco_version: <str>
  mode: <str>
  dt_s: <float>
  overall_status: <str>
  isaac_native_physx: <str>
  isaac_evidence: <str>
  tests[]:
    test_id: <str>
    status: <str>
    summary: <str>
    metrics: {}
dr_recommendations:
  friction: [min, max] {range, note}
  size_scale: [min, max] {range, note}
  mass_scale: [min, max] {range, note}
  extra: []
limitations: [<str>]
pending_items: [<str>]
```
<!-- END:AUTO_CONTRACT -->
