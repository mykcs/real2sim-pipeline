/**
 * Validate provenance_scorecard.json and render Chinese DELIVERY_CARD.md.
 * Ported from scripts/render_delivery_card.py with strict redline checks.
 */

export const SCHEMA_VERSION = "1.0";
export const TOOL_NAME = "render_delivery_card.ts";

const ALLOWED_SOURCE_CLASS = new Set(["real", "incidental", "imagination", "unknown"]);
const ALLOWED_G = new Set(["G0", "G1", "G2", "G3", "UNKNOWN"]);
const ALLOWED_P = new Set(["P0", "P1", "P2", "P3", "UNKNOWN"]);
const ALLOWED_VERSION_TAG = new Set(["stable", "research", "candidate", "draft", "deprecated"]);
const ALLOWED_CREATION_MODE = new Set([
  "blind_video_inference",
  "forensic_catalog_anchored",
  "field_measured",
  "partner_spec_driven",
  "ai_imagination_synthetic",
]);

export const CREATION_MODE_LABELS: Record<string, string> = {
  blind_video_inference: "视频盲推建模（blind_video_inference）",
  forensic_catalog_anchored: "侦探级型号/标准件反查锚定（forensic_catalog_anchored）",
  field_measured: "现场实测驱动（field_measured）",
  partner_spec_driven: "合作方规格驱动（partner_spec_driven）",
  ai_imagination_synthetic: "无实物 AI 合成/想象建模（ai_imagination_synthetic）",
};

const ALLOWED_METHOD_STATUS = new Set(["adopted", "not_adopted", "not_applicable"]);
const METHOD_SYMBOLS: Record<string, string> = {
  adopted: "✅ 已采用",
  not_adopted: "❌ 未采用",
  not_applicable: "⏭️ 不适用",
};

export const REQUIRED_METHODS: Record<string, string> = {
  video_frame_extraction: "视频抽帧解析",
  forensic_model_or_standard_part_inference: "侦探级型号/标准件反推",
  geometry_pure_python_cad: "几何建模后端：纯 Python 参数化 CAD",
  geometry_sculta: "几何建模后端：Sculta（Rust 无头 B-rep / GLB）",
  geometry_headless_blender: "几何建模后端：Headless Blender（bpy）",
  geometry_3d_scan_or_3dgs: "几何建模后端：3D 扫描 / 3DGS",
  surface_pbr_texture: "表面 PBR 纹理",
  analytic_collision_separation: "解析碰撞分离",
  compliant_deformable_contact_approximation: "柔顺/易形变接触近似",
  mujoco_physics_gate: "MuJoCo 确定性物理体检",
  isaac_native_physx: "Isaac 原生 PhysX",
};

const GEOMETRY_BACKEND_KEYS = [
  "geometry_pure_python_cad",
  "geometry_sculta",
  "geometry_headless_blender",
  "geometry_3d_scan_or_3dgs",
];

const ALLOWED_INPUT_STATUS = new Set(["collected", "missing", "pending", "not_applicable"]);
const ALLOWED_INPUT_SOURCE = new Set(["measured", "provided", "estimated", "assumed"]);

const REQUIRED_TRAINING_KEYS = [
  "overall_dimensions_measured",
  "support_surface_heights",
  "mass_empty_loaded",
  "movable_joint_travel",
  "deformable_contact_features",
];

const REQUIRED_NON_TRAINING_KEYS = [
  "chamfers_fillets",
  "weld_fasteners",
  "logos_stickers",
];

const ALLOWED_PHYSICS_STATUS = new Set(["PASS", "FAIL", "HOLD", "NOT_RUN", "UNKNOWN"]);
const PHYSICS_TEST_IDS: Record<string, string[]> = {
  static_support: ["T1_rest_3s", "T2_top_load_stability"],
  dynamic_prop: ["T1_rest_3s", "T2_drop_impact", "T3_lateral_push", "T4_two_box_stack"],
};
const DR_REQUIRED_KEYS = ["friction", "size_scale", "mass_scale"];
const ALLOWED_P3_CAL_STATUS = new Set(["not_needed_yet", "recommended", "completed"]);

export interface ComputedDeltaEntry {
  item: string;
  metric: string;
  unit: string;
  baseline_label: string;
  baseline_value: number;
  reference_label: string;
  reference_value: number;
  note: string;
  delta_pct: number;
  flagged: boolean;
  threshold_pct: number;
}

export interface ValidationResult {
  valid: boolean;
  errors: string[];
  computed_ledger: ComputedDeltaEntry[];
}

