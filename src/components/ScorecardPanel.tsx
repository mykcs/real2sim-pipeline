import { useEffect, useState } from "react";
import { CheckCircle2, Copy, Download, FileCheck2, AlertTriangle, XCircle } from "lucide-react";
import type { ScorecardValidateResponse } from "../types.ts";

interface ScorecardPanelProps {
  templateScorecard: Record<string, unknown> | null;
  initialResult?: ScorecardValidateResponse | null;
  externalScorecardJson?: string | null;
}

function buildRollCageSample(base: Record<string, unknown>): Record<string, unknown> {
  const sc = structuredClone(base);
  const asset = sc.asset as Record<string, unknown>;
  asset.asset_id = "roll-cage-001";
  asset.label = "物流笼车";
  asset.version = "v0.4";
  asset.creation_mode = "field_measured";
  asset.creation_mode_note = "基于实测卷尺数据锁定外廓深度 1.00 m，对照旧版视频盲推 0.65 m 偏差。";
  asset.bundle_size_mb = 1.42;
  sc.delta_ledger = [
    {
      item: "笼车深度（外廓）",
      metric: "overall_depth_m",
      unit: "m",
      baseline_label: "旧版视频盲推估算",
      baseline_value: 0.65,
      reference_label: "采集实测锁定",
      reference_value: 1.0,
      note: "已同步修正侧网长度与脚轮 Y 间距。",
    },
  ];
  const pg = sc.physics_gate as Record<string, unknown>;
  pg.mujoco_version = "3.2.7";
  pg.overall_status = "PASS";
  pg.tests = [
    { test_id: "T1_rest_3s", status: "PASS", summary: "空载 3 s 稳态漂移 0.0002 m", metrics: { max_free_body_drift_m: 0.0002 } },
    { test_id: "T2_top_load_stability", status: "PASS", summary: "2.2 kg 顶载稳定，Z 抖动 0.0001 m", metrics: { xy_drift_m: 0.0003, z_jitter_m: 0.0001 } },
  ];
  return sc;
}

function buildDualPassSample(base: Record<string, unknown>): Record<string, unknown> {
  const sc = buildRollCageSample(base);
  const asset = sc.asset as Record<string, unknown>;
  asset.asset_id = "mini-desk-001";
  asset.label = "电动升降工作台";
  asset.version = "v1.0";
  asset.version_tag = "stable";
  const methods = sc.methods as Array<Record<string, unknown>>;
  const isaacRow = methods.find((m) => m.key === "isaac_native_physx");
  if (isaacRow) {
    isaacRow.status = "adopted";
    isaacRow.note = "已在 GPU 服务器完成原生 Isaac Sim PhysX 静态 + 关节双体检（dt=0.002s, 1500 steps）。";
  }
  const pg = sc.physics_gate as Record<string, unknown>;
  pg.isaac_native_physx = "PASS";
  pg.isaac_evidence = "evidence/isaac_physx_selfcheck.json";
  return sc;
}

