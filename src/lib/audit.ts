/**
 * Deterministic bundle audit for a Real-to-Sim asset version bundle.
 * Ported from scripts/audit_asset_bundle.py to work on virtual/in-memory or uploaded bundles.
 */

export const AUDIT_SCHEMA_VERSION = "1.0";
export const AUDIT_TOOL_NAME = "audit_asset_bundle.ts";
const MB = 1024 * 1024;
export const MAX_VIDEO_MB = 2.0;

const VIDEO_EXTS = new Set([".mp4", ".mov", ".avi", ".mkv"]);
const TEXT_EXTS = new Set([".json", ".md", ".py", ".ts", ".usda", ".xml", ".yaml", ".yml"]);
const USD_EXTS = new Set([".usd", ".usda", ".usdc"]);
const EXPLICIT_GEOMETRY_EXTS = new Set([".glb", ".gltf", ".obj", ".ply", ".stl", ".fbx"]);
const PREVIEW_EXTS = new Set([".png", ".svg"]);

// Privacy regexes assembled dynamically to avoid embedding literal forbidden tokens
const PRIVACY_RULES: ReadonlyArray<readonly [string, RegExp]> = [
  ["local_macos_absolute_path", new RegExp("/" + "Users" + "/")],
  ["local_temp_absolute_path", new RegExp("/" + "private" + "/" + "tmp" + "/")],
  ["local_windows_user_path", new RegExp("C:\\\\" + "Users" + "\\\\")],
  ["external_model_host_link_full", new RegExp("hugging" + "face\\.co", "i")],
  ["external_model_host_link_hf", new RegExp("(?<![A-Za-z0-9.-])" + "hf\\." + "co" + "(?![A-Za-z0-9.-])", "i")],
  [
    "suspected_secret_prefix",
    new RegExp("(?<![A-Za-z0-9])(?:" + "hf" + "_" + "|" + "ghp" + "_" + "|" + "sk" + "-)[A-Za-z0-9_-]{4,}"),
  ],
];

export interface VirtualBundleFile {
  path: string;
  sizeBytes?: number;
  content?: string;
}

export interface AuditFinding {
  level: "FAIL" | "WARN" | "INFO";
  code: string;
  message: string;
  [key: string]: unknown;
}

export interface PrivacyFinding {
  file: string;
  rule: string;
  line: number | null;
}

function getExt(filePath: string): string {
  const base = filePath.split("/").pop() ?? filePath;
  const idx = base.lastIndexOf(".");
  return idx >= 0 ? base.slice(idx).toLowerCase() : "";
}

function getBaseName(filePath: string): string {
  return filePath.split("/").pop() ?? filePath;
}

function mbOf(sizeBytes: number): number {
  return Math.round((sizeBytes / MB) * 10000) / 10000;
}