function isFiniteNumber(v: unknown): v is number {
  return typeof v === "number" && Number.isFinite(v);
}

function isNonEmptyStr(v: unknown): v is string {
  return typeof v === "string" && v.trim().length > 0;
}

function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function validateMethods(methods: unknown, physicsGate: unknown, errors: string[]): void {
  if (!Array.isArray(methods) || methods.length === 0) {
    errors.push("methods 必须是非空数组");
    return;
  }
  const seen = new Map<string, Record<string, unknown>>();
  methods.forEach((m, idx) => {
    if (!isRecord(m)) {
      errors.push(`methods[${idx}] 必须是对象`);
      return;
    }
    const key = m.key;
    if (!isNonEmptyStr(key)) {
      errors.push(`methods[${idx}] 缺少 key`);
      return;
    }
    if (seen.has(key)) {
      errors.push(`methods 中重复的 key: ${key}`);
    }
    seen.set(key, m);
    if (!isNonEmptyStr(m.name)) {
      errors.push(`methods[${key}] 缺少 name`);
    }
    const status = m.status;
    if (typeof status !== "string" || !ALLOWED_METHOD_STATUS.has(status)) {
      errors.push(`methods[${key}] status 非法: ${JSON.stringify(status)}`);
    }
    if (!isNonEmptyStr(m.note)) {
      errors.push(`methods[${key}] 缺少 note（未采用项必须写明原因）`);
    }
  });

  for (const [key, label] of Object.entries(REQUIRED_METHODS)) {
    if (!seen.has(key)) {
      errors.push(`methods 缺少必需行: ${key} (${label})`);
    }
  }

  const adoptedGeometry = GEOMETRY_BACKEND_KEYS.filter(
    (k) => seen.get(k)?.status === "adopted",
  );
  if (adoptedGeometry.length === 0) {
    errors.push("至少需要一个几何建模后端标记为 adopted");
  }

  const mj = seen.get("mujoco_physics_gate") ?? {};
  const isaac = seen.get("isaac_native_physx") ?? {};
  const pg = isRecord(physicsGate) ? physicsGate : {};
  const tests = Array.isArray(pg.tests) ? pg.tests : [];

  if (mj.status === "adopted" && tests.length === 0) {
    errors.push("mujoco_physics_gate 标为 adopted，但 physics_gate.tests 为空");
  }
  if (pg.overall_status === "PASS" && mj.status !== "adopted") {
    errors.push("physics_gate.overall_status=PASS 与 mujoco_physics_gate 非 adopted 矛盾");
  }
  const isaacStatus = pg.isaac_native_physx;
  if (isaacStatus === "PASS") {
    if (isaac.status !== "adopted") {
      errors.push("Isaac PhysX 标为 PASS 但方法矩阵未将 Isaac 标为 adopted");
    }
    const evidence = pg.isaac_evidence;
    const hasEvidence =
      (typeof evidence === "string" && evidence.trim().length > 0) ||
      (Array.isArray(evidence) && evidence.some((x) => isNonEmptyStr(x)));
    if (!hasEvidence) {
      errors.push("Isaac PhysX 标为 PASS 但缺少 isaac_evidence");
    }
  } else if (
    typeof isaacStatus === "string" &&
    ALLOWED_PHYSICS_STATUS.has(isaacStatus) &&
    isaac.status === "adopted"
  ) {
    errors.push(`isaac_native_physx=${isaacStatus} 与 Isaac 方法标为 adopted 矛盾`);
  }
}