export function ScorecardPanel({ templateScorecard, initialResult, externalScorecardJson }: ScorecardPanelProps) {
  const [jsonText, setJsonText] = useState("");
  const [parseError, setParseError] = useState<string | null>(null);
  const [result, setResult] = useState<ScorecardValidateResponse | null>(initialResult ?? null);
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const [activePreset, setActivePreset] = useState<"template" | "roll_cage" | "dual_pass">("template");

  useEffect(() => {
    if (externalScorecardJson) {
      setJsonText(externalScorecardJson);
      void runValidation(externalScorecardJson);
      return;
    }
    if (templateScorecard && !jsonText) {
      const text = JSON.stringify(templateScorecard, null, 2);
      setJsonText(text);
      if (initialResult) {
        setResult(initialResult);
      } else {
        void runValidation(text);
      }
    }
  }, [templateScorecard, initialResult, externalScorecardJson]);

  async function runValidation(rawText: string) {
    setParseError(null);
    let parsed: unknown;
    try {
      parsed = JSON.parse(rawText);
    } catch (err) {
      setParseError(err instanceof Error ? err.message : "JSON 语法格式错误");
      setResult(null);
      return;
    }

    setLoading(true);
    try {
      const res = await fetch("/api/scorecard/validate-render", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scorecard: parsed }),
      });
      const data = (await res.json()) as ScorecardValidateResponse & { error?: string };
      if (!res.ok) {
        setParseError(data.error ?? "校验请求失败");
        setResult(null);
      } else {
        setResult(data);
      }
    } catch (err) {
      setParseError(err instanceof Error ? err.message : "网络请求异常");
    } finally {
      setLoading(false);
    }
  }

  function loadPreset(preset: "template" | "roll_cage" | "dual_pass") {
    if (!templateScorecard) return;
    setActivePreset(preset);
    const obj =
      preset === "template"
        ? templateScorecard
        : preset === "roll_cage"
          ? buildRollCageSample(templateScorecard)
          : buildDualPassSample(templateScorecard);
    const formatted = JSON.stringify(obj, null, 2);
    setJsonText(formatted);
    void runValidation(formatted);
  }

  function downloadMarkdown() {
    if (!result?.markdown) return;
    const blob = new Blob([result.markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "DELIVERY_CARD.md";
    a.click();
    URL.revokeObjectURL(url);
  }

  function copyMarkdown() {
    if (!result?.markdown) return;
    void navigator.clipboard.writeText(result.markdown);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Scorecard 校验与交付体检卡渲染
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            严格校验 <code className="font-mono text-xs text-slate-800">provenance_scorecard.json</code> 的 11 项方法透明披露、多源偏差账本公式与双引擎红线，并一键渲染 <code className="font-mono text-xs text-slate-800">DELIVERY_CARD.md</code>。
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 rounded-lg bg-slate-100 p-1">
            {(
              [
                ["template", "标准模板 (NOT_RUN)"],
                ["roll_cage", "物流笼车 (草稿)"],
                ["dual_pass", "双引擎全通关 (PASS)"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => loadPreset(key)}
                className={`rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors ${
                  activePreset === key
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => void runValidation(jsonText)}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white whitespace-nowrap transition-colors hover:bg-slate-800 disabled:opacity-50"
          >
            <FileCheck2 className="h-3.5 w-3.5" />
            {loading ? "校验中..." : "校验并渲染"}
          </button>
        </div>
      </div>

      {/* 状态栏 */}
      {result?.status && (
        <div
          className={`flex flex-wrap items-center justify-between gap-3 rounded-lg border px-4 py-3 text-sm ${
            !result.valid
              ? "border-red-200 bg-red-50/70 text-red-900"
              : result.status.tier === "pass"
                ? "border-emerald-200 bg-emerald-50/70 text-emerald-900"
                : result.status.tier === "draft"
                  ? "border-amber-200 bg-amber-50/70 text-amber-900"
                  : "border-slate-200 bg-white text-slate-800"
          }`}
        >
          <div className="flex items-center gap-2.5 font-medium">
            {!result.valid ? (
              <XCircle className="h-4 w-4 shrink-0 text-red-600" />
            ) : result.status.tier === "pass" ? (
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
            ) : (
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
            )}
            <span>
              {!result.valid
                ? `校验未通过（共 ${result.errors.length} 处错误）`
                : result.status.badge}
            </span>
          </div>
          <div className="flex items-center gap-3 text-xs text-slate-600 tabular-nums">
            <span>Schema v1.0</span>
            <span aria-hidden="true">·</span>
            <span>偏差条目：{result.computed_ledger.length}</span>
            <span aria-hidden="true">·</span>
            <span>超阈值（&gt;5%）：{result.computed_ledger.filter((d) => d.flagged).length}</span>
          </div>
        </div>
      )}

      {parseError && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800 font-mono">
          JSON 解析错误：{parseError}
        </div>
      )}

      {/* 左右分栏：JSON 编辑 + 渲染输出 */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="flex flex-col rounded-lg border border-slate-200 bg-white">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
            <span className="text-xs font-semibold text-slate-900">provenance_scorecard.json（可编辑）</span>
            <span className="text-xs text-slate-500 tabular-nums">{jsonText.split("\n").length} 行</span>
          </div>
          <textarea
            value={jsonText}
            onChange={(e) => setJsonText(e.target.value)}
            spellCheck={false}
            aria-label="provenance_scorecard.json 编辑器"
            className="min-h-[540px] w-full flex-1 resize-y bg-white p-4 font-mono text-xs leading-relaxed text-slate-800 focus:outline-none"
          />
        </div>

        <div className="flex flex-col rounded-lg border border-slate-200 bg-white">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
            <span className="text-xs font-semibold text-slate-900">
              {result && !result.valid ? "校验错误详情" : "DELIVERY_CARD.md 渲染结果"}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={copyMarkdown}
                disabled={!result?.markdown}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                <Copy className="h-3.5 w-3.5" />
                {copied ? "已复制" : "复制"}
              </button>
              <button
                type="button"
                onClick={downloadMarkdown}
                disabled={!result?.markdown}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                <Download className="h-3.5 w-3.5" />
                下载 .md
              </button>
            </div>
          </div>

          {result && !result.valid ? (
            <div className="divide-y divide-red-100 p-4">
              {result.errors.map((err, i) => (
                <div key={i} className="flex items-start gap-2.5 py-2.5 text-xs text-red-800">
                  <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-600" />
                  <span className="font-mono leading-relaxed">{err}</span>
                </div>
              ))}
            </div>
          ) : (
            <div className="flex-1 overflow-auto p-4">
              {result?.computed_ledger && result.computed_ledger.length > 0 && (
                <div className="mb-4 overflow-x-auto rounded-md border border-slate-200">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 text-slate-600">
                      <tr>
                        <th className="px-3 py-2 font-medium">对照项</th>
                        <th className="px-3 py-2 font-medium text-right">基准估算</th>
                        <th className="px-3 py-2 font-medium text-right">实测 / 参考</th>
                        <th className="px-3 py-2 font-medium text-right">偏差</th>
                        <th className="px-3 py-2 font-medium">阈值判定</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 tabular-nums">
                      {result.computed_ledger.map((row, idx) => (
                        <tr key={idx}>
                          <td className="px-3 py-2 font-medium text-slate-900">{row.item}</td>
                          <td className="px-3 py-2 text-right font-mono text-slate-600">
                            {row.baseline_value} {row.unit}
                          </td>
                          <td className="px-3 py-2 text-right font-mono text-slate-600">
                            {row.reference_value} {row.unit}
                          </td>
                          <td
                            className={`px-3 py-2 text-right font-mono font-semibold ${
                              row.flagged ? "text-amber-700" : "text-emerald-700"
                            }`}
                          >
                            {row.delta_pct >= 0 ? "+" : ""}
                            {row.delta_pct.toFixed(1)}%
                          </td>
                          <td className="px-3 py-2 text-slate-700">
                            {row.flagged ? `需复核（> ±${row.threshold_pct}%）` : `合格（<= ±${row.threshold_pct}%）`}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <pre className="whitespace-pre-wrap font-mono text-xs leading-relaxed text-slate-800">
                {result?.markdown || "点击「校验并渲染」即可生成中文 DELIVERY_CARD.md。"}
              </pre>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
