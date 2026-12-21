#!/usr/bin/env python3
"""Deterministic single-source-of-truth contract syncer for SKILL.md (v2.1).

Extracts live constants & all 6 Dataclasses from scripts/r2s_kit/contract.py,
all PUBLIC_API signatures + 1-line docstrings from scripts/r2s_kit/exporters.py,
and compact nested JSON schemas from assets/*.template.json, then syncs or checks
the fenced block between <!-- BEGIN:AUTO_CONTRACT --> and <!-- END:AUTO_CONTRACT -->
in SKILL.md.

Zero timestamps, pure Python stdlib (byte-identical with or without numpy/mujoco).
"""
from __future__ import annotations

import argparse
import ast
import difflib
import json
import sys
from pathlib import Path
from typing import Any, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
SKILL_MD = ROOT / "SKILL.md"
CONTRACT_PY = ROOT / "scripts" / "r2s_kit" / "contract.py"
EXPORTERS_PY = ROOT / "scripts" / "r2s_kit" / "exporters.py"
SPEC_TPL = ROOT / "assets" / "spec.template.json"
SCORECARD_TPL = ROOT / "assets" / "provenance_scorecard.template.json"

BEGIN_MARK = "<!-- BEGIN:AUTO_CONTRACT -->"
END_MARK = "<!-- END:AUTO_CONTRACT -->"
MAX_PROSE_LINES = 200
MAX_TOTAL_LINES = 450


def _load_contract_module():
    sys.path.insert(0, str(ROOT / "scripts"))
    import importlib
    return importlib.import_module("r2s_kit.contract")


def _format_args(args: ast.arguments, skip_first: bool = False) -> str:
    parts: List[str] = []
    pos = list(args.posonlyargs) + list(args.args)
    if skip_first and pos:
        pos = pos[1:]
    num_pos = len(pos)
    defaults = list(args.defaults)
    first_def = num_pos - len(defaults)
    for i, a in enumerate(pos):
        s = a.arg
        if a.annotation is not None:
            s += f": {ast.unparse(a.annotation)}"
        if i >= first_def:
            s += f" = {ast.unparse(defaults[i - first_def])}"
        parts.append(s)
    if args.vararg:
        s = f"*{args.vararg.arg}"
        if args.vararg.annotation is not None:
            s += f": {ast.unparse(args.vararg.annotation)}"
        parts.append(s)
    elif args.kwonlyargs:
        parts.append("*")
    for kw, kd in zip(args.kwonlyargs, args.kw_defaults):
        s = kw.arg
        if kw.annotation is not None:
            s += f": {ast.unparse(kw.annotation)}"
        if kd is not None:
            s += f" = {ast.unparse(kd)}"
        parts.append(s)
    if args.kwarg:
        s = f"**{args.kwarg.arg}"
        if args.kwarg.annotation is not None:
            s += f": {ast.unparse(args.kwarg.annotation)}"
        parts.append(s)
    return ", ".join(parts)


def _format_func_sig(fn: ast.FunctionDef, prefix: str = "", skip_first: bool = False) -> str:
    params = _format_args(fn.args, skip_first=skip_first)
    ret = f" -> {ast.unparse(fn.returns)}" if fn.returns is not None else ""
    return f"{prefix}{fn.name}({params}){ret}"


def _extract_dataclasses_block() -> List[str]:
    src = CONTRACT_PY.read_text(encoding="utf-8")
    src_lines = src.splitlines()
    tree = ast.parse(src, filename=str(CONTRACT_PY))
    out: List[str] = []
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        is_dc = any(
            (isinstance(d, ast.Name) and d.id == "dataclass")
            or (isinstance(d, ast.Call) and isinstance(d.func, ast.Name) and d.func.id == "dataclass")
            for d in node.decorator_list
        )
        if not is_dc:
            continue
        out.append("@dataclass")
        out.append(f"class {node.name}:")
        for item in node.body:
            if isinstance(item, ast.AnnAssign):
                # Preserve exact source line (including crisp inline unit/default comments)
                raw = src_lines[item.lineno - 1]
                out.append(raw)
            elif isinstance(item, ast.FunctionDef):
                is_cm = any(isinstance(d, ast.Name) and d.id == "classmethod" for d in item.decorator_list)
                if is_cm:
                    sig = _format_func_sig(item, prefix=f"{node.name}.", skip_first=True)
                    doc = (ast.get_docstring(item) or "").splitlines()[0].strip()
                    out.append(f"    # Factory: {sig}")
                    if doc:
                        out.append(f"    #   {doc}")
        out.append("")
    if out and out[-1] == "":
        out.pop()
    return out


