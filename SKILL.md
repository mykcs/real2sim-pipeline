---
name: real2sim-pipeline
description: Use when creating or upgrading physics-reliable (G2/P2, and optional P2->P3 micro-interaction calibration) Real-to-Sim simulation assets (OpenUSD, MuJoCo MJCF, GLB, DELIVERY_CARD.md) from capture videos, field measurements, catalog blueprints, or synthetic imagination for robotic manipulation; also compose or edit Worlds from pinned existing assets. Do NOT use for general 3D art rendering or unrelated coding tasks.
---

# Real-to-Sim Asset Skill (v2.2.1 · `/no-prose`)

Cloud Brain Entry (SINGLE FILE): **read ONLY this `SKILL.md`**.
All typed contracts, `exporters.py` `PUBLIC_API` signatures, and compact JSON schemas are embedded in the auto-synced fenced block at the bottom via `scripts/sync_skill_contract.py` — no second URL is required. Executable gates protect package and physics facts; human visual approval and external permissions remain explicit.

## 1. Guided 5-Step Workflow (`S0 → S4`)

Always announce the current step in plain Chinese before acting. **Protect non-expert data-collection students from jargon (use deep-learning analogies)**: never dump raw English enum menus; explain `RL DR` as "物理世界的数据增强（Data Augmentation）", `GLB` as "浏览器里肉眼看长相的 3D 图", `MuJoCo` + `Isaac Sim` as "两个不同的物理仿真考场（类比 PyTorch 与 TensorRT 双端推理校验）", and `G2/P2` as "外观准 + 物理能交互"。

### S0 先分流：只做对用户目标有用的工作
- **新资产/新实物重建**：走完整 S0→S4；**已有 World 复制、删除实例、统一 Z 偏移**：走 `compose_world` 快速路径（如下）；任意新增/移动实例先编辑单一组合配置并使用已有消费者生成工具，当前 CLI 不支持则明示，不重新建模、不重新索要视频或测量、不修改子资产、跳过 S2；**局部修复**：只检查变更范围对应门禁；**仅交付/接入**：先读回既有包、收据与权限，不因上传/写文档重新实验。已明确的普通可逆选择直接做，不重复询问。
- **快速组合**：先找已存在的固定版本与 World 配置；保留未明确要求变更的 XY、朝向和相对高度。对现有静态 World 去除外壳并将地垫底面从 0.005 m 移到 0，可运行 `python3 scripts/compose_world.py --from-dir <原版本目录> --id <新ID> --remove <外壳asset_id> --z-offset -0.005 --studio-lighting --preview`；输出独立 v1.0 candidate，保留原包；`--preview` 使用已有 MuJoCo 环境，省略则只生成模型草稿（不满足正式包预览要求）。门户注册属于消费仓库，不由本工具写 catalog 或自动发布。Z 偏移为显式设计选择、不是测量或通用默认；仅支持固定静态实例与明确一种 attach root 的既有组合，不支持的布局拒绝并说明，不自造万能工具。
- **速度优先**：先生成本地候选供用户看（目标机器生成≤30s、端到端≤2min，非已证明指标，GPU 排队另算）；只有用户认可布局/目标后才补正式双引擎门禁。已有消费者工具优先复用；不得为每个 World 写专用门户逻辑、重复维护三份布局或把构建成功当作验收成功。新复杂能力先以一个真实任务验证增益，无关工作不展开。
- **边界**：Asset 是独立模型，World 是环境实例组合；机器人、初始位姿、箱子扰动、任务成功条件属于机器人/任务配置（只有明确要求才纳入该 World）。训练站位从既有成功配置与机器人碰撞/可达性验证推导，不能把例子当通用标准。仅保留地垫的 World 不自动增加地面，地垫外支承缺失须明示。

