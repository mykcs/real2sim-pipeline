#!/usr/bin/env python3
"""Deterministic bundle audit for a Real-to-Sim asset version directory.

Checks:
  1. Total size report (recommended <= 100.0 MB as soft WARN, never hard FAIL) and Top-5 largest files.
  2. Forbidden files: any .exr FAIL; videos > 2.0 MB FAIL; tiny videos INFO.
  3. Required artifacts: README.md, manifest.json, USD, MJCF, portal geometry,
     preview image, and a reproducible generator script (.py, WARN if absent).
  4. Privacy / external-link text scan on source-like text files.

Exit code: 0 when there is no FAIL finding, 1 when any FAIL finding exists,
2 for invalid CLI input.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCHEMA_VERSION = "1.0"
TOOL_NAME = "audit_asset_bundle.py"
MB = 1024 * 1024
MAX_VIDEO_MB = 2.0

VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv"}
TEXT_EXTS = {".json", ".md", ".py", ".usda", ".xml", ".yaml", ".yml"}
USD_EXTS = {".usd", ".usda", ".usdc"}
EXPLICIT_GEOMETRY_EXTS = {".glb", ".gltf", ".obj", ".ply", ".stl", ".fbx"}
PREVIEW_EXTS = {".png", ".svg"}

# Build privacy patterns from concatenated fragments so this scanner itself
# never embeds a literal personal path, external domain, or token prefix.
PRIVACY_RULES = [
    (
        "local_macos_absolute_path",
        re.compile("/" "Users" "/"),
    ),
    (
        "local_temp_absolute_path",
        re.compile("/" + "private" + "/" + "tmp" + "/"),
    ),
    (
        "local_windows_user_path",
        re.compile(re.escape("C:" + "\\" + "Users" + "\\")),
    ),
    (
        "external_model_host_link_full",
        re.compile(re.escape("hugging" + "face.co"), re.IGNORECASE),
    ),
    (
        "external_model_host_link_hf",
        re.compile(
            r"(?<![A-Za-z0-9.-])" + re.escape("hf." + "co") + r"(?![A-Za-z0-9.-])",
            re.IGNORECASE,
        ),
    ),
    (
        "suspected_secret_prefix",
        re.compile(
            r"(?<![A-Za-z0-9])(?:"
            + re.escape("hf" + "_")
            + "|"
            + re.escape("ghp" + "_")
            + "|"
            + re.escape("sk" + "-")
            + r")[A-Za-z0-9_-]{4,}"
        ),
    ),
]


def walk_files(root: Path) -> list[Path]:
    """Return all regular files under root in deterministic sorted order."""
    if not root.exists():
        return []
    return sorted((p for p in root.rglob("*") if p.is_file()), key=lambda p: p.as_posix())


def rel_posix(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def mb_of(size_bytes: int) -> float:
    return round(size_bytes / MB, 4)


def add_finding(findings: list[dict], level: str, code: str, message: str, **extra) -> None:
    item = {"level": level, "code": code, "message": message}
    item.update(extra)
    findings.append(item)


def scan_privacy(files: list[Path], asset_dir: Path) -> tuple[list[dict], int]:
    """Scan text-like files for personal paths, external links, and token prefixes."""
    findings: list[dict] = []
    scanned = 0
    for path in files:
        if path.suffix.lower() not in TEXT_EXTS:
            continue
        scanned += 1
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            findings.append(
                {
                    "file": rel_posix(path, asset_dir),
                    "rule": "unreadable_text_file",
                    "line": None,
                    "detail": str(exc),
                }
            )
            continue
        lines = text.splitlines()
        for rule_name, pattern in PRIVACY_RULES:
            for idx, line in enumerate(lines, start=1):
                if pattern.search(line):
                    findings.append(
                        {
                            "file": rel_posix(path, asset_dir),
                            "rule": rule_name,
                            "line": idx,
                        }
                    )
    return findings, scanned


def audit_bundle(asset_dir: Path, max_mb: float) -> dict:
    files = walk_files(asset_dir)
    findings: list[dict] = []
    total_bytes = sum(p.stat().st_size for p in files)
    total_mb = mb_of(total_bytes)

    # 1. Total size and Top-5 largest files
    largest = sorted(files, key=lambda p: (-p.stat().st_size, p.as_posix()))[:5]
    largest_files = [
        {
            "path": rel_posix(p, asset_dir),
            "bytes": p.stat().st_size,
            "mb": mb_of(p.stat().st_size),
        }
        for p in largest
    ]
    size_status = "PASS" if total_mb <= max_mb else "WARN"
    if size_status == "WARN":
        add_finding(
            findings,
            "WARN",
            "total_size_exceeds_recommendation",
            f"资产版本总大小 {total_mb:.4f} MB 超过推荐值 {max_mb:.1f} MB（仅作建议提醒，不作为硬性阻断）；如无需大贴图可酌情精简。",
            total_mb=total_mb,
            max_mb=max_mb,
        )

    # 2. Forbidden files: EXR and oversized videos
    exr_files: list[str] = []
    oversized_videos: list[dict] = []
    small_videos: list[dict] = []
    video_limit_bytes = MAX_VIDEO_MB * MB
    for path in files:
        ext = path.suffix.lower()
        if ext == ".exr":
            exr_files.append(rel_posix(path, asset_dir))
        elif ext in VIDEO_EXTS:
            size = path.stat().st_size
            item = {
                "path": rel_posix(path, asset_dir),
                "bytes": size,
                "mb": mb_of(size),
            }
            if size > video_limit_bytes:
                oversized_videos.append(item)
            else:
                small_videos.append(item)
    if exr_files:
        add_finding(
            findings,
            "FAIL",
            "exr_forbidden",
            f"发现禁止的 .exr 文件（{len(exr_files)} 个）：{', '.join(exr_files)}",
            files=exr_files,
        )
    for item in oversized_videos:
        add_finding(
            findings,
            "FAIL",
            "oversized_video",
            f"视频文件超过 {MAX_VIDEO_MB:.1f} MB 上限：{item['path']}（{item['mb']:.4f} MB）",
            **item,
        )
    for item in small_videos:
        add_finding(
            findings,
            "INFO",
            "small_evidence_video",
            f"存在轻量仿真证据短视频（<= {MAX_VIDEO_MB:.1f} MB）：{item['path']}（{item['mb']:.4f} MB）",
            **item,
        )
    forbidden_status = "FAIL" if (exr_files or oversized_videos) else "PASS"

    # 3. Required artifacts
    def first_paths(pred) -> list[str]:
        return [rel_posix(p, asset_dir) for p in files if pred(p)]

    readme_paths = first_paths(lambda p: p.name == "README.md")
    manifest_paths = first_paths(lambda p: p.name == "manifest.json")
    usd_paths = first_paths(lambda p: p.suffix.lower() in USD_EXTS)
    xml_paths = first_paths(lambda p: p.suffix.lower() == ".xml")
    mjcf_paths = []
    for rel in xml_paths:
        try:
            text = (asset_dir / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "<mujoco" in text:
            mjcf_paths.append(rel)
    explicit_geometry = first_paths(lambda p: p.suffix.lower() in EXPLICIT_GEOMETRY_EXTS)
    preview_paths = first_paths(lambda p: p.suffix.lower() in PREVIEW_EXTS)
    script_paths = first_paths(lambda p: p.suffix.lower() == ".py")

    if explicit_geometry:
        portal_status = "PASS"
        portal_paths = explicit_geometry
        portal_note = "发现显式 3D 门户几何文件（GLB/GLTF/OBJ 等）。"
    elif usd_paths or mjcf_paths:
        portal_status = "PASS"
        portal_paths = usd_paths + [p for p in mjcf_paths if p not in usd_paths]
        portal_note = "未发现独立 GLB；使用模型文件（USD/MJCF）作为门户几何回退，建议新版本补齐 GLB。"
        add_finding(
            findings,
            "INFO",
            "portal_glb_missing",
            "未发现 .glb/.gltf；当前以既有 USD/MJCF 模型文件满足门户几何检查，建议新版本补充离线可读 GLB。",
        )
    else:
        portal_status = "FAIL"
        portal_paths = []
        portal_note = "未发现 .glb 或任何模型文件。"
        add_finding(findings, "FAIL", "missing_portal_geometry", portal_note)

    artifact_items = {
        "readme": {
            "status": "PASS" if readme_paths else "FAIL",
            "paths": readme_paths,
            "requirement": "README.md",
        },
        "manifest": {
            "status": "PASS" if manifest_paths else "FAIL",
            "paths": manifest_paths,
            "requirement": "manifest.json",
        },
        "usd_model": {
            "status": "PASS" if usd_paths else "FAIL",
            "paths": usd_paths,
            "requirement": ".usd / .usda / .usdc",
        },
        "mjcf_model": {
            "status": "PASS" if mjcf_paths else "FAIL",
            "paths": mjcf_paths,
            "requirement": "含 <mujoco> 根元素的 .xml 文件",
        },
        "portal_geometry": {
            "status": portal_status,
            "paths": portal_paths,
            "requirement": ".glb 或模型文件",
            "note": portal_note,
        },
        "preview_image": {
            "status": "PASS" if preview_paths else "FAIL",
            "paths": preview_paths,
            "requirement": ".png / .svg",
        },
        "reproducible_generator_script": {
            "status": "PASS" if script_paths else "WARN",
            "paths": script_paths,
            "requirement": "版本目录内保留驱动生成的 .py 脚本",
        },
    }
    for key, item in artifact_items.items():
        if item["status"] == "FAIL":
            add_finding(
                findings,
                "FAIL",
                f"missing_required_artifact_{key}",
                f"缺少必需产物：{key}（要求：{item['requirement']}）。",
            )
        elif item["status"] == "WARN":
            add_finding(
                findings,
                "WARN",
                "generator_script_not_in_bundle",
                "版本目录内未找到 .py 生成脚本；请确认共享生成器（如仓内 tools/ 下脚本）可复现，或在新版本 source/ 中保留生成脚本。",
            )
    required_status = "PASS" if all(i["status"] != "FAIL" for i in artifact_items.values()) else "FAIL"

    # 4. Privacy and external-link scan
    privacy_findings, scanned_files = scan_privacy(files, asset_dir)
    for item in privacy_findings:
        add_finding(
            findings,
            "FAIL",
            "privacy_or_secret_leak",
            f"隐私/外链/密钥扫描命中：{item['file']} 第 {item.get('line')} 行（规则 {item['rule']}）。",
            file=item["file"],
            rule=item["rule"],
            line=item.get("line"),
        )
    privacy_status = "FAIL" if privacy_findings else "PASS"

    fail_count = sum(1 for f in findings if f["level"] == "FAIL")
    warn_count = sum(1 for f in findings if f["level"] == "WARN")
    info_count = sum(1 for f in findings if f["level"] == "INFO")
    overall_status = "FAIL" if fail_count else "PASS"

    return {
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL_NAME,
        "asset_dir": asset_dir.name,
        "thresholds": {"max_mb": max_mb, "max_video_mb": MAX_VIDEO_MB},
        "status": overall_status,
        "summary": {
            "total_files": len(files),
            "total_bytes": total_bytes,
            "total_mb": total_mb,
            "fail_count": fail_count,
            "warn_count": warn_count,
            "info_count": info_count,
            "privacy_scanned_text_files": scanned_files,
        },
        "checks": {
            "total_size": {
                "status": size_status,
                "total_bytes": total_bytes,
                "total_mb": total_mb,
                "max_mb": max_mb,
                "largest_files_top5": largest_files,
            },
            "forbidden_files": {
                "status": forbidden_status,
                "exr_files": exr_files,
                "oversized_videos": oversized_videos,
                "small_evidence_videos": small_videos,
                "video_size_limit_mb": MAX_VIDEO_MB,
            },
            "required_artifacts": {
                "status": required_status,
                "items": artifact_items,
            },
            "privacy_scan": {
                "status": privacy_status,
                "scanned_files": scanned_files,
                "findings": privacy_findings,
            },
        },
        "findings": findings,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit a Real-to-Sim asset version bundle for size, forbidden files, required artifacts, and privacy leaks."
    )
    parser.add_argument("--asset-dir", required=True, help="Asset version directory to audit")
    parser.add_argument("--max-mb", type=float, default=100.0, help="Recommended total bundle size in MB (default 100.0, emits soft WARN if exceeded)")
    parser.add_argument("--output", "--out", default=None, help="Optional path to write the JSON report")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    asset_dir = Path(args.asset_dir)
    if not asset_dir.exists() or not asset_dir.is_dir():
        print(f"ERROR: --asset-dir is not a directory: {args.asset_dir}", file=sys.stderr)
        return 2
    if args.max_mb <= 0:
        print("ERROR: --max-mb must be positive", file=sys.stderr)
        return 2

    report = audit_bundle(asset_dir, args.max_mb)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