def _extract_exporters_block() -> List[str]:
    src = EXPORTERS_PY.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(EXPORTERS_PY))
    public_api: List[str] = []
    funcs: dict[str, ast.FunctionDef] = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "PUBLIC_API":
            public_api = list(ast.literal_eval(node.value))
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "PUBLIC_API":
                    public_api = list(ast.literal_eval(node.value))
        elif isinstance(node, ast.FunctionDef):
            funcs[node.name] = node

    if not public_api:
        raise RuntimeError(f"PUBLIC_API not found in {EXPORTERS_PY}")

    out: List[str] = []
    for name in public_api:
        if name not in funcs:
            raise RuntimeError(f"PUBLIC_API symbol '{name}' missing in {EXPORTERS_PY}")
        fn = funcs[name]
        sig = _format_func_sig(fn)
        doc = (ast.get_docstring(fn) or "").splitlines()[0].strip()
        if not doc:
            raise RuntimeError(f"PUBLIC_API function '{name}' missing 1-line docstring in {EXPORTERS_PY}")
        out.append(f"{sig}  # {doc}")
    return out


def _compact_schema(obj: Any, depth: int = 0) -> Any:
    """Produce a compact deterministic key skeleton preserving nested object & list-item shapes."""
    if isinstance(obj, dict):
        # Detect scalar provenance wrapper {value, source, note}
        if set(obj.keys()) == {"value", "source", "note"}:
            val = obj["value"]
            vtype = "list[float]" if isinstance(val, list) else type(val).__name__
            return f"<{vtype}> {{value, source, note}}"
        if set(obj.keys()) == {"range", "source", "note"}:
            return "[min, max] {range, source, note}"
        if set(obj.keys()) == {"range", "note"}:
            return "[min, max] {range, note}"
        return {k: _compact_schema(v, depth + 1) for k, v in obj.items()}
    if isinstance(obj, list):
        if not obj:
            return []
        first = obj[0]
        if isinstance(first, dict):
            return [_compact_schema(first, depth + 1)]
        return [f"<{type(first).__name__}>"]
    if isinstance(obj, bool):
        return "<bool>"
    if isinstance(obj, int):
        return "<int>"
    if isinstance(obj, float):
        return "<float>"
    if isinstance(obj, str):
        return "<str>"
    return "<any>"


def _render_compact_json_lines(data: dict[str, Any], top_notes: dict[str, str] | None = None) -> List[str]:
    """Render compact schema as readable YAML-like indented JSON key lines (1 line per leaf/item)."""
    top_notes = top_notes or {}
    lines: List[str] = []

    def emit(k: str, v: Any, indent: str) -> None:
        suffix = f"  # {top_notes[k]}" if (indent == "" and k in top_notes) else ""
        if isinstance(v, dict):
            if not v:
                lines.append(f"{indent}{k}: {{}}{suffix}")
            # If flat dict of only primitive/tag values and <= 5 keys, inline cleanly
            elif all(not isinstance(sv, (dict, list)) for sv in v.values()) and len(v) <= 5:
                inner = ", ".join(f"{sk}: {sv}" for sk, sv in v.items())
                lines.append(f"{indent}{k}: {{{inner}}}{suffix}")
            else:
                lines.append(f"{indent}{k}:{suffix}")
                for sk, sv in v.items():
                    emit(sk, sv, indent + "  ")
        elif isinstance(v, list):
            if len(v) == 1 and isinstance(v[0], dict):
                item = v[0]
                if all(not isinstance(sv, (dict, list)) for sv in item.values()):
                    inner = ", ".join(f"{sk}: {sv}" for sk, sv in item.items())
                    lines.append(f"{indent}{k}[]: {{{inner}}}{suffix}")
                else:
                    lines.append(f"{indent}{k}[]:{suffix}")
                    for sk, sv in item.items():
                        emit(sk, sv, indent + "  ")
            elif not v:
                lines.append(f"{indent}{k}: []{suffix}")
            else:
                lines.append(f"{indent}{k}: [{', '.join(str(x) for x in v)}]{suffix}")
        else:
            lines.append(f"{indent}{k}: {v}{suffix}")

    for k, v in data.items():
        emit(k, v, "")
    return lines


