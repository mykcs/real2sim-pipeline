import { useEffect, useState, type ChangeEvent } from "react";
import { CheckCircle2, FilePlus2, FolderSearch, Trash2, Upload, XCircle, AlertTriangle, Info } from "lucide-react";
import type { AuditFileItem, AuditReportResponse } from "../types.ts";

interface AuditPanelProps {
  incomingBundle?: { assetName: string; files: AuditFileItem[] } | null;
}

const ARTIFACT_LABELS: Record<string, string> = {
  readme: "说明文档（README.md）",
  manifest: "清单文件（manifest.json）",
  usd_model: "OpenUSD 模型",
  mjcf_model: "MuJoCo MJCF 模型",
  portal_geometry: "3D 门户几何（GLB / 模型）",
  preview_image: "预览渲染图（PNG / SVG）",
  reproducible_generator_script: "可复现生成脚本（.py / .ts）",
};

const CLEAN_BUNDLE: AuditFileItem[] = [
  { id: "1", path: "README.md", content: "# cardboard-box-001 v0.2\n\n实测物流瓦楞纸箱资产。\n" },
  { id: "2", path: "manifest.json", content: '{"asset_id":"cardboard-box-001","version":"v0.2"}\n' },
  { id: "3", path: "source/spec.json", content: '{"schema_version":"1.0","asset_id":"cardboard-box-001"}\n' },
  { id: "4", path: "source/build_box.py", content: "# 可复现参数化生成脚本\n" },
  { id: "5", path: "models/usd/cardboard_box.usda", content: '#usda 1.0\ndef Xform "CardboardBox" {}\n' },
  { id: "6", path: "models/mujoco/cardboard_box.xml", content: '<mujoco model="cardboard_box"><worldbody/></mujoco>\n' },
  { id: "7", path: "models/glb/cardboard_box.glb", content: "", sizeBytes: 18420 },
  { id: "8", path: "previews/front.png", content: "", sizeBytes: 64200 },
];

function buildLeakyBundle(): AuditFileItem[] {
  const macPath = "/" + "Users" + "/engineer/Desktop/raw_capture.mp4";
  const fakeTok = "ghp" + "_ExampleLeakyToken1234";
  return [
    ...CLEAN_BUNDLE,
    { id: "9", path: "textures/studio_env.exr", content: "", sizeBytes: 14_200_000 },
    { id: "10", path: "evidence/raw_video.mp4", content: "", sizeBytes: 3_400_000 },
    {
      id: "11",
      path: "source/notes.md",
      content: `本机采集路径：${macPath}\n上传令牌：${fakeTok}\n`,
    },
  ];
}

