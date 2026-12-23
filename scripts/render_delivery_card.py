#!/usr/bin/env python3
"""Validate provenance_scorecard.json and render a readable Chinese DELIVERY_CARD.md.

Strict validation rejects missing fields and logical contradictions:
  - schema / enums / required method rows / external-input groups
  - delta ledger arithmetic contradictions and zero reference values
  - physics gate PASS/NOT_RUN contradictions (mirrors repository redlines)
  - Isaac PhysX PASS without adopted method and evidence
  - 50-60 kg load claims must be marked as unverified assumptions

Exit codes: 0 valid (and rendered when requested), 1 validation error, 2 CLI error.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from evidence_binding import receipt_status, PHYSICS_TEST_IDS

SCHEMA_VERSION = "1.0"
TOOL_NAME = "render_delivery_card.py"

ALLOWED_SOURCE_CLASS = {"real", "incidental", "imagination", "unknown"}
ALLOWED_G = {"G0", "G1", "G2", "G3", "UNKNOWN"}
ALLOWED_P = {"P0", "P1", "P2", "P3", "UNKNOWN"}
ALLOWED_VERSION_TAG = {"stable", "research", "candidate", "draft", "deprecated"}
ALLOWED_CREATION_MODE = {
    "blind_video_inference",
    "forensic_catalog_anchored",
    "field_measured",
    "partner_spec_driven",
    "ai_imagination_synthetic",
}
CREATION_MODE_LABELS = {
    "blind_video_inference": "视频盲推建模（blind_video_inference）",
    "forensic_catalog_anchored": "侦探级型号/标准件反查锚定（forensic_catalog_anchored）",
    "field_measured": "现场实测驱动（field_measured）",
    "partner_spec_driven": "合作方规格驱动（partner_spec_driven）",
    "ai_imagination_synthetic": "AI 合理想象/推演生成（ai_imagination_synthetic）",
}
ALLOWED_METHOD_STATUS = {"adopted", "not_adopted", "not_applicable"}
METHOD_SYMBOLS = {"adopted": "✅ 已采用", "not_adopted": "❌ 未采用", "not_applicable": "⏭️ 不适用"}
REQUIRED_METHODS = {
    "video_frame_extraction": "视频抽帧解析",
    "forensic_model_or_standard_part_inference": "侦探级型号/标准件反推",
    "geometry_pure_python_cad": "几何建模后端：纯 Python 参数化 CAD",
    "geometry_sculta": "几何建模后端：Sculta（Rust 无头 B-rep / GLB）",
    "geometry_headless_blender": "几何建模后端：Headless Blender（bpy）",
    "geometry_3d_scan_or_3dgs": "几何建模后端：3D 扫描 / 3DGS",
    "surface_pbr_texture": "表面 PBR 纹理",
    "analytic_collision_separation": "解析碰撞分离",
    "compliant_deformable_contact_approximation": "柔顺/易形变接触近似",
    "mujoco_physics_gate": "MuJoCo 确定性物理体检",
    "isaac_native_physx": "Isaac 原生 PhysX",
}
GEOMETRY_BACKEND_KEYS = {
    "geometry_pure_python_cad",
    "geometry_sculta",
    "geometry_headless_blender",
    "geometry_3d_scan_or_3dgs",
}
ALLOWED_INPUT_STATUS = {"collected", "missing", "pending", "not_applicable"}
ALLOWED_INPUT_SOURCE = {"measured", "provided", "estimated", "assumed"}
REQUIRED_TRAINING_KEYS = [
    "overall_dimensions_measured",
    "support_surface_heights",
    "mass_empty_loaded",
    "movable_joint_travel",
    "deformable_contact_features",
]
REQUIRED_NON_TRAINING_KEYS = [
    "chamfers_fillets",
    "weld_fasteners",
    "logos_stickers",
]
ALLOWED_PHYSICS_STATUS = {"PASS", "FAIL", "HOLD", "NOT_RUN", "UNKNOWN"}
DR_REQUIRED_KEYS = ["friction", "size_scale", "mass_scale"]
ALLOWED_P3_CAL_STATUS = {"not_needed_yet", "recommended", "completed"}


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def _nonempty_str(v) -> bool:
    return isinstance(v, str) and len(v.strip()) > 0


def _validate_methods(methods, physics_gate, errors) -> None:
    if not isinstance(methods, list) or not methods:
        errors.append("methods 必须是非空数组")
        return
    seen = {}
    for idx, m in enumerate(methods):
        if not isinstance(m, dict):
            errors.append(f"methods[{idx}] 必须是对象")
            continue
        key = m.get("key")
        if not _nonempty_str(key):
            errors.append(f"methods[{idx}] 缺少 key")
            continue
        if key in seen:
            errors.append(f"methods 中重复的 key: {key}")
        seen[key] = m
        if not _nonempty_str(m.get("name")):
            errors.append(f"methods[{key}] 缺少 name")
        status = m.get("status")
        if status not in ALLOWED_METHOD_STATUS:
            errors.append(f"methods[{key}] status 非法: {status!r}")
        if not _nonempty_str(m.get("note")):
            errors.append(f"methods[{key}] 缺少 note（未采用项必须写明原因）")
    for key, label in REQUIRED_METHODS.items():
        if key not in seen:
            errors.append(f"methods 缺少必需行: {key} ({label})")
    adopted_geometry = [k for k in GEOMETRY_BACKEND_KEYS if seen.get(k, {}).get("status") == "adopted"]
    if not adopted_geometry:
        errors.append("至少需要一个几何建模后端标记为 adopted")

    mj = seen.get("mujoco_physics_gate", {})
    isaac = seen.get("isaac_native_physx", {})
    pg = physics_gate if isinstance(physics_gate, dict) else {}
    tests = pg.get("tests") if isinstance(pg.get("tests"), list) else []
    if mj.get("status") == "adopted" and not tests:
        errors.append("mujoco_physics_gate 标为 adopted，但 physics_gate.tests 为空")
    if pg.get("overall_status") == "PASS" and mj.get("status") != "adopted":
        errors.append("physics_gate.overall_status=PASS 与 mujoco_physics_gate 非 adopted 矛盾")
    isaac_status = pg.get("isaac_native_physx")
    if isaac_status == "PASS":
        if isaac.get("status") != "adopted":
            errors.append("Isaac PhysX 标为 PASS 但方法矩阵未将 Isaac 标为 adopted")
        evidence = pg.get("isaac_evidence")
        if not (isinstance(evidence, str) and evidence.strip()) and not (
            isinstance(evidence, list) and any(_nonempty_str(x) for x in evidence)
        ):
            errors.append("Isaac PhysX 标为 PASS 但缺少 isaac_evidence")
    elif isaac_status in ALLOWED_PHYSICS_STATUS and isaac.get("status") == "adopted":
        errors.append(f"isaac_native_physx={isaac_status} 与 Isaac 方法标为 adopted 矛盾")


def _validate_external_inputs(external_inputs, errors) -> None:
    if not isinstance(external_inputs, dict):
        errors.append("external_inputs 必须是对象")
        return
    load_re = re.compile(r"50\s*[–-]\s*60\s*kg", re.IGNORECASE)
    for group_key, required_keys in (
        ("training_critical", REQUIRED_TRAINING_KEYS),
        ("non_training_details", REQUIRED_NON_TRAINING_KEYS),
    ):
        items = external_inputs.get(group_key)
        if not isinstance(items, list):
            errors.append(f"external_inputs.{group_key} 必须是数组")
            continue
        by_key = {}
        for idx, item in enumerate(items):
            ctx = f"external_inputs.{group_key}[{idx}]"
            if not isinstance(item, dict):
                errors.append(f"{ctx} 必须是对象")
                continue
            key = item.get("key")
            if not _nonempty_str(key):
                errors.append(f"{ctx} 缺少 key")
                continue
            if key in by_key:
                errors.append(f"{ctx} 重复的 key: {key}")
            by_key[key] = item
            if not _nonempty_str(item.get("item")):
                errors.append(f"{ctx} 缺少 item")
            if item.get("status") not in ALLOWED_INPUT_STATUS:
                errors.append(f"{ctx} status 非法: {item.get('status')!r}")
            if item.get("source") not in ALLOWED_INPUT_SOURCE:
                errors.append(f"{ctx} source 非法: {item.get('source')!r}")
            if not isinstance(item.get("note"), str):
                errors.append(f"{ctx} 缺少 note（字符串，可为空但需显式给出）")
            text = f"{item.get('item', '')} {item.get('note', '')}"
            if load_re.search(text):
                note = item.get("note", "")
                if item.get("source") != "assumed" and not re.search(
                    r"假设|未验证|unverified|assumption", note, re.IGNORECASE
                ):
                    errors.append(
                        f"{ctx} 出现 50-60 kg 承载值，必须显式标为未验证假设（source=assumed 或 note 标注）"
                    )
        for req in required_keys:
            if req not in by_key:
                errors.append(f"external_inputs.{group_key} 缺少必需项: {req}")


def _validate_delta_ledger(data, errors) -> list[dict]:
    threshold = data.get("delta_flag_threshold_pct")
    if not _is_number(threshold) or float(threshold) <= 0:
        errors.append("delta_flag_threshold_pct 必须是大于 0 的数值（默认 5.0）")
        threshold = 5.0
    threshold = float(threshold)
    ledger = data.get("delta_ledger")
    if not isinstance(ledger, list):
        errors.append("delta_ledger 必须是数组")
        return []
    computed = []
    for idx, entry in enumerate(ledger):
        ctx = f"delta_ledger[{idx}]"
        if not isinstance(entry, dict):
            errors.append(f"{ctx} 必须是对象")
            continue
        for field in ("item", "baseline_label", "reference_label", "unit"):
            if not _nonempty_str(entry.get(field)):
                errors.append(f"{ctx} 缺少 {field}")
        if not isinstance(entry.get("note", ""), str):
            errors.append(f"{ctx}.note 必须是字符串")
        b = entry.get("baseline_value")
        r = entry.get("reference_value")
        if not _is_number(b):
            errors.append(f"{ctx}.baseline_value 必须是有限数值")
            continue
        if not _is_number(r):
            errors.append(f"{ctx}.reference_value 必须是有限数值")
            continue
        b = float(b)
        r = float(r)
        if r == 0:
            errors.append(f"{ctx}.reference_value 不能为 0（无法计算百分比偏差）")
            continue
        delta = (b - r) / r * 100.0
        if "delta_pct" in entry:
            given = entry.get("delta_pct")
            if not _is_number(given):
                errors.append(f"{ctx}.delta_pct 必须是有限数值")
            elif abs(float(given) - delta) > 0.05:
                errors.append(
                    f"{ctx}.delta_pct={given} 与按公式计算值 {delta:.4f} 矛盾"
                )
        computed.append(
            {
                "item": entry.get("item", ""),
                "metric": entry.get("metric", ""),
                "unit": entry.get("unit", ""),
                "baseline_label": entry.get("baseline_label", ""),
                "baseline_value": b,
                "reference_label": entry.get("reference_label", ""),
                "reference_value": r,
                "note": entry.get("note", ""),
                "delta_pct": delta,
                "flagged": abs(delta) > threshold,
                "threshold_pct": threshold,
            }
        )
    return computed


def _validate_physics_gate(pg, errors) -> None:
    if not isinstance(pg, dict):
        errors.append("physics_gate 必须是对象")
        return
    if not _nonempty_str(pg.get("mujoco_version")):
        errors.append("physics_gate.mujoco_version 缺失")
    mode = pg.get("mode")
    if mode not in PHYSICS_TEST_IDS:
        errors.append(f"physics_gate.mode 非法: {mode!r}")
    dt = pg.get("dt_s")
    if not _is_number(dt) or float(dt) <= 0:
        errors.append("physics_gate.dt_s 必须是正数")
    overall = pg.get("overall_status")
    if overall not in ALLOWED_PHYSICS_STATUS:
        errors.append(f"physics_gate.overall_status 非法: {overall!r}")
    isaac = pg.get("isaac_native_physx")
    if isaac not in ALLOWED_PHYSICS_STATUS:
        errors.append(f"physics_gate.isaac_native_physx 非法: {isaac!r}")
    tests = pg.get("tests")
    if not isinstance(tests, list) or not tests:
        errors.append("physics_gate.tests 必须是非空数组")
        return
    seen_ids = []
    any_fail = False
    all_pass = True
    for idx, t in enumerate(tests):
        ctx = f"physics_gate.tests[{idx}]"
        if not isinstance(t, dict):
            errors.append(f"{ctx} 必须是对象")
            all_pass = False
            continue
        tid = t.get("test_id")
        if not _nonempty_str(tid):
            errors.append(f"{ctx} 缺少 test_id")
        else:
            if tid in seen_ids:
                errors.append(f"physics_gate.tests 重复 test_id: {tid}")
            seen_ids.append(tid)
        status = t.get("status")
        if status not in ALLOWED_PHYSICS_STATUS:
            errors.append(f"{ctx}.status 非法: {status!r}")
        if not _nonempty_str(t.get("summary")):
            errors.append(f"{ctx} 缺少 summary")
        if "metrics" in t and not isinstance(t.get("metrics"), dict):
            errors.append(f"{ctx}.metrics 必须是对象")
        text = f"{t.get('summary', '')}"
        if status == "PASS" and re.search(r"NOT_RUN|NOT RUN|未运行", text, re.IGNORECASE):
            errors.append(f"{ctx} 状态为 PASS 但 summary 含 NOT_RUN/未运行 描述")
        if status == "FAIL":
            any_fail = True
        if status != "PASS":
            all_pass = False
    if mode in PHYSICS_TEST_IDS:
        for req in PHYSICS_TEST_IDS[mode]:
            if req not in seen_ids:
                errors.append(f"physics_gate.mode={mode} 缺少必需测试: {req}")
    if overall == "PASS" and not all_pass:
        errors.append("physics_gate.overall_status=PASS 但存在非 PASS 测试")
    if overall == "FAIL" and not any_fail:
        errors.append("physics_gate.overall_status=FAIL 但没有任何 FAIL 测试")


def _validate_dr(dr, errors) -> None:
    if not isinstance(dr, dict):
        errors.append("dr_recommendations 必须是对象")
        return
    for key in DR_REQUIRED_KEYS:
        entry = dr.get(key)
        if not isinstance(entry, dict):
            errors.append(f"dr_recommendations.{key} 缺失或不是对象")
            continue
        rng = entry.get("range")
        if not (
            isinstance(rng, list)
            and len(rng) == 2
            and _is_number(rng[0])
            and _is_number(rng[1])
        ):
            errors.append(f"dr_recommendations.{key}.range 必须是两个有限数值")
            continue
        lo, hi = float(rng[0]), float(rng[1])
        if lo > hi:
            errors.append(f"dr_recommendations.{key}.range 下限大于上限: {rng}")
        if key == "friction" and lo < 0:
            errors.append("dr_recommendations.friction.range 不能为负")
        if key in ("size_scale", "mass_scale") and lo <= 0:
            errors.append(f"dr_recommendations.{key}.range 必须为正数比例")
        if not _nonempty_str(entry.get("note")):
            errors.append(f"dr_recommendations.{key} 缺少 note")
    extra = dr.get("extra", [])
    if not isinstance(extra, list):
        errors.append("dr_recommendations.extra 必须是数组")
        return
    for idx, item in enumerate(extra):
        ctx = f"dr_recommendations.extra[{idx}]"
        if not isinstance(item, dict):
            errors.append(f"{ctx} 必须是对象")
            continue
        if not _nonempty_str(item.get("parameter")):
            errors.append(f"{ctx} 缺少 parameter")
        rng = item.get("range")
        if not (
            isinstance(rng, list)
            and len(rng) == 2
            and _is_number(rng[0])
            and _is_number(rng[1])
            and float(rng[0]) <= float(rng[1])
        ):
            errors.append(f"{ctx}.range 必须是 [low, high] 有限数值")
        if not _nonempty_str(item.get("note")):
            errors.append(f"{ctx} 缺少 note")


def validate_scorecard(data) -> tuple[list[str], list[dict]]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["scorecard 顶层必须是 JSON 对象"], []
    if data.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version 必须为 {SCHEMA_VERSION!r}")
    asset = data.get("asset")
    if not isinstance(asset, dict):
        errors.append("asset 必须是对象")
        asset = {}
    asset_id = asset.get("asset_id")
    if not (isinstance(asset_id, str) and re.match(r"^[a-z0-9-]+-\d{3}$", asset_id)):
        errors.append(f"asset.asset_id 非法（应为小写短横线+三位编号）: {asset_id!r}")
    for field in ("label", "version", "creation_mode_note", "produced_at"):
        if not _nonempty_str(asset.get(field)):
            errors.append(f"asset.{field} 缺失或为空")
    if asset.get("source_class") not in ALLOWED_SOURCE_CLASS:
        errors.append(f"asset.source_class 非法: {asset.get('source_class')!r}")
    if asset.get("creation_mode") not in ALLOWED_CREATION_MODE:
        errors.append(f"asset.creation_mode 非法: {asset.get('creation_mode')!r}")
    if asset.get("geometry_grade") not in ALLOWED_G:
        errors.append(f"asset.geometry_grade 非法: {asset.get('geometry_grade')!r}")
    if asset.get("physics_grade") not in ALLOWED_P:
        errors.append(f"asset.physics_grade 非法: {asset.get('physics_grade')!r}")
    if asset.get("version_tag") not in ALLOWED_VERSION_TAG:
        errors.append(f"asset.version_tag 非法: {asset.get('version_tag')!r}")
    if not _is_number(asset.get("bundle_size_mb")) or float(asset.get("bundle_size_mb", -1)) < 0:
        errors.append("asset.bundle_size_mb 必须是非负数值")

    _validate_methods(data.get("methods"), data.get("physics_gate"), errors)
    _validate_external_inputs(data.get("external_inputs"), errors)
    computed_ledger = _validate_delta_ledger(data, errors)
    _validate_physics_gate(data.get("physics_gate"), errors)
    _validate_dr(data.get("dr_recommendations"), errors)
    if "p3_calibration" in data and data.get("p3_calibration") is not None:
        p3 = data.get("p3_calibration")
        if not isinstance(p3, dict):
            errors.append("p3_calibration 必须是对象")
        else:
            st = p3.get("status")
            if st not in ALLOWED_P3_CAL_STATUS:
                errors.append(f"p3_calibration.status 非法: {st!r}")
            if st == "completed" and not _nonempty_str(p3.get("evidence_path")):
                errors.append("p3_calibration.status=completed 时必须提供 evidence_path（防假 P3）")
            pairs = p3.get("calibrated_pairs", [])
            if not isinstance(pairs, list) or not all(isinstance(x, str) for x in pairs):
                errors.append("p3_calibration.calibrated_pairs 必须是字符串数组")
            if "note" in p3 and not isinstance(p3.get("note"), str):
                errors.append("p3_calibration.note 必须是字符串")
    limitations = data.get("limitations")
    if not isinstance(limitations, list) or not limitations or not all(_nonempty_str(x) for x in limitations):
        errors.append("limitations 必须是非空字符串数组")
    if "pending_items" in data and not (
        isinstance(data.get("pending_items"), list)
        and all(isinstance(x, str) for x in data.get("pending_items"))
    ):
        errors.append("pending_items 必须是字符串数组")
    return errors, computed_ledger


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _fmt_value(v) -> str:
    if isinstance(v, float):
        if v == int(v):
            return f"{v:.2f}"
        return f"{v:.4g}"
    return str(v)


def _fmt_metrics(metrics: dict) -> str:
    if not isinstance(metrics, dict) or not metrics:
        return "（无）"
    parts = []
    for key in sorted(metrics):
        value = metrics[key]
        if isinstance(value, (dict, list)):
            rendered = json.dumps(value, ensure_ascii=False, sort_keys=True)
        else:
            rendered = str(value)
        parts.append(f"{key}={rendered}")
    return "; ".join(parts)


def render_card(data: dict, computed_ledger: list[dict]) -> str:
    asset = data["asset"]
    threshold = float(data["delta_flag_threshold_pct"])
    lines: list[str] = []
    lines.append(f"# 交付体检卡：{asset['label']}（{asset['asset_id']} @ {asset['version']}）")
    lines.append("")
    pg = data.get("physics_gate", {})
    mj_status = pg.get("overall_status")
    isaac_status = pg.get("isaac_native_physx")
    if mj_status == "PASS" and isaac_status == "PASS":
        lines.append("> **交付状态：✅ 双引擎全通关完工（MuJoCo + 原生 Isaac Sim PhysX 双 PASS）**")
    elif mj_status == "PASS":
        lines.append("> **交付状态：⚠️ 尚未完工（半成品草稿）— 本地 MuJoCo 已过，缺必考项 Isaac Sim 原生 PhysX 测试**")
    else:
        lines.append("> **交付状态：🔴 未通过物理门禁（仅作调试草稿，禁止正式入库）**")
    lines.append("")
    lines.append(
        "> 本卡由 `render_delivery_card.py` 依据 `provenance_scorecard.json` 自动校验并渲染，"
        "供实验室同学与外部合作物流方约 30 秒审阅纠偏。"
    )
    lines.append("")

    # 1. Basic info
    lines.append("## 1. 基本信息与创建模式归因")
    lines.append("")
    lines.append("| 项目 | 内容 |")
    lines.append("| :--- | :--- |")
    lines.append(f"| 资产 ID | `{asset['asset_id']}` |")
    lines.append(f"| 资产名称 | {asset['label']} |")
    lines.append(f"| 版本 | `{asset['version']}` |")
    lines.append(f"| 来源分类（Source Class） | `{asset['source_class']}` |")
    lines.append(f"| 总大小 | {float(asset['bundle_size_mb']):.4f} MB |")
    lines.append(f"| 几何等级 / 物理等级 | **{asset['geometry_grade']} / {asset['physics_grade']}** |")
    lines.append(f"| 版本标签（version_tag） | `{asset['version_tag']}` |")
    mode = asset["creation_mode"]
    lines.append(f"| 创建模式归因 | `{mode}` — {CREATION_MODE_LABELS.get(mode, mode)} |")
    lines.append(f"| 归因说明 | {asset['creation_mode_note']} |")
    lines.append(f"| 产出日期 | {asset['produced_at']} |")
    lines.append("")

    # 2. Method transparency matrix
    lines.append("## 2. 方法透明矩阵（已采用 + 明确未采用及原因）")
    lines.append("")
    lines.append("| 状态 | 方法 | 说明与原因 |")
    lines.append("| :--- | :--- | :--- |")
    method_by_key = {m["key"]: m for m in data["methods"]}
    ordered_keys = list(REQUIRED_METHODS.keys()) + [
        m["key"] for m in data["methods"] if m["key"] not in REQUIRED_METHODS
    ]
    for key in ordered_keys:
        m = method_by_key.get(key)
        if not m:
            continue
        symbol = METHOD_SYMBOLS.get(m["status"], m["status"])
        lines.append(f"| {symbol} | {m['name']} | {m['note']} |")
    lines.append("")

    # 3. External inputs
    lines.append("## 3. 外部输入齐备度清单（区分训练关键 vs 非关键细节）")
    lines.append("")
    ext = data["external_inputs"]

    def render_input_group(title: str, items: list[dict], note: str = "") -> None:
        lines.append(f"### {title}")
        lines.append("")
        if note:
            lines.append(note)
            lines.append("")
        lines.append("| 检查项 | 状态 | 来源（source） | 备注 |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for item in items:
            lines.append(
                f"| {item['item']} | `{item['status']}` | `{item['source']}` | {item['note']} |"
            )
        lines.append("")

    render_input_group("3.1 具身训练强相关", ext["training_critical"])
    render_input_group(
        "3.2 非训练关键细节",
        ext["non_training_details"],
        "说明：倒角圆角、焊缝/紧固件、外观 Logo/贴纸等对当前搬运策略低影响，供合作物流方快速排优先级。",
    )

    # 4. Delta ledger
    lines.append("## 4. 多源偏差账本（Delta Ledger）")
    lines.append("")
    lines.append(
        f"偏差公式：`delta_pct = (baseline - reference) / reference * 100%`；"
        f"超过 `±{threshold:g}%` 自动标记为需复核。"
    )
    lines.append("")
    if not computed_ledger:
        lines.append("（本版本无基准估算 vs 实测/参考的对照项。）")
        lines.append("")
    else:
        lines.append("| 对照项 | 基准估算 | 实测 / 参考 | 计算偏差 | 阈值判定 | 备注 |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for d in computed_ledger:
            sign = "+" if d["delta_pct"] >= 0 else ""
            delta_text = f"{sign}{d['delta_pct']:.1f}%"
            flag = (
                f"⚠️ 超出 ±{threshold:g}%（需复核）"
                if d["flagged"]
                else f"✅ 在 ±{threshold:g}% 内"
            )
            unit = d["unit"]
            baseline_txt = f"{d['baseline_label']}：{_fmt_value(d['baseline_value'])} {unit}".strip()
            reference_txt = f"{d['reference_label']}：{_fmt_value(d['reference_value'])} {unit}".strip()
            lines.append(
                f"| {d['item']} | {baseline_txt} | {reference_txt} | {delta_text} | {flag} | {d['note']} |"
            )
        lines.append("")

    # 5. Physics gate + DR
    lines.append("## 5. 85–90 分物理可靠性与 RL 域随机化建议")
    lines.append("")
    pg = data["physics_gate"]
    lines.append(
        f"- MuJoCo 确定性物理体检：模式 `{pg['mode']}`，dt = `{pg['dt_s']}` s（500 Hz 口径），"
        f"MuJoCo `{pg['mujoco_version']}`，总判定 **{pg['overall_status']}**。"
    )
    lines.append(
        "- 85–90 分可靠性口径：以版本内保留的可复现生成脚本 + 确定性 MuJoCo 静态/动态门禁"
        "（静置漂移、承重、跌落、侧推等效摩擦、堆叠）作为可机检基线；不等同于实机或 Isaac PhysX 验收。"
    )
    lines.append("")
    lines.append("| 测试 | 状态 | 摘要 | 实测指标 |")
    lines.append("| :--- | :--- | :--- | :--- |")
    for t in pg["tests"]:
        metrics_txt = _fmt_metrics(t.get("metrics", {}))
        lines.append(
            f"| `{t['test_id']}` | {t['status']} | {t['summary']} | `{metrics_txt}` |"
        )
    lines.append("")
    lines.append("### RL 域随机化（DR）建议区间")
    lines.append("")
    lines.append("| 参数 | 推荐区间 | 备注 |")
    lines.append("| :--- | :--- | :--- |")
    dr = data["dr_recommendations"]
    for key, label in (("friction", "摩擦系数"), ("size_scale", "尺寸缩放"), ("mass_scale", "质量缩放")):
        entry = dr[key]
        lo, hi = entry["range"]
        lines.append(f"| {label}（`{key}`） | [{_fmt_value(float(lo))}, {_fmt_value(float(hi))}] | {entry['note']} |")
    for item in dr.get("extra", []):
        lo, hi = item["range"]
        unit_suffix = f" {item['unit']}" if _nonempty_str(item.get("unit")) else ""
        lines.append(
            f"| {item['parameter']} | [{_fmt_value(float(lo))}{unit_suffix}, {_fmt_value(float(hi))}{unit_suffix}] | {item['note']} |"
        )
    lines.append("")
    lines.append("### 可选 P2 → P3 真机微标定预留口子")
    lines.append("")
    p3 = data.get("p3_calibration") if isinstance(data.get("p3_calibration"), dict) else {}
    p3_status = p3.get("status", "not_needed_yet")
    p3_note = p3.get("note") or (
        "默认先用 P2（先验 + 宽 DR）进仿真训练；仅当真机部署暴露打滑、滑距差 >30%、流利条阻力异常或软箱漏抓时，"
        "再按 `references/p2-to-p3-calibration.md` 做 3–5 次受控微实验并运行 `scripts/calibrate_p2_to_p3.py` 升 P3。"
    )
    if p3_status == "completed":
        pairs_txt = "、".join(p3.get("calibrated_pairs") or []) or "见标定证据"
        lines.append(f"- **状态**：✅ 已完成 P2 → P3 受控微交互标定（证据：`{p3.get('evidence_path', '')}`）")
        lines.append(f"- **已实测接触对**：{pairs_txt}")
        lines.append(f"- **说明**：{p3_note}")
    elif p3_status == "recommended":
        lines.append("- **状态**：🔧 建议执行 P2 → P3 定点微交互标定")
        lines.append(f"- **建议动作**：{p3_note}")
    else:
        lines.append("- **状态**：⏭️ 暂不需要 P3 标定（已留好代码与证据口子，不提前内卷）")
        lines.append(f"- **后续建议**：{p3_note}")
    lines.append("")

    # 6. Honest limitations
    lines.append("## 6. 诚实局限与待补项")
    lines.append("")
    isaac_status = pg["isaac_native_physx"]
    if isaac_status == "NOT_RUN":
        lines.append("- **Isaac PhysX = NOT_RUN**（Isaac Sim 原生 PhysX 未运行；严禁标为 PASS）。")
    else:
        lines.append(f"- **Isaac PhysX = {isaac_status}**。")
    lines.append(
        "- 本卡中的 MuJoCo 门禁结果是离线确定性自检，不等同于实机物理成功或 Isaac Sim/PhysX 原生验收。"
    )
    lines.append("")
    lines.append("### 已声明的局限")
    lines.append("")
    for item in data["limitations"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("### 待补项（未独立实测 / 估算假设 / 显式待办）")
    lines.append("")
    pending_any = False
    for group_key, group_label in (
        ("training_critical", "具身训练强相关"),
        ("non_training_details", "非训练关键细节"),
    ):
        for item in ext[group_key]:
            if item["status"] in {"missing", "pending"} or item["source"] in {"estimated", "assumed"}:
                pending_any = True
                lines.append(
                    f"- [{group_label}] {item['item']}（来源 `{item['source']}`，状态 `{item['status']}`）：{item['note']}"
                )
    for extra_item in data.get("pending_items", []):
        pending_any = True
        lines.append(f"- {extra_item}")
    if not pending_any:
        lines.append("- 无额外待补项（仍保留上方局限声明）。")
    lines.append("")
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate provenance_scorecard.json and render DELIVERY_CARD.md."
    )
    parser.add_argument("--scorecard", required=True, help="Path to provenance_scorecard.json")
    parser.add_argument("--output", "--out", default=None, help="Path to write rendered DELIVERY_CARD.md")
    parser.add_argument("--validate-only", action="store_true", help="Only validate; do not render")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.validate_only and not args.output:
        print("ERROR: --output is required unless --validate-only is set", file=sys.stderr)
        return 2
    path = Path(args.scorecard)
    if not path.exists() or not path.is_file():
        print(f"ERROR: scorecard file not found: {args.scorecard}", file=sys.stderr)
        return 2
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"VALIDATION_ERROR: 无法解析 JSON: {exc}", file=sys.stderr)
        return 1
    errors, computed_ledger = validate_scorecard(data)
    pg = data.get("physics_gate", {}) if isinstance(data, dict) else {}
    if isinstance(pg, dict):
        for key, name, engine in (("overall_status", "physics_selfcheck.json", "mujoco"), ("isaac_native_physx", "isaac_physx_selfcheck.json", "isaac")):
            if pg.get(key) == "PASS" and receipt_status(path.parent, name, engine, pg.get("mode")) != "PASS":
                errors.append(f"{key}=PASS lacks current bound evidence")
    if isinstance(data, dict) and isinstance(data.get("asset"), dict) and data["asset"].get("version_tag") == "stable":
        if not isinstance(pg, dict) or (pg.get("overall_status"), pg.get("isaac_native_physx")) != ("PASS", "PASS"):
            errors.append("stable requires dual-engine PASS")
    if errors:
        for err in errors:
            print(f"VALIDATION_ERROR: {err}", file=sys.stderr)
        return 1
    if args.validate_only:
        print(f"VALID: {data['asset']['asset_id']}@{data['asset']['version']}")
        return 0
    card = render_card(data, computed_ledger)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(card, encoding="utf-8")
    print(f"WROTE: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