function validateExternalInputs(externalInputs: unknown, errors: string[]): void {
  if (!isRecord(externalInputs)) {
    errors.push("external_inputs 必须是对象");
    return;
  }
  const loadRe = /50\s*[–-]\s*60\s*kg/i;
  const groups: ReadonlyArray<readonly [string, string[]]> = [
    ["training_critical", REQUIRED_TRAINING_KEYS],
    ["non_training_details", REQUIRED_NON_TRAINING_KEYS],
  ];

  for (const [groupKey, requiredKeys] of groups) {
    const items = externalInputs[groupKey];
    if (!Array.isArray(items)) {
      errors.push(`external_inputs.${groupKey} 必须是数组`);
      continue;
    }
    const byKey = new Map<string, Record<string, unknown>>();
    items.forEach((item, idx) => {
      const ctx = `external_inputs.${groupKey}[${idx}]`;
      if (!isRecord(item)) {
        errors.push(`${ctx} 必须是对象`);
        return;
      }
      const key = item.key;
      if (!isNonEmptyStr(key)) {
        errors.push(`${ctx} 缺少 key`);
        return;
      }
      if (byKey.has(key)) {
        errors.push(`${ctx} 重复的 key: ${key}`);
      }
      byKey.set(key, item);
      if (!isNonEmptyStr(item.item)) {
        errors.push(`${ctx} 缺少 item`);
      }
      if (typeof item.status !== "string" || !ALLOWED_INPUT_STATUS.has(item.status)) {
        errors.push(`${ctx} status 非法: ${JSON.stringify(item.status)}`);
      }
      if (typeof item.source !== "string" || !ALLOWED_INPUT_SOURCE.has(item.source)) {
        errors.push(`${ctx} source 非法: ${JSON.stringify(item.source)}`);
      }
      if (typeof item.note !== "string") {
        errors.push(`${ctx} 缺少 note（字符串，可为空但需显式给出）`);
      }
      const text = `${String(item.item ?? "")} ${String(item.note ?? "")}`;
      if (loadRe.test(text)) {
        const note = String(item.note ?? "");
        if (item.source !== "assumed" && !/假设|未验证|unverified|assumption/i.test(note)) {
          errors.push(
            `${ctx} 出现 50-60 kg 承载值，必须显式标为未验证假设（source=assumed 或 note 标注）`,
          );
        }
      }
    });

    for (const req of requiredKeys) {
      if (!byKey.has(req)) {
        errors.push(`external_inputs.${groupKey} 缺少必需项: ${req}`);
      }
    }
  }
}

function validateDeltaLedger(data: Record<string, unknown>, errors: string[]): ComputedDeltaEntry[] {
  const rawThreshold = data.delta_flag_threshold_pct;
  let threshold = 5.0;
  if (!isFiniteNumber(rawThreshold) || rawThreshold <= 0) {
    errors.push("delta_flag_threshold_pct 必须是大于 0 的数值（默认 5.0）");
  } else {
    threshold = rawThreshold;
  }

  const ledger = data.delta_ledger;
  if (!Array.isArray(ledger)) {
    errors.push("delta_ledger 必须是数组");
    return [];
  }

  const computed: ComputedDeltaEntry[] = [];
  ledger.forEach((entry, idx) => {
    const ctx = `delta_ledger[${idx}]`;
    if (!isRecord(entry)) {
      errors.push(`${ctx} 必须是对象`);
      return;
    }
    for (const field of ["item", "baseline_label", "reference_label", "unit"] as const) {
      if (!isNonEmptyStr(entry[field])) {
        errors.push(`${ctx} 缺少 ${field}`);
      }
    }
    if (entry.note !== undefined && typeof entry.note !== "string") {
      errors.push(`${ctx}.note 必须是字符串`);
    }
    const b = entry.baseline_value;
    const r = entry.reference_value;
    if (!isFiniteNumber(b)) {
      errors.push(`${ctx}.baseline_value 必须是有限数值`);
      return;
    }
    if (!isFiniteNumber(r)) {
      errors.push(`${ctx}.reference_value 必须是有限数值`);
      return;
    }
    if (r === 0) {
      errors.push(`${ctx}.reference_value 不能为 0（无法计算百分比偏差）`);
      return;
    }
    const delta = ((b - r) / r) * 100.0;
    if ("delta_pct" in entry) {
      const given = entry.delta_pct;
      if (!isFiniteNumber(given)) {
        errors.push(`${ctx}.delta_pct 必须是有限数值`);
      } else if (Math.abs(given - delta) > 0.05) {
        errors.push(`${ctx}.delta_pct=${given} 与按公式计算值 ${delta.toFixed(4)} 矛盾`);
      }
    }
    computed.push({
      item: String(entry.item ?? ""),
      metric: String(entry.metric ?? ""),
      unit: String(entry.unit ?? ""),
      baseline_label: String(entry.baseline_label ?? ""),
      baseline_value: b,
      reference_label: String(entry.reference_label ?? ""),
      reference_value: r,
      note: String(entry.note ?? ""),
      delta_pct: delta,
      flagged: Math.abs(delta) > threshold,
      threshold_pct: threshold,
    });
  });

  return computed;
}

