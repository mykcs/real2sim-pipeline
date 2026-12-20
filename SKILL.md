---
name: real-to-sim-asset
description: 将真机视频、照片或规格转化为可复现的 OpenUSD + MJCF + GLB 机器人仿真资产，升级既有资产版本、核算多源尺寸偏差并生成透明交付体检卡；当需要新建或升级 Real-to-Sim 资产、核查尺寸来源与物理门禁、生成 DELIVERY_CARD 或对账多源尺寸偏差时使用。
metadata:
  version: "1.1.0"
  standard: "agentskills.io"
  target_simulators: ["mujoco", "isaac-sim"]
---

# Real-to-Sim 资产生产 Skill

本 Skill 面向本资产仓库的版本化仿真资产生产：从真机视频/照片/实测/图纸出发，
产出**可复现、可审计、离线可用**的 OpenUSD + MJCF + GLB 资产包，并用确定性脚本
完成体积/隐私审计、85–90 分 MuJoCo 物理体检与面向实验室及外部合作物流方的交付体检卡。

## 0. 双端协作模式（Cloud Brain + Local Executor）

- **云端多模态强脑（Cloud Brain）**：直接观看真机视频/照片并做多模态理解，直接产出**极简依赖的完整生成代码**、`source/spec.json` 与 `provenance_scorecard.json` 初稿。
- **本地执行器（Local Executor）**：负责落盘写入版本目录、生成模型并执行 `scripts/` 三件套（`audit_asset_bundle.py` → `run_physics_gate.py` → `render_delivery_card.py`）及 `npm run check`。
- **Isaac Sim 对接**：本地有 GPU 服务器与 Isaac Sim 环境时实跑 Isaac Sim 原生 PhysX 并更新证据；无该环境时必须保持 `isaac_native_physx: NOT_RUN`，严禁标为 `PASS`。
- **回传迭代**：本地执行器把渲染截图、物理体检 JSON 与日志回传云端，由 Cloud Brain 迭代生成代码或 `spec.json`，直到体积/隐私审计与物理门禁全部通过。

## 适用场景

- 首次创建某资产的仿真版本（`assets/<asset_id>/versions/v0.1/`）。
- 依据新实测尺寸/工业型号规格升级既有资产版本（新版本目录，不修改历史版本）。
- 需要核算「旧版盲推估算 vs 实测/侦探数据」偏差，或向实验室与物流合作方透明交付。

## 三层渐进式披露地图

| 阶段                         | 读取 `references/`                     | 复制 `assets/`                                                            | 运行 `scripts/`                                                             |
| :--------------------------- | :------------------------------------- | :------------------------------------------------------------------------ | :-------------------------------------------------------------------------- |
| 1. 输入盘点与诚实立规        | `references/gp-standards-and-gates.md` | `assets/spec.template.json` → 版本目录 `source/spec.json`                 | —                                                                           |
| 2. 创建模式归因与偏差核算    | `references/gp-standards-and-gates.md` | —                                                                         | —                                                                           |
| 3. 参数化生成与外观/碰撞分离 | `references/tech-radar.md`             | 版本内保留 `source/` 生成脚本                                             | —                                                                           |
| 4. 体积红线与离线预览        | `references/gp-standards-and-gates.md` | —                                                                         | —                                                                           |
| 5. 确定性闭环验证            | `references/friction-and-dr-priors.md` | `assets/provenance_scorecard.template.json` → `provenance_scorecard.json` | `audit_asset_bundle.py` → `run_physics_gate.py` → `render_delivery_card.py` |
| 6. 交付人读体检卡            | —                                      | 渲染 `DELIVERY_CARD.md`                                                   | `render_delivery_card.py`（违反校验非零退出）                               |

> 只读当前阶段需要的参考文件，不要把全部 references 一次装进上下文。

## 不可逾越的边界