export function AuditPanel({ incomingBundle }: AuditPanelProps) {
  const [assetName, setAssetName] = useState("cardboard-box-001-v0.2");
  const [maxMb, setMaxMb] = useState(100.0);
  const [files, setFiles] = useState<AuditFileItem[]>(CLEAN_BUNDLE);
  const [report, setReport] = useState<AuditReportResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [newPath, setNewPath] = useState("");
  const [newContent, setNewContent] = useState("");

  useEffect(() => {
    if (incomingBundle) {
      setAssetName(incomingBundle.assetName);
      setFiles(incomingBundle.files);
      void runAudit(incomingBundle.assetName, incomingBundle.files, maxMb);
    } else if (!report) {
      void runAudit(assetName, files, maxMb);
    }
  }, [incomingBundle]);

  async function runAudit(name = assetName, list = files, limit = maxMb) {
    setLoading(true);
    try {
      const res = await fetch("/api/audit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          assetName: name,
          maxMb: limit,
          files: list.map((f) => ({ path: f.path, content: f.content, sizeBytes: f.sizeBytes })),
        }),
      });
      const data = (await res.json()) as AuditReportResponse;
      if (res.ok) setReport(data);
    } finally {
      setLoading(false);
    }
  }

  function loadPreset(kind: "clean" | "leaky") {
    const next = kind === "clean" ? CLEAN_BUNDLE : buildLeakyBundle();
    const nextName = kind === "clean" ? "cardboard-box-001-v0.2" : "leaky-draft-v0.1";
    setAssetName(nextName);
    setFiles(next);
    void runAudit(nextName, next, maxMb);
  }

  function addFile() {
    if (!newPath.trim()) return;
    const item: AuditFileItem = {
      id: String(Date.now()),
      path: newPath.trim(),
      content: newContent,
    };
    const next = [...files, item];
    setFiles(next);
    setNewPath("");
    setNewContent("");
    void runAudit(assetName, next, maxMb);
  }

  function removeFile(id: string) {
    const next = files.filter((f) => f.id !== id);
    setFiles(next);
    void runAudit(assetName, next, maxMb);
  }

  async function handleFileUpload(e: ChangeEvent<HTMLInputElement>) {
    const selected = e.target.files;
    if (!selected || selected.length === 0) return;
    const added: AuditFileItem[] = [];
    for (const file of Array.from(selected)) {
      const rel = (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name;
      const isText = /\.(json|md|py|ts|usda|xml|yaml|yml|txt)$/i.test(rel);
      const content = isText ? await file.text() : "";
      added.push({
        id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
        path: rel,
        content,
        sizeBytes: file.size,
      });
    }
    const next = [...files, ...added];
    setFiles(next);
    e.target.value = "";
    void runAudit(assetName, next, maxMb);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            确定性资产包合规审计（Bundle Audit）
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            如实汇报单版本总大小与 Top-5 最大文件（建议 &le; 100 MB，仅作软提醒），禁止 <code className="font-mono text-xs">.exr</code> 与超过 2 MB 的原始视频、核验必需多引擎产物，并扫描个人绝对路径、外链与敏感令牌泄露。
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 rounded-lg bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => loadPreset("clean")}
              className="rounded-md px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-white hover:text-slate-900 whitespace-nowrap"
            >
              合规资产包
            </button>
            <button
              type="button"
              onClick={() => loadPreset("leaky")}
              className="rounded-md px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-white hover:text-slate-900 whitespace-nowrap"
            >
              EXR + 隐私泄露测试
            </button>
          </div>

          <button
            type="button"
            onClick={() => void runAudit()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 whitespace-nowrap disabled:opacity-50"
          >
            <FolderSearch className="h-3.5 w-3.5" />
            {loading ? "审计中..." : "运行资产包审计"}
          </button>
        </div>
      </div>

      {/* 审计摘要栏 */}
      {report && (
        <div
          className={`flex flex-wrap items-center justify-between gap-4 rounded-lg border px-4 py-3.5 ${
            report.status === "PASS"
              ? "border-emerald-200 bg-emerald-50/70 text-emerald-900"
              : "border-red-200 bg-red-50/70 text-red-900"
          }`}
        >
          <div className="flex items-center gap-2.5 text-sm font-semibold">
            {report.status === "PASS" ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            ) : (
              <XCircle className="h-4 w-4 text-red-600" />
            )}
            <span>资产包审计判定：{report.status}</span>
          </div>

          <div className="flex flex-wrap items-center gap-4 text-xs text-slate-700 tabular-nums">
            <span>文件数：{report.summary.total_files}</span>
            <span aria-hidden="true">·</span>
            <span>
              总大小：{report.summary.total_mb.toFixed(4)} / {report.thresholds.max_mb} MB
            </span>
            <span aria-hidden="true">·</span>
            <span>失败项：{report.summary.fail_count}</span>
            <span aria-hidden="true">·</span>
            <span>警告项：{report.summary.warn_count}</span>
            <span aria-hidden="true">·</span>
            <span>已扫文本：{report.summary.privacy_scanned_text_files} 个</span>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* 左侧：虚拟资产包文件清单 */}
        <div className="space-y-4 lg:col-span-6">
          <div className="rounded-lg border border-slate-200 bg-white">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
              <div className="flex items-center gap-3">
                <span className="text-xs font-semibold text-slate-900">资产包文件清单（{files.length}）</span>
                <label className="flex items-center gap-1.5 text-xs text-slate-600">
                  <span>推荐体积 (MB)：</span>
                  <input
                    type="number"
                    step="10"
                    min="1"
                    max="1000"
                    value={maxMb}
                    onChange={(e) => setMaxMb(Number(e.target.value) || 100)}
                    className="w-16 rounded border border-slate-200 px-2 py-0.5 font-mono text-xs tabular-nums"
                  />
                </label>
              </div>

              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50">
                <Upload className="h-3.5 w-3.5" />
                <span>导入本地文件</span>
                <input type="file" multiple onChange={(e) => void handleFileUpload(e)} className="hidden" />
              </label>
            </div>

            <div className="max-h-[300px] divide-y divide-slate-100 overflow-y-auto">
              {files.map((f) => {
                const sz = f.sizeBytes ?? new TextEncoder().encode(f.content).length;
                return (
                  <div key={f.id} className="flex items-center justify-between gap-3 px-4 py-2 text-xs hover:bg-slate-50">
                    <span className="truncate font-mono text-slate-800">{f.path}</span>
                    <div className="flex items-center gap-3 shrink-0">
                      <span className="font-mono text-slate-500 tabular-nums">
                        {sz >= 1024 * 1024 ? `${(sz / 1024 / 1024).toFixed(2)} MB` : `${(sz / 1024).toFixed(1)} KB`}
                      </span>
                      <button
                        type="button"
                        onClick={() => removeFile(f.id)}
                        aria-label={`移除 ${f.path}`}
                        className="text-slate-400 hover:text-red-600"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="border-t border-slate-200 bg-slate-50/70 p-3 space-y-2">
              <div className="flex gap-2">
                <input
                  type="text"
                  placeholder="相对路径（例如 source/notes.md）"
                  value={newPath}
                  onChange={(e) => setNewPath(e.target.value)}
                  className="flex-1 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-xs focus:border-slate-900 focus:outline-none"
                />
                <button
                  type="button"
                  onClick={addFile}
                  className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 whitespace-nowrap"
                >
                  <FilePlus2 className="h-3.5 w-3.5" />
                  添加文件
                </button>
              </div>
              <textarea
                placeholder="可选文本内容（将自动参与隐私与 MJCF 规则扫描）"
                value={newContent}
                onChange={(e) => setNewContent(e.target.value)}
                rows={2}
                className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-xs focus:border-slate-900 focus:outline-none"
              />
            </div>
          </div>
        </div>

        {/* 右侧：必需产物与审计发现 */}
        <div className="space-y-4 lg:col-span-6">
          {report && (
            <>
              <div className="rounded-lg border border-slate-200 bg-white">
                <div className="border-b border-slate-200 px-4 py-3 text-xs font-semibold text-slate-900">
                  必需产物核验矩阵
                </div>
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                    <tr>
                      <th className="px-4 py-2 font-medium">产物项</th>
                      <th className="px-4 py-2 font-medium">状态</th>
                      <th className="px-4 py-2 font-medium">匹配路径</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {Object.entries(report.checks.required_artifacts.items).map(([key, item]) => (
                      <tr key={key}>
                        <td className="px-4 py-2 text-slate-800">{ARTIFACT_LABELS[key] ?? key}</td>
                        <td className="px-4 py-2 font-mono font-semibold">
                          <span
                            className={
                              item.status === "PASS"
                                ? "text-emerald-700"
                                : item.status === "WARN"
                                  ? "text-amber-700"
                                  : "text-red-700"
                            }
                          >
                            {item.status}
                          </span>
                        </td>
                        <td className="px-4 py-2 font-mono text-slate-600">
                          {item.paths.length > 0 ? item.paths.join(", ") : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="rounded-lg border border-slate-200 bg-white">
                <div className="border-b border-slate-200 px-4 py-3 text-xs font-semibold text-slate-900">
                  审计发现与隐私扫描（{report.findings.length}）
                </div>
                <div className="divide-y divide-slate-100 p-4">
                  {report.findings.length === 0 ? (
                    <p className="text-xs text-emerald-700">
                      四项门禁全部通过，未发现体积超标、违禁文件、产物缺失或隐私泄露问题。
                    </p>
                  ) : (
                    report.findings.map((f, i) => (
                      <div key={i} className="flex items-start gap-2.5 py-2 text-xs">
                        {f.level === "FAIL" ? (
                          <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-600" />
                        ) : f.level === "WARN" ? (
                          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                        ) : (
                          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
                        )}
                        <div>
                          <span className="font-mono font-semibold text-slate-900">[{f.level}] {f.code}</span>
                          <p className="mt-0.5 text-slate-700">{f.message}</p>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
