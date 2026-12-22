# 交付体检卡：机器人实验室整体静态环境（Robotics Lab Static Environment）（robotics-lab-001 @ v2.0）

> **交付状态：✅ 双引擎全通关完工（MuJoCo + 原生 Isaac Sim PhysX 双 PASS）**

> 本卡由 `render_delivery_card.py` 依据 `provenance_scorecard.json` 自动校验并渲染，供实验室同学与外部合作物流方约 30 秒审阅纠偏。

## 1. 基本信息与创建模式归因

| 项目 | 内容 |
| :--- | :--- |
| 资产 ID | `robotics-lab-001` |
| 资产名称 | 机器人实验室整体静态环境（Robotics Lab Static Environment） |
| 版本 | `v2.0` |
| 来源分类（Source Class） | `real` |
| 总大小 | 3.2551 MB |
| 几何等级 / 物理等级 | **G2 / P2** |
| 版本标签（version_tag） | `stable` |
| 创建模式归因 | `forensic_catalog_anchored` — 侦探级型号/标准件反查锚定（forensic_catalog_anchored） |
| 归因说明 | v2.0 为方案 B 去地垫建筑外壳（matless background shell），由 v1.0 几何解耦衍生，v0.1 与 v1.0 保持只读留档；移除内置 12 块黑橡胶地垫、橙色地垫胶带及压在地垫区的右后 5 爪绿布办公椅，中央 3.00 x 4.00 m 地垫预留区完全净空；保留灰底地坪、24 段 U 形弧墙、3 圈弧形吊顶灯带与全部灰边靠墙陈设。主承重基底为灰底地坪顶面 Z=0.005 m，供 scene/World 层引用拼装 12 x floor-mat-001 与 white-crank-desk-001；本地 MuJoCo 4.2.0 静态承重体检 PASS，NVIDIA GPU server 原生 Isaac Sim 6.2.0.0 / Isaac Lab 3.0.0 CPU PhysX 静态承重体检 PASS；v2.0 已定版 stable。 |
| 产出日期 | 2026-12-22 |

## 2. 方法透明矩阵（已采用 + 明确未采用及原因）

| 状态 | 方法 | 说明与原因 |
| :--- | :--- | :--- |
| ✅ 已采用 | 视频抽帧解析 | 完整审阅 6 段真机环拍视频（含全室慢扫、升降桌环拍与开灯全景），复核确认黑地垫为 3x4 = 12 块（入口侧第 4 排初版漏数）并重排全室纵深陈设；v2.0 沿用该取证结论确定地垫预留区与靠墙陈设坐标 |
| ✅ 已采用 | 侦探级型号/标准件反推 | 四重独立物理标尺交叉取证：3x4 块 1.00 m x 1.00 m 地垫、1.20 x 0.60 x 0.88 m 参照桌、GB 4351.1 国标 MFZ/ABC4 干粉灭火器（Ø130 mm x 含压把总高 0.49 m）与 GB 2099 86型墙面插座（中心 ~0.34 m），将室内净层高收敛至 2.70 m；v2.0 保留标尺结论，地垫由独立 floor-mat-001 资产在 World 层铺放 |
| ✅ 已采用 | 几何建模后端：纯 Python 参数化 CAD | 采用纯 Python 参数化 CAD 构建 U 形弧墙（24 段加密弧面）、3 圈弧形吊顶灯带与边缘家具陈设；v2.0 方案 B 去地垫外壳移除内置地垫、橙色胶带与办公椅，中央 3.00 x 4.00 m 地垫预留区净空，便于 World 层引用拼装 |
| ❌ 未采用 | 几何建模后端：Sculta（Rust 无头 B-rep / GLB） | 本场景由规则弧墙、平面地垫与方正桌椅构成，不需要艺术雕刻软件，纯参数化脚本更精准可控 |
| ❌ 未采用 | 几何建模后端：Headless Blender（bpy） | 实验室核心空间与家具均可用基础几何体与圆弧阵列干净表达，无需引入重型 Blender 依赖链路 |
| ❌ 未采用 | 几何建模后端：3D 扫描 / 3DGS | 深灰哑光墙与黑地垫扫描易产生波浪地面与杂乱三角面，会绊倒仿真机器人且无法在 S2 按实测尺寸联动修改 |
| ✅ 已采用 | 表面 PBR 纹理 | 程序化生成深灰微水泥墙面与灰底地坪 PNG 贴图（<=512px），无 EXR 依赖；v2.0 已移除黑橡胶颗粒贴图（由独立 floor-mat-001 资产负责地垫表面），兼顾 USD 与 GLB 观感 |
| ✅ 已采用 | 解析碰撞分离 | 视觉保留 24 段弧墙、吸顶灯带与灰边陈设细节；物理碰撞采用 26 个解析碰撞体（整块灰底地坪盒体 3.86 x 4.85 x 0.005 m、分段弧墙圆柱与简化家具包围盒），v2.0 已移除 col_rubber_mat_grid 与 col_office_chair，杜绝 World 层铺回地垫时双层地板碰撞 |
| ⏭️ 不适用 | 柔顺/易形变接触近似 | v2.0 去地垫刚性静态建筑外壳，不涉及大形变柔性体抓取交互；原办公椅绿布已随办公椅移至 World 层（仍为视觉摆件） |
| ✅ 已采用 | MuJoCo 确定性物理体检 | v2.0 已重跑 MuJoCo 4.2.0 500 Hz（dt=0.002 s）static_support 体检：指定主承重面 --support-z 0.005 m（灰底地坪顶面），26 个解析碰撞体；T1 静置 3 s 与 T2 2.2 kg 顶载稳定均 PASS（最终底面 0.004943 m，误差 -0.057 mm，xy 漂移 1.54e-7 m，z 抖动 0）；原生 Isaac Sim PhysX 另行实测 PASS（见 isaac_native_physx 行）。 |
| ✅ 已采用 | Isaac 原生 PhysX | 已在 NVIDIA GPU server（Isaac Sim 6.2.0.0 / Isaac Lab 3.0.0）运行原生 CPU PhysX 静态承重体检（--support-prim col_subfloor，support_z=0.005 m，dt=0.002 s，1500 步，2.2 kg 顶载）：26/26 碰撞体，T1 漂移 0，T2 静止误差 1.02e-8 m、xy 漂移 4.33e-8 m、z 抖动 4.47e-8 m、角速度 8.08e-4 rad/s，status=PASS |