- **版本只增不改**：严禁修改已有 `assets/*/versions/*`、`catalog.json` 或 `docs/`（本仓库
  `docs/` 受 ≤6 文件 / ≤8000 B 门禁约束）；新版本写入新的版本目录。
- **隐私与脱敏**：资产与 Skill 文件内不得出现个人本机绝对路径、私有组织/仓库名称、
  外部模型托管链接或疑似令牌/密钥；统一使用中性表述（「本资产仓库」「外部备份存储」）。
- **原始视频与重资产**：原始视频、20 MB+ EXR HDRI 不进入资产版本目录。
- **科学诚实**：`NOT_RUN` 绝不写成 `PASS`；未验证承载（如 50–60 kg）必须显式标为未验证假设；
  自定义脚本不得绕过仓库机械门禁。

---

## 核心 6 步闭环

### 1. 输入盘点与诚实立规

1. 读取本阶段参考 `references/gp-standards-and-gates.md`，确认 G0–G3 / P0–P3、
   Source Class 与四条验证红线。
2. 从真机视频抽取关键帧，或读取实测记录/图纸/规格书；形成版本目录 `source/spec.json`
   （从 `assets/spec.template.json` 复制并填写）。
3. 每个尺寸、质量、摩擦、关节行程、承重参数都必须显式标注来源枚举：
   `measured` / `provided` / `estimated` / `assumed`，并附 `note`。
4. 未验证承载值（如 50–60 kg）必须标为未验证假设，不得混入实测规格；
   空/满载质量未称重时保持 `assumed` 或 `estimated`。

### 2. 创建模式归因与多源偏差核算

1. 在版本元数据/体检卡中明确归因本次创建模式：
   - `blind_video_inference`：仅凭视频/照片推断尺寸；
   - `forensic_catalog_anchored`：通过工业型号铭牌/标准件规格反查锚定；
   - `field_measured`：现场卷尺/称重等实测驱动；
   - `partner_spec_driven`：合作方提供规格驱动。
2. 若新获得的实测尺寸或工业型号规格替换了旧版盲推估算，必须写入偏差账本（Delta Ledger）：
   ```
   delta_pct = (baseline - reference) / reference * 100%
   ```
   记录基准估算值、实测/参考值、来源标签与备注；超过 `±5%` 在体检卡中醒目标记。

### 3. 可复现参数化生成（拒绝一次性黑盒）

1. 所有模型必须由保留在版本目录 `source/` 内的 Python 生成脚本驱动，读取 `spec.json`
   或同目录规格文件；不依赖不可复现的交互式手工导出。
2. 严格实行**视觉网格与解析碰撞基元分离**：碰撞端使用箱体/圆柱/凸包等解析基元，
   避免扫描网格法向翻转与凸包膨胀。
3. 动力学刚体显式记录质量、质心与惯量张量；静态支承件记录支承面与几何等级依据。
4. 易形变物体（如框架布箱）采用：
   - 还原外观（视觉网/贴图或简洁 PBR 基色）；
   - **柔顺接触刚体代理**（可调 `solref`/`solimp`）；
   - 训练侧推荐 DR 区间（摩擦、尺寸/宽度微扰、质量）；
     并诚实标注**未做大形变布料仿真**。
5. 后端选型先读 `references/tech-radar.md`；默认纯 Python 参数化 CAD。

### 4. 体积红线与离线预览

- 单资产默认 **≤ 10 MB**；贴图默认 **≤ 1024 px**；禁止将 20 MB+ EXR HDRI 或原始视频
  塞入资产版本目录。
- 必须产出：USD（`.usd`/`.usda`/`.usdc`）、MJCF（`.xml`）、离线可读 **GLB**、
  清晰预览图（`.png`/`.svg`）、`README.md`、`manifest.json`；
  生成脚本建议保留在版本目录 `source/`（缺失时审计给 WARN）。
- 轻量仿真证据短视频仅允许 ≤ 2 MB；`.exr` 一律不允许。