- **`S0_INTAKE` (先判定物体角色与有无实物，再自然分流)**
  1. **确认新旧**：是全新物体（分配 `lowercase-kebab-001`），还是升级仓库已有资产（递增版本 `v0.2`，旧版本只读严禁覆盖）。
  2. **先分物体类别（`ASSET_ROLES`，AI 可直接判断并请同学点头确认）**：
     - **`dynamic_prop`（强交互动态物体）**：纸箱、框架布箱等机器人直接抓/搬/堆的物体。
     - **`static_support`（静态/半动承重交互体）**：升降桌、货架、笼车（含自由门）、带滚轮流利条。
     - **`mechanism_without_hardware`（无实物大型分拣/动态机构）**：厂家未送到实验室、无法拍视频的设备（如带滚轴流利条分拣台、持续吐出带初速度快递的分拣机）→ **不索要视频**，主动抛 **3 个极简问题帮同学开口**（① 有品牌型号、网图或微信截图吗？② 大概占多大一块地、操作/出料口到人腰还是胸口？③ 上面跑多大箱子、大概多快吐出？），再走网上侦探查厂家图纸（`forensic_catalog_anchored`）或 AI 合理推演（`ai_imagination_synthetic` + `source_class="imagination"`）。
     - **`visual_context_prop`（纯视觉/环境烘托件）**：为真机或 VLA 启动顺手做的实验室背景物 → 走 `ai_imagination_synthetic` / `incidental`，不强求精密物理实测。
  3. **按有无实物自然走后续（不再让新手面对复杂 Track 菜单）**：
     - **有实物（第 1/2 类）**：先用一句大白话要环拍视频（*"请先发给我物体的环拍视频！"*），顺附 **20 秒拍摄贴士**：**1080p 慢走稳拍、退后一步拍全整机轮廓（别糊）**，水平绕一圈 + 俯拍顶面 + 特写拍门/滚轮等可动处，可放尺子/水瓶作参照，避开无关人脸和敏感屏幕。收到视频后自然问一句：“手头有卷尺量好的尺寸吗？”（有 → `direct_with_dims` 一步直出；没有 → 默认 `blind_then_reflect` 先盲猜出图再核对，或 `blind_only` 纯视频估算）。
     - **无实物（第 3/4 类）**：跳过拍视频，直接基于 3 问信息、厂家图纸或合理想象进入 `S1_DRAFT`。
  4. **5 秒盘点已有资产 + `Asset vs. World` 边界预拆分（建模前必做）**：
     - 先查仓库是否已有可复用的独立物体/地垫/桌子/椅子，**绝不把已有独立资产烘焙进新房间外壳**。
     - 双层模型：Assets = `kind: object`（道具）+ `kind: background`（空摄影棚 / 无垫房间壳，可被多个 Worlds 复用）；Worlds = `kind: scene`（通过零拷贝相对引用组合各 Assets：OpenUSD `prepend references` + MuJoCo `<attach>` + Eden `world_*.yaml`）。MuJoCo `<attach>` **不继承**子模型 `<worldbody>` 的 `<light>`：外壳带顶灯时 World 组合脚本须把外壳 `<light>` 显式写入顶层 `<worldbody>` 并核对 `nlight` 无重复；自发光材质只让灯面发亮、不替代室内光源（MuJoCo 4.2 实测 `directional="false"` 会解析成 `intensity=0` 聚光灯压暗画面，均匀补光优先用多盏斜向 `directional="true" castshadow="false"` 灯并实测渲染亮度）。
  5. **开工先定交付终点**：明确产出类型（Dataset / Asset / World）、目标团队平台及其既有接口/维护者、来源素材权利与共享授权；未获共享授权的原始素材不入 Dataset 或共享库。

