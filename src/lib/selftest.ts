/**
 * One-click Skill v2.0 Self-Test Suite.
 * Ported from scripts/selftest_skill.py — runs completely in-memory with zero temp file leftovers.
 */

import fs from "node:fs";
import path from "node:path";
import { auditVirtualBundle } from "./audit.ts";
import { renderDeliveryCard, validateScorecard } from "./deliveryCard.ts";
import { buildPresetAsset } from "./exporters.ts";
import { checkUsda } from "./preflight.ts";
import { runReflect, stripPrivate, syncScorecard } from "./workflow.ts";

export interface SelftestStep {
  id: string;
  name: string;
  status: "PASS" | "FAIL";
  detail: string;
  durationMs: number;
}

export interface SelftestReport {
  overall: "PASS" | "FAIL";
  passed: number;
  total: number;
  steps: SelftestStep[];
}

export function runSkillSelftest(workspaceRoot: string): SelftestReport {
  const steps: SelftestStep[] = [];

  const execStep = (id: string, name: string, fn: () => string) => {
    const t0 = performance.now();
    try {
      const detail = fn();
      steps.push({ id, name, status: "PASS", detail, durationMs: Math.round(performance.now() - t0) });
    } catch (err) {
      steps.push({
        id,
        name,
        status: "FAIL",
        detail: err instanceof Error ? err.message : String(err),
        durationMs: Math.round(performance.now() - t0),
      });
    }
  };

  let templateScorecard: Record<string, unknown> = {};

  // 1. Template scorecard zero schema drift
  execStep("template_validation", "模板 Scorecard 校验与交付卡渲染", () => {
    const templatePath = path.join(workspaceRoot, "assets/provenance_scorecard.template.json");
    templateScorecard = JSON.parse(fs.readFileSync(templatePath, "utf-8")) as Record<string, unknown>;
    const val = validateScorecard(templateScorecard);
    if (!val.valid) {
      throw new Error(`模板校验失败：${val.errors.join("；")}`);
    }
    const md = renderDeliveryCard(templateScorecard, val.computed_ledger);
    if (!md.includes("交付体检卡") || !md.includes("Isaac PhysX = NOT_RUN")) {
      throw new Error("渲染出的交付卡缺少必需板块或 Isaac NOT_RUN 声明");
    }
    return `已校验 11 项方法透明矩阵与 6 大交付卡板块（共渲染 ${md.length} 字符）`;
  });

  // 2. Synthetic articulated mini-desk export + USD preflight PASS
  let miniDeskUsda = "";
  let miniDeskSpec: Record<string, unknown> = {};
  let miniDeskMjcf = "";
  let miniDeskGlbLen = 0;
  execStep("exporters_and_preflight", "关节升降桌多引擎导出与 OpenUSD 预检", () => {
    const built = buildPresetAsset({
      preset: "mini_desk",
      lengthX: 1.2,
      depthY: 0.6,
      heightZ: 0.88,
      massKg: 26.0,
      slidingMu: 0.45,
      usdStiffness: 1_000_000.0,
      articulated: true,
    });
    miniDeskUsda = built.usda;
    miniDeskSpec = built.spec;
    miniDeskMjcf = built.mjcf;
    miniDeskGlbLen = built.glb.length;

    const pf = checkUsda(built.usda, built.spec, null);
    if (pf.status !== "PASS") {
      throw new Error(`OpenUSD 预检意外失败：${pf.errors.join("；")}`);
    }
    if (built.glb.readUInt32LE(0) !== 0x46546c67) {
      throw new Error("GLB 文件头校验失败");
    }
    return `成功导出 USDA (${built.usda.length} B)、MJCF (${built.mjcf.length} B)、GLB (${miniDeskGlbLen} B)，全部 ${pf.checks.length} 项预检 PASS`;
  });

  // 3. Negative gravity-sag test (weak stiffness 50,000 N/m MUST fail)
  execStep("negative_gravity_sag", "反向测试：低刚度重力下沉拦截（50,000 N/m → FAIL）", () => {
    const weakUsda = miniDeskUsda.replace("1000000.0", "50000.0");
    const pf = checkUsda(weakUsda, miniDeskSpec, null);
    const hasSagFail = pf.errors.some((e) => e.includes("GRAVITY_SAG_FAIL"));
    if (!hasSagFail) {
      throw new Error(`预期捕获 GRAVITY_SAG_FAIL，实际返回：${JSON.stringify(pf.errors)}`);
    }
    return `已准确拦截弱驱动刚度：${pf.errors.find((e) => e.includes("GRAVITY_SAG_FAIL"))}`;
  });

  // 4. Privacy path sanitizer
  execStep("privacy_sanitizer", "Isaac 证据与本地隐私路径脱敏", () => {
    const sample = stripPrivate({
      a: "/" + "Users" + "/demo/x",
      b: "/" + "home" + "/demo/y",
      c: "/" + "private/" + "tmp/demo/z",
      d: "/" + "data1/demo/w",
      e: "/World/Desk/Collisions/col_top",
      cuda_uuid: "GPU-secret-uuid",
    });
    if (
      sample.a !== "<redacted-home>" ||
      sample.b !== "<redacted-home>" ||
      sample.c !== "<redacted-tmp>" ||
      sample.d !== "<redacted-data>" ||
      sample.e !== "/World/Desk/Collisions/col_top" ||
      "cuda_uuid" in sample
    ) {
      throw new Error(`脱敏结果异常：${JSON.stringify(sample)}`);
    }
    return "已脱敏 home/tmp/data 本地路径并移除 cuda_uuid，同时完整保留 OpenUSD Prim 路径";
  });

  // 5. Blind -> Measured Reflect + Sync + Status Badge
  execStep("reflect_and_sync", "盲推 vs 实测反思（Reflect）与 Scorecard 同步", () => {
    const oldSpec = { dimensions: { overall: { height_z_m: { value: 0.80 } } } };
    const refl = runReflect(oldSpec, miniDeskSpec, templateScorecard);
    if (refl.comparisons.length !== 1 || !refl.comparisons[0].flagged || refl.cascades.length === 0) {
      throw new Error("未能标出超过 5% 的 height_z_m 偏差或未触发联动修正提示");
    }
    const synced = syncScorecard(refl.updatedScorecard ?? templateScorecard);
    if (!synced.ok || !synced.status) {
      throw new Error(`Scorecard 同步失败：${synced.errors.join("；")}`);
    }
    return `检测到高度偏差 ${refl.comparisons[0].delta_pct.toFixed(1)}% 并触发联动修正；状态：${synced.status.badge}`;
  });

  // 6. Virtual Asset Bundle Audit
  execStep("bundle_audit", "确定性资产包合规审计", () => {
    const report = auditVirtualBundle("v0.1", [
      { path: "README.md", content: "# mini-desk-001 v0.1\n" },
      { path: "manifest.json", content: JSON.stringify({ asset_id: "mini-desk-001", version: "v0.1" }) },
      { path: "models/usd/mini_desk.usda", content: miniDeskUsda },
      { path: "models/mujoco/mini_desk.xml", content: miniDeskMjcf },
      { path: "models/glb/mini_desk.glb", sizeBytes: miniDeskGlbLen },
      { path: "previews/front.png", sizeBytes: 4200 },
      { path: "source/build_mini_desk.py", content: "# parametric generator\n" },
    ]);
    if (report.status !== "PASS") {
      throw new Error(`合规模拟资产包审计失败：${JSON.stringify(report.findings)}`);
    }
    return `审计 PASS（共 ${report.summary.total_files} 个文件，总大小 ${report.summary.total_mb} MB，0 隐私泄露）`;
  });

  const passed = steps.filter((s) => s.status === "PASS").length;
  return {
    overall: passed === steps.length ? "PASS" : "FAIL",
    passed,
    total: steps.length,
    steps,
  };
}
