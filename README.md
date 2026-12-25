# real2sim-pipeline

Real-to-Sim Asset Skill v2.4（`/no-prose` 单链接云端入口版）：从物体环拍视频出发，制作可复现、物理可靠的 **G2/P2 仿真资产**（`OpenUSD` + `MuJoCo MJCF` + `GLB` + 透明交付体检卡 `DELIVERY_CARD.md`）。

全面兼容 **`static_support`**（升降桌、货架、笼车自由门、流利条滚轮）与 **`dynamic_prop`**（瓦楞纸箱、柔顺框架布箱）两大物理模式，内置“盲推 → 预览 → 实测反思修正”引导工作流，以及 **MuJoCo + 原生 Isaac Sim PhysX** 双引擎必考门禁。

## 云端大脑单链接入口（按需查参考）

- [SKILL.md](./SKILL.md) — 完整 `S0–S4` 五步引导工作流、云端↔本地交接规范、执行命令，以及由 `sync_skill_contract.py` 自动锁定的第 4 节代码契约（全部 6 个 Dataclass、`exporters.py` `PUBLIC_API` 精确签名、双 JSON 骨架）

## 默认协作：AI Studio + MacBook Agent

AI Studio 主导需求、设计、代码编写、证据审查与节奏；MacBook Agent 仅负责必须在真实本地/授权服务器环境执行的工作。按 [SKILL.md §2](./SKILL.md) 发送单一执行工单，并要求四段回执：状态、日志/QA JSON、实际图片绝对路径、环境与仓库确认。图片目录默认在 Finder 打开；本机路径仅用于私下交接，不进入公开仓库。若云端具备经核实且已授权的直接执行能力，无需用户中转。

## 分层验收与证据绑定

AI Studio 审目标、代码、视觉和原始 receipt；MacBook/授权服务器执行真实文件、物理引擎、CI 和消费加载。独立模型的本地 verify 记录模型树前后 SHA-256；旧 PASS 收据未绑定或哈希失配只能 HOLD，不能晋级 stable。组合/外部依赖和复杂 profile 沿用目标消费者已有完整闭包双引擎门禁，避免重复实现。旧历史资产不因 Skill 升级自动修改或重新实验。新建或修订发布按 [quality-review](references/quality-review.md) 明确最低验收线、优化目标、有限试验预算和停止条件，并以当前模型及证据哈希绑定验收。

## 示例与实际科研资产的边界

本仓是 Skill、工具和可复现示例的权威来源。`assets/robotics-lab-001/v1.0/` 保留公开的 2026-12-23 灯光校准示例及其原有证据（26 个碰撞体）；它不代表目标资产库中同名版本的最新模型。用于训练、任务配置或团队平台时，应从目标资产库的 catalog / manifest 解析推荐版本，并校对完整模型引用闭包和 SHA-256。仅凭资产 ID 和版本字符串相同，不能互换模型或复用验收收据。

## 已有 World 快速组合

优先复用已有固定版本资产；复制或删除实例无需重新建模。以下为去外壳、保留原地垫与桌子位姿的示例：

```bash
python3 scripts/compose_world.py --from-dir <world-version-dir> --id <new-world-id> \
  --remove <shell-asset-id> --studio-lighting --preview
```

仅在明确要求整体高度调整时追加 `--z-offset <explicit-m>`。只支持已有静态引用组合的复制、按资产 ID 删除及统一 Z 偏移；不支持的布局明确拒绝。生成独立 v1.0 candidate、固定相对模型引用、原生 MuJoCo 预览、统一包和哈希；不改输入资产、不更新消费者 catalog、不跑原生双引擎物理测试或发布。无 `--preview` 时只生成模型草稿。正式验收与平台接入继续按 SKILL.md。

## Python 工具链与脚本（唯一权威源）

