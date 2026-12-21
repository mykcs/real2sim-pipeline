/**
 * Shift-Left static OpenUSD physics preflight checker (v2.1 companion mirror).
 * Supports both static_support and dynamic_prop modes, and allows passive_free revolute joints.
 */

import { type AssetMode, USD_PREFLIGHT } from "./contract.ts";

export interface PreflightCheckDetail {
  id: string;
  label: string;
  status: "PASS" | "FAIL" | "SKIP";
  detail: string;
}

export interface PreflightResult {
  status: "PASS" | "FAIL";
  effectiveMode: AssetMode;
  errors: string[];
  checks: PreflightCheckDetail[];
  usdchecker: "NOT_AVAILABLE";
}

function extractPrimBlocks(usdText: string, primType: string): Array<{ name: string; header: string; body: string }> {
  const results: Array<{ name: string; header: string; body: string }> = [];
  const re = new RegExp(`def\\s+${primType}\\s+"([^"]+)"([\\s\\S]*?)\\{`, "g");
  let m: RegExpExecArray | null;
  while ((m = re.exec(usdText)) !== null) {
    const name = m[1];
    const header = m[2] ?? "";
    let depth = 1;
    let i = re.lastIndex;
    while (i < usdText.length && depth > 0) {
      if (usdText[i] === "{") depth += 1;
      else if (usdText[i] === "}") depth -= 1;
      i += 1;
    }
    const body = usdText.slice(re.lastIndex, Math.max(re.lastIndex, i - 1));
    results.push({ name, header, body });
  }
  return results;
}