### 5. 确定性脚本闭环验证（85–90 分物理可靠性）

先读 `references/friction-and-dr-priors.md` 了解材质摩擦先验与 DR 区间；然后依次执行：

```bash
# 1) 体积 / 禁用文件 / 必需产物 / 隐私脱敏审计（无 FAIL 退出码 0）
python3 scripts/audit_asset_bundle.py \
  --asset-dir <version-dir> --max-mb 10.0 --output <evidence/audit_bundle.json>

# 2) MuJoCo 500 Hz 确定性物理体检（静态支承件或动态搬运件二选一）
python3 scripts/run_physics_gate.py \
  --mjcf <version-dir>/models/mujoco/<model>.xml \
  --mode static_support --output <version-dir>/evidence/physics_selfcheck.json
python3 scripts/run_physics_gate.py \
  --mjcf <version-dir>/models/mujoco/<model>.xml \
  --mode dynamic_prop --output <version-dir>/evidence/physics_selfcheck.json

# 3) 体检卡校验与渲染
python3 scripts/render_delivery_card.py \
  --scorecard <version-dir>/provenance_scorecard.json \
  --output <version-dir>/DELIVERY_CARD.md

# 4) 仓库全门禁（lint → test → build 必须全 PASS）
npm run check
```

- 脚本位于本 Skill 的 `scripts/` 下；在仓库根运行 `npm run check` 前确认未新增隐私/门禁违规文本。
- `static_support` 覆盖 `T1_rest_3s`、`T2_top_load_stability`；
  `dynamic_prop` 覆盖 `T1_rest_3s`、`T2_drop_impact`、`T3_lateral_push`（反算等效摩擦 `mu_eff`）、
  `T4_two_box_stack`。具体阈值见 `references/gp-standards-and-gates.md`。
- **无 GPU / 无 Isaac Sim 环境时，Isaac 原生 PhysX 状态必须诚实标为 `NOT_RUN`，严禁标为 `PASS`。**
- 任一脚本非零退出或 `npm run check` 报错时，先定位修复再重跑，直到全部通过。

### 6. 交付人读体检卡

1. 每个新版本必须产出 `provenance_scorecard.json`
   （从 `assets/provenance_scorecard.template.json` 复制填写），并渲染 `DELIVERY_CARD.md`。
2. `render_delivery_card.py` 会严格校验缺项与逻辑矛盾（如 PASS 夹带 NOT_RUN、
   Isaac PASS 缺证据、偏差账本公式不一致、50–60 kg 未标假设等），校验失败必须修正。
3. 体检卡必须包含 6 大板块：基本信息与创建模式归因、方法透明矩阵（已采用/未采用/不适用及原因）、
   外部输入齐备度（训练关键 vs 非关键细节）、多源偏差账本、85–90 分物理可靠性 + RL DR 建议、
   诚实局限与待补项，供实验室同学与外部合作物流方约 30 秒审阅纠偏。

## 交付前自检清单

- [ ] 新建版本目录，未改动任何既有版本、`catalog.json`、`docs/`。
- [ ] `source/spec.json` 每个参数带 `source` 与 `note`；50–60 kg 载重为未验证假设。
- [ ] 版本目录含 USD、MJCF、离线 GLB、预览 PNG、README、manifest、可复现生成脚本。
- [ ] 版本总大小 ≤ 10 MB，无 `.exr`、无超 2 MB 视频、无个人路径/外链/令牌。
- [ ] `audit_asset_bundle.py` 无 FAIL；`run_physics_gate.py` 单项与总计符合预期；
      `provenance_scorecard.json` 校验通过并已渲染 `DELIVERY_CARD.md`；
      `npm run check` 全绿；Isaac 原生 PhysX 如实标记 `NOT_RUN`。
- [ ] 未获明确授权时不执行 `git commit` / `git push` / 远程上传。