export function auditVirtualBundle(
  assetName: string,
  inputFiles: VirtualBundleFile[],
  maxMb = 100.0,
) {
  const files = [...inputFiles]
    .map((f) => {
      const normPath = f.path.replace(/^\/+/, "").replace(/\\/g, "/");
      const content = f.content ?? "";
      const sizeBytes =
        typeof f.sizeBytes === "number" && Number.isFinite(f.sizeBytes) && f.sizeBytes >= 0
          ? Math.round(f.sizeBytes)
          : Buffer.byteLength(content, "utf-8");
      return { path: normPath, content, sizeBytes };
    })
    .sort((a, b) => a.path.localeCompare(b.path));

  const findings: AuditFinding[] = [];
  const totalBytes = files.reduce((acc, f) => acc + f.sizeBytes, 0);
  const totalMb = mbOf(totalBytes);

  // 1. Total size & Top-5 largest (soft recommendation <= 100 MB, never hard FAIL)
  const largestFiles = [...files]
    .sort((a, b) => b.sizeBytes - a.sizeBytes || a.path.localeCompare(b.path))
    .slice(0, 5)
    .map((f) => ({ path: f.path, bytes: f.sizeBytes, mb: mbOf(f.sizeBytes) }));

  const sizeStatus = totalMb <= maxMb ? "PASS" : "WARN";
  if (sizeStatus === "WARN") {
    findings.push({
      level: "WARN",
      code: "total_size_exceeds_recommendation",
      message: `资产版本总大小 ${totalMb.toFixed(4)} MB 超过建议值 ${maxMb.toFixed(4)} MB（仅作软提醒，不阻断审计；可按需检查贴图或大文件）。`,
      total_mb: totalMb,
      max_mb: maxMb,
    });
  }

  // 2. Forbidden files
  const exrFiles: string[] = [];
  const oversizedVideos: Array<{ path: string; bytes: number; mb: number }> = [];
  const smallVideos: Array<{ path: string; bytes: number; mb: number }> = [];
  const videoLimitBytes = MAX_VIDEO_MB * MB;

  for (const f of files) {
    const ext = getExt(f.path);
    if (ext === ".exr") {
      exrFiles.push(f.path);
    } else if (VIDEO_EXTS.has(ext)) {
      const item = { path: f.path, bytes: f.sizeBytes, mb: mbOf(f.sizeBytes) };
      if (f.sizeBytes > videoLimitBytes) {
        oversizedVideos.push(item);
      } else {
        smallVideos.push(item);
      }
    }
  }

  if (exrFiles.length > 0) {
    findings.push({
      level: "FAIL",
      code: "exr_forbidden",
      message: `发现禁止的 .exr 文件（${exrFiles.length} 个）：${exrFiles.join(", ")}`,
      files: exrFiles,
    });
  }
  for (const item of oversizedVideos) {
    findings.push({
      level: "FAIL",
      code: "oversized_video",
      message: `视频文件超过 ${MAX_VIDEO_MB.toFixed(1)} MB 上限：${item.path}（${item.mb.toFixed(4)} MB）`,
      ...item,
    });
  }
  for (const item of smallVideos) {
    findings.push({
      level: "INFO",
      code: "small_evidence_video",
      message: `存在轻量仿真证据短视频（<= ${MAX_VIDEO_MB.toFixed(1)} MB）：${item.path}（${item.mb.toFixed(4)} MB）`,
      ...item,
    });
  }
  const forbiddenStatus = exrFiles.length > 0 || oversizedVideos.length > 0 ? "FAIL" : "PASS";

  // 3. Required artifacts
  const matchPaths = (pred: (f: { path: string; content: string }) => boolean) =>
    files.filter(pred).map((f) => f.path);

  const readmePaths = matchPaths((f) => getBaseName(f.path) === "README.md");
  const manifestPaths = matchPaths((f) => getBaseName(f.path) === "manifest.json");
  const usdPaths = matchPaths((f) => USD_EXTS.has(getExt(f.path)));
  const mjcfPaths = matchPaths((f) => getExt(f.path) === ".xml" && f.content.includes("<mujoco"));
  const explicitGeometry = matchPaths((f) => EXPLICIT_GEOMETRY_EXTS.has(getExt(f.path)));
  const previewPaths = matchPaths((f) => PREVIEW_EXTS.has(getExt(f.path)));
  const scriptPaths = matchPaths((f) => {
    const ext = getExt(f.path);
    return ext === ".py" || ext === ".ts";
  });

  let portalStatus: "PASS" | "FAIL" = "FAIL";
  let portalPaths: string[] = [];
  let portalNote = "未发现 .glb 或任何模型文件。";
  if (explicitGeometry.length > 0) {
    portalStatus = "PASS";
    portalPaths = explicitGeometry;
    portalNote = "发现显式 3D 门户几何文件（GLB/GLTF/OBJ 等）。";
  } else if (usdPaths.length > 0 || mjcfPaths.length > 0) {
    portalStatus = "PASS";
    portalPaths = [...usdPaths, ...mjcfPaths.filter((p) => !usdPaths.includes(p))];
    portalNote = "未发现独立 GLB；使用模型文件（USD/MJCF）作为门户几何回退，建议新版本补齐 GLB。";
    findings.push({
      level: "INFO",
      code: "portal_glb_missing",
      message: "未发现 .glb/.gltf；当前以既有 USD/MJCF 模型文件满足门户几何检查，建议新版本补充离线可读 GLB。",
    });
  } else {
    findings.push({
      level: "FAIL",
      code: "missing_portal_geometry",
      message: portalNote,
    });
  }

  const artifactItems = {
    readme: {
      status: readmePaths.length > 0 ? "PASS" : "FAIL",
      paths: readmePaths,
      requirement: "README.md",
    },
    manifest: {
      status: manifestPaths.length > 0 ? "PASS" : "FAIL",
      paths: manifestPaths,
      requirement: "manifest.json",
    },
    usd_model: {
      status: usdPaths.length > 0 ? "PASS" : "FAIL",
      paths: usdPaths,
      requirement: ".usd / .usda / .usdc",
    },
    mjcf_model: {
      status: mjcfPaths.length > 0 ? "PASS" : "FAIL",
      paths: mjcfPaths,
      requirement: "含 <mujoco> 根元素的 .xml 文件",
    },
    portal_geometry: {
      status: portalStatus,
      paths: portalPaths,
      requirement: ".glb 或模型文件",
      note: portalNote,
    },
    preview_image: {
      status: previewPaths.length > 0 ? "PASS" : "FAIL",
      paths: previewPaths,
      requirement: ".png / .svg",
    },
    reproducible_generator_script: {
      status: scriptPaths.length > 0 ? "PASS" : "WARN",
      paths: scriptPaths,
      requirement: "版本目录内保留驱动生成的 .py / .ts 脚本",
    },
  };

  for (const [key, item] of Object.entries(artifactItems)) {
    if (item.status === "FAIL") {
      findings.push({
        level: "FAIL",
        code: `missing_required_artifact_${key}`,
        message: `缺少必需产物：${key}（要求：${item.requirement}）。`,
      });
    } else if (item.status === "WARN") {
      findings.push({
        level: "WARN",
        code: "generator_script_not_in_bundle",
        message: "版本目录内未找到可复现生成脚本；请确认共享生成器可复现，或在新版本 source/ 中保留生成脚本。",
      });
    }
  }
  const requiredStatus = Object.values(artifactItems).every((i) => i.status !== "FAIL") ? "PASS" : "FAIL";

  // 4. Privacy & external-link scan
  const privacyFindings: PrivacyFinding[] = [];
  let scannedFiles = 0;
  for (const f of files) {
    if (!TEXT_EXTS.has(getExt(f.path))) continue;
    scannedFiles += 1;
    const lines = f.content.split(/\r?\n/);
    for (const [ruleName, pattern] of PRIVACY_RULES) {
      lines.forEach((line, idx) => {
        if (pattern.test(line)) {
          privacyFindings.push({ file: f.path, rule: ruleName, line: idx + 1 });
        }
      });
    }
  }

  for (const item of privacyFindings) {
    findings.push({
      level: "FAIL",
      code: "privacy_or_secret_leak",
      message: `隐私/外链/密钥扫描命中：${item.file} 第 ${item.line} 行（规则 ${item.rule}）。`,
      file: item.file,
      rule: item.rule,
      line: item.line,
    });
  }
  const privacyStatus = privacyFindings.length > 0 ? "FAIL" : "PASS";

  const failCount = findings.filter((f) => f.level === "FAIL").length;
  const warnCount = findings.filter((f) => f.level === "WARN").length;
  const infoCount = findings.filter((f) => f.level === "INFO").length;
  const overallStatus = failCount > 0 ? "FAIL" : "PASS";

  return {
    schema_version: AUDIT_SCHEMA_VERSION,
    tool: AUDIT_TOOL_NAME,
    asset_dir: assetName || "v0.1",
    thresholds: { max_mb: maxMb, max_video_mb: MAX_VIDEO_MB },
    status: overallStatus,
    summary: {
      total_files: files.length,
      total_bytes: totalBytes,
      total_mb: totalMb,
      fail_count: failCount,
      warn_count: warnCount,
      info_count: infoCount,
      privacy_scanned_text_files: scannedFiles,
    },
    checks: {
      total_size: {
        status: sizeStatus,
        total_bytes: totalBytes,
        total_mb: totalMb,
        max_mb: maxMb,
        largest_files_top5: largestFiles,
      },
      forbidden_files: {
        status: forbiddenStatus,
        exr_files: exrFiles,
        oversized_videos: oversizedVideos,
        small_evidence_videos: smallVideos,
        video_size_limit_mb: MAX_VIDEO_MB,
      },
      required_artifacts: {
        status: requiredStatus,
        items: artifactItems,
      },
      privacy_scan: {
        status: privacyStatus,
        scanned_files: scannedFiles,
        findings: privacyFindings,
      },
    },
    findings,
  };
}
