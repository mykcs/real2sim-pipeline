# robotics-lab-001 v1.0（去地垫吊顶灯光建筑外壳 / Ceiling-lit Matless Shell）

`robotics-lab-001` 的唯一正式稳定版本（`v1.0` · `stable`）。由仓库负责人显式批准将早期过渡版本收口合并为本目录，早期过渡目录已清理。本外壳为纯视觉/灯光与静态承重建模，供 `scene` / World 层拼装独立地垫与家具资产。

## 关键信息

- **资产角色**：`static_support`（静态建筑围护 + 灰边陈设，固连世界）
- **版本状态**：`v1.0` · `stable`（服务器双引擎验收通过：MuJoCo 4.2.0 PASS + 原生 Isaac Sim 6.2.0.0 / Isaac Lab 3.0.0 CPU PhysX PASS）
- **吊顶灯光**：
  - **4 圈同心 U 形 LED 灯带**（`offsets = (0.18, 0.36, 0.54, 0.72) m`，`n_arc=24`），每圈 `0.064 m` 宽灯带通过 `+0.0205 m` 偏移精确居中在 `0.105 m` 宽黑色灯槽内（两侧各留 `20.5 mm` 黑边）；
  - **实心发光三角形吸顶灯箱** `ceil_tri_panel`（实心三棱柱，`MatLedStrip`）+ 3 根细黑框条；
  - **跨引擎自发光**：MJCF `MatLedStrip` `emission="1.0"`（`rgba` `0.99/0.99/0.98`）；GLB `emissiveFactor = [1.0, 0.99, 0.96]`；USD `MatLedStrip` `emissiveColor = (1.0, 0.99, 0.96)`、`diffuseColor = (0.99, 0.99, 0.98)`、`roughness = 0.15`；
  - **天花白底对比度**：`MatCeilingWhite` 漫反射为 `(0.78, 0.78, 0.77)`，使纯白发光灯带与灯箱在浅灰白天花上清晰突出；
  - **室内均匀补光**：MJCF 5 盏 `directional="true"`、`intensity="1.0"`、`castshadow="false"` 柔光方向灯（`TopDown`、`WallLeft`、`WallRight`、`BackWallFill`、`CeilingBounce`）；USD `Scope "Lights"` 下 3 盏 `UsdLux.RectLight`（`normalize = true`，`intensity` 分别为 `1500` / `1200` / `1200`，平移变换使局部 `-Z` 发光方向竖直向下）。注：MuJoCo 4.2 经典 OpenGL 渲染器以 `diffuse`/`ambient` 为准（`light_intensity` 不参与经典着色，`type="point"` 点光源不贡献光照）。
- **去地垫外壳**：不烘焙内置黑橡胶地垫、橙色地垫胶带与办公椅；中央 `3.00 m × 4.00 m` 地垫预留区完全净空，供 World 层铺放 12 块独立 `floor-mat-001`（每块 `1.00 m × 1.00 m × 0.020 m`，叠放后顶面 `Z = 0.025 m`）与 `white-crank-desk-001`。
- **保留陈设与结构**：灰底地坪、24 段 U 形微水泥弧墙、黑白踢脚线、后弧小黑桌 + 3 箱 + 杯、蓝色 `<<<<` 箭头、左墙 2 纸箱 + 2 具 `MFZ/ABC4` 灭火器、右墙 3 收纳筐、4 组 86 型插座。
- **尺度与主承载面**：室内净尺寸宽 `3.86 m` × 深 `4.85 m` × 净高 `2.70 m`；主承重面 `col_subfloor` 顶面 `Z = 0.005 m`（`SubfloorPhysicsMaterial` 静/动摩擦 `0.65/0.55`，恢复 `0.05`，均为未实测行业先验）。
- **定级**：`G2 / P2`

## 文件

- `source/spec.json`（`version: "v1.0"`）、`source/spec_blind.json`（历史盲推基线快照，仅用于 `delta_ledger` 溯源对照）、`source/build_robotics_lab_001.py`
- `provenance_scorecard.json`、`manifest.json`
- `models/usd/robotics_lab_001.usda`（相对贴图在 `models/usd/textures/`）
- `models/mujoco/robotics_lab_001.xml` + `models/mujoco/meshes/`
- `models/glb/robotics_lab_001.glb`
- `renders/` 4 张多视角预览图
- `evidence/physics_selfcheck.json`、`evidence/isaac_physx_selfcheck.json`、`evidence/lab_gate_raw_isaac.json`、`evidence/audit_bundle.json`、`DELIVERY_CARD.md`

## 验证状态

- 本地 OpenUSD `usdchecker`：`Success!`；`usdcat --flatten` 正常展开。
- 碰撞结构：26 个解析 `col_*` 碰撞体（MJCF 与 USD `CollisionAPI` 均为 26 个），主承重 prim `col_subfloor` 顶面 `Z = 0.005 m`。
- 本地 `verify_asset.py --version-dir assets/robotics-lab-001/v1.0 --mode static_support --support-z 0.005`：5/5 PASS。
- 服务器 MuJoCo 4.2.0（Linux，`dt=0.002 s`，1500 步，`--support-z 0.005`）：`static_support` PASS，T1 漂移 `0.0 m`，T2 2.2 kg 顶载最终底面约 `0.004943 m`、误差约 `-0.057 mm`。
- 服务器原生 Isaac Sim 6.2.0.0 / Isaac Lab 3.0.0 CPU PhysX（`dt=0.002 s`，1500 步，`--support-prim col_subfloor`）：PASS（26/26 碰撞体，`support_z = 0.005 m`，T1 漂移 `0.0 m`，T2 静止误差约 `1.02e-8 m`）。精确数值以 `evidence/` 内服务器原始输出为准。

## 重建

```bash
.venv/bin/python assets/robotics-lab-001/v1.0/source/build_robotics_lab_001.py
```

脚本输出路径由 `__file__` 相对解析，始终重建本 `v1.0` 目录内的模型、贴图与 4 张预览图。

## 局限

- 用户选择不做现场卷尺复测；房间净宽/净深/层高为视频与标准件反推估算，建议训练开启 `size_scale` DR `[0.95, 1.05]`。
- 灰底地坪摩擦参数为行业先验（`assumed`），未做实物摩擦实验。
- 靠墙纸箱、收纳筐与后弧小黑桌/杯等简化为刚体视觉 + 包围盒占位；办公椅与地垫由 World 层组装。
- 预览图中的柔和明暗渐变部分来自 `r2s_kit.exporters.render_mujoco_studio` 自带的摄影棚主光；纯模型自身灯光（无摄影棚灯）下室内同样明亮均匀。