## 3. 外部输入齐备度清单（区分训练关键 vs 非关键细节）

### 3.1 具身训练强相关

| 检查项 | 状态 | 来源（source） | 备注 |
| :--- | :--- | :--- | :--- |
| 实验室内部净宽（X）、净深（Y）、地面到吊顶净层高（Z） | `pending` | `estimated` | 用户选择选项 B 不做现场卷尺复测；净宽由横向 3 块 1.00 m 地垫与 1.20 m 参照桌双重印证，净深由 3x4=12 块地垫（4.00 m 纵深 + 0.15 m 前沿 + 0.70 m 后弧灰边）纠偏至 4.85 m（初版 3.85 m 偏差 -20.6%），净层高经四重标尺收敛至 2.70 m；v2.0 外壳沿用上述尺寸，剩余误差由 size_scale DR [0.95, 1.05] 兜底 |
| 主交互承载面高度：灰底地坪顶面（v2.0 去地垫外壳；独立 floor-mat-001 顶面 Z=0.025 m 由 World 层叠放） | `collected` | `estimated` | v2.0 移除内置 12 块橡胶地垫与压在地垫区的办公椅后，中央 3.00 x 4.00 m 区域主承重基底为灰底地坪顶面 Z=0.005 m；MuJoCo 门禁使用 --support-z 0.005 m；独立 floor-mat-001 与 white-crank-desk-001 由后续 World 层组装 |
| 静态建筑围护与室内陈设等效名义总质量 | `pending` | `assumed` | 未称重，static_support 固连世界；v2.0 去地垫建筑外壳与灰边靠墙陈设的等效名义总质量 |
| 可动关节行程 | `not_applicable` | `estimated` | 静态承重环境，无活动关节；桌椅与箱子当前固连于场景 |
| 易形变 / 柔顺接触特征 | `not_applicable` | `estimated` | 刚性静态环境；办公椅绿布仅作视觉摆件，不建入柔顺物理 |
| 黑颗粒橡胶地垫表面摩擦与恢复系数 | `pending` | `assumed` | v2.0 主承重面为 SubfloorPhysicsMaterial（静 0.65 / 动 0.55 / 恢复 0.05，行业先验未实测）；黑橡胶地垫已拆分出外壳，由独立 floor-mat-001 资产提供；训练用 friction DR [0.40, 0.75] 兜底 |
| 地面与橡胶地垫静态承重参考（未验证假设） | `pending` | `assumed` | 按常规室内楼板与橡胶地垫静态承重参考估算，属未验证假设（unverified assumption），非实测认证；升降桌已移除，不包含 50-60 kg 桌面承重参考 |
| 预留地垫区标尺：单块独立地垫 1.00 m x 1.00 m 与 3x4 = 12 块排布（v2.0 外壳不烘焙地垫） | `collected` | `provided` | 整个实验室平面尺度的核心标尺；v2.0 方案 B 已将内置 12 块地垫移除，中央 3.00 x 4.00 m 预留区完全净空，避免与独立 floor-mat-001 资产双层碰撞 |

