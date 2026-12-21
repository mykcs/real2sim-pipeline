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
  - **Explicit user report + mandatory `HANDOFF_TO_LOCAL` preview gate**: state current step, summarize methods adopted vs skipped, list top 3–5 dimensions to measure, and **end `S1_DRAFT` with a `HANDOFF_TO_LOCAL` block** instructing the local agent to run `build_<asset>.py` + `render_mujoco_studio` in `/tmp/` sandbox. **Inspect draft multi-view preview renders BEFORE entering `S2_REFLECT`.**

- **`S2_REFLECT` (Measurement Reveal & Cascade Correction — Track 1)**
  - Only after inspecting S1 draft preview renders, remind the user: *"初版模型和预览图已出，现在可以把真实测量尺寸发给我了，我来核算猜错多少并联动修正。"*
  - Run:
    ```bash
    python3 scripts/workflow_tools.py reflect \
      --old-spec <ver>/source/spec_blind.json \
      --new-spec <ver>/source/spec.json \
      --scorecard <ver>/provenance_scorecard.json
    ```
  - Apply cascade fixes (support height, overlap, joint limits, COM, camera targets) and rebuild.

- **`S3_VERIFY` (Mandatory Dual-Engine Physics Gates + Dual-Mode Commands)**
  - **Both MuJoCo AND Native Isaac Sim PhysX are MANDATORY** for graduation. Select `<mode>` ∈ `{static_support, dynamic_prop}`:
    - **`--mode static_support`**（桌/架/笼车）：含静置 3 s 漂移 + `2.2 kg` 顶载稳定；预检仅对带驱动/自锁的竖直 `prismatic` 关节做重力下沉（`≤ 1.0 mm`）检查，放行无驱动的 `passive_free` 自由铰链/滚轮。
    - **`--mode dynamic_prop`**（纸箱/框架布箱）：含静置 3 s + `0.15 m` 自由跌落稳停 + 侧推滑停 + 双箱堆叠；预检校核 `mass > 0`、合法 Prim 名、有效碰撞体与摩擦一致性。
  - Local sandbox execution (local agent auto-fixes mechanical venv/compiler errors up to 3 retries):
    1. `python3 scripts/check_usd_physics_preflight.py --usd <ver>/models/usd/<name>.usda --spec <ver>/source/spec.json --builder <ver>/source/build_<name>.py --mode <mode>`
    2. `python3 scripts/run_physics_gate.py --mjcf <ver>/models/mujoco/<name>.xml --mode <mode> --output <ver>/evidence/physics_selfcheck.json`
    3. `python3 scripts/audit_asset_bundle.py --asset-dir <ver> --output <ver>/evidence/audit_bundle.json`
    4. `python3 scripts/workflow_tools.py sync --version-dir <ver>`
    5. `python3 scripts/render_delivery_card.py --scorecard <ver>/provenance_scorecard.json --output <ver>/DELIVERY_CARD.md`
  - **Two-tier graduation rule**:
    - MuJoCo PASS + Isaac `NOT_RUN` → local preview ONLY; delivery card stamps **`⚠️ 尚未完工（半成品草稿）：缺必考项 Isaac Sim 原生 PhysX 测试`**.
    - GPU server runs native Isaac Sim PhysX verification with matching `--mode <mode>` (`dt=0.002 s`, `1500` steps, `UsdPhysicsMaterial` check; `static_support` tests `2.2 kg` top load, `dynamic_prop` tests `0.15 m` drop settle + lateral push slide-stop) → run `workflow_tools.py sanitize-isaac` → re-run `sync` + `render_delivery_card.py` → stamps **`✅ 双引擎全通关完工`**.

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
> Auto-sync fence for `scripts/sync_skill_contract.py` (`--write` / `--check`). In the local Git repo, run `python3 scripts/sync_skill_contract.py --write` after editing `scripts/r2s_kit/` or `assets/*.template.json` to lock byte-exact parity against live Python signatures.

### 4.1 Core Constants (`scripts/r2s_kit/contract.py`)
```python
TRACKS = ("blind_then_reflect", "direct_with_dims", "blind_only")
ASSET_MODES = ("static_support", "dynamic_prop")
SOURCE_TAGS = ("measured", "provided", "estimated", "assumed")
USD_PREFLIGHT = {
    "max_gravity_sag_m": 0.001,  # (upper_mass + 2.2) * 9.81 / stiffness <= 1.0 mm (vertical driven prismatic only)
    "test_load_kg": 2.2,
    "gravity_mps2": 9.81,
    "friction_tol": 0.005,
}
# METHOD_KEYS (11 required methods[] entries):
# video_frame_extraction | forensic_model_or_standard_part_inference |
# geometry_pure_python_cad | geometry_sculta | geometry_headless_blender | geometry_3d_scan_or_3dgs |
# surface_pbr_texture | analytic_collision_separation | compliant_deformable_contact_approximation |
# mujoco_physics_gate | isaac_native_physx
```