export function checkUsda(
  usdText: string,
  specObj?: Record<string, unknown> | null,
  builderText?: string | null,
  mode: "auto" | AssetMode = "auto",
): PreflightResult {
  const errors: string[] = [];
  const checks: PreflightCheckDetail[] = [];

  const prismaticBlocks = extractPrimBlocks(usdText, "PhysicsPrismaticJoint");
  const revoluteBlocks = extractPrimBlocks(usdText, "PhysicsRevoluteJoint");
  const fixedBlocks = extractPrimBlocks(usdText, "PhysicsFixedJoint");
  const hasAnyJoint = prismaticBlocks.length + revoluteBlocks.length + fixedBlocks.length > 0;

  let effectiveMode: AssetMode;
  if (mode !== "auto") {
    effectiveMode = mode;
  } else if (specObj && (specObj.asset_mode === "dynamic_prop" || specObj.asset_mode === "static_support")) {
    effectiveMode = specObj.asset_mode;
  } else if (!hasAnyJoint && /\bphysics:mass\s*=/.test(usdText)) {
    effectiveMode = "dynamic_prop";
  } else {
    effectiveMode = "static_support";
  }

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

  // 5. dynamic_prop positive mass check
  if (effectiveMode === "dynamic_prop") {
    const usdMasses = [...usdText.matchAll(/\bfloat\s+physics:mass\s*=\s*([0-9.eE+-]+)/g)].map((m) => Number(m[1]));
    const specMass = Number(((specObj?.mass_inertia as Record<string, unknown> | undefined)?.mass_kg as Record<string, unknown> | undefined)?.value ?? NaN);
    const hasPositiveUsdMass = usdMasses.some((v) => Number.isFinite(v) && v > 0);
    const hasPositiveSpecMass = Number.isFinite(specMass) && specMass > 0;
    const massOk = hasPositiveUsdMass || hasPositiveSpecMass;
    if (!massOk) {
      errors.push("DYNAMIC_PROP_MASS_ERROR: dynamic_prop 资产必须声明大于 0 的有效质量（physics:mass > 0）");
    }
    checks.push({
      id: "dynamic_prop_mass",
      label: "dynamic_prop 正质量校核",
      status: massOk ? "PASS" : "FAIL",
      detail: hasPositiveUsdMass
        ? `检测到有效 USD physics:mass=${usdMasses.join(", ")} kg`
        : hasPositiveSpecMass
          ? `spec.json mass_kg=${specMass} kg（建议同时在 USD 写明 PhysicsMassAPI）`
          : "未检测到 > 0 的有效质量声明",
    });
  }

  // 6. Friction parity & mode-aware joint checks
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
  } else {
    checks.push({
      id: "friction_parity",
      label: "摩擦系数与 spec.json 一致性",
      status: "SKIP",
      detail: "未提供 spec.json",
    });
  }

  // 7. Driven vertical prismatic gravity sag check (v2.1: ONLY vertical driven prismatic joints)
  const drivenVerticalPrismatics = prismaticBlocks.filter((blk) => {
    const isZ = /physics:axis\s*=\s*"Z"/.test(blk.body);
    const hasDrive = blk.header.includes("PhysicsDriveAPI:linear") || /drive:linear:physics:stiffness/.test(blk.body);
    return isZ && hasDrive;
  });

  if (drivenVerticalPrismatics.length > 0) {
    const mi = (specObj?.mass_inertia ?? {}) as Record<string, unknown>;
    const bm = (mi.body_masses_kg ?? {}) as Record<string, unknown>;
    const fallbackMassObj = (mi.mass_kg ?? {}) as Record<string, unknown>;
    const upperM = Number(bm.lift_assembly ?? bm.upper_assembly ?? fallbackMassObj.value ?? 16.0);
    const loadM = USD_PREFLIGHT.test_load_kg;
    const g = USD_PREFLIGHT.gravity_mps2;
    const sagErrs: string[] = [];
    let checkedCount = 0;

    for (const blk of drivenVerticalPrismatics) {
      const m = blk.body.match(/float\s+drive:linear:physics:stiffness\s*=\s*([0-9.eE+-]+)/);
      const k = m ? Number(m[1]) : 0;
      checkedCount += 1;
      const sag = ((upperM + loadM) * g) / Math.max(k, 1e-6);
      if (sag > USD_PREFLIGHT.max_gravity_sag_m) {
        const msg =
          `GRAVITY_SAG_FAIL: 驱动竖直移动副 '${blk.name}' 刚度=${k.toFixed(1)} N/m，在 (${upperM.toFixed(1)}+${loadM.toFixed(1)}) kg 载荷下` +
          `下沉 ${(sag * 1000).toFixed(2)} mm > ${(USD_PREFLIGHT.max_gravity_sag_m * 1000).toFixed(1)} mm 上限`;
        errors.push(msg);
        sagErrs.push(msg);
      }
    }
    checks.push({
      id: "gravity_sag",
      label: "驱动竖直移动副重力下沉检查（胡克定律）",
      status: sagErrs.length === 0 ? "PASS" : "FAIL",
      detail:
        sagErrs.length === 0
          ? `已校验 ${checkedCount} 处驱动 Z 轴移动副，(${upperM}+${loadM}) kg 载荷下沉 <= 1.0 mm`
          : sagErrs.join("；"),
    });
  } else {
    checks.push({
      id: "gravity_sag",
      label: "驱动竖直移动副重力下沉检查（胡克定律）",
      status: "SKIP",
      detail:
        effectiveMode === "dynamic_prop"
          ? "dynamic_prop 模式无驱动竖直移动副，按 v2.1 规范跳过"
          : "未检测到带 PhysicsDriveAPI 的 Z 轴移动副",
    });
  }

  // 8. Passive free revolute joints (rollers / hinged doors) pass without drive stiffness error
  if (revoluteBlocks.length > 0) {
    const passiveNames: string[] = [];
    const drivenNames: string[] = [];
    for (const blk of revoluteBlocks) {
      const hasDrive = blk.header.includes("PhysicsDriveAPI:angular");
      const stiffMatch = blk.body.match(/float\s+drive:angular:physics:stiffness\s*=\s*([0-9.eE+-]+)/);
      const stiff = stiffMatch ? Number(stiffMatch[1]) : 0;
      if (!hasDrive || stiff === 0) passiveNames.push(blk.name);
      else drivenNames.push(blk.name);
    }
    checks.push({
      id: "passive_revolute_joints",
      label: "自由被动旋转关节放行检查（v2.1）",
      status: "PASS",
      detail:
        passiveNames.length > 0
          ? `已放行 ${passiveNames.length} 个无驱动/零刚度自由旋转关节（${passiveNames.join(", ")}），不再误报 FAIL`
          : `检测到 ${drivenNames.length} 个受驱旋转关节（${drivenNames.join(", ")}）`,
    });
  }

  // 9. Optional heavy import check on builder script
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
    effectiveMode,
    errors,
    checks,
    usdchecker: "NOT_AVAILABLE",
  };
}