### 3.2 非训练关键细节

说明：倒角圆角、焊缝/紧固件、外观 Logo/贴纸等对当前搬运策略低影响，供合作物流方快速排优先级。

| 检查项 | 状态 | 来源（source） | 备注 |
| :--- | :--- | :--- | :--- |
| 踢脚线黑白饰条倒角与墙面电源插座面板孔位 | `not_applicable` | `estimated` | 不影响机器人导航与抓取物理，无需拿卡尺测量 |
| 吊顶弧形灯带铝槽壁厚、空调风口格栅与烟感喷淋探头细部 | `not_applicable` | `estimated` | 高空纯视觉特征，只保留位置与外观轮廓，无需实测 |
| 黑色橡胶地垫局部拼缝微裂纹、红/蓝贴纸胶带精确长度及靠墙纸箱折耳、灭火器铭牌挂签与收纳筐内玩偶 | `not_applicable` | `estimated` | 仅作为视觉定位参考与次要背景杂物呈现，不建入物理凹凸以免干扰步态，无需逐件测量 |

## 4. 多源偏差账本（Delta Ledger）

偏差公式：`delta_pct = (baseline - reference) / reference * 100%`；超过 `±10%` 自动标记为需复核。

| 对照项 | 基准估算 | 实测 / 参考 | 计算偏差 | 阈值判定 | 备注 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| length_x_m | blind_draft：4.16 m | measured_or_updated：4.16 m | +0.0% | ✅ 在 ±10% 内 | 自动反思核算：偏差 +0.00%（误差在 5% 内） |
| depth_y_m | blind_draft：4.00 m | measured_or_updated：5.00 m | -20.0% | ⚠️ 超出 ±10%（需复核） | 自动反思核算：偏差 -20.00%（需联动复核） |
| height_z_m | blind_draft：2.9 m | measured_or_updated：2.8 m | +3.6% | ✅ 在 ±10% 内 | 自动反思核算：偏差 +3.57%（误差在 5% 内） |
| interior_clear_width_x | blind_draft：3.86 unit | measured_or_updated：3.86 unit | +0.0% | ✅ 在 ±10% 内 | 自动反思核算：偏差 +0.00%（误差在 5% 内） |
| interior_clear_depth_y | blind_draft：3.85 unit | measured_or_updated：4.85 unit | -20.6% | ⚠️ 超出 ±10%（需复核） | 自动反思核算：偏差 -20.62%（需联动复核） |
| interior_ceiling_height_z | blind_draft：2.8 unit | measured_or_updated：2.7 unit | +3.7% | ✅ 在 ±10% 内 | 自动反思核算：偏差 +3.70%（误差在 5% 内） |
| rubber_tile_edge_length | blind_draft：1.00 unit | measured_or_updated：1.00 unit | +0.0% | ✅ 在 ±10% 内 | 自动反思核算：偏差 +0.00%（误差在 5% 内） |
| rubber_mat_zone_width_x | blind_draft：3.00 unit | measured_or_updated：3.00 unit | +0.0% | ✅ 在 ±10% 内 | 自动反思核算：偏差 +0.00%（误差在 5% 内） |
| rubber_mat_zone_depth_y | blind_draft：3.00 unit | measured_or_updated：4.00 unit | -25.0% | ⚠️ 超出 ±10%（需复核） | 自动反思核算：偏差 -25.00%（需联动复核） |
| rubber_mat_thickness | blind_draft：0.02 unit | measured_or_updated：0.02 unit | +0.0% | ✅ 在 ±10% 内 | 自动反思核算：偏差 +0.00%（误差在 5% 内） |
| rubber_mat_top_z | blind_draft：0.025 unit | measured_or_updated：0.025 unit | +0.0% | ✅ 在 ±10% 内 | 自动反思核算：偏差 +0.00%（误差在 5% 内） |
| standing_desk_length_x | blind_draft：1.2 unit | measured_or_updated：1.2 unit | +0.0% | ✅ 在 ±10% 内 | 自动反思核算：偏差 +0.00%（误差在 5% 内） |
| standing_desk_depth_y | blind_draft：0.6 unit | measured_or_updated：0.6 unit | +0.0% | ✅ 在 ±10% 内 | 自动反思核算：偏差 +0.00%（误差在 5% 内） |
| standing_desk_height_above_mat | blind_draft：0.75 unit | measured_or_updated：0.88 unit | -14.8% | ⚠️ 超出 ±10%（需复核） | 自动反思核算：偏差 -14.77%（需联动复核） |

