---
name: real2sim-pipeline
description: Create, upgrade, or compose physics-reliable Real-to-Sim assets and Worlds from videos, dimensions or existing versioned assets; produce OpenUSD, MuJoCo, preview, evidence and an authorized team-platform handoff. Not general 3D art.
---

# Real-to-Sim Asset Skill (v2.4)

Single-link entry: read this file; load references only on demand. Code and generated §4 are the API contract. User's actual goal, authority and verifiable evidence outrank a mechanical checklist.

## 1. S0→S4: choose the shortest correct route
- **S0 先问目标**：用人话复述复杂任务的最终成果与边界，再确定 Asset / World / Dataset、交付对象、实物/素材与授权。明确的简单任务直接做，不重复问。已有资产先查固定版本；不重新建模。资产是可复用物体或背景；World 是实例组合；机器人、站姿、扰动与搬运成功条件属于任务配置，非默认 World 内容。训练站位以已成功配置和可达性/碰撞验证推导，不凭空规定万能距离。
- **快速 World**：复制、去壳等已有静态组合直接用 `python3 scripts/compose_world.py --from-dir <ver> --id <new-id> --remove <asset-id> [--z-offset <explicit-m>] [--studio-lighting] --preview`（`--id` 必须是仓库约定的新 lowercase-kebab-case ID，如 `robotics-lab-world-002`，不可用下划线；先查是否存在，已存在则核查/复用而非覆盖。只有明确要求整体 Z 平移才加 `--z-offset`；删除 background 外壳时 `--studio-lighting` 必填，保留背景时不可加 studio 灯）。保留未要求改变的 XY/朝向/相对高度；不复制几何、不改子资产、不加隐形地面、不自动注册或发布。去壳后先查地垫底面/白桌接触与光照；若仅保留地垫与桌，明确披露「地垫外没有额外支撑面」，不能假定外壳地坪依然存在；预览发现悬空则报告并等用户决定 Z 偏移，不擅改。当前 CLI 仅支持固定静态复制/删除/统一偏移；其它布局用既有消费者配置工具，不扩展万能系统。先出候选图，再按变更范围补正式验收。目标生成≤30s、端到端≤2min（目标非实测保证）。
- **S0 新资产**：分 dynamic_prop（搬运物体）、static_support（桌/货架/笼车）、mechanism_without_hardware（未到货机构）、visual_context_prop（背景）。有实物先复用已给视频与尺寸；缺素材才索要慢速环拍/顶面/关节特写及关键尺寸。无实物用厂家图或合理想象并标来源；不要求不存在的实测。
- **S1 建模**：选择真实必要的强交互参数（尺寸、承托高度、质量/质心/惯量、摩擦、关节/速度），次要装饰不精测。按 §4 模板记录 measured/provided/estimated/assumed；没实测摩擦用先验与 RL DR（数据增强），承载能力未验不得宣称。房间至少三组独立已知标尺交叉校准，禁止单锚点外推。用既有导出器生成 USD/MJCF/GLB、可复现源代码与真实多视角预览；根据任务选择几何后端，不为先进技术重建。技术矩阵必须填写有意义的理由而非凑字。
- **S2 核对**：仅 blind_then_reflect 路线先保存盲猜（`workflow_tools.py snapshot-blind --spec <spec>`），实测后 `workflow_tools.py reflect --old-spec <old> --new-spec <new> --scorecard <card>`，联动修正几何、物理与相机；其它路线直接 S3。看实际初版/改版图后再继续；未经用户定稿只留本地候选，不逐版发 main。原垫上家具由 World 按 mat_top 放置。
- **S3 验收**：见 §2 双方验收分工。独立物理资产用 `python3 scripts/verify_asset.py --version-dir <ver> --mode <static_support|dynamic_prop> [--support-z <m>]`。高墙/货架必须显式支持面；Isaac 按实际 support prim 世界坐标。原生 Isaac 路由先按 profile 决定：独立自包含 static_support 才用 §2.1 的 `run-bound`；dynamic_prop（如待搬纸箱）必须用目标库既有 dynamic native PhysX T1–T4 gate（禁止下发 `run-bound`）；组合 World、外部依赖及复杂 profile 用目标库已有 dual gate（含递归引用/前后哈希/原生运行）。保持相对目录结构；不套专用考场，不造第二套。Standalone binding 只接受自包含文本 USD/MJCF；不能证明闭包时 HOLD，转消费者 gate。只有双原生 PASS 与当前输入绑定才可 stable。
- **S3 最小充分检查**：文档/门户只验对应链接、构建和实际页面；纯视觉改动同机位原生图并证明编译物理字段/碰撞等价，旧收据标历史；无法证明才重跑受影响物理门禁。增删/移动实例核对闭包、数量、位姿、支承面、双引擎 profile；质量/摩擦/碰撞/关节变化跑相关物理测试。GPU 先核对授权/隔离/资源，禁止盲目重试或修改共享生产。
- **S3 主动优化（不等用户催）**：首次验收前由 Brain 区分最低验收线、合理优化目标、试验预算/停止条件（目标有来源，非万能阈值）；初次达标后仍主动审基线、真实图和误差，找低成本高收益改进；有价值且授权内就试最小变更，比较基线/候选与副作用，保留最佳满足硬门禁的版本。只在目标达成、边际收益不足、明确质量权衡、预算用尽或真实阻塞时停止并给证据；不能仅以及格为理由，也不为追数字破坏真实性或重复物理试验。Brain 判断科学价值、设计与停止；Executor 实测、回传，不擅改阈值。新建/修订发布保存 `evidence/quality_review.json`，按 references/quality-review.md 执行 `python3 scripts/workflow_tools.py quality-check --version-dir <ver>`；该门禁独立于原生物理验收。
- **S3 视觉**：浏览器碰撞代理不是外观；同视角/FOV/分辨率对比两个原生引擎。发光材质不等于照明，MuJoCo attach 不自动继承子模型 worldbody light；校对纹理 UV、灯具、曝光/色彩映射、相对亮度，先定 ROI/阈值/停止条件；无可靠光度参照不宣称 lux 实测。允许渲染器阴影/反射差异，不追像素一致。案例阈值仅见 references/world-composition-case.md。
- **S4 交付**：标准包平级 models/usd、models/mujoco（必要时 models/eden）；README、manifest、SHA256SUMS、preview、适用的 source/evidence/scorecard；新增/修订 stable 必须通过 quality-check（standalone sync 已强制，World/复杂资产在消费者发布前执行）；只读旧版本不补造收据。严格校验，原始素材、缓存、私有路径不入公开包。版本冻结；同一指定 stable 收口例外须明确批准，通过前向 PR 更新全部引用、哈希、卡片并核验归位输入；其它历史版本不动。依赖必须真实 stable。自己仓库 exact-head CI、合并后 main 读回，外部仓库按授权。
- **S4 门户与消费**：Assets/Worlds 一级分开，scene 才是 World，隐藏 deprecated；显示真实版本选择器、实例组成与数量、三类预览（浏览器/Isaac/MuJoCo）、完整路径与复制反馈、专业信息折叠。不可虚构版本/图片/路径。生成唯一 canonical 包的消费投影并按目标平台既有接口注册；实际页面/API 与引擎加载旧/新版本须有 witness 和输入哈希；加载不等于任务成功。上游无权限时只准备最小候选（base/head、diff、PR 正文、正负测试、加载证据、回滚），HOLD；不擅自提交 PR/合并/发布/重启。Dataset 原始素材另获共享授权。
- **P2→P3 可选**：先以 P2 + 宽 DR 训练；真机明确接触失配才按 references/p2-to-p3-calibration.md 做受控标定、`calibrate_p2_to_p3.py` 收窄已实测参数，再验受影响物理项。不把科学探索阻塞基本交付。