- [scripts/compose_world.py](./scripts/compose_world.py) — 既有静态 World 快速克隆、去组件与显式高度偏移；候选包不自动升版。
- [scripts/r2s_kit/contract.py](./scripts/r2s_kit/contract.py) — 类型契约定义（`ASSET_MODES`、`CollisionPrim` 的 `sphere`/`capsule` 与 `engine_override`、`PhysicsMaterialDef` 柔顺/滚阻参数、`JointDef.passive_free`、11 项方法披露键、USD 预检阈值）
- [scripts/r2s_kit/exporters.py](./scripts/r2s_kit/exporters.py) — 纯 Python + NumPy 参数化建模原语（`make_box`、`make_cylinder`、`make_sphere`、`make_capsule`、`make_rounded_rect_prism`、`make_prism_xz`）与 `OpenUSD` / `MJCF` / `GLB` / `PNG` 导出器
- [scripts/sync_skill_contract.py](./scripts/sync_skill_contract.py) — 零时间戳防漂移同步脚本（`--write` / `--check`），锁定 `SKILL.md` 第 4 节与 Python 源码/模板逐字节一致（围栏外正文 `<= 200` 行，全文 `<= 450` 行）
- [scripts/check_usd_physics_preflight.py](./scripts/check_usd_physics_preflight.py) — 本地快速 `OpenUSD` 物理预检（支持 `--mode auto|static_support|dynamic_prop`，校核 Prim 命名、惯量配对、物理材质绑定、摩擦一致性、竖直驱动 `prismatic` 重力下沉，放行 `passive_free` 自由关节，并按需调用 `usdchecker`）
- [scripts/run_physics_gate.py](./scripts/run_physics_gate.py) — `MuJoCo` 500 Hz（`dt=0.002 s`）确定性物理体检（含 `static_support` 静置/顶载与 `dynamic_prop` 静置/跌落/侧推/双箱堆叠）
- [scripts/verify_asset.py](./scripts/verify_asset.py) — 一键本地体检总闸（串联预检 → `MuJoCo` 500 Hz → 资产包审计 → Scorecard 同步 → 渲染 `DELIVERY_CARD.md`）
- [scripts/calibrate_p2_to_p3.py](./scripts/calibrate_p2_to_p3.py) — 可选 `P2 → P3` 受控微交互标定计算器（支持斜面起滑静摩擦 `tilt`、轻推滑停动摩擦 `slide`、流利条滚轮阻力 `roller`、软箱侧壁轻压 `squeeze`，输出 `evidence/p3_calibration.json` 并一键回填 `spec.json` 与 `delta_ledger`）
- [scripts/audit_asset_bundle.py](./scripts/audit_asset_bundle.py) — 如实汇报资产包总大小（建议 `<= 100 MB`，超限仅作软提醒 `WARN`）、核验必需产物、禁用文件（`.exr` / 大视频）与隐私泄露扫描
- [scripts/workflow_tools.py](./scripts/workflow_tools.py) — `snapshot-blind`（盲猜基线保护）、`reflect`（偏差核算与联动清单）、`sanitize-isaac`（Isaac 证据脱敏合并）、`sync` 与状态徽章
- [scripts/render_delivery_card.py](./scripts/render_delivery_card.py) — 校验 `provenance_scorecard.json` 并渲染带双引擎完工状态的 `DELIVERY_CARD.md`
- [scripts/test_r2s_kit.py](./scripts/test_r2s_kit.py) — v2.1 七项自动化回归测试（契约同步、升降桌向后兼容、动态柔顺布箱、自由滚轮与跨引擎碰撞覆盖、全仓隐私扫描、v2.1 政策与一键总闸、`P2 → P3` 标定计算器）
- [scripts/selftest_skill.py](./scripts/selftest_skill.py) — 向后兼容自检及 World 快速组合回归（含负例）

## 规范文档、模板与评测

- [AGENTS.md](./AGENTS.md) — 给所有 AI Agent 的仓库协作边界说明（Python Skill 与伴生网页工作台的分工规则）
- [references/](./references) — `G0–G3` / `P0–P3` 分级标准、材质摩擦与 `RL DR` 先验区间、`P2 → P3` 受控微交互标定协议（`p2-to-p3-calibration.md`）、建模后端选型雷达
- [assets/](./assets) — `spec.template.json` 与 `provenance_scorecard.template.json` 模板
- [evals/evals.json](./evals/evals.json) — 评测用例集
- [隐私与权限.md](./隐私与权限.md) — 公开内容边界与隐私脱敏红线

## 伴生 Web 工作台（有意保留在根目录）

根目录有意保留了 8 个前端与服务文件（`src/`、`server.ts`、`package.json`、`vite.config.ts`、`index.html`、`tsconfig.json`、`bun.lock`、`metadata.json`），方便本仓库直接在 **AI Studio Build** 中打开、开发和实时预览。

这些文件**不会影响**纯 Python Skill 的运行；资产建模与物理体检的唯一权威源始终是 `SKILL.md` + `scripts/`。如果仍在使用 AI Studio Build 进行开发同步，请**不要删除或将这 8 个文件挪入子目录**。

## 快速验证

```bash
python3 -m py_compile scripts/r2s_kit/*.py scripts/*.py
python3 scripts/sync_skill_contract.py --check
python3 scripts/selftest_skill.py
python3 scripts/test_r2s_kit.py
```

说明：只通过 `MuJoCo` 而未跑原生 `Isaac Sim PhysX` 时，交付卡会明确盖章为「尚未完工（半成品草稿）」；双引擎全部 `PASS` 才算正式完工。