## 5. 85–90 分物理可靠性与 RL 域随机化建议

- MuJoCo 确定性物理体检：模式 `static_support`，dt = `0.002` s（500 Hz 口径），MuJoCo `4.2.0`，总判定 **PASS**。
- 85–90 分可靠性口径：以版本内保留的可复现生成脚本 + 确定性 MuJoCo 静态/动态门禁（静置漂移、承重、跌落、侧推等效摩擦、堆叠）作为可机检基线；不等同于实机或 Isaac PhysX 验收。

| 测试 | 状态 | 摘要 | 实测指标 |
| :--- | :--- | :--- | :--- |
| `T1_rest_3s` | PASS | T1_rest_3s: PASS | `diverged=False; dt_s=0.002; finite=True; joint_drift_detail={}; max_free_body_drift_m=0.0; max_movable_joint_drift=0.0; movable_joint_count=0; steps=1500` |
| `T2_top_load_stability` | PASS | T2_top_load_stability: PASS | `diverged=False; dt_s=0.002; final_box_bottom_z_m=0.004942866589967315; final_box_top_z_m=0.25494286660244936; finite=True; initial_box_bottom_z_m=0.024999999999999994; max_angular_speed_last_1s_rad_s=2.0597495532461246e-09; rest_bottom_error_m=-5.71334100326849e-05; steps=1500; support_xy_m=[0.0, 0.349999904632567]; support_z_m=0.005; test_box_size_m=[0.3, 0.25, 0.25]; top_load_kg=2.2; xy_drift_last_1s_m=1.5400410381976575e-07; z_jitter_last_1s_m=0.0` |

### RL 域随机化（DR）建议区间

| 参数 | 推荐区间 | 备注 |
| :--- | :--- | :--- |
| 摩擦系数（`friction`） | [0.4, 0.75] | 灰底地坪主承载面（v2.0 去地垫外壳）：覆盖干湿/粉尘及不同机器人足底材料差异；黑橡胶地垫由独立 floor-mat-001 资产提供（其原 DR [0.55, 1.05] 由 World 层管理） |
| 尺寸缩放（`size_scale`） | [0.95, 1.05] | 用户选择选项 B 未做现场卷尺复测，保留 ±5% 空间尺度随机化兜底由 3x4 地垫与多标尺视频反推的墙体/层高误差（v2.0 外壳与 World 拼装均适用） |
| 质量缩放（`mass_scale`） | [0.85, 1.15] | 静态环境质量不影响固连碰撞，保留标准模板范围 |
| lighting_intensity_and_color_temperature | [0.6, 1.4] | 照明与墙面反光随开灯/关灯变化明显，VLA 视觉训练建议叠加灯光亮度与色温域随机化 |

### 可选 P2 → P3 真机微标定预留口子

- **状态**：⏭️ 暂不需要 P3 标定（已留好代码与证据口子，不提前内卷）
- **后续建议**：默认先以 P2 物理基准配合宽范围 RL DR 进训练；仅当真机回放出现足底打滑或桌面推送明显失配时再启动 P2->P3 微标定

## 6. 诚实局限与待补项

- **Isaac PhysX = PASS**。
- 本卡中的 MuJoCo 门禁结果是离线确定性自检，不等同于实机物理成功或 Isaac Sim/PhysX 原生验收。

### 已声明的局限

