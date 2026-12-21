/**
 * Shift-Left static OpenUSD physics preflight checker.
 * Ported from scripts/check_usd_physics_preflight.py.
 */

import { USD_PREFLIGHT } from "./contract.ts";

export interface PreflightCheckDetail {
  id: string;
  label: string;
  status: "PASS" | "FAIL" | "SKIP";
  detail: string;
}

export interface PreflightResult {
  status: "PASS" | "FAIL";
  errors: string[];
  checks: PreflightCheckDetail[];
  usdchecker: "NOT_AVAILABLE";
}

export function checkUsda(
  usdText: string,
  specObj?: Record<string, unknown> | null,
  builderText?: string | null,
): PreflightResult {
  const errors: string[] = [];
  const checks: PreflightCheckDetail[] = [];

  // 1. Valid USD prim names
  const primRe = /def\s+\w+\s+"([^"]+)"/g;
  const badPrims: string[] = [];
  let match: RegExpExecArray | null;
  while ((match = primRe.exec(usdText)) !== null) {
    const pname = match[1];
    if (!USD_PREFLIGHT.prim_name_regex.test(pname)) {
      const msg = `INVALID_PRIM_NAME: Prim 名称 '${pname}' 包含 OpenUSD 非法字符`;
      errors.push(msg);
      badPrims.push(pname);
    }
  }
  checks.push({
    id: "prim_names",
    label: "OpenUSD Prim 命名规范",
    status: badPrims.length === 0 ? "PASS" : "FAIL",
    detail:
      badPrims.length === 0
        ? "所有 Prim 名称均符合 ^[A-Za-z_][A-Za-z0-9_]*$"
        : `非法命名：${badPrims.join(", ")}`,
  });

  // 2. UsdPrimvarReader_float2 varname must be string, never token
  const sdrBad = /\btoken\s+inputs:varname\s*=/.test(usdText);
  if (sdrBad) {
    errors.push("SDR_TYPE_ERROR: StReader 的 inputs:varname 必须为 'string'，检测到 'token'");
  }
  checks.push({
    id: "sdr_varname",
    label: "UsdPrimvarReader varname 类型",
    status: sdrBad ? "FAIL" : "PASS",
    detail: sdrBad ? "检测到 'token inputs:varname'（必须改为 'string'）" : "未发现 token inputs:varname 类型错误",
  });

  // 3. RigidBody diagonalInertia requires principalAxes
  const diagCount = (usdText.match(/\bphysics:diagonalInertia\s*=/g) ?? []).length;
  const axesCount = (usdText.match(/\bphysics:principalAxes\s*=/g) ?? []).length;
  const inertiaBad = diagCount > 0 && diagCount !== axesCount;
  if (inertiaBad) {
    errors.push(`INERTIA_ERROR: diagonalInertia (${diagCount}) 与 principalAxes (${axesCount}) 数量不一致，必须成对声明`);
  }
  checks.push({
    id: "inertia_axes",
    label: "惯量张量与 principalAxes 成对检查",
    status: inertiaBad ? "FAIL" : "PASS",
    detail: `diagonalInertia=${diagCount} 个，principalAxes=${axesCount} 个`,
  });

  // 4. PhysicsMaterialAPI presence & binding on every PhysicsCollisionAPI prim
  const colCount = (usdText.match(/"PhysicsCollisionAPI"/g) ?? []).length;
  const bindCount = (usdText.match(/rel\s+material:binding:physics\s*=/g) ?? []).length;
  const pmatCount = (usdText.match(/"PhysicsMaterialAPI"/g) ?? []).length;
  const matErrs: string[] = [];
  if (colCount === 0) {
    const msg = "COLLISION_ERROR: 场景中未检测到任何 PhysicsCollisionAPI 碰撞体";
    errors.push(msg);
    matErrs.push(msg);
  }
  if (pmatCount === 0) {
    const msg = "PHYSICS_MATERIAL_MISSING: 场景中未声明任何 PhysicsMaterialAPI 物理材质";
    errors.push(msg);
    matErrs.push(msg);
  }
  if (bindCount < colCount) {
    const msg = `PHYSICS_MATERIAL_UNBOUND: 仅 ${bindCount}/${colCount} 个碰撞体绑定了 material:binding:physics`;
    errors.push(msg);
    matErrs.push(msg);
  }
  checks.push({
    id: "physics_materials",
    label: "PhysicsMaterialAPI 与碰撞绑定",
    status: matErrs.length === 0 ? "PASS" : "FAIL",
    detail: `碰撞体=${colCount}，物理材质=${pmatCount}，已绑定=${bindCount}`,
  });

  // 5. Friction parity & Hooke's law gravity sag check
  if (specObj && typeof specObj === "object") {
    const friction = specObj.friction as Record<string, unknown> | undefined;
    const slidingMuObj = friction?.sliding_mu as Record<string, unknown> | undefined;
    const muSpec = slidingMuObj?.value;
    if (typeof muSpec === "number" && Number.isFinite(muSpec)) {
      const mus = [...usdText.matchAll(/float\s+physics:dynamicFriction\s*=\s*([0-9.eE+-]+)/g)].map((m) => Number(m[1]));
      const mismatch = mus.length > 0 && !mus.some((m) => Math.abs(m - muSpec) <= USD_PREFLIGHT.friction_tol);
      if (mismatch) {
        errors.push(`FRICTION_MISMATCH: spec.json 中 sliding_mu=${muSpec}，但 USD dynamicFriction=${JSON.stringify(mus)}`);
      }
      checks.push({
        id: "friction_parity",
        label: "摩擦系数与 spec.json 一致性",
        status: mismatch ? "FAIL" : "PASS",
        detail: `spec.json sliding_mu=${muSpec}，USD dynamicFriction=${JSON.stringify(mus)}`,
      });
    } else {
      checks.push({
        id: "friction_parity",
        label: "摩擦系数与 spec.json 一致性",
        status: "SKIP",
        detail: "spec.json 中未提供数值型 friction.sliding_mu.value",
      });
    }

    if (usdText.includes("PhysicsPrismaticJoint") && usdText.includes('physics:axis = "Z"')) {
      const stiffHits = [...usdText.matchAll(/float\s+drive:linear:physics:stiffness\s*=\s*([0-9.eE+-]+)/g)].map((m) =>
        Number(m[1]),
      );
      const mi = (specObj.mass_inertia ?? {}) as Record<string, unknown>;
      const bm = (mi.body_masses_kg ?? {}) as Record<string, unknown>;
      const fallbackMassObj = (mi.mass_kg ?? {}) as Record<string, unknown>;
      const upperM = Number(bm.lift_assembly ?? bm.upper_assembly ?? fallbackMassObj.value ?? 16.0);
      const loadM = USD_PREFLIGHT.test_load_kg;
      const g = USD_PREFLIGHT.gravity_mps2;
      const sagErrs: string[] = [];
      for (const k of stiffHits) {
        const sag = ((upperM + loadM) * g) / Math.max(k, 1e-6);
        if (sag > USD_PREFLIGHT.max_gravity_sag_m) {
          const msg =
            `GRAVITY_SAG_FAIL: 升降驱动刚度=${k.toFixed(1)} N/m，在 (${upperM.toFixed(1)}+${loadM.toFixed(1)}) kg 载荷下` +
            `下沉 ${(sag * 1000).toFixed(2)} mm > ${(USD_PREFLIGHT.max_gravity_sag_m * 1000).toFixed(1)} mm 上限`;
          errors.push(msg);
          sagErrs.push(msg);
        }
      }
      checks.push({
        id: "gravity_sag",
        label: "竖直移动副重力下沉检查（胡克定律）",
        status: sagErrs.length === 0 ? "PASS" : "FAIL",
        detail:
          sagErrs.length === 0
            ? `已校验 ${stiffHits.length} 处驱动刚度，(${upperM}+${loadM}) kg 载荷下沉 <= 1.0 mm`
            : sagErrs.join("；"),
      });
    } else {
      checks.push({
        id: "gravity_sag",
        label: "竖直移动副重力下沉检查（胡克定律）",
        status: "SKIP",
        detail: "未检测到 Z 轴 PhysicsPrismaticJoint",
      });
    }
  } else {
    checks.push({
      id: "spec_checks",
      label: "Spec 摩擦与重力下沉检查",
      status: "SKIP",
      detail: "未提供 spec.json",
    });
  }

  // 6. Optional heavy import check on builder script
  if (builderText && builderText.trim().length > 0) {
    const forbidden = ["bpy", "omni", "isaacsim"];
    const badImports: string[] = [];
    const lines = builderText.split(/\r?\n/);
    for (const line of lines) {
      const stripped = line.trim();
      if (stripped.startsWith("#")) continue;
      const impMatch = stripped.match(/^import\s+(.+)$/);
      if (impMatch) {
        for (const part of impMatch[1].split(",")) {
          const mod = part.trim().split(/\s+as\s+/)[0].trim();
          const root = mod.split(".")[0];
          if (forbidden.includes(root)) {
            badImports.push(mod);
            errors.push(`HEAVY_IMPORT_ERROR: 生成脚本禁止导入重依赖 '${mod}'`);
          }
        }
      }
      const fromMatch = stripped.match(/^from\s+([A-Za-z0-9_.]+)\s+import\s+/);
      if (fromMatch) {
        const mod = fromMatch[1];
        const root = mod.split(".")[0];
        if (forbidden.includes(root)) {
          badImports.push(mod);
          errors.push(`HEAVY_IMPORT_ERROR: 生成脚本禁止从重依赖 '${mod}' 导入`);
        }
      }
    }
    checks.push({
      id: "builder_imports",
      label: "生成脚本零重依赖检查",
      status: badImports.length === 0 ? "PASS" : "FAIL",
      detail:
        badImports.length === 0
          ? "未检测到禁止的重依赖导入（bpy / omni / isaacsim）"
          : `发现违规导入：${badImports.join(", ")}`,
    });
  }

  return {
    status: errors.length === 0 ? "PASS" : "FAIL",
    errors,
    checks,
    usdchecker: "NOT_AVAILABLE",
  };
}
