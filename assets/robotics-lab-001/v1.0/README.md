# robotics-lab-001 v1.0

实验室整体静态承重环境（`static_support`），用于 Real-to-Sim / VLA 仿真。

## 关键信息

- **资产角色**：`static_support`（静态建筑围护 + 边缘陈设，固连世界）
- **来源类别**：`real`；创建模式：`forensic_catalog_anchored`
- **尺度标尺**：单块黑色橡胶地垫 `1.00 m × 1.00 m`，`3 × 4 = 12` 块（`3.00 m × 4.00 m`）；参照升降桌 `1.20 × 0.60 × 0.88 m`（仅作标尺，已从几何中移除）；GB 4351.1 `MFZ/ABC4` 灭火器 `0.49 m`；GB 2099 `86型` 插座中心 `0.34 m`
- **室内净尺寸**：宽 `3.86 m` × 深 `4.85 m` × 净高 `2.70 m`（外廓含墙 `4.16 × 5.00 × 2.80 m`）
- **主交互承载面**：黑颗粒橡胶地垫顶面 `Z = 0.025 m`（`RubberMatPhysicsMaterial` 静/动摩擦 `0.85/0.75`，恢复 `0.05`，均为未实测行业先验）
- **中央升降桌**：已移除，中央 3×4 地垫操作区完全净空，便于放入独立精细升降桌资产
- **定级**：`G2 / P2`（外观准 + 物理能交互）
- **版本状态**：`v1.0` · `stable`（双引擎验收通过：MuJoCo 4.2.0 + 原生 Isaac Sim 6.2.0.0 / Isaac Lab 3.0.0 PhysX）

## 文件

- `source/spec.json`、`source/spec_blind.json`（只读盲推基线）、`source/build_robotics_lab_001.py`
- `provenance_scorecard.json`
- `models/usd/robotics_lab_001.usda`（Isaac Sim / OpenUSD，相对贴图在 `models/usd/textures/`）
- `models/mujoco/robotics_lab_001.xml` + `models/mujoco/meshes/`
- `models/glb/robotics_lab_001.glb`（浏览器 3D 预览）
- `renders/` 4 张多视角预览图
- `evidence/physics_selfcheck.json`、`evidence/isaac_physx_selfcheck.json`、`evidence/lab_gate_raw_isaac.json`、`evidence/audit_bundle.json`、`DELIVERY_CARD.md`

## 验证状态

- 本地 OpenUSD 物理预检：PASS
- 本地 MuJoCo 4.2.0（500 Hz，`dt=0.002 s`）`static_support`：T1 静置 3 s 与 T2 2.2 kg 顶载稳定均 PASS（`--support-z 0.025`，主承重面为橡胶地垫顶面）
- 原生 Isaac Sim 6.2.0.0 / Isaac Lab 3.0.0 PhysX（NVIDIA GPU server，500 Hz，`dt=0.002 s`，1500 步）：`static_support` PASS（28/28 碰撞体，主承重面 `col_rubber_mat_grid`，`support_z = 0.025 m`，T1 漂移 `0.0 m`，T2 静止误差 `-8.72e-9 m`）

## 局限

- 用户选择不做现场卷尺复测；除单块地垫 `1.00 m × 1.00 m` 外，墙体/层高/厚度为视频与标准件反推估算，建议训练开启 `size_scale` DR `[0.95, 1.05]`。
- 摩擦参数为行业先验（`assumed`），未做实物摩擦实验。
- 椅子绿布、纸箱与收纳筐为刚体视觉 + 包围盒占位；绿布不做柔顺布料仿真。