- **`S1_DRAFT` (两类指标分级 + 透明技术选型 + 初版预览把关)**
  - **强弱两类指标明确区分（避免同学拿游标卡尺纠结细节）**：
    - **强交互关键指标**（写入 `spec.json` 并标 `source ∈ SOURCE_TAGS`）：外廓长宽高、主要操作/支承面高度、空载/满载质量、可动关节行程或出料初速度、**表面摩擦**（重要但不便实测时，必须标 `assumed` 并写清怎么沟通选定标称先验 + `RL DR` 区间兜底）；未验证承重（如 `50-60 kg`）必标 `assumed` + `"未验证假设"`。
    - **非关键细节**（直接告知同学不必测量）：拼接倒角、焊缝、Logo 贴纸，以及具身任务中机器人看不见也不交互处的轻微静态穿模。
  - **技术与 3D 重建选型透明披露**：在 `provenance_scorecard.json` 填全全部 11 项 `methods[]`（脚本强检每项理由 `>= 6` 字），向用户用大白话讲明**用了什么技术（如纯 Python 参数化 CAD）、明确没用什么（如拒绝杂乱的 3D 点云/3DGS 或不必要的重型 Blender）以及为什么**。
  - **基线与脚本**：`blind_then_reflect` 路线必存盲猜原稿 `source/spec_blind.json`（`workflow_tools.py snapshot-blind --spec <ver>/source/spec.json`）；写 `source/build_<asset>.py`（~100–150 行，调用 §4 `PUBLIC_API`，勿覆盖仓库级 `manifest.json`）。
  - **v2.1 通用物理规则**：自由门铰链/无限滚轮用 `JointDef.passive_free(...)`（滚轮 `limits=None`）；跨引擎碰撞差异（如滚轮 MuJoCo `sphere` vs USD `cylinder`）用 `CollisionPrim.engine_override`；柔顺布箱用 `PhysicsMaterialDef(mj_solref=..., mj_solimp=...)` 并在交付卡声明非大形变布料仿真。
  - **大型房间/场景多锚点交叉收敛**：至少取 3 个独立已知尺寸或国标锚点交叉校验（如逐排视频对齐地垫网格 + GB 2099 86 型墙面插座 ~0.34 m + GB 4351.1 MFZ/ABC4 灭火器 ~0.49 m + 已知尺寸家具）；**严禁用单个物体误差线性外推到整间房高度/深度**。
  - **无垫房间壳的家具归属**：原本放在地垫上的家具（如办公椅）改放 World 层并置于 `Z = mat_top`，避免与独立地垫资产互穿。
  - **灯光校准边界**：发光材质 ≠ 实际照明；校准固定视角/曝光/色彩映射，核对 USD 灯光与 MJCF `<light>` 各自语义与单位（不直接等同）；校准只调光与材质亮度，不改碰撞/几何/物理参数，候选版本不覆写已发布 `stable`。
  - **极简大白话汇报 + 自适应执行**：用 3~5 句人话总结“选用的技术与未用项、建议卷尺量的 3~5 个关键数、预览图重点看哪儿”；**按 §2 默认云端主导协作：云端先完成能完成的设计/代码/审查，只把需要真实本机或服务器的执行交给 MacBook；已有授权且可直接执行时无需人肉转发。** **必须检查初版多视角预览图后再推进**（`blind_then_reflect` → `S2_REFLECT`；其余路线跳过 `S2` → `S3_VERIFY`）；同日视觉迭代未获用户肉眼定稿确认前先在本地构建/预览，不要把多个过渡版本目录合入 `main`（已合入版本只读不代表要把未验收草稿逐个发进主线）；若过渡版已合入，经负责人明确拍板后用普通前向 PR 收口为唯一目标版本（严禁 `force-push`），同步更新 `asset.json`/catalog/USD/MJCF/YAML 引用与预览图/GLB，并在归位版本路径重跑双引擎、strict 包校验与哈希清单，无关资产版本保持不动。

- **`S2_REFLECT` (拿卷尺核对 & 联动改模 — 仅盲猜核对路线)**
  - 看完初版图后提醒同学：*"初版模型和预览图已出，现在可以把真实测量尺寸发给我了，我来核算猜错多少并联动修正。"*
  - 运行 `python3 scripts/workflow_tools.py reflect --old-spec <ver>/source/spec_blind.json --new-spec <ver>/source/spec.json --scorecard <ver>/provenance_scorecard.json`，联动修正高度/重叠/关节/质心/相机并重建，**重拍并检查更新后的预览图再进 `S3_VERIFY`**。
  - **大场景复核**：房间/场景级偏差也须用 ≥3 个独立/国标锚点交叉收敛（铁律见 `S1_DRAFT`），不得拿单个物体误差线性外推整屋尺寸；核对家具是否已按地垫高度归入正确的 World 层。
  - **亮度/色度对照边界**：手机自动曝光（AE）参考仅做相对亮度/色度对照；无可靠光度参考时绝对照度 lux 记 `NOT_RUN` 或 `assumed`，不冒充 `measured`。