## 2. AI Studio 主导，MacBook 真实执行
默认 AI Studio 负责看、想、查、算、写、审（理解真实目标、确定路线/参数/指标、写完整代码、审据、控节奏）；MacBook 负责跑、存、连（真实仓库/本机文件、执行代码/引擎、原生图、校验/打包、授权 Git/SSH/GPU）。人工或获授权真机负责实测。实际工具能力优先；云端有授权且能直接完成就做，不额外转发。不能凭模型文字推断真实运行结果。

### 2.1 分层验收（不可互相替代）
| 验收 | AI Studio / Brain | MacBook / Executor |
|---|---|---|
| S0/S1/S2 | 素材、尺寸来源、参数、代码、布局与真实回传图的视觉审核 | 盘点实际版本，构建、文件存在/可打开、原生图、尺寸/引用自动检查 |
| S3 | 定义 profile/工况/验收线/优化目标/停止线；主动判断机会并审 JSON、同机位真实图与限制；定位错误并修代码 | 运行真实引擎，记录版本/命令/运行 ID/指标/模型绑定/退出码；执行最小充分的自动检查；核对 quality 决策证据及退出码 |
| S4 | 审包语义、用户需求与视觉定稿、发布权限；不把文本审查称作原生测试 | strict 包/哈希/Git/CI/门户实际加载/目标消费 witness |
| P3 | 设计及解释实测、确认数据来源 | 已获准的人/真机/服务器实际采集与执行 |

