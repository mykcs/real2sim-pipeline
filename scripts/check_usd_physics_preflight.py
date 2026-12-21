#!/usr/bin/env python3
"""Shift-Left static OpenUSD physics preflight checker (v2.1: static_support + dynamic_prop + passive_free)."""
from __future__ import annotations

import argparse
import ast
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple

from r2s_kit.contract import USD_PREFLIGHT


def _extract_prim_blocks(text: str, prim_type: str) -> List[Tuple[str, str]]:
    """Extract (prim_name, full_header_and_body) for each `def <prim_type> "<name>" ... { ... }`."""
    blocks: List[Tuple[str, str]] = []
    pattern = re.compile(rf'def\s+{re.escape(prim_type)}\s+"([^"]+)"')
    for m in pattern.finditer(text):
        name = m.group(1)
        brace_start = text.find("{", m.end())
        if brace_start == -1:
            continue
        depth = 0
        end = brace_start
        for i in range(brace_start, len(text)):
            ch = text[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        blocks.append((name, text[m.start():end]))
    return blocks


def check_usda(
    usd_path: Path,
    spec_path: Path | None,
    builder_path: Path | None,
    mode: str = "auto",
) -> List[str]:
    errors: List[str] = []
    text = usd_path.read_text(encoding="utf-8")

    effective_mode = mode
    if effective_mode == "auto":
        if '"PhysicsRigidBodyAPI"' in text and '"PhysicsArticulationRootAPI"' not in text and "PhysicsPrismaticJoint" not in text:
            effective_mode = "dynamic_prop"
        else:
            effective_mode = "static_support"

    # 1. Valid USD prim names
    prim_re = re.compile(r'def\s+\w+\s+"([^"]+)"')
    valid_re = re.compile(USD_PREFLIGHT["prim_name_regex"])
    for pname in prim_re.findall(text):
        if not valid_re.match(pname):
            errors.append(f"INVALID_PRIM_NAME: '{pname}' contains illegal characters for OpenUSD")

    # 2. UsdPrimvarReader_float2 varname must be string, never token
    if re.search(r'\btoken\s+inputs:varname\s*=', text):
        errors.append("SDR_TYPE_ERROR: StReader inputs:varname must be 'string', found 'token'")

    # 3. RigidBody diagonalInertia requires principalAxes
    diag_count = len(re.findall(r'\bphysics:diagonalInertia\s*=', text))
    axes_count = len(re.findall(r'\bphysics:principalAxes\s*=', text))
    if diag_count > 0 and diag_count != axes_count:
        errors.append(f"INERTIA_ERROR: diagonalInertia ({diag_count}) != principalAxes ({axes_count}); both must be authored")

    # 4. PhysicsMaterialAPI presence & binding on every PhysicsCollisionAPI prim
    col_count = len(re.findall(r'"PhysicsCollisionAPI"', text))
    bind_count = len(re.findall(r'rel\s+material:binding:physics\s*=', text))
    pmat_count = len(re.findall(r'"PhysicsMaterialAPI"', text))
    if col_count == 0:
        errors.append("COLLISION_ERROR: zero PhysicsCollisionAPI prims found")
    if pmat_count == 0:
        errors.append("PHYSICS_MATERIAL_MISSING: no PhysicsMaterialAPI authored in stage")
    if bind_count < col_count:
        errors.append(f"PHYSICS_MATERIAL_UNBOUND: {bind_count}/{col_count} collision prims bind material:binding:physics")

    spec = json.loads(spec_path.read_text(encoding="utf-8")) if (spec_path and spec_path.exists()) else None

    # 5a. Dynamic prop mass sanity check
    if effective_mode == "dynamic_prop":
        usd_masses = [float(x) for x in re.findall(r'float\s+physics:mass\s*=\s*([0-9.eE+-]+)', text)]
        spec_mass = None
        if spec is not None:
            raw_m = spec.get("mass_inertia", {}).get("mass_kg", {}).get("value")
            if isinstance(raw_m, (int, float)):
                spec_mass = float(raw_m)
        if not any(m > 0.0 for m in usd_masses) and not (spec_mass is not None and spec_mass > 0.0):
            errors.append("DYNAMIC_MASS_ERROR: dynamic_prop requires positive physics:mass in USD or mass_inertia.mass_kg.value > 0 in spec.json")

    # 5b. Friction parity with spec.json & Hooke's law sag pre-check on vertical driven prismatic joints ONLY
    if spec is not None:
        mu_spec = spec.get("friction", {}).get("sliding_mu", {}).get("value")
        if isinstance(mu_spec, (int, float)):
            mus = [float(x) for x in re.findall(r'float\s+physics:dynamicFriction\s*=\s*([0-9.eE+-]+)', text)]
            if mus and not any(abs(m - float(mu_spec)) <= USD_PREFLIGHT["friction_tol"] for m in mus):
                errors.append(f"FRICTION_MISMATCH: spec sliding_mu={mu_spec}, USD dynamicFriction={mus}")

        # Hooke's law check ONLY on vertical ("Z") prismatic joints that author PhysicsDriveAPI:linear or stiffness > 0.
        # Passive free revolute joints (cage door hinges, flow-rack rollers) without PhysicsDriveAPI:angular or with stiffness == 0 are explicitly allowed.
        body_masses = spec.get("mass_inertia", {}).get("body_masses_kg", {})
        upper_m = float(body_masses.get("lift_assembly", body_masses.get("upper_assembly", spec.get("mass_inertia", {}).get("mass_kg", {}).get("value", 16.0))))
        load_m = USD_PREFLIGHT["test_load_kg"]
        g = USD_PREFLIGHT["gravity_mps2"]
        for jname, block in _extract_prim_blocks(text, "PhysicsPrismaticJoint"):
            if 'physics:axis = "Z"' not in block:
                continue
            has_drive = "PhysicsDriveAPI:linear" in block
            stiff_hits = [float(x) for x in re.findall(r'float\s+drive:linear:physics:stiffness\s*=\s*([0-9.eE+-]+)', block)]
            if not has_drive and not any(k > 0.0 for k in stiff_hits):
                continue
            for k in stiff_hits:
                sag = (upper_m + load_m) * g / max(k, 1e-6)
                if sag > USD_PREFLIGHT["max_gravity_sag_m"]:
                    errors.append(
                        f"GRAVITY_SAG_FAIL: vertical prismatic joint '{jname}' stiffness={k:.1f} N/m under ({upper_m:.1f}+{load_m:.1f}) kg "
                        f"sags {sag*1000:.2f} mm > {USD_PREFLIGHT['max_gravity_sag_m']*1000:.1f} mm limit"
                    )

    # 6. Optional AST dependency check on builder script
    if builder_path and builder_path.exists():
        tree = ast.parse(builder_path.read_text(encoding="utf-8"))
        forbidden = {"bpy", "omni", "isaacsim"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] in forbidden:
                        errors.append(f"HEAVY_IMPORT_ERROR: builder imports '{alias.name}'")
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.module.split(".")[0] in forbidden:
                    errors.append(f"HEAVY_IMPORT_ERROR: builder imports from '{node.module}'")

    # 7. Run usdchecker if available on PATH
    if shutil.which("usdchecker"):
        proc = subprocess.run(["usdchecker", str(usd_path)], capture_output=True, text=True)
        if proc.returncode != 0:
            errors.append(f"USDCHECKER_FAIL: {(proc.stdout + proc.stderr).strip()}")

    return errors


def main() -> None:
    ap = argparse.ArgumentParser(description="Static OpenUSD physics preflight checker (v2.1)")
    ap.add_argument("--usd", type=Path, required=True)
    ap.add_argument("--spec", type=Path, default=None)
    ap.add_argument("--builder", type=Path, default=None)
    ap.add_argument("--mode", choices=["auto", "static_support", "dynamic_prop"], default="auto")
    args = ap.parse_args()

    errs = check_usda(
        args.usd.resolve(),
        args.spec.resolve() if args.spec else None,
        args.builder.resolve() if args.builder else None,
        mode=args.mode,
    )
    if errs:
        for e in errs:
            print(f"PREFLIGHT_ERROR: {e}")
        sys.exit(1)
    print(f"PREFLIGHT_PASS: {args.usd.name} (mode={args.mode})")


if __name__ == "__main__":
    main()
