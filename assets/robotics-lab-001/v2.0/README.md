# robotics-lab-001 v2.0（去地垫建筑外壳 / Matless Background Shell）

实验室整体静态承重环境（`static_support`）的方案 B 解耦外壳，用于后续 `scene` / World 层拼装独立地垫与家具资产。

## 关键信息

- **资产角色**：`static_support`（静态建筑围护 + 灰边陈设，固连世界）
- **版本状态**：`v2.0` · `stable`（双引擎验收通过：MuJoCo 4.2.0 PASS + 原生 Isaac Sim 6.2.0.0 / Isaac Lab 3.0.0 PhysX PASS）
- **去地垫改动**：移除内置 `3 × 4 = 12` 块黑橡胶地垫、橙色地垫胶带与压在黑地垫区的右后 5 爪绿布办公椅；中央 `3.00 m × 4.00 m` 地垫预留区完全净空
- **保留内容**：灰底地坪、24 段 U 形弧墙、3 圈弧形吊顶灯带、后弧小黑桌 + 3 箱 + 杯、蓝色 `<<<<` 箭头、左墙 2 纸箱 + 2 具 `MFZ/ABC4` 灭火器、右墙 3 收纳筐、4 组 86 型墙面插座
- **尺度标尺**：单块黑色橡胶地垫 `1.00 m × 1.00 m`、`3 × 4 = 12` 块（预留区 `3.00 × 4.00 m`）；参照升降桌 `1.20 × 0.60 × 0.88 m`（仅作标尺）；GB 4351.1 `MFZ/ABC4` 灭火器 `0.49 m`；GB 2099 `86型` 插座中心 `0.34 m`
- **室内净尺寸**：宽 `3.86 m` × 深 `4.85 m` × 净高 `2.70 m`（外廓含墙 `4.16 × 5.00 × 2.80 m`）
- **主交互承载面**：灰底地坪顶面 `Z = 0.005 m`（`SubfloorPhysicsMaterial` 静/动摩擦 `0.65/0.55`，恢复 `0.05`，均为未实测行业先验）
- **World 拼装提示**：独立 `floor-mat-001`（厚 `0.020 m`）铺放后顶面 `Z = 0.025 m`；`white-crank-desk-001 @ v1.0` 与办公椅应在 World 层置于地垫顶面上
- **定级**：`G2 / P2`

## 文件

- `source/spec.json`、`source/spec_blind.json`（只读历史盲推基线）、`source/build_robotics_lab_001.py`
- `provenance_scorecard.json`
- `models/usd/robotics_lab_001.usda`（Isaac Sim / OpenUSD，相对贴图在 `models/usd/textures/`）
- `models/mujoco/robotics_lab_001.xml` + `models/mujoco/meshes/`
- `models/glb/robotics_lab_001.glb`（浏览器 3D 预览）
- `renders/` 4 张多视角预览图
- `evidence/physics_selfcheck.json`、`evidence/isaac_physx_selfcheck.json`、`evidence/lab_gate_raw_isaac.json`、`evidence/audit_bundle.json`、`DELIVERY_CARD.md`

## 验证状态

- 本地 OpenUSD 物理预检：PASS
- 本地 MuJoCo 4.2.0（500 Hz，`dt=0.002 s`）`static_support`：PASS（`--support-z 0.005`，26 个解析碰撞体；T1 静置漂移 0，T2 2.2 kg 顶载最终底面 `0.004943 m`、误差 `-0.057 mm`）
- 原生 Isaac Sim 6.2.0.0 / Isaac Lab 3.0.0 PhysX（NVIDIA GPU server，500 Hz，`dt=0.002 s`，1500 步）：`static_support` PASS（26/26 碰撞体，`--support-prim col_subfloor`，`support_z = 0.005 m`，T1 漂移 `0.0 m`，T2 静止误差 `1.02e-8 m`）；v2.0 已定版 `stable`

## 局限

- 用户选择不做现场卷尺复测；除单块地垫 `1.00 m × 1.00 m` 外，墙体/层高/厚度为视频与标准件反推估算，建议训练开启 `size_scale` DR `[0.95, 1.05]`。
- 灰底地坪摩擦参数为行业先验（`assumed`），未做实物摩擦实验；独立黑橡胶地垫由 `floor-mat-001` 资产提供。
- 靠墙纸箱、收纳筐与后弧小黑桌/杯等简化为刚体视觉 + 包围盒占位；办公椅与绿布不在 v2.0 外壳中。
