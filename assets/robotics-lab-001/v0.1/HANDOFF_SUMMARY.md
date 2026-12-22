# robotics-lab-001 v0.1 打包交接摘要

## 资产概览

- **资产 ID / 版本**：`robotics-lab-001` / `v0.1`（`static_support`，`candidate`）
- **定位**：机器人实验室整体静态承重环境（U 形弧墙 + 3x4 黑橡胶地垫 + 3 圈弧形吊顶灯带 + 边缘陈设）
- **等级**：`G2 / P2`（外观准 + 物理能交互）
- **室内净尺寸**：宽 `3.86 m` × 深 `4.85 m` × 净高 `2.70 m`（外廓含墙 `4.16 × 5.00 × 2.80 m`）
- **主交互承载面**：黑橡胶地垫顶面 `Z = 0.025 m`（3x4 = 12 块 `1.00 × 1.00 m`，`3.00 × 4.00 m`）
- **中央白色升降桌**：已移除；`1.20 × 0.60 × 0.88 m` 仅作为垂直标尺记录
- **包大小**：约 `3.86 MB`（36 个文件，隐私扫描 0 findings，零 EXR / 零原始视频）

## 交付文件

| 类型                 | 路径                                                                                                                   |
| :------------------- | :--------------------------------------------------------------------------------------------------------------------- |
| OpenUSD（Isaac Sim） | `models/usd/robotics_lab_001.usda` + `models/usd/textures/*.png`                                                       |
| MuJoCo MJCF          | `models/mujoco/robotics_lab_001.xml` + `models/mujoco/meshes/*.stl`                                                    |
| GLB 预览             | `models/glb/robotics_lab_001.glb`                                                                                      |
| 规格与复现           | `source/spec.json`、`source/spec_blind.json`（只读基线）、`source/build_robotics_lab_001.py`                           |
| 体检卡与证据         | `provenance_scorecard.json`、`DELIVERY_CARD.md`、`evidence/physics_selfcheck.json`、`evidence/audit_bundle.json`       |
| 预览图               | `renders/view_front_entrance.png`、`view_left_three_quarter.png`、`view_right_three_quarter.png`、`view_floor_grid_high.png` |
| 说明                 | `README.md`、`manifest.json`                                                                                           |

## 已执行验收（2026-12-22）

- OpenUSD 物理预检：**PASS**
- 资产包合规审计：**PASS**（`3.8599 MB`）
- MuJoCo 4.2.0 静态承重体检（500 Hz，`dt = 0.002 s`，`--support-z 0.025`）：
  - `T1_rest_3s`：**PASS**（零漂移、零发散）
  - `T2_top_load_stability`：**PASS**（2.2 kg 顶载最终底面 `0.024943 m`，下陷 `0.057 mm`）
- 原生 Isaac Sim PhysX：**NOT_RUN**（本机无 NVIDIA GPU，严禁伪造 P2 为双引擎完工）

## 上 GPU 服务器补跑原生 Isaac Sim PhysX

1. 将本版本包上传/挂载到带 Isaac Sim 的 GPU 服务器，保持 MuJoCo 结果不变。
2. 按 Real-to-Sim 流程运行原生 Isaac Sim/PhysX 体检（`dt = 0.002 s`、1500 步、2.2 kg 顶载，校验 `UsdPhysicsMaterial`），输出静态/动态两份 Isaac 报告。
3. 合并脱敏并同步交付卡（在 real2sim-pipeline 仓库执行）：

```bash
python3 scripts/workflow_tools.py sanitize-isaac \
  --static <isaac_static.json> \
  --articulated <isaac_articulated.json> \
  --output <version-dir>/evidence/isaac_physx_selfcheck.json
python3 scripts/workflow_tools.py sync --version-dir <version-dir>
python3 scripts/render_delivery_card.py \
  --scorecard <version-dir>/provenance_scorecard.json \
  --output <version-dir>/DELIVERY_CARD.md
```

4. 仅在原生 PhysX 实测 PASS 后，交付卡才会升级为“双引擎全通关”；此前请保留 `isaac_native_physx = NOT_RUN`。

## 训练建议（物理世界数据增强）

- 橡胶地垫摩擦 DR：`[0.55, 1.05]`（静/动先验 `0.85 / 0.75`，未实测）
- 空间尺度 DR：`[0.95, 1.05]`（用户选择选项 B 未做现场卷尺复测）
- 视觉照明亮度/色温 DR：`[0.6, 1.4]`（VLA 推荐）
- 暂不需要 `P2 -> P3` 真机微标定，保留口子按需启用。

## 隐私与交付红线

- 原始环拍视频、`.exr` 文件、个人电脑绝对路径和密钥不得放入本版本包。
- 历史版本只读；本版本为 `v0.1` 初版候选。
