"""Conservative standalone model binding. Composed/external closures use the consumer's native dual gate."""
from __future__ import annotations
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

PHYSICS_TEST_IDS = {
    "static_support": ["T1_rest_3s", "T2_top_load_stability"],
    "dynamic_prop": ["T1_rest_3s", "T2_drop_impact", "T3_lateral_push", "T4_two_box_stack"],
}


def local_model_hashes(version: Path, *, native_only: bool = False) -> dict[str, str]:
    """Hash local model bytes; does not claim external dependency closure."""
    root = version.resolve() / "models"
    if not root.is_dir() or root.is_symlink():
        raise ValueError("missing or symlinked models directory")
    files = {}
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            raise ValueError("symlinked model input; use consumer closure gate")
        if p.is_file():
            rel = p.relative_to(version.resolve()).as_posix()
            # Browser-only output and consumer configuration are not native standalone inputs.
            if not native_only or not rel.startswith(("models/glb/", "models/eden/")):
                files[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    if not files:
        raise ValueError("empty models directory")

    return files


def snapshot(version: Path) -> dict[str, str]:
    """Hash the self-contained native models tree and verify dependency closure."""
    root = version.resolve() / "models"
    files = local_model_hashes(version, native_only=True)

    def ref(base: Path, name: str):
        if not name or Path(name).is_absolute() or ":" in name or "\\" in name:
            raise ValueError("unsupported model dependency; use consumer closure gate")
        target = (base / name).resolve()
        if not target.is_relative_to(root) or not target.is_file() or target.relative_to(version.resolve()).as_posix() not in files:
            raise ValueError("dependency outside models tree or missing; use consumer closure gate")

    for rel in files:
        p = version / rel
        if p.suffix.lower() in {".usd", ".usdc", ".usdz"}:
            raise ValueError("opaque USD dependencies; use consumer closure gate")
        if p.suffix.lower() == ".usda":
            raw = p.read_text()
            if raw.count("@") % 2 or "@@@" in raw:
                raise ValueError("unsupported USDA asset syntax")
            for name in re.findall(r"@([^@]+)@", raw):
                ref(p.parent, name)
        if p.suffix.lower() == ".xml":
            doc = ET.parse(p).getroot()
            compiler = doc.find("compiler")
            dirs = compiler.attrib if compiler is not None else {}
            if dirs.get("strippath") == "true":
                raise ValueError("unsupported MJCF strippath")
            for el in doc.iter():
                for key, name in el.attrib.items():
                    if not key.startswith("file"):
                        continue
                    if el.tag == "include" or el.tag == "model":
                        # Includes can inherit compiler settings; don't duplicate closure resolution.
                        raise ValueError("MJCF composition requires consumer closure gate")
                    directory = dirs.get("meshdir" if el.tag == "mesh" else "texturedir", dirs.get("assetdir", "")) if el.tag in {"mesh", "texture"} else ""
                    base = (p.parent / directory).resolve()
                    if not base.is_relative_to(root):
                        raise ValueError("external MJCF directory")
                    ref(base, name)
    return files


def current_pass(version: Path, receipt: dict, engine: str) -> bool:
    """Legacy or mismatched evidence is never a current PASS."""
    binding = receipt.get("input_binding")
    if not isinstance(binding, dict) or binding.get("engine") != engine or not binding.get("model_sha256"):
        return False
    try:
        if binding.get("model_sha256") != snapshot(version):
            return False
        if engine == "isaac":
            variants = [receipt.get("static")]
            if "articulated" in receipt:
                variants.append(receipt["articulated"])
            return bool(receipt.get("run_id")) and bool(re.fullmatch(r"[a-f0-9]{64}", str(receipt.get("raw_sha256", "")))) and bool(receipt.get("runtime", {}).get("isaacsim_version")) and all(isinstance(v, dict) and v.get("status") == "PASS" for v in variants)
        tests = receipt.get("tests")
        required = PHYSICS_TEST_IDS.get(receipt.get("mode"))
        return bool(required) and isinstance(tests, dict) and set(required).issubset(tests) and all(isinstance(v, dict) and v.get("status") == "PASS" for v in tests.values())
    except (OSError, ValueError, ET.ParseError):
        return False


def receipt_status(version: Path, name: str, engine: str, mode: str | None = None) -> str:
    path = version / "evidence" / name
    if not path.is_file():
        return "NOT_RUN"
    try:
        data = json.loads(path.read_text())
        status = data.get("overall_status")
        if status == "PASS":
            return "PASS" if (mode is None or mode == data.get("mode")) and current_pass(version, data, engine) else "HOLD"
        return status if status in {"FAIL", "HOLD", "NOT_RUN"} else "HOLD"
    except (OSError, ValueError, AttributeError):
        return "HOLD"