### 4.2 Dataclass Contracts (`scripts/r2s_kit/contract.py`)
```python
@dataclass
class CollisionPrim:
    name: str
    body: str
    shape: Literal["box", "cylinder", "sphere", "capsule"]
    pos: tuple[float, float, float]                # meters, local to body origin
    size: tuple[float, float, float]               # box:(lx,ly,lz) full extents; cylinder:(r,h,0); sphere:(r,0,0); capsule:(r,cyl_len,0) total=cyl_len+2*r
    axis: Literal["X", "Y", "Z"] = "Z"
    physics_material: str = "DefaultPhys"
    engine_override: Optional[Literal["mujoco_only", "usd_only"]] = None

@dataclass
class PhysicsMaterialDef:
    name: str
    static_friction: float
    dynamic_friction: float
    restitution: float = 0.05
    mj_solref: Optional[tuple[float, float]] = None          # e.g. compliant soft box (0.04, 1.0)
    mj_solimp: Optional[tuple[float, float, float]] = None
    mj_condim: int = 3                                       # set 6 when rolling friction is needed
    mj_rolling_friction: float = 0.0

@dataclass
class JointDef:
    name: str
    joint_type: Literal["fixed", "prismatic", "revolute"]
    body0: Optional[str]
    body1: str
    axis: Literal["X", "Y", "Z"] = "Z"
    local_pos0: tuple[float, float, float] = (0.0, 0.0, 0.0)
    local_pos1: tuple[float, float, float] = (0.0, 0.0, 0.0)
    limits: Optional[tuple[float, float]] = None             # None => unlimited (e.g. flow-rack roller)
    mode: Literal["self_locking", "driven", "passive_free"] = "self_locking"
    usd_stiffness: float = 1_000_000.0
    usd_damping: float = 12_000.0
    usd_max_force: float = 0.0
    mj_damping: float = 60.0
    mj_armature: float = 0.5
    mj_frictionloss: float = 5.0
    # Factory: JointDef.passive_free(name, jtype, parent_body, child_body, axis, pos, limits=None, default_pos=0.0, mj_damping=1e-4, usd_damping=1e-4) -> JointDef
```

### 4.3 Exporter `PUBLIC_API` Signatures (`scripts/r2s_kit/exporters.py`)
```python
make_box(name, body, mat, sx, sy, sz, cx, cy, cz, rx=0.0, ry=0.0, rz=0.0) -> MeshPart        # full extents (sx,sy,sz) in m, center (cx,cy,cz)
make_cylinder(name, body, mat, radius, height, cx, cy, cz, axis="Z", segments=20) -> MeshPart  # radius & full height in m along axis
make_sphere(name, body, mat, radius, cx, cy, cz, rings=12, segments=20) -> MeshPart          # radius in m, center (cx,cy,cz)
make_rounded_rect_prism(name, body, mat, sx, sy, sz, corner_r, cx, cy, cz) -> MeshPart       # full extents (sx,sy,sz) & corner radius in m
make_prism_xz(name, body, mat, poly_xz, y0, y1) -> MeshPart                                  # extruded XZ polygon in m along Y=[y0,y1]
export_usda(out_path, root_name, visuals, collisions, materials, physics_materials, articulated=False, bodies=None, joints=None) -> Path  # skips mujoco_only; omits DriveAPI on passive_free
export_mujoco(out_path, model_name, visuals, collisions, materials, bodies, joints, sliding_mu, articulated=True, physics_materials=None) -> Path  # skips usd_only; exports solref/solimp/condim/rolling
export_glb(out_path, visuals, materials, png_by_mat=None) -> Path                            # Z-up to Y-up glTF 2.0 binary
render_mujoco_studio(mjcf_path, out_dir, views=None) -> list[Path]                           # deterministic offscreen multi-view PNGs
```

### 4.4 Compact JSON Schemas (`assets/*.template.json`)
- **`spec.json`** (`schema_version="1.0"`): `asset_id`, `version`, `creation_mode` (`blind_video_inference|forensic_catalog_anchored|field_measured|partner_spec_driven`), `source_class` (`real|incidental|imagination|unknown`), `coordinate_system{handedness,up_axis,units,origin}`, `dimensions{overall{length_x_m,depth_y_m,height_z_m},key_surfaces[]}`, `mass_inertia{mass_kg,load_design_kg,inertia_kg_m2}`, `friction{sliding_mu,restitution}`, `rl_domain_randomization{friction,size_scale,mass_scale}`, `joints_or_compliance{movable_joints[],deformable{is_deformable,approach,contact_model{solref,solimp}}}`, `notes[]`. Every scalar carries `{value, source ∈ SOURCE_TAGS, note}`.
- **`provenance_scorecard.json`** (`schema_version="1.0"`): `asset{asset_id,label,version,source_class,creation_mode,creation_mode_note,geometry_grade(G0-G3),physics_grade(P0-P3),version_tag,bundle_size_mb,produced_at}`, `methods[11 required keys]{key,name,status(adopted|not_adopted|not_applicable),note}`, `external_inputs{training_critical[>=5],non_training_details[>=3]}`, `delta_ledger[]{item,metric,unit,baseline_label,baseline_value,reference_label,reference_value,note}`, `delta_flag_threshold_pct(5.0)`, `physics_gate{mujoco_version,mode(ASSET_MODES),dt_s,overall_status,isaac_native_physx,isaac_evidence,tests[]}`, `dr_recommendations{friction,size_scale,mass_scale,extra[]}`, `limitations[]`, `pending_items[]`.
<!-- END:AUTO_CONTRACT -->
