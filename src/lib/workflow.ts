/**
 * Code-driven workflow tools: status, blind->measured reflect,
 * Isaac evidence sanitizer, and scorecard sync.
 * Ported from scripts/workflow_tools.py.
 */

import { METHOD_KEYS } from "./contract.ts";

export const CASCADE_HINTS: Record<string, string> = {
  height_z_m: "检查：立柱重叠量、摇把/横梁净空、桌面碰撞顶面 z、质心 Z、俯视/特写相机高度",
  length_x_m: "检查：左右立柱中心距、横梁与联动杆长度、桌面悬挑与摇把探出量",
  depth_y_m: "检查：T 型地脚长度、侧托臂长度、脚垫 Y 偏移",
  tabletop_thickness_m: "检查：桌面碰撞盒厚度、桌底横梁与托臂起始 Z",
  sliding_mu: "检查：MJCF geom friction、USD PhysicsMaterialAPI 静态/动摩擦、RL DR 区间",
};

const DROP_KEYS = new Set([
  "cuda_uuid",
  "cuda_visible_devices",
  "active_gpu_setting",
  "hostname",
  "host",
  "node",
]);

export function stripPrivate<T>(obj: T): T {
  if (obj && typeof obj === "object") {
    if (Array.isArray(obj)) {
      return obj.map((item) => stripPrivate(item)) as unknown as T;
    }
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(obj as Record<string, unknown>)) {
      if (!DROP_KEYS.has(k)) {
        out[k] = stripPrivate(v);
      }
    }
    return out as T;
  }
  if (typeof obj === "string") {
    let s = obj.replace(/\/(?:Users|home)\/[^\s"']+/g, "<redacted-home>");
    s = s.replace(/\/(?:private\/)?tmp\/[^\s"']+/g, "<redacted-tmp>");
    s = s.replace(/\/data[0-9]+\/[^\s"']+/g, "<redacted-data>");
    s = s.replace(/[A-Za-z]:\\Users\\[^\s"']+/g, "<redacted-home>");
    return s as unknown as T;
  }
  return obj;
}

export interface ReflectEntry {
  item: string;
  metric: string;
  unit: string;
  baseline_label: string;
  baseline_value: number;
  reference_label: string;
  reference_value: number;
  note: string;
}

export interface ReflectLine {
  group: string;
  key: string;
  blind: number;
  actual: number;
  delta_pct: number;
  flagged: boolean;
}

export interface ReflectResult {
  comparisons: ReflectLine[];
  cascades: string[];
  ledger: ReflectEntry[];
  updatedScorecard?: Record<string, unknown>;
}

export function runReflect(
  oldSpec: Record<string, unknown>,
  newSpec: Record<string, unknown>,
  scorecard?: Record<string, unknown> | null,
): ReflectResult {
  const comparisons: ReflectLine[] = [];
  const cascades: string[] = [];
  const ledger: ReflectEntry[] = [];

  const getDimGroup = (spec: Record<string, unknown>, group: string): Record<string, unknown> => {
    const dims = spec?.dimensions;
    if (!dims || typeof dims !== "object" || Array.isArray(dims)) return {};
    const g = (dims as Record<string, unknown>)[group];
    if (!g || typeof g !== "object" || Array.isArray(g)) return {};
    return g as Record<string, unknown>;
  };

  const compareGroup = (group: string, oldG: Record<string, unknown>, newG: Record<string, unknown>) => {
    for (const [k, nv] of Object.entries(newG)) {
      const ov = oldG[k];
      if (
        ov && typeof ov === "object" && !Array.isArray(ov) &&
        nv && typeof nv === "object" && !Array.isArray(nv)
      ) {
        const bvRaw = (ov as Record<string, unknown>).value;
        const rvRaw = (nv as Record<string, unknown>).value;
        if (typeof bvRaw === "number" && Number.isFinite(bvRaw) && typeof rvRaw === "number" && Number.isFinite(rvRaw)) {
          if (rvRaw === 0) continue;
          const pct = ((bvRaw - rvRaw) / rvRaw) * 100.0;
          const flagged = Math.abs(pct) > 5.0;
          comparisons.push({ group, key: k, blind: bvRaw, actual: rvRaw, delta_pct: pct, flagged });
          if (Math.abs(pct) > 1e-6 && k in CASCADE_HINTS) {
            const sign = pct >= 0 ? "+" : "";
            cascades.push(`- ${k} (${sign}${pct.toFixed(1)}%): ${CASCADE_HINTS[k]}`);
          }
          const sign = pct >= 0 ? "+" : "";
          ledger.push({
            item: k,
            metric: k,
            unit: k.endsWith("_m") ? "m" : "unit",
            baseline_label: "blind_draft",
            baseline_value: bvRaw,
            reference_label: "measured_or_updated",
            reference_value: rvRaw,
            note: `自动反思核算：偏差 ${sign}${pct.toFixed(2)}%（${flagged ? "需联动复核" : "误差在 5% 内"}）`,
          });
        }
      }
    }
  };

  compareGroup("overall", getDimGroup(oldSpec, "overall"), getDimGroup(newSpec, "overall"));
  compareGroup("key_surfaces", getDimGroup(oldSpec, "key_surfaces"), getDimGroup(newSpec, "key_surfaces"));

  let updatedScorecard: Record<string, unknown> | undefined;
  if (scorecard && ledger.length > 0) {
    updatedScorecard = structuredClone(scorecard);
    updatedScorecard.delta_ledger = ledger;
  }

  return { comparisons, cascades, ledger, updatedScorecard };
}

export function sanitizeIsaacEvidence(
  staticRaw: Record<string, unknown>,
  artRaw: Record<string, unknown>,
): Record<string, unknown> {
  const st = stripPrivate(staticRaw);
  const ar = stripPrivate(artRaw);
  const overall = st.status === "PASS" && ar.status === "PASS" ? "PASS" : "FAIL";
  return {
    schema: "r2s-native-physx-gate-combined/v1",
    asset_id: (ar.asset_id as string) ?? (st.asset_id as string) ?? "",
    version: (ar.version as string) ?? (st.version as string) ?? "",
    overall_status: overall,
    runtime: (ar.runtime as Record<string, unknown>) ?? {},
    static: st,
    articulated: ar,
  };
}

export function getStatusBadge(scorecard: Record<string, unknown>): { badge: string; tier: "pass" | "draft" | "fail"; message: string } {
  const asset = (scorecard.asset ?? {}) as Record<string, unknown>;
  const pg = (scorecard.physics_gate ?? {}) as Record<string, unknown>;
  const mjS = String(pg.overall_status ?? "NOT_RUN");
  const isS = String(pg.isaac_native_physx ?? "NOT_RUN");
  let badge: string;
  let tier: "pass" | "draft" | "fail";
  if (mjS === "PASS" && isS === "PASS") {
    badge = "✅ 双引擎全通关完工（MuJoCo + 原生 Isaac Sim PhysX 双 PASS）";
    tier = "pass";
  } else if (mjS === "PASS") {
    badge = "⚠️ 尚未完工（半成品草稿）：本地 MuJoCo 已过，缺必考项 Isaac Sim 原生 PhysX 测试";
    tier = "draft";
  } else {
    badge = "🔴 未通过物理门禁（待修复）";
    tier = "fail";
  }
  return {
    badge,
    tier,
    message: `STATUS [${String(asset.asset_id ?? "unknown")} ${String(asset.version ?? "unknown")}]: ${badge}`,
  };
}

export function syncScorecard(
  scorecardInput: Record<string, unknown>,
  options: {
    auditReport?: Record<string, unknown> | null;
    mujocoReport?: Record<string, unknown> | null;
    isaacReport?: Record<string, unknown> | null;
  } = {},
): { ok: boolean; errors: string[]; scorecard?: Record<string, unknown>; status?: ReturnType<typeof getStatusBadge> } {
  const sc = structuredClone(scorecardInput);
  const errors: string[] = [];

  const methods = Array.isArray(sc.methods) ? sc.methods : [];
  const mMap = new Map<string, Record<string, unknown>>();
  for (const m of methods) {
    if (m && typeof m === "object") {
      const k = (m as Record<string, unknown>).key;
      if (typeof k === "string") mMap.set(k, m as Record<string, unknown>);
    }
  }
  const missing = METHOD_KEYS.filter(([k]) => {
    const row = mMap.get(k);
    return !row || String(row.note ?? "").trim().length < 6;
  }).map(([k]) => k);
  if (missing.length > 0) {
    errors.push(`SYNC_ERROR: methods[] missing or too-brief (<6 chars) rationale note for: ${JSON.stringify(missing)}`);
    return { ok: false, errors };
  }

  if (options.auditReport) {
    const summary = options.auditReport.summary as Record<string, unknown> | undefined;
    const mb = summary?.total_mb;
    if (typeof mb === "number" && Number.isFinite(mb)) {
      const asset = (sc.asset ?? {}) as Record<string, unknown>;
      asset.bundle_size_mb = Math.round(mb * 10000) / 10000;
      sc.asset = asset;
    }
  }

  const pg = ((sc.physics_gate ?? {}) as Record<string, unknown>);
  sc.physics_gate = pg;

  if (options.mujocoReport) {
    const mj = options.mujocoReport;
    pg.mujoco_version = String(mj.mujoco_version ?? "NOT_RUN");
    pg.mode = String(mj.mode ?? "static_support");
    pg.dt_s = Number(mj.dt_s ?? 0.002);
    pg.overall_status = String(mj.overall_status ?? "NOT_RUN");
    const rawT = mj.tests;
    if (rawT && typeof rawT === "object" && !Array.isArray(rawT)) {
      pg.tests = Object.entries(rawT as Record<string, Record<string, unknown>>).map(([tid, td]) => ({
        test_id: tid,
        status: String(td?.status ?? "NOT_RUN"),
        summary: String(td?.summary || `${tid}: ${td?.status}`),
        metrics: td?.metrics ?? {},
      }));
    }
  }

  if (options.isaacReport) {
    pg.isaac_native_physx = String(options.isaacReport.overall_status ?? "NOT_RUN");
    pg.isaac_evidence = "evidence/isaac_physx_selfcheck.json";
  } else {
    pg.isaac_native_physx = String(pg.isaac_native_physx ?? "NOT_RUN");
    if (pg.isaac_native_physx === "NOT_RUN") {
      pg.isaac_evidence = "";
    }
  }

  const tests = Array.isArray(pg.tests) ? pg.tests : [];
  for (const t of tests) {
    if (t && typeof t === "object") {
      const rec = t as Record<string, unknown>;
      if (rec.status === "PASS") {
        const sum = String(rec.summary ?? "");
        for (const bad of ["NOT_RUN", "NOT RUN", "未运行"]) {
          if (sum.includes(bad)) {
            errors.push(`SYNC_ERROR: PASS test '${String(rec.test_id)}' contains '${bad}'`);
          }
        }
      }
    }
  }

  if (errors.length > 0) {
    return { ok: false, errors };
  }

  if (!sc.p3_calibration || typeof sc.p3_calibration !== "object" || Array.isArray(sc.p3_calibration)) {
    sc.p3_calibration = {
      status: "not_needed_yet",
      evidence_path: "",
      calibrated_pairs: [],
      note: "默认 P2（先验 + 宽 DR）即可进仿真训练；仅当真机出现打滑、滑距差 >30%、流利条卡顿或软箱漏抓时，再按 references/p2-to-p3-calibration.md 运行 scripts/calibrate_p2_to_p3.py 升级 P3。",
    };
  }

  return { ok: true, errors: [], scorecard: sc, status: getStatusBadge(sc) };
}
