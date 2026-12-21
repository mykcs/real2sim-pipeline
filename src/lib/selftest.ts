/**
 * One-click Skill v2.1 Companion Self-Test Suite (static contract, structure & privacy checks).
 * Note: Real MuJoCo & Isaac Sim PhysX solver verification runs on the local workstation / GPU server.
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

export function inspectSkillContractMeta(workspaceRoot: string) {
  const skillPath = path.join(workspaceRoot, "SKILL.md");
  const content = fs.existsSync(skillPath) ? fs.readFileSync(skillPath, "utf-8") : "";
  const lines = content ? content.split(/\r?\n/) : [];
  const lineCount = lines.length;
  const beginIdx = lines.findIndex((l) => l.includes("<!-- BEGIN:AUTO_CONTRACT -->"));
  const endIdx = lines.findIndex((l) => l.includes("<!-- END:AUTO_CONTRACT -->"));
  const hasContractFence = beginIdx >= 0 && endIdx > beginIdx;
  const fenceLineCount = hasContractFence ? endIdx - beginIdx + 1 : 0;
  const proseLineCount = hasContractFence ? lineCount - fenceLineCount : lineCount;
  const singleFileEntry = content.includes("Cloud Brain Entry (SINGLE FILE)");
  return {
    lineCount,
    maxLines: 450,
    withinLimit: lineCount > 0 && lineCount <= 450,
    proseLineCount,
    maxProseLines: 200,
    proseWithinLimit: proseLineCount > 0 && proseLineCount <= 200,
    fenceLineCount,
    hasContractFence,
    singleFileEntry,
  };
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

  // 1. SKILL.md v2.1 single-file entry + prose <= 200 + total <= 450 + fence check
  execStep("skill_v21_entry", "SKILL.md v2.1 单链接入口与行数红线（正文 ≤ 200 / 全文 ≤ 450）", () => {
    const meta = inspectSkillContractMeta(workspaceRoot);
    if (!meta.singleFileEntry) {
      throw new Error("SKILL.md 缺少单链接入口声明 'Cloud Brain Entry (SINGLE FILE)'");
    }
    if (!meta.hasContractFence) {
      throw new Error("SKILL.md 缺少 AUTO_CONTRACT 围栏标记");
    }
    if (!meta.proseWithinLimit) {
      throw new Error(`SKILL.md 围栏外正文 ${meta.proseLineCount} 行超过 ${meta.maxProseLines} 行红线`);
    }
    if (!meta.withinLimit) {
      throw new Error(`SKILL.md 总行数 ${meta.lineCount} 超过 ${meta.maxLines} 行红线`);
    }
    return `围栏外正文 ${meta.proseLineCount}/${meta.maxProseLines} 行，围栏内 ${meta.fenceLineCount} 行，全文 ${meta.lineCount}/${meta.maxLines} 行`;
  });

  // 2. Template scorecard zero schema drift
  let templateScorecard: Record<string, unknown> = {};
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

  // 3. Lifting desk backward compatibility (static_support + self_locking prismatic)
  let miniDeskUsda = "";
  let miniDeskSpec: Record<string, unknown> = {};
  let miniDeskMjcf = "";
  let miniDeskGlbLen = 0;
  execStep("desk_backward_compat", "升降桌向后兼容导出与 OpenUSD 预检（static_support）", () => {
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

    const pf = checkUsda(built.usda, built.spec, null, "static_support");
    if (pf.status !== "PASS") {
      throw new Error(`OpenUSD 预检意外失败：${pf.errors.join("；")}`);
    }
    if (built.glb.readUInt32LE(0) !== 0x46546c67) {
      throw new Error("GLB 文件头校验失败");
    }
    return `导出 USDA (${built.usda.length} B)、MJCF (${built.mjcf.length} B)、GLB (${miniDeskGlbLen} B)，${pf.checks.length} 项预检 PASS`;
  });

  // 4. Negative gravity-sag test (weak stiffness 50,000 N/m MUST fail)
  execStep("negative_gravity_sag", "反向测试：低刚度重力下沉拦截（50,000 N/m → FAIL）", () => {
    const weakUsda = miniDeskUsda.replace("1000000.0", "50000.0");
    const pf = checkUsda(weakUsda, miniDeskSpec, null, "static_support");
    const hasSagFail = pf.errors.some((e) => e.includes("GRAVITY_SAG_FAIL"));
    if (!hasSagFail) {
      throw new Error(`预期捕获 GRAVITY_SAG_FAIL，实际返回：${JSON.stringify(pf.errors)}`);
    }
    return `已准确拦截弱驱动刚度：${pf.errors.find((e) => e.includes("GRAVITY_SAG_FAIL"))}`;
  });

  // 5. Dynamic compliant box (dynamic_prop + mj_solref)
  execStep("dynamic_compliant_box", "动态柔顺框架布箱导出与预检（dynamic_prop）", () => {
    const built = buildPresetAsset({
      preset: "fabric_frame_box",
      lengthX: 0.6,
      depthY: 0.4,
      heightZ: 0.35,
      massKg: 1.2,
      slidingMu: 0.6,
      mjSolrefTime: 0.04,
    });
    if (!built.mjcf.includes('solref="0.040 1.000"')) {
      throw new Error("MJCF 未正确导出柔顺接触参数 solref=\"0.040 1.000\"");
    }
    const pf = checkUsda(built.usda, built.spec, null, "dynamic_prop");
    if (pf.status !== "PASS" || pf.effectiveMode !== "dynamic_prop") {
      throw new Error(`dynamic_prop 预检失败：${pf.errors.join("；")}`);
    }
    return "MJCF 含 solref=\"0.040 1.000\"，USD 含正质量 PhysicsMassAPI，dynamic_prop 预检 PASS";
  });

  // 6. Free-spinning flow roller + cross-engine sphere/cylinder override
  execStep("passive_free_roller_override", "自由滚轮与跨引擎球/柱碰撞覆盖（passive_free）", () => {
    const built = buildPresetAsset({
      preset: "flow_roller",
      lengthX: 0.25,
      depthY: 0.12,
      heightZ: 0.06,
      massKg: 0.8,
      slidingMu: 0.3,
    });
    if (!built.mjcf.includes('type="sphere"') || built.mjcf.includes('type="cylinder"')) {
      throw new Error("MuJoCo 未正确执行 engine_override（应仅含 sphere、跳过 usd_only cylinder）");
    }
    if (!built.mjcf.includes('limited="false"')) {
      throw new Error("无限旋转滚轮未导出 limited=\"false\"");
    }
    if (!built.usda.includes('def Cylinder "col_roller_usd_cyl"') || built.usda.includes("def Sphere")) {
      throw new Error("OpenUSD 未正确执行 engine_override（应仅含 cylinder、跳过 mujoco_only sphere）");
    }
    if (built.usda.includes("PhysicsDriveAPI:angular")) {
      throw new Error("passive_free 自由滚轮不应写入 PhysicsDriveAPI:angular");
    }
    const pf = checkUsda(built.usda, built.spec, null, "static_support");
    if (pf.status !== "PASS") {
      throw new Error(`自由滚轮预检被误杀：${pf.errors.join("；")}`);
    }
    return "MuJoCo 仅导出 sphere + limited=false，OpenUSD 仅导出 cylinder 且无 DriveAPI，预检放行 PASS";
  });

  // 7. Blind -> Measured Reflect + Sync + Privacy Sanitizer
  execStep("reflect_and_privacy", "盲推反思（Reflect）、Scorecard 同步与路径脱敏", () => {
    const oldSpec = { dimensions: { overall: { height_z_m: { value: 0.80 } } } };
    const refl = runReflect(oldSpec, miniDeskSpec, templateScorecard);
    if (refl.comparisons.length !== 1 || !refl.comparisons[0].flagged || refl.cascades.length === 0) {
      throw new Error("未能标出超过 5% 的 height_z_m 偏差或未触发联动修正提示");
    }
    const synced = syncScorecard(refl.updatedScorecard ?? templateScorecard);
    if (!synced.ok || !synced.status) {
      throw new Error(`Scorecard 同步失败：${synced.errors.join("；")}`);
    }
    const sample = stripPrivate({
      a: "/" + "Users" + "/demo/x",
      b: "/World/Desk/Collisions/col_top",
      cuda_uuid: "GPU-secret-uuid",
    });
    if (sample.a !== "<redacted-home>" || sample.b !== "/World/Desk/Collisions/col_top" || "cuda_uuid" in sample) {
      throw new Error(`脱敏结果异常：${JSON.stringify(sample)}`);
    }
    return `偏差 ${refl.comparisons[0].delta_pct.toFixed(1)}% 触发联动修正，本地路径与 cuda_uuid 已脱敏`;
  });

  // 8. Virtual Asset Bundle Audit + Public Repo Privacy Scan
  execStep("bundle_and_repo_privacy", "资产包合规审计与公开文档脱敏扫描", () => {
    const skillText = fs.readFileSync(path.join(workspaceRoot, "SKILL.md"), "utf-8");
    const report = auditVirtualBundle("v0.1", [
      { path: "README.md", content: "# mini-desk-001 v0.1\n" },
      { path: "SKILL.md", content: skillText },
      { path: "manifest.json", content: JSON.stringify({ asset_id: "mini-desk-001", version: "v0.1" }) },
      { path: "models/usd/mini_desk.usda", content: miniDeskUsda },
      { path: "models/mujoco/mini_desk.xml", content: miniDeskMjcf },
      { path: "models/glb/mini_desk.glb", sizeBytes: miniDeskGlbLen },
      { path: "previews/front.png", sizeBytes: 4200 },
      { path: "source/build_mini_desk.py", content: "# parametric generator\n" },
    ]);
    if (report.status !== "PASS") {
      throw new Error(`审计或隐私扫描失败：${JSON.stringify(report.findings)}`);
    }
    return `审计 PASS（${report.summary.total_files} 个文件，${report.summary.total_mb} MB，0 隐私/密钥命中）`;
  });

  const passed = steps.filter((s) => s.status === "PASS").length;
  return {
    overall: passed === steps.length ? "PASS" : "FAIL",
    passed,
    total: steps.length,
    steps,
  };
}