function validatePhysicsGate(pg: unknown, errors: string[]): void {
  if (!isRecord(pg)) {
    errors.push("physics_gate 必须是对象");
    return;
  }
  if (!isNonEmptyStr(pg.mujoco_version)) {
    errors.push("physics_gate.mujoco_version 缺失");
  }
  const mode = pg.mode;
  if (typeof mode !== "string" || !(mode in PHYSICS_TEST_IDS)) {
    errors.push(`physics_gate.mode 非法: ${JSON.stringify(mode)}`);
  }
  if (!isFiniteNumber(pg.dt_s) || pg.dt_s <= 0) {
    errors.push("physics_gate.dt_s 必须是正数");
  }
  const overall = pg.overall_status;
  if (typeof overall !== "string" || !ALLOWED_PHYSICS_STATUS.has(overall)) {
    errors.push(`physics_gate.overall_status 非法: ${JSON.stringify(overall)}`);
  }
  const isaac = pg.isaac_native_physx;
  if (typeof isaac !== "string" || !ALLOWED_PHYSICS_STATUS.has(isaac)) {
    errors.push(`physics_gate.isaac_native_physx 非法: ${JSON.stringify(isaac)}`);
  }
  const tests = pg.tests;
  if (!Array.isArray(tests) || tests.length === 0) {
    errors.push("physics_gate.tests 必须是非空数组");
    return;
  }

  const seenIds: string[] = [];
  let anyFail = false;
  let allPass = true;
  tests.forEach((t, idx) => {
    const ctx = `physics_gate.tests[${idx}]`;
    if (!isRecord(t)) {
      errors.push(`${ctx} 必须是对象`);
      allPass = false;
      return;
    }
    const tid = t.test_id;
    if (!isNonEmptyStr(tid)) {
      errors.push(`${ctx} 缺少 test_id`);
    } else {
      if (seenIds.includes(tid)) {
        errors.push(`physics_gate.tests 重复 test_id: ${tid}`);
      }
      seenIds.push(tid);
    }
    const status = t.status;
    if (typeof status !== "string" || !ALLOWED_PHYSICS_STATUS.has(status)) {
      errors.push(`${ctx}.status 非法: ${JSON.stringify(status)}`);
    }
    if (!isNonEmptyStr(t.summary)) {
      errors.push(`${ctx} 缺少 summary`);
    }
    if ("metrics" in t && !isRecord(t.metrics)) {
      errors.push(`${ctx}.metrics 必须是对象`);
    }
    const summaryText = String(t.summary ?? "");
    if (status === "PASS" && /NOT_RUN|NOT RUN|未运行/i.test(summaryText)) {
      errors.push(`${ctx} 状态为 PASS 但 summary 含 NOT_RUN/未运行 描述`);
    }
    if (status === "FAIL") anyFail = true;
    if (status !== "PASS") allPass = false;
  });

  if (typeof mode === "string" && mode in PHYSICS_TEST_IDS) {
    for (const req of PHYSICS_TEST_IDS[mode]) {
      if (!seenIds.includes(req)) {
        errors.push(`physics_gate.mode=${mode} 缺少必需测试: ${req}`);
      }
    }
  }
  if (overall === "PASS" && !allPass) {
    errors.push("physics_gate.overall_status=PASS 但存在非 PASS 测试");
  }
  if (overall === "FAIL" && !anyFail) {
    errors.push("physics_gate.overall_status=FAIL 但没有任何 FAIL 测试");
  }
}

function validateDr(dr: unknown, errors: string[]): void {
  if (!isRecord(dr)) {
    errors.push("dr_recommendations 必须是对象");
    return;
  }
  for (const key of DR_REQUIRED_KEYS) {
    const entry = dr[key];
    if (!isRecord(entry)) {
      errors.push(`dr_recommendations.${key} 缺失或不是对象`);
      continue;
    }
    const rng = entry.range;
    if (!Array.isArray(rng) || rng.length !== 2 || !isFiniteNumber(rng[0]) || !isFiniteNumber(rng[1])) {
      errors.push(`dr_recommendations.${key}.range 必须是两个有限数值`);
      continue;
    }
    const [lo, hi] = rng;
    if (lo > hi) {
      errors.push(`dr_recommendations.${key}.range 下限大于上限: ${JSON.stringify(rng)}`);
    }
    if (key === "friction" && lo < 0) {
      errors.push("dr_recommendations.friction.range 不能为负");
    }
    if ((key === "size_scale" || key === "mass_scale") && lo <= 0) {
      errors.push(`dr_recommendations.${key}.range 必须为正数比例`);
    }
    if (!isNonEmptyStr(entry.note)) {
      errors.push(`dr_recommendations.${key} 缺少 note`);
    }
  }

  const extra = dr.extra ?? [];
  if (!Array.isArray(extra)) {
    errors.push("dr_recommendations.extra 必须是数组");
    return;
  }
  extra.forEach((item, idx) => {
    const ctx = `dr_recommendations.extra[${idx}]`;
    if (!isRecord(item)) {
      errors.push(`${ctx} 必须是对象`);
      return;
    }
    if (!isNonEmptyStr(item.parameter)) {
      errors.push(`${ctx} 缺少 parameter`);
    }
    const rng = item.range;
    if (
      !Array.isArray(rng) ||
      rng.length !== 2 ||
      !isFiniteNumber(rng[0]) ||
      !isFiniteNumber(rng[1]) ||
      rng[0] > rng[1]
    ) {
      errors.push(`${ctx}.range 必须是 [low, high] 有限数值`);
    }
    if (!isNonEmptyStr(item.note)) {
      errors.push(`${ctx} 缺少 note`);
    }
  });
}