验收回执区分 `PASS/FAIL/HOLD/NOT_RUN` 与范围；人工审美/实物真值需实际证据，云端未拿到图片不能验图；本地未执行 Isaac 不可 PASS。已存在文件/旧收据不代表当前输入通过。Standalone `verify_asset.py` 记录 MuJoCo pre/post 模型树；**仅限自包含 static_support（含适用的静态支撑/机构变体），绝不能用于 dynamic_prop、World 或外部闭包**：已有静态 native gate 可由 `workflow_tools.py run-bound --version-dir <ver> --raw <fresh-json> -- <native command --static-usd ... --strict-support --run-id ... --out same-fresh-json>` 包装（按需 articulated）；原生远端在真实 frozen 输入目录执行。 `workflow_tools.py sync --version-dir <ver>` 与 `render_delivery_card.py` 拒绝无绑定/失配 PASS；旧收据不追认、不删除。复杂/动态/组合闭包沿用消费者双引擎工具与其收据/包校验器；不把消费者收据直接送入 standalone sync/card，除非已明确支持相同绑定 schema；不伪造或转换 PASS。仅本地通关不等于发布或任务通关。必须保存原始 JSON 与完整 receipt。

### 2.2 HANDOFF_TO_LOCAL（仅实际需要本地时）
一次可复制工单：当前阶段、目标/停线、已有固定输入、完整代码/精确补丁或既有命令、顺序、验收口径、图片视角、授权边界（Git/SSH/GPU/发布）。先确认成果和唯一 writer。不得自行改设计/参数/门禁/版本；普通环境机械修复最多三次并记录，若要求原样执行则不改。真正设计问题返还 Brain。讨论无需工单。工单末尾附：

### 2.3 HANDOFF_FROM_LOCAL（四段回传）
1. 执行状态：阶段、实际构建/渲染/引擎验收状态、引擎版本、exit code；失败报根因及最后约 30 行日志，HOLD/NOT_RUN 说明原因。
2. 核心日志与 QA JSON：命令、输入哈希、运行 ID、指标与阈值、收据/包路径；小型脱敏 JSON 原样，大文件给位置与关键字段。
3. 待上传图片：每行「引擎/视角/用途: Mac 绝对路径」（通常 2–4 张；真实存在可打开、必要对照不省略）；默认 Finder `open <图片目录>`，不可用说明，未生成则列缺口。不能把代理图冒充原生。
4. 环境与仓库确认：工作目录、Git/PR/远端实际动作、发布状态、机械修复差异、限制。没有则写无。
本机路径仅私下交接；不进公开仓库/包；不擅自上传素材、凭据或私密日志。Brain 收到路径不等于取得图。用户不需要中转无影响重复日志。

## 3. Conditional references
- 分级与 gate：references/gp-standards-and-gates.md；摩擦/DR：references/friction-and-dr-priors.md；后端选型：references/tech-radar.md。
- World、光照与实测速度案例：references/world-composition-case.md；真机：references/p2-to-p3-calibration.md。
- 改 code/schema 后 `python3 scripts/sync_skill_contract.py --write && python3 scripts/sync_skill_contract.py --check`。运行已有 CI 测试；规则能被类型/测试表达就不重复写文字；不能自动验收的科学判断留在 Skill。不得把文本压缩或 CI 成功当作 Agent 行为提效证据。

## 4. Embedded core contract & exporter signatures (Auto-Synced)

<!-- BEGIN:AUTO_CONTRACT -->
> Auto-generated by `python3 scripts/sync_skill_contract.py --write`. Do not edit manually; verify with `--check`.

### 4.1 Core Constants (`scripts/r2s_kit/contract.py`)
```python
CREATION_MODES = ('blind_video_inference', 'forensic_catalog_anchored', 'field_measured', 'partner_spec_driven', 'ai_imagination_synthetic')
ASSET_ROLES = ('dynamic_prop', 'static_support', 'mechanism_without_hardware', 'visual_context_prop')
ASSET_MODES = ('static_support', 'dynamic_prop')
TRACKS = ('blind_then_reflect', 'direct_with_dims', 'blind_only')
SOURCE_TAGS = ('measured', 'provided', 'estimated', 'assumed')
BUNDLE_RECOMMENDED_MAX_MB = 100.0  # soft WARN only; always report total_mb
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
p3_calibration:
  status: <str>
  evidence_path: <str>
  calibrated_pairs: []
  note: <str>
limitations: [<str>]
pending_items: [<str>]
```
<!-- END:AUTO_CONTRACT -->
