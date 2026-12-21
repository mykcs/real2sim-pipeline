# P2 → P3 受控微交互动力学标定协议（Mini-SysID / CUE-Lite）

> **一句话定位**：本协议承接主流程（`S0 → S4` 产出的 85–90 分 **P2** 资产），用 **3–5 次低成本受控微交互实验**，把真机部署中暴露出来的关键动力学误差（打滑、滑行距离不对、滚轮卡顿、软箱侧壁形变）从“先验假设 + 宽 DR”升级为 **P3（实测标定 + 窄 DR）**。
>
> 思想参考：主动探索标定（`CUE: Calibration Using Exploration`, `arXiv:2611.02691`）与轻量视频滑行辨识（`Mini-SysID`），并针对物流与人形机器人安全边界做了极简化裁剪——**不做高风险无监督乱撞，只针对真机出错的那 1–2 个接触对做精准微测**。

---

## 1. 什么时候才需要用本协议？（防过度内卷）

**不要在首次建模时就强做 P3！** 遵循“先宽 DR 跑通，真机暴露误差再定点标定”的原则：

1. **先走完主流程拿到 P2**：用 Skill v2.1 做好几何 + 双引擎体检 + 材质先验 + 宽 `RL DR`（物理世界的数据增强）区间，直接进训练与真机首测。
2. **出现以下真机/实测失配信号时，再触发 P2 → P3**：
   - 机器人抓取/侧推纸箱或框架布箱时**明显打滑**，或实际滑行距离比仿真远/近 **30% 以上**；
   - 流利条上的箱子在真实货架上**滑不下去**或**冲速过快**，与仿真滚轮行为明显不一致；
   - 夹持框架布箱/软包时，侧壁压缩软硬度导致真机漏抓或夹扁。
3. **版本铁律**：P3 标定必须**新建递增版本目录**（如从 `v0.2` 升为 `v0.3`），严禁覆盖原 P2 历史版本。

---

## 2. 四项零门槛微交互实验（卷尺 + 手机 60fps 即可，10 分钟做完）

每项实验至少重复 **3–5 次**（去掉明显手抖/卡顿的异常次），只记录**具体哪一对接触面**（例如 `cardboard_box vs tabletop` 或 `fabric_box vs robot_finger_pad`）。**绝不允许测了地面摩擦，却把结果谎写成手爪摩擦。**

### 实验 A：斜面起滑法（测静摩擦 `static_friction`）
- **适用对象**：纸箱、框架布箱、托盘底面等。
- **怎么做**：把物体放在目标接触面（木板、桌面、或贴有同款手爪垫片的平板）上，缓慢平稳抬高平板一端，直到物体**刚开始滑动**的瞬间停住，用卷尺量抬起高度 `h`（米）和平板全长 `L`（米）（或直接用手机水平仪读倾角 `deg`）。重复 3–5 次。
- **原理**：$\mu_s = \tan\theta = \frac{h}{\sqrt{L^2 - h^2}}$。
- **一键计算与回填**：
  ```bash
  python3 scripts/calibrate_p2_to_p3.py tilt \
    --contact-pair "cardboard_box vs tabletop" \
    --ramp-length 0.60 \
    --heights 0.28,0.30,0.29,0.31 \
    --output <ver>/evidence/p3_calibration.json \
    --apply-spec <ver>/source/spec.json \
    --scorecard <ver>/provenance_scorecard.json
  ```

### 实验 B：轻推滑停法（测动摩擦 `dynamic_friction` / `sliding_mu`）
- **适用对象**：箱体在桌面、地面或分拣台上的滑行减速。
- **怎么做**：在水平面上给物体一次平稳水平轻推，放手后让它自然滑停；用手机 60fps 视频拍下过程（旁放卷尺作比例尺），读出脱手后总滑行距离 `d`（米）与滑停时间 `t`（秒），或脱手瞬时初速 `v0`（m/s）与滑行距离 `d`。重复 3–5 次。
- **原理**：匀减速近似 $a = \frac{2d}{t^2}$ 或 $a = \frac{v_0^2}{2d}$，等效动摩擦 $\mu_d = \frac{a}{g}$。
- **一键计算与回填**：
  ```bash
  python3 scripts/calibrate_p2_to_p3.py slide \
    --contact-pair "cardboard_box vs tabletop" \
    --pairs 0.42:0.55,0.45:0.57,0.40:0.54,0.43:0.56 \
    --output <ver>/evidence/p3_calibration.json \
    --apply-spec <ver>/source/spec.json \
    --scorecard <ver>/provenance_scorecard.json
  ```
  *(若从视频直接测得脱手初速 `v0` 与滑距 `d`，改传 `--vel-pairs v0:d,...`。)*