def generate_contract_block() -> str:
    mod = _load_contract_module()
    method_keys = [k for k, _ in mod.METHOD_KEYS]

    spec_raw = json.loads(SPEC_TPL.read_text(encoding="utf-8"))
    sc_raw = json.loads(SCORECARD_TPL.read_text(encoding="utf-8"))
    spec_schema = _compact_schema(spec_raw)
    sc_schema = _compact_schema(sc_raw)

    lines: List[str] = [
        BEGIN_MARK,
        "> Auto-generated by `python3 scripts/sync_skill_contract.py --write`. Do not edit manually; verify with `--check`.",
        "",
        "### 4.1 Core Constants (`scripts/r2s_kit/contract.py`)",
        "```python",
        f"CREATION_MODES = {mod.CREATION_MODES!r}",
        f"ASSET_ROLES = {mod.ASSET_ROLES!r}",
        f"ASSET_MODES = {mod.ASSET_MODES!r}",
        f"TRACKS = {mod.TRACKS!r}",
        f"SOURCE_TAGS = {mod.SOURCE_TAGS!r}",
        f"BUNDLE_RECOMMENDED_MAX_MB = {mod.BUNDLE_RECOMMENDED_MAX_MB!r}  # soft WARN only; always report total_mb",
        f"USD_PREFLIGHT = {mod.USD_PREFLIGHT!r}",
        f"METHOD_KEYS_11 = {tuple(method_keys)!r}",
        "```",
        "",
        "### 4.2 All 6 Dataclasses (`scripts/r2s_kit/contract.py`)",
        "```python",
        *_extract_dataclasses_block(),
        "```",
        "",
        "### 4.3 Exporter `PUBLIC_API` Signatures (`scripts/r2s_kit/exporters.py`)",
        "```python",
        *_extract_exporters_block(),
        "```",
        "",
        "### 4.4 Compact JSON Schemas (`assets/spec.template.json` & `assets/provenance_scorecard.template.json`)",
        "```yaml",
        "# source/spec.json (every scalar carries {value, source in SOURCE_TAGS, note})",
        *_render_compact_json_lines(
            spec_schema,
            {
                "creation_mode": "CREATION_MODES",
                "source_class": "real|incidental|imagination|unknown",
            },
        ),
        "",
        "# provenance_scorecard.json (methods[] MUST cover all 11 METHOD_KEYS_11)",
        *_render_compact_json_lines(
            sc_schema,
            {
                "methods": "11 required keys; status in adopted|not_adopted|not_applicable",
                "external_inputs": "training_critical[>=5], non_training_details[>=3]",
                "physics_gate": "mode in ASSET_MODES; isaac_native_physx=NOT_RUN until GPU PhysX",
            },
        ),
        "```",
        END_MARK,
    ]
    return "\n".join(lines)


def _split_skill(text: str) -> Tuple[str, str, str]:
    b = text.find(BEGIN_MARK)
    e = text.find(END_MARK)
    if b == -1 or e == -1 or e < b:
        raise RuntimeError(f"SKILL.md missing valid {BEGIN_MARK} ... {END_MARK} markers")
    before = text[:b]
    current = text[b : e + len(END_MARK)]
    after = text[e + len(END_MARK) :]
    return before, current, after


def _count_metrics(full_text: str) -> Tuple[int, int, int]:
    before, current, after = _split_skill(full_text)
    total_lines = len(full_text.splitlines())
    fence_lines = len(current.splitlines())
    prose_text = (before + after).strip("\n")
    prose_lines = len(prose_text.splitlines()) if prose_text else 0
    return prose_lines, fence_lines, total_lines


def main() -> int:
    ap = argparse.ArgumentParser(description="Sync or check SKILL.md auto-contract block (v2.1)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true", help="Write synced contract block into SKILL.md")
    g.add_argument("--check", action="store_true", help="Verify SKILL.md contract block & line budgets")
    args = ap.parse_args()

    skill_text = SKILL_MD.read_text(encoding="utf-8")
    before, current, after = _split_skill(skill_text)
    expected = generate_contract_block()

    if args.write:
        new_text = before + expected + after
        if not new_text.endswith("\n"):
            new_text += "\n"
        SKILL_MD.write_text(new_text, encoding="utf-8")
        prose_n, fence_n, total_n = _count_metrics(new_text)
        print(f"SYNC_SKILL_CONTRACT_WRITTEN: prose={prose_n}/{MAX_PROSE_LINES}, fence={fence_n}, total={total_n}/{MAX_TOTAL_LINES}")
        if prose_n > MAX_PROSE_LINES or total_n > MAX_TOTAL_LINES:
            print(f"LINE_BUDGET_ERROR: prose={prose_n} (max {MAX_PROSE_LINES}), total={total_n} (max {MAX_TOTAL_LINES})", file=sys.stderr)
            return 1
        return 0

    # --check mode
    ok = True
    if current != expected:
        ok = False
        diff = difflib.unified_diff(
            current.splitlines(),
            expected.splitlines(),
            fromfile="SKILL.md (current)",
            tofile="SKILL.md (expected)",
            lineterm="",
        )
        print("CONTRACT_DRIFT_ERROR: SKILL.md fenced block is out of sync with Python source / templates:", file=sys.stderr)
        for line in diff:
            print(line, file=sys.stderr)

    prose_n, fence_n, total_n = _count_metrics(skill_text)
    if prose_n > MAX_PROSE_LINES:
        ok = False
        print(f"LINE_BUDGET_ERROR: prose lines {prose_n} > {MAX_PROSE_LINES}", file=sys.stderr)
    if total_n > MAX_TOTAL_LINES:
        ok = False
        print(f"LINE_BUDGET_ERROR: total lines {total_n} > {MAX_TOTAL_LINES}", file=sys.stderr)

    if not ok:
        return 1
    print(f"SYNC_SKILL_CONTRACT_PASS: prose={prose_n}/{MAX_PROSE_LINES}, fence={fence_n}, total={total_n}/{MAX_TOTAL_LINES}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