export function validateScorecard(data: unknown): ValidationResult {
  const errors: string[] = [];
  if (!isRecord(data)) {
    return { valid: false, errors: ["scorecard 顶层必须是 JSON 对象"], computed_ledger: [] };
  }
  if (data.schema_version !== SCHEMA_VERSION) {
    errors.push(`schema_version 必须为 ${JSON.stringify(SCHEMA_VERSION)}`);
  }
  let asset: Record<string, unknown> = {};
  if (!isRecord(data.asset)) {
    errors.push("asset 必须是对象");
  } else {
    asset = data.asset;
  }

  const assetId = asset.asset_id;
  if (typeof assetId !== "string" || !/^[a-z0-9-]+-\d{3}$/.test(assetId)) {
    errors.push(`asset.asset_id 非法（应为小写短横线+三位编号）: ${JSON.stringify(assetId)}`);
  }
  for (const field of ["label", "version", "creation_mode_note", "produced_at"] as const) {
    if (!isNonEmptyStr(asset[field])) {
      errors.push(`asset.${field} 缺失或为空`);
    }
  }
  if (typeof asset.source_class !== "string" || !ALLOWED_SOURCE_CLASS.has(asset.source_class)) {
    errors.push(`asset.source_class 非法: ${JSON.stringify(asset.source_class)}`);
  }
  if (typeof asset.creation_mode !== "string" || !ALLOWED_CREATION_MODE.has(asset.creation_mode)) {
    errors.push(`asset.creation_mode 非法: ${JSON.stringify(asset.creation_mode)}`);
  }
  if (typeof asset.geometry_grade !== "string" || !ALLOWED_G.has(asset.geometry_grade)) {
    errors.push(`asset.geometry_grade 非法: ${JSON.stringify(asset.geometry_grade)}`);
  }
  if (typeof asset.physics_grade !== "string" || !ALLOWED_P.has(asset.physics_grade)) {
    errors.push(`asset.physics_grade 非法: ${JSON.stringify(asset.physics_grade)}`);
  }
  if (typeof asset.version_tag !== "string" || !ALLOWED_VERSION_TAG.has(asset.version_tag)) {
    errors.push(`asset.version_tag 非法: ${JSON.stringify(asset.version_tag)}`);
  }
  if (!isFiniteNumber(asset.bundle_size_mb) || asset.bundle_size_mb < 0) {
    errors.push("asset.bundle_size_mb 必须是非负数值");
  }

  validateMethods(data.methods, data.physics_gate, errors);
  validateExternalInputs(data.external_inputs, errors);
  const computedLedger = validateDeltaLedger(data, errors);
  validatePhysicsGate(data.physics_gate, errors);
  validateDr(data.dr_recommendations, errors);
  if ("p3_calibration" in data && data.p3_calibration !== null && data.p3_calibration !== undefined) {
    const p3 = data.p3_calibration;
    if (!isRecord(p3)) {
      errors.push("p3_calibration 必须是对象");
    } else {
      const st = p3.status;
      if (typeof st !== "string" || !ALLOWED_P3_CAL_STATUS.has(st)) {
        errors.push(`p3_calibration.status 非法: ${JSON.stringify(st)}`);
      }
      if (st === "completed" && !isNonEmptyStr(p3.evidence_path)) {
        errors.push("p3_calibration.status=completed 时必须提供 evidence_path（防假 P3）");
      }
      const pairs = p3.calibrated_pairs ?? [];
      if (!Array.isArray(pairs) || !pairs.every((x) => typeof x === "string")) {
        errors.push("p3_calibration.calibrated_pairs 必须是字符串数组");
      }
      if ("note" in p3 && typeof p3.note !== "string") {
        errors.push("p3_calibration.note 必须是字符串");
      }
    }
  }

  const limitations = data.limitations;
  if (!Array.isArray(limitations) || limitations.length === 0 || !limitations.every((x) => isNonEmptyStr(x))) {
    errors.push("limitations 必须是非空字符串数组");
  }
  if (
    "pending_items" in data &&
    (!Array.isArray(data.pending_items) || !data.pending_items.every((x) => typeof x === "string"))
  ) {
    errors.push("pending_items 必须是字符串数组");
  }

  return {
    valid: errors.length === 0,
    errors,
    computed_ledger: computedLedger,
  };
}