- **`S3_VERIFY` (一键本地总闸 + 双引擎必考规则)**
  - **MuJoCo 与原生 Isaac Sim PhysX 均为正式完工必考项**。按 `<mode>` ∈ `{static_support, dynamic_prop}`（USD 默认放 `<ver>/models/usd/`，兼容旧 `<ver>/models/isaac/`）：
    - **推荐一键总闸**（一步串跑预检 → MuJoCo 500 Hz → 资产包审计 → Scorecard 同步 → 渲染体检卡）：
      `python3 scripts/verify_asset.py --version-dir <ver> --mode <mode>`
      *(亦支持单步执行 `check_usd_physics_preflight.py`、`run_physics_gate.py`、`audit_asset_bundle.py`、`workflow_tools.py sync`、`render_delivery_card.py`。)*
  - **封闭空间与组合 World 的双引擎参数约定**：
    - 封闭房间/货架/笼车等墙体高于主承重面的资产，本地 `verify_asset.py` / `run_physics_gate.py` **必须显式传 `--support-z <主承重面 Z>`**（绝不靠放宽物理阈值绕过）。
    - **跨目录路径解析**：`run_physics_gate.py` 按外层 MJCF 所在目录解析 `<asset><model file>`（子模型内 `meshdir`/`texturedir`/`include` 由 MuJoCo 相对该子模型目录解析），可从任意 cwd 调用，缺失依赖会非零报错。
    - 原生 Isaac `isaac_gate.py` 用 **`--support-prim <prim_name>`** 读取该碰撞体的世界坐标 `(support_x, support_y, support_z)`；在 GPU 服务器（Isaac Sim 6.2.0.0 / Isaac Lab 3.0.0）跑 `kind: scene` 零拷贝跨资产 World 时，在远端临时目录保留同级相对布局 `assets/<asset>/versions/<ver>/...`。
  - **无 GPU 采集同学安抚与双档盖章**：
    - 本地 `MuJoCo` PASS + Isaac `NOT_RUN` → 体检卡如实盖章 **`⚠️ 尚未完工（半成品草稿）：缺必考项 Isaac Sim 原生 PhysX 测试`**。本地通关只代表已有测试通过，可先交候选包；不得猜测完成百分比。
    - 静态资产跑完原生 Isaac Sim PhysX（`dt=0.002 s`、`1500` 步、`UsdPhysicsMaterial` 校验、`2.2 kg` 顶载）后执行：
      ```bash
      python3 scripts/workflow_tools.py sanitize-isaac --static <isaac_static.json> --articulated <isaac_articulated.json> --output <ver>/evidence/isaac_physx_selfcheck.json
      python3 scripts/workflow_tools.py sync --version-dir <ver>
      python3 scripts/render_delivery_card.py --scorecard <ver>/provenance_scorecard.json --output <ver>/DELIVERY_CARD.md
      ```
      静态双 PASS → 盖章 **`✅ 双引擎全通关完工`**。动态资产按 [T1–T4 协议](references/gp-standards-and-gates.md#dynamic_prop纸箱框架布箱等搬运件) 分别验收两引擎，保留同一轮的原生静置、跌落、侧向滑停和双件堆叠收据。缺原生收据时保留 HOLD。
  - **按变更选择最小充分验收**：文档/门户只跑链接、哈希、构建、真实浏览器；纯视觉改动跑同机位原生渲染并按输入哈希比较编译物理字段/碰撞子树，旧物理收据仍标历史，不能安全证明等价时才重跑受影响门禁；增删/移动实例验证引用、碰撞、支承面与受影响双引擎 profile；质量、摩擦、碰撞或关节变化必须重跑对应物理门禁。只加载不代表任务成功。GPU 先读当前授权、连接、隔离与资源规则，禁止重复 writer、盲目重试、未经授权启动或改共享环境。
  - **跨引擎视觉验收**：同资产/World 用同机位、视野、分辨率的原生图对照；材质、纹理 UV、颜色、相对亮度及灯具一致性为独立门禁，不用碰撞代理图替代；渲染器差异须实证说明，视觉变更不得冒用旧输入哈希的物理收据。 已证实为线性像素的原生输出保留 raw，网页展示仅做标准 sRGB 编码，不使用任意调色掩盖差异。先声明同机位 ROI 的相对亮度比、容许阈值和停止条件；说明光照模型/阴影/反射差异，低误差更好但不要求像素一致。实验室案例三区域最大 5.93%（目标≤15%），不是通用行业标准或 lux 误差；绝对照度未测、最后阴影试验未达标即回退并停止。
  - **正式包统一模板**：`models/usd/` 与 `models/mujoco/` 平级（必要时加 `models/eden/` 消费配置）；`README`、`manifest`、根 `SHA256SUMS`、`preview` 必需，`source`/`evidence`/`scorecard` 按类型与素材权利配置；不塞原始视频或缓存，并跑过严格包校验器。
  - **按 manifest/kind/role 分派双引擎 profile**：`static_support`、`dynamic_prop`、笼车专用或 scene/world 闭包与原相对布局各用对应 profile，不把专用测试套到无关资产；profile 不匹配非零拒绝或 HOLD；未实现的 profile 同样标 HOLD；收据绑定输入 SHA 与 `run_id`，不自动升 `stable`。

- **`S4_DELIVER` (30 秒人工终审 + 4 行大白话交作业清单)**
  - 展示 3~4 张多视角图 + `DELIVERY_CARD.md`，并给出 **4 行大白话交作业清单**（严禁硬编码私有仓库名或本机路径）：
    1. **交什么**：把整个版本文件夹提交到团队指定的目标资产仓库，**如实汇报总大小**（建议 `<= 100 MB`，超限仅作软提醒、不作硬阻断）；
    2. **别交什么**：原始环拍视频、`.exr`、个人电脑路径和密钥**严禁**放进该文件夹（原始视频单独存团队约定的备份位置）；
    3. **旧版别动**：升级旧资产时绝不改动历史版本目录；
    4. **快速过审**：把 3~4 张预览图和 `DELIVERY_CARD.md` 发给负责人扫 30 秒，点头后进入团队平台交付。
  - **本地门户预览只是中间检查**：确认 Assets 与 Worlds 一级分开，`?family=world` 只展示活跃 `scene`（不限数量）、`background` 归 Assets、`deprecated` 隐藏；每项真实版本有选择器（即使只有 v1.0），不得虚构稳定版本。World 组成与数量、路径及引擎入口由固定版本配置生成，3D 浏览器碰撞预览、Isaac 原生渲染、MuJoCo 原生渲染明确三栏；完整路径可见可复制，复制成功绿色反馈后恢复，专业信息默认折叠。预览候选与正式发布隔离，未上线路径明确为目标路径。**本地资产门户/3D 预览通过不等于团队平台最终交付**。
  - **S4 真实团队平台交付链路**：
    1. **生成消费投影**：用生成器从 canonical 包生成经授权的消费投影并重算 metadata 与 `SHA256SUMS`（不手工双写）；平台契约不同则写显式 adapter（如把 `asset_id@version` 转成相对 `item_root` 路径）。
    2. **按既有接口注册**：使用平台既有注册 API、PR 或目录约定（例如资产 YAML 放入 `item_root`，场景 `world.yaml` 放入 `world_root`）；新增共享目录与重启共享面板均须维护者确认。
    3. **真实消费 witness**：在目标团队平台（非生产者本地预览站）页面/API 找到至少目标 Asset 与 World，核对版本/分类/预览/路径，并在既有引擎环境实际加载模型（仅加载则只报加载通过，不宣称物理任务 PASS）。
    4. **移交证据**：记录负责人/维护者确认、平台入口/URL、版本与模型 SHA-256、witness 证据与限制后移交；平台或上游权限不足时交付可审查候选（准确 base/head、diff、PR 草稿、正负测试、当前模型哈希实际加载 witness 与兼容/回滚），标 `HOLD`；遵守明确的 PR 提交审批边界，未经授权不得提交、合并、发布或重启。输入变化使旧 witness 失效时只更新受影响的候选证据。
  - **Dataset 对接边界**：按平台对 Dataset 的实际定义对接经审核导出的数据，并取得明确的素材共享同意；否则不发布原始素材并如实记录 `NOT_RUN`/`HOLD`。
  - **诚实的依赖链 `stable` 纪律**：组合 World 升 `stable` 前核对依赖固定版本均具备真实验收与 stable 资格，不把 candidate 当 stable；依赖不满足时保留候选并说明。版本收口只针对用户指定对象，经批准作废过渡版本，保留 Git 历史与其他资产；本方 PR 走 exact-head CI、合并后 main 读回，独立验收与执行者自述分开。
  - **可选 `P2 → P3` 真机微标定预留口子（不提前内卷）**：`provenance_scorecard.json` 与 `DELIVERY_CARD.md` 已内置 `p3_calibration` 代码口子（默认 `not_needed_yet`，先用 P2 + 宽 DR 进训练）；仅当真机暴露明确接触失配（打滑、滑距差 >30%、流利条卡顿/冲速、软箱漏抓）时，新建递增版本并按 `references/p2-to-p3-calibration.md` 做 3–5 次受控微实验，运行 `python3 scripts/calibrate_p2_to_p3.py`（自动生成 `evidence/p3_calibration.json`、将实测接触对 `source` 升为 `measured`、收窄 `DR` 并同步更新 `p3_calibration.status="completed"`），再重跑 `verify_asset.py` + 原生 Isaac Sim PhysX 晋级 `P3`。
  - **Skill 仓库维护铁律**：改动 `scripts/r2s_kit/` 或 `assets/*.template.json` 后必跑 `python3 scripts/sync_skill_contract.py --write && python3 scripts/sync_skill_contract.py --check`（正文 `<= 200` 行，全文 `<= 450` 行）。

## 2. 默认协作协议：AI Studio（设计与审查） ↔ MacBook Agent（真实执行）

### 2.1 分工与实际能力
- **默认 Brain = AI Studio**：用户在这里讨论需求、选路、看图、定技术与参数、管节奏、设计验收、写完整可执行代码/补丁/文档、审结果、分析报错与修正方案；能自己完成的文本、推导、检索（有联网权限时优先一手官方资料）与代码编写不下放。不把模型的文本推导冒充真实实测或运行；视频尺寸估算仍按来源标签与不确定性记录。
- **默认 Executor = MacBook 本地 Agent**：只承接必须访问真实运行环境/文件/权限的操作：读取本机与私仓现状、原样落盘脚本、运行 Python/构建/原生引擎与出图、打包/校验、授权范围内的 Git/SSH/GPU 任务、拉回证据。现实量测或真机动作由获授权的人/实际机器人执行，不假设本地 Agent 能亲测。云端可写 MJCF/URDF/USDA 文本不代表已生成或实际加载模型。
- **能力按当前工具实际核实**，不是所有 AI Studio/云端会话永久无 Python、网络或 Git 权限；本地 Agent 也不保证可连接 GPU。若 Brain 已有同范围授权且能直接运行/读取，直接用现成能力，无需用户转发，不启动第二 writer；用户明确指定纯执行分工时遵守。仅讨论/审查时不发执行工单。禁止因工具受阻绕过真实权限拒绝。
- **设计权与执行权分离**：默认本地不得擅改几何/物理参数、材质设计、任务目标、门禁阈值、版本、发布范围或覆盖他人成果；发现问题返还可复现证据及建议。允许授权范围内普通机械修复（环境路径、依赖、编码、拷贝、语法等不改变设计语义的操作）有限尝试（最多 3 次），记录修改/差异、失败与结果；若用户要求原样执行，不能改代码；真正科学/设计决策交 Brain，看图验收由 Brain 结合真实证据向用户确认，不以执行者自述替代独立检查。
- **逐阶段**：S0 Brain 看素材/定路线与关键参数，本地只盘点实际仓库、接收人工实测；S1/S2 Brain 编写和修订全套代码/配置并审图，本地构建与出图；S3 Brain 定测试、预查 API/阈值和审据，本地跑指定引擎及收取原始日志；S4 Brain 审包与决定交付方案，本地实际校验/打包/按授权入库；P2→P3 Brain 设计/分析真实对照，本地或人工仅执行已批准的测量与运行。所有状态区分 PASS/FAIL/HOLD/NOT_RUN，不伪造。

### 2.2 云端下发工单（`HANDOFF_TO_LOCAL`）
- 只有必须本地执行时才发，单个可直接复制的工单：当前阶段、目标与停止条件、确定的输入版本/文件及完整代码或精确补丁（已在仓库的脚本直接复用）、准确命令与执行顺序、验收指标、产出位置/视角、哪些禁止修改、是否允许 Git 改动/SSH/GPU/发布。先让本地核对已有结果/当前 writer，已经完成的不要重跑；默认不碰未授权的远端、共享生产或上游 PR。
- 工单末尾必须原样附下述「四段回传」要求；不要只给泛泛任务句或让本地重新选技术路线。阻塞时仅要求最小缺失信息；Brain 收到回执后审原始证据、决定下一轮必要改动，禁止反复让用户中转不改变结果的日志。

### 2.3 MacBook Agent 四段回传（`HANDOFF_FROM_LOCAL`，可直接复制给 AI Studio）
1. **执行状态**：工单/阶段、实际 PASS / FAIL / HOLD / NOT_RUN；分别标明建模、渲染、物理门禁运行状态与引擎版本，局部 PASS 不等于 S3/S4 完工。失败保留原始退出码、第一条根因及最后约 30 行 traceback（脱敏，不更改事实）；HOLD/NOT_RUN 说明原因，无则写无。
2. **核心日志与 QA JSON**：准确命令、输入版本/哈希、运行 ID（若有）、关键指标/阈值/结果、构建摘要、产物与收据路径；短小脱敏 QA JSON 原样完整粘贴，过大时提供完整文件位置 + 必要字段/日志尾部，避免复制整段冗长日志。不得采用旧数据冒充本轮结果。
3. **待上传给 AI Studio 的图片清单**（单独成块，每行 `描述（引擎/视角/用途）: <Mac绝对路径>`）：列出本轮真实存在且能打开的关键 PNG/JPG（通常 2–4 张，必要对照图不省略）；注明未生成/缺失的图片，禁止捏造路径、把代理图标为原生渲染。默认在 MacBook 的 Finder 打开图片所在目录（`open <图片目录>`），方便用户拖拽；GUI 不可用就说明，不把 `open` 当作上传或成功渲染。需要时另列包/GLB 的绝对路径，不主动打开或上传无关文件。
4. **环境与仓库确认**：实际运行环境、工作目录、Git 工作树/commit/PR 变更或明确未修改、是否连接远端/实际动作、是否发布、机械修复差异与剩余限制。没有权限或未执行就明确说，不虚构。
- **回传骨架（填真实值，无则写无 / NOT_RUN，不添加客套话）**：
  ```text
  HANDOFF_FROM_LOCAL
  1. 执行状态：<阶段/工单>；<状态、引擎版本、退出码；失败日志>
  2. 核心日志与 QA JSON：<命令、输入/哈希、指标、收据、包路径>
  3. 待上传图片（Mac 绝对路径）：
     - <引擎/视角/用途>: <实际绝对路径>
     Finder：<已打开/不可用/无图>
  4. 环境与仓库确认：<工作目录、Git、远端、发布、改动、剩余限制>
  ```
- 本机绝对路径和 Finder 操作只用于用户授权的私密交接，不写入公开 Skill、Commit/PR、资产包或共享发布。上传图像/视频由用户选择或另有明确授权；不外发原始素材、个人信息、凭据或未脱敏日志。Brain 收到路径不等于看到图像，必须实际取得对应图像才做视觉判定；未经确认不把设计建议当成实物证据。

## 3. Conditional References (Load Only When Needed)
- Read `references/gp-standards-and-gates.md` ONLY when calibrating G0–G3 / P0–P3 grade boundaries.
- Read `references/friction-and-dr-priors.md` ONLY when choosing nominal unmeasured friction values or `RL DR` ranges.
- Read `references/tech-radar.md` ONLY when justifying why a geometry backend (Python CAD vs Sculta vs Blender vs 3DGS) was chosen or rejected.
- Read `references/world-composition-case.md` ONLY when evaluating the fast-composition route, visual stop rule or consumer handoff against the recorded case.
- Read `references/p2-to-p3-calibration.md` ONLY when real-robot deployment exposes a contact mismatch (slipping, slide distance error, roller drag, soft-box squeeze) and you are upgrading an asset from `P2` to `P3`.

## 4. Embedded core v2.1 Contract & Exporter Signatures (Auto-Synced)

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