- v2.0 方案 B 去地垫建筑外壳：中央 3.00 x 4.00 m 地垫预留区完全净空，独立地垫（12 x floor-mat-001）、白色升降桌与右后 5 爪绿布办公椅均不在本版本几何中，需由 scene/World 层按 Z=0.025 m 地垫顶面组装。
- 用户选择选项 B（不做现场卷尺复测）：除单块地垫 1.00 m x 1.00 m 为提供值外，房间净宽 3.86 m、净深 4.85 m、净层高 2.70 m、灰底厚度 0.005 m 与独立地垫厚度 0.020 m 均为基于 3x4=12 块地垫、1.20 x 0.60 x 0.88 m 参照桌、GB 4351.1 MFZ/ABC4 灭火器（0.49 m）与 GB 2099 86型插座（0.34 m）的视频/标准件反推估算，靠 size_scale DR [0.95, 1.05] 兜底。
- 灰底地坪表面摩擦参数采用行业先验（assumed，static 0.65 / sliding 0.55 / restitution 0.05），尚未做实体摩擦实验；黑橡胶地垫摩擦由独立 floor-mat-001 资产在 World 层定义；训练用 friction DR [0.40, 0.75] 兜底。
- 靠墙纸箱、收纳筐与后弧小黑桌/杯等灰边陈设简化为刚体视觉+包围盒占位；v2.0 不包含办公椅及其绿布。
- 双物理引擎仅覆盖 static_support 静置与 2.2 kg 顶载协议，不代表真实结构承重认证或主动交互任务验证。

### 待补项（未独立实测 / 估算假设 / 显式待办）

- [具身训练强相关] 实验室内部净宽（X）、净深（Y）、地面到吊顶净层高（Z）（来源 `estimated`，状态 `pending`）：用户选择选项 B 不做现场卷尺复测；净宽由横向 3 块 1.00 m 地垫与 1.20 m 参照桌双重印证，净深由 3x4=12 块地垫（4.00 m 纵深 + 0.15 m 前沿 + 0.70 m 后弧灰边）纠偏至 4.85 m（初版 3.85 m 偏差 -20.6%），净层高经四重标尺收敛至 2.70 m；v2.0 外壳沿用上述尺寸，剩余误差由 size_scale DR [0.95, 1.05] 兜底
- [具身训练强相关] 主交互承载面高度：灰底地坪顶面（v2.0 去地垫外壳；独立 floor-mat-001 顶面 Z=0.025 m 由 World 层叠放）（来源 `estimated`，状态 `collected`）：v2.0 移除内置 12 块橡胶地垫与压在地垫区的办公椅后，中央 3.00 x 4.00 m 区域主承重基底为灰底地坪顶面 Z=0.005 m；MuJoCo 门禁使用 --support-z 0.005 m；独立 floor-mat-001 与 white-crank-desk-001 由后续 World 层组装
- [具身训练强相关] 静态建筑围护与室内陈设等效名义总质量（来源 `assumed`，状态 `pending`）：未称重，static_support 固连世界；v2.0 去地垫建筑外壳与灰边靠墙陈设的等效名义总质量
- [具身训练强相关] 可动关节行程（来源 `estimated`，状态 `not_applicable`）：静态承重环境，无活动关节；桌椅与箱子当前固连于场景
- [具身训练强相关] 易形变 / 柔顺接触特征（来源 `estimated`，状态 `not_applicable`）：刚性静态环境；办公椅绿布仅作视觉摆件，不建入柔顺物理
- [具身训练强相关] 黑颗粒橡胶地垫表面摩擦与恢复系数（来源 `assumed`，状态 `pending`）：v2.0 主承重面为 SubfloorPhysicsMaterial（静 0.65 / 动 0.55 / 恢复 0.05，行业先验未实测）；黑橡胶地垫已拆分出外壳，由独立 floor-mat-001 资产提供；训练用 friction DR [0.40, 0.75] 兜底
- [具身训练强相关] 地面与橡胶地垫静态承重参考（未验证假设）（来源 `assumed`，状态 `pending`）：按常规室内楼板与橡胶地垫静态承重参考估算，属未验证假设（unverified assumption），非实测认证；升降桌已移除，不包含 50-60 kg 桌面承重参考
- [非训练关键细节] 踢脚线黑白饰条倒角与墙面电源插座面板孔位（来源 `estimated`，状态 `not_applicable`）：不影响机器人导航与抓取物理，无需拿卡尺测量
- [非训练关键细节] 吊顶弧形灯带铝槽壁厚、空调风口格栅与烟感喷淋探头细部（来源 `estimated`，状态 `not_applicable`）：高空纯视觉特征，只保留位置与外观轮廓，无需实测
- [非训练关键细节] 黑色橡胶地垫局部拼缝微裂纹、红/蓝贴纸胶带精确长度及靠墙纸箱折耳、灭火器铭牌挂签与收纳筐内玩偶（来源 `estimated`，状态 `not_applicable`）：仅作为视觉定位参考与次要背景杂物呈现，不建入物理凹凸以免干扰步态，无需逐件测量
- 如需更高精度，可在现场用卷尺复核墙体净宽/净深/层高与地垫厚度并升级 P2->P3 摩擦标定（当前为非必须）。