function fmtValue(v: unknown): string {
  if (typeof v === "number" && Number.isFinite(v)) {
    if (Number.isInteger(v)) return v.toFixed(2);
    return Number(v.toPrecision(4)).toString();
  }
  return String(v);
}

function fmtMetrics(metrics: unknown): string {
  if (!isRecord(metrics) || Object.keys(metrics).length === 0) return "（无）";
  return Object.keys(metrics)
    .sort()
    .map((key) => {
      const value = metrics[key];
      const rendered = typeof value === "object" && value !== null ? JSON.stringify(value) : String(value);
      return `${key}=${rendered}`;
    })
    .join("; ");
}

export function renderDeliveryCard(
  data: Record<string, unknown>,
  computedLedger: ComputedDeltaEntry[],
): string {
  const asset = data.asset as Record<string, unknown>;
  const threshold = Number(data.delta_flag_threshold_pct);
  const pg = (data.physics_gate ?? {}) as Record<string, unknown>;
  const lines: string[] = [];

  lines.push(`# 交付体检卡：${asset.label}（${asset.asset_id} @ ${asset.version}）`);
  lines.push("");

  const mjStatus = pg.overall_status;
  const isaacStatus = pg.isaac_native_physx;
  if (mjStatus === "PASS" && isaacStatus === "PASS") {
    lines.push("> **交付状态：✅ 双引擎全通关完工（MuJoCo + 原生 Isaac Sim PhysX 双 PASS）**");
  } else if (mjStatus === "PASS") {
    lines.push("> **交付状态：⚠️ 尚未完工（半成品草稿）— 本地 MuJoCo 已过，缺必考项 Isaac Sim 原生 PhysX 测试**");
  } else {
    lines.push("> **交付状态：🔴 未通过物理门禁（仅作调试草稿，禁止正式入库）**");
  }
  lines.push("");
  lines.push(
    "> 本卡由 `render_delivery_card` 依据 `provenance_scorecard.json` 自动校验并渲染，供实验室同学与外部合作物流方约 30 秒审阅纠偏。",
  );
  lines.push("");

  // 1. Basic info
  lines.push("## 1. 基本信息与创建模式归因");
  lines.push("");
  lines.push("| 项目 | 内容 |");
  lines.push("| :--- | :--- |");
  lines.push(`| 资产 ID | \`${asset.asset_id}\` |`);
  lines.push(`| 资产名称 | ${asset.label} |`);
  lines.push(`| 版本 | \`${asset.version}\` |`);
  lines.push(`| 来源分类（Source Class） | \`${asset.source_class}\` |`);
  lines.push(`| 总大小 | ${Number(asset.bundle_size_mb).toFixed(4)} MB |`);
  lines.push(`| 几何等级 / 物理等级 | **${asset.geometry_grade} / ${asset.physics_grade}** |`);
  lines.push(`| 版本标签（version_tag） | \`${asset.version_tag}\` |`);
  const mode = String(asset.creation_mode);
  lines.push(`| 创建模式归因 | \`${mode}\` — ${CREATION_MODE_LABELS[mode] ?? mode} |`);
  lines.push(`| 归因说明 | ${asset.creation_mode_note} |`);
  lines.push(`| 产出日期 | ${asset.produced_at} |`);
  lines.push("");

  // 2. Method transparency matrix
  lines.push("## 2. 方法透明矩阵（已采用 + 明确未采用及原因）");
  lines.push("");
  lines.push("| 状态 | 方法 | 说明与原因 |");
  lines.push("| :--- | :--- | :--- |");
  const methods = (data.methods ?? []) as Array<Record<string, unknown>>;
  const methodByKey = new Map(methods.map((m) => [String(m.key), m]));
  const orderedKeys = [
    ...Object.keys(REQUIRED_METHODS),
    ...methods.map((m) => String(m.key)).filter((k) => !(k in REQUIRED_METHODS)),
  ];
  for (const key of orderedKeys) {
    const m = methodByKey.get(key);
    if (!m) continue;
    const symbol = METHOD_SYMBOLS[String(m.status)] ?? String(m.status);
    lines.push(`| ${symbol} | ${m.name} | ${m.note} |`);
  }
  lines.push("");

  // 3. External inputs
  lines.push("## 3. 外部输入齐备度清单（区分训练关键 vs 非关键细节）");
  lines.push("");
  const ext = data.external_inputs as Record<string, Array<Record<string, unknown>>>;
  const renderInputGroup = (title: string, items: Array<Record<string, unknown>>, note = "") => {
    lines.push(`### ${title}`);
    lines.push("");
    if (note) {
      lines.push(note);
      lines.push("");
    }
    lines.push("| 检查项 | 状态 | 来源（source） | 备注 |");
    lines.push("| :--- | :--- | :--- | :--- |");
    for (const item of items) {
      lines.push(`| ${item.item} | \`${item.status}\` | \`${item.source}\` | ${item.note} |`);
    }
    lines.push("");
  };
  renderInputGroup("3.1 具身训练强相关", ext.training_critical);
  renderInputGroup(
    "3.2 非训练关键细节",
    ext.non_training_details,
    "说明：倒角圆角、焊缝/紧固件、外观 Logo/贴纸等对当前搬运策略低影响，供合作物流方快速排优先级。",
  );

  // 4. Delta ledger
  lines.push("## 4. 多源偏差账本（Delta Ledger）");
  lines.push("");
  lines.push(
    `偏差公式：\`delta_pct = (baseline - reference) / reference * 100%\`；超过 \`±${threshold}%\` 自动标记为需复核。`,
  );
  lines.push("");
  if (computedLedger.length === 0) {
    lines.push("（本版本无基准估算 vs 实测/参考的对照项。）");
    lines.push("");
  } else {
    lines.push("| 对照项 | 基准估算 | 实测 / 参考 | 计算偏差 | 阈值判定 | 备注 |");
    lines.push("| :--- | :--- | :--- | :--- | :--- | :--- |");
    for (const d of computedLedger) {
      const sign = d.delta_pct >= 0 ? "+" : "";
      const deltaText = `${sign}${d.delta_pct.toFixed(1)}%`;
      const flag = d.flagged
        ? `⚠️ 超出 ±${threshold}%（需复核）`
        : `✅ 在 ±${threshold}% 内`;
      const baselineTxt = `${d.baseline_label}：${fmtValue(d.baseline_value)} ${d.unit}`.trim();
      const referenceTxt = `${d.reference_label}：${fmtValue(d.reference_value)} ${d.unit}`.trim();
      lines.push(`| ${d.item} | ${baselineTxt} | ${referenceTxt} | ${deltaText} | ${flag} | ${d.note} |`);
    }
    lines.push("");
  }

  // 5. Physics gate + DR
  lines.push("## 5. 85–90 分物理可靠性与 RL 域随机化建议");
  lines.push("");
  lines.push(
    `- MuJoCo 确定性物理体检：模式 \`${pg.mode}\`，dt = \`${pg.dt_s}\` s（500 Hz 口径），MuJoCo \`${pg.mujoco_version}\`，总判定 **${pg.overall_status}**。`,
  );
  lines.push(
    "- 85–90 分可靠性口径：以版本内保留的可复现生成脚本 + 确定性 MuJoCo 静态/动态门禁（静置漂移、承重、跌落、侧推等效摩擦、堆叠）作为可机检基线；不等同于实机或 Isaac PhysX 验收。",
  );
  lines.push("");
  lines.push("| 测试 | 状态 | 摘要 | 实测指标 |");
  lines.push("| :--- | :--- | :--- | :--- |");
  for (const t of (pg.tests ?? []) as Array<Record<string, unknown>>) {
    lines.push(`| \`${t.test_id}\` | ${t.status} | ${t.summary} | \`${fmtMetrics(t.metrics)}\` |`);
  }
  lines.push("");
  lines.push("### RL 域随机化（DR）建议区间");
  lines.push("");
  lines.push("| 参数 | 推荐区间 | 备注 |");
  lines.push("| :--- | :--- | :--- |");
  const dr = data.dr_recommendations as Record<string, Record<string, unknown>>;
  for (const [key, label] of [
    ["friction", "摩擦系数"],
    ["size_scale", "尺寸缩放"],
    ["mass_scale", "质量缩放"],
  ] as const) {
    const entry = dr[key];
    const [lo, hi] = entry.range as [number, number];
    lines.push(`| ${label}（\`${key}\`） | [${fmtValue(lo)}, ${fmtValue(hi)}] | ${entry.note} |`);
  }
  const drExtra = (data.dr_recommendations as Record<string, unknown>).extra;
  if (Array.isArray(drExtra)) {
    for (const item of drExtra as Array<Record<string, unknown>>) {
      const [lo, hi] = item.range as [number, number];
      const unitSuffix = isNonEmptyStr(item.unit) ? ` ${item.unit}` : "";
      lines.push(
        `| ${item.parameter} | [${fmtValue(lo)}${unitSuffix}, ${fmtValue(hi)}${unitSuffix}] | ${item.note} |`,
      );
    }
  }
  lines.push("");
  lines.push("### 可选 P2 → P3 真机微标定预留口子");
  lines.push("");
  const p3 = isRecord(data.p3_calibration) ? data.p3_calibration : {};
  const p3Status = typeof p3.status === "string" ? p3.status : "not_needed_yet";
  const p3Note =
    (typeof p3.note === "string" && p3.note.trim()) ||
    "默认先用 P2（先验 + 宽 DR）进仿真训练；仅当真机部署暴露打滑、滑距差 >30%、流利条阻力异常或软箱漏抓时，再按 `references/p2-to-p3-calibration.md` 做 3–5 次受控微实验并运行 `scripts/calibrate_p2_to_p3.py` 升 P3。";
  if (p3Status === "completed") {
    const pairs = Array.isArray(p3.calibrated_pairs) ? (p3.calibrated_pairs as string[]) : [];
    const pairsTxt = pairs.length > 0 ? pairs.join("、") : "见标定证据";
    lines.push(`- **状态**：✅ 已完成 P2 → P3 受控微交互标定（证据：\`${String(p3.evidence_path ?? "")}\`）`);
    lines.push(`- **已实测接触对**：${pairsTxt}`);
    lines.push(`- **说明**：${p3Note}`);
  } else if (p3Status === "recommended") {
    lines.push("- **状态**：🔧 建议执行 P2 → P3 定点微交互标定");
    lines.push(`- **建议动作**：${p3Note}`);
  } else {
    lines.push("- **状态**：⏭️ 暂不需要 P3 标定（已留好代码与证据口子，不提前内卷）");
    lines.push(`- **后续建议**：${p3Note}`);
  }
  lines.push("");

  // 6. Honest limitations
  lines.push("## 6. 诚实局限与待补项");
  lines.push("");
  if (isaacStatus === "NOT_RUN") {
    lines.push("- **Isaac PhysX = NOT_RUN**（Isaac Sim 原生 PhysX 未运行；严禁标为 PASS）。");
  } else {
    lines.push(`- **Isaac PhysX = ${isaacStatus}**。`);
  }
  lines.push("- 本卡中的 MuJoCo 门禁结果是离线确定性自检，不等同于实机物理成功或 Isaac Sim/PhysX 原生验收。");
  lines.push("");
  lines.push("### 已声明的局限");
  lines.push("");
  for (const item of data.limitations as string[]) {
    lines.push(`- ${item}`);
  }
  lines.push("");
  lines.push("### 待补项（未独立实测 / 估算假设 / 显式待办）");
  lines.push("");
  let pendingAny = false;
  for (const [groupKey, groupLabel] of [
    ["training_critical", "具身训练强相关"],
    ["non_training_details", "非训练关键细节"],
  ] as const) {
    for (const item of ext[groupKey]) {
      if (
        item.status === "missing" ||
        item.status === "pending" ||
        item.source === "estimated" ||
        item.source === "assumed"
      ) {
        pendingAny = true;
        lines.push(`- [${groupLabel}] ${item.item}（来源 \`${item.source}\`，状态 \`${item.status}\`）：${item.note}`);
      }
    }
  }
  if (Array.isArray(data.pending_items)) {
    for (const extraItem of data.pending_items as string[]) {
      pendingAny = true;
      lines.push(`- ${extraItem}`);
    }
  }
  if (!pendingAny) {
    lines.push("- 无额外待补项（仍保留上方局限声明）。");
  }
  lines.push("");

  return lines.join("\n");
}