### 实验 C：流利条滚轮倾角滑落法（测等效滚动阻力 `mj_rolling_friction`）
- **适用对象**：带滚轴的流利条货架、无动力滚筒分拣台。
- **怎么做**：量出流利条倾角 $\alpha$（度，通常 3°–6°），把标准重量的箱子从静止松手，用手机视频记录下滑固定距离 `d`（如 `0.80 m`）所用时间 `t`（秒）。重复 3–5 次。
- **原理**：$a = \frac{2d}{t^2}$，等效滚动阻力系数 $\mu_{\text{roll}} = \max\!\left(0,\ \tan\alpha - \frac{a}{g\cos\alpha}\right)$。
- **一键计算与回填**：
  ```bash
  python3 scripts/calibrate_p2_to_p3.py roller \
    --contact-pair "cardboard_box vs flow_rack_rollers" \
    --angle-deg 4.0 \
    --pairs 0.80:1.25,0.80:1.22,0.80:1.28 \
    --output <ver>/evidence/p3_calibration.json \
    --apply-spec <ver>/source/spec.json \
    --scorecard <ver>/provenance_scorecard.json
  ```

### 实验 D：软箱侧壁轻压法（标定柔顺接触代理 `mj_solref`）
- **适用对象**：框架布箱、软包等有小幅弹性凹陷的物体。
- **怎么做**：把已知质量 `m`（如 `1.5 kg` 装满水瓶或简易推拉力计）平稳压在侧壁中部，用直尺量出稳态凹陷量 `dx`（毫米）。重复 3–5 次。
- **原理**：等效刚度 $k = \frac{m_{\text{load}} g}{\Delta x}$，结合箱体质量换算接触特征时间常数 $\tau \approx \sqrt{m_{\text{box}}/k}$，映射到 MuJoCo 稳定 `mj_solref` 候选区间 `[0.015, 0.06] s`（阻尼比默认 `1.0`）。
- **诚实边界**：仅用于**小形变柔顺刚体代理**，不等同于大形变布料/FEM 仿真。
- **一键计算与回填**：
  ```bash
  python3 scripts/calibrate_p2_to_p3.py squeeze \
    --contact-pair "fabric_box_sidewall vs gripper_pad" \
    --load-kg 1.5 \
    --box-mass-kg 1.2 \
    --deflections-mm 6.0,6.5,5.8,6.2 \
    --output <ver>/evidence/p3_calibration.json \
    --apply-spec <ver>/source/spec.json
  ```

---

## 3. P2 → P3 升级闭环与防“假 P3”硬标准

跑完上述 1 项或多项实验后，按以下 4 步收口：

1. **留证据不留大视频**：实验计算脚本自动生成轻量脱敏证据 `<ver>/evidence/p3_calibration.json`（保留每次原始读数、均值、中位数、标准差与收窄后的推荐 DR 区间）。**手机原始录像仍留在外部备份存储，严禁塞进资产版本目录。**
2. **回填 `spec.json` 与偏差账本**：
   - `--apply-spec` 会自动把被测参数的 `source` 从 `assumed` 升级为 `measured`，并把旧 P2 先验记入 `note`；
   - 若传入 `--scorecard`，脚本还会把 `P2 先验 vs P3 实测` 自动写入 `delta_ledger`，供合作方一眼看到标定修正幅度。
3. **收窄 DR 区间并升级物理等级**：
   - 针对已实测的接触对，可将 `dr_recommendations` 从 P2 盲猜宽区间收窄到脚本给出的实测推荐区间（约中位数 `±15%` 并外扩 `1σ`）；
   - **未实测的其它接触对（如未测的手指材质、未称重的满载工况）必须继续保留 `assumed` 与宽 DR**，并在 `limitations` 写清“本次 P3 仅标定了 XX 接触对”。
   - 满足“至少 1 项核心失配参数 ≥ 3 次实测 + `evidence/p3_calibration.json` 落盘”后，可将 `provenance_scorecard.json` 中的 `physics_grade` 从 `P2` 升级为 `P3`。
4. **重跑双引擎总闸**：
   - 重建 USD / MJCF 模型后，执行 `python3 scripts/verify_asset.py --version-dir <ver> --mode <mode>`，并补跑 GPU 原生 Isaac Sim PhysX 体检，重新渲染 `DELIVERY_CARD.md`。
