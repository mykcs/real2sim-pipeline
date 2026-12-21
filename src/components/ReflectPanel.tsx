import { useEffect, useState } from "react";
import { ArrowRight, GitCompareArrows, Shield } from "lucide-react";
import type { ReflectResponse } from "../types.ts";

interface ReflectPanelProps {
  templateScorecard: Record<string, unknown> | null;
  onApplyScorecard: (scorecardJson: string) => void;
}

const DEFAULT_BLIND_SPEC = JSON.stringify(
  {
    dimensions: {
      overall: {
        length_x_m: { value: 1.15, source: "estimated" },
        depth_y_m: { value: 0.65, source: "estimated" },
        height_z_m: { value: 0.80, source: "estimated" },
      },
    },
  },
  null,
  2,
);

const DEFAULT_MEASURED_SPEC = JSON.stringify(
  {
    dimensions: {
      overall: {
        length_x_m: { value: 1.20, source: "measured" },
        depth_y_m: { value: 0.60, source: "measured" },
        height_z_m: { value: 0.88, source: "measured" },
      },
    },
  },
  null,
  2,
);

const DEFAULT_ISAAC_STATIC = JSON.stringify(
  {
    asset_id: "mini-desk-001",
    version: "v1.0",
    status: "PASS",
    hostname: "gpu-cluster-node-04",
    cuda_uuid: "GPU-9182-SECRET-UUID",
    stage_path: "/home/researcher/sim/mini_desk.usda",
    work_dir: "/private/tmp/r2s_run_42",
    top_load_sag_mm: 0.18,
  },
  null,
  2,
);

const DEFAULT_ISAAC_ARTICULATED = JSON.stringify(
  {
    asset_id: "mini-desk-001",
    version: "v1.0",
    status: "PASS",
    active_gpu_setting: "CUDA:0",
    runtime: { isaac_sim: "4.5.0", dt_s: 0.002, steps: 1500, data_root: "/data1/assets/mini_desk" },
    prim_checked: "/World/MiniDesk/Collisions/col_top",
    joint_drift_mm: 0.12,
  },
  null,
  2,
);

const BOX_BLIND_SPEC = JSON.stringify(
  {
    asset_mode: "dynamic_prop",
    dimensions: {
      overall: {
        length_x_m: { value: 0.55, source: "estimated" },
        depth_y_m: { value: 0.36, source: "estimated" },
        height_z_m: { value: 0.32, source: "estimated" },
      },
    },
  },
  null,
  2,
);

const BOX_MEASURED_SPEC = JSON.stringify(
  {
    asset_mode: "dynamic_prop",
    dimensions: {
      overall: {
        length_x_m: { value: 0.60, source: "measured" },
        depth_y_m: { value: 0.40, source: "measured" },
        height_z_m: { value: 0.35, source: "measured" },
      },
    },
  },
  null,
  2,
);

export function ReflectPanel({ templateScorecard, onApplyScorecard }: ReflectPanelProps) {
  const [subMode, setSubMode] = useState<"reflect" | "isaac">("reflect");

  // 盲推反思状态
  const [oldSpecText, setOldSpecText] = useState(DEFAULT_BLIND_SPEC);
  const [newSpecText, setNewSpecText] = useState(DEFAULT_MEASURED_SPEC);
  const [snapshotNotice, setSnapshotNotice] = useState<string | null>(null);
  const [reflectResult, setReflectResult] = useState<ReflectResponse | null>(null);
  const [reflectErr, setReflectErr] = useState<string | null>(null);

  // Isaac 证据脱敏状态
  const [staticRaw, setStaticRaw] = useState(DEFAULT_ISAAC_STATIC);
  const [artRaw, setArtRaw] = useState(DEFAULT_ISAAC_ARTICULATED);
  const [sanitizedOut, setSanitizedOut] = useState<Record<string, unknown> | null>(null);
  const [isaacErr, setIsaacErr] = useState<string | null>(null);

  useEffect(() => {
    void runReflectAction();
    void runSanitizeAction();
  }, [templateScorecard]);

  function freezeBlindSnapshot() {
    setOldSpecText(newSpecText);
    setSnapshotNotice("已将当前 spec.json 冻结为不可变盲猜基线 spec_blind.json（对应 workflow_tools.py snapshot-blind）");
    window.setTimeout(() => setSnapshotNotice(null), 3000);
  }

  function loadSample(kind: "desk" | "box") {
    const oldTxt = kind === "box" ? BOX_BLIND_SPEC : DEFAULT_BLIND_SPEC;
    const newTxt = kind === "box" ? BOX_MEASURED_SPEC : DEFAULT_MEASURED_SPEC;
    setOldSpecText(oldTxt);
    setNewSpecText(newTxt);
    setSnapshotNotice(null);
    void runReflectAction(oldTxt, newTxt);
  }

  async function runReflectAction(oldRaw = oldSpecText, newRaw = newSpecText) {
    setReflectErr(null);
    let oldObj: unknown;
    let newObj: unknown;
    try {
      oldObj = JSON.parse(oldRaw);
      newObj = JSON.parse(newRaw);
    } catch (err) {
      setReflectErr(err instanceof Error ? err.message : "JSON 语法格式错误");
      return;
    }

    try {
      const res = await fetch("/api/reflect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ oldSpec: oldObj, newSpec: newObj, scorecard: templateScorecard }),
      });
      const data = (await res.json()) as ReflectResponse & { error?: string };
      if (!res.ok) setReflectErr(data.error ?? "偏差核算失败");
      else setReflectResult(data);
    } catch (err) {
      setReflectErr(err instanceof Error ? err.message : "网络请求异常");
    }
  }

  async function runSanitizeAction() {
    setIsaacErr(null);
    let stObj: unknown;
    let arObj: unknown;
    try {
      stObj = JSON.parse(staticRaw);
      arObj = JSON.parse(artRaw);
    } catch (err) {
      setIsaacErr(err instanceof Error ? err.message : "JSON 语法格式错误");
      return;
    }

    try {
      const res = await fetch("/api/sanitize-isaac", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ staticEvidence: stObj, articulatedEvidence: arObj }),
      });
      const data = (await res.json()) as Record<string, unknown> & { error?: string };
      if (!res.ok) setIsaacErr(data.error ?? "脱敏处理失败");
      else setSanitizedOut(data);
    } catch (err) {
      setIsaacErr(err instanceof Error ? err.message : "网络请求异常");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            盲推 vs 实测反思与 Isaac 证据脱敏
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Track 1（<code className="font-mono text-xs">S1 → S2_REFLECT</code>）在落盘只读盲猜基线 <code className="font-mono text-xs">spec_blind.json</code> 后自动核算带符号偏差并输出联动修正清单；同时支持 GPU 服务器 Isaac Sim PhysX 证据隐私脱敏。
          </p>
        </div>

        <div className="flex items-center gap-1 rounded-lg bg-slate-100 p-1">
          <button
            type="button"
            onClick={() => setSubMode("reflect")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap ${
              subMode === "reflect" ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900"
            }`}
          >
            盲推 → 实测反思（Reflect）
          </button>
          <button
            type="button"
            onClick={() => setSubMode("isaac")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap ${
              subMode === "isaac" ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900"
            }`}
          >
            Isaac 证据脱敏（Sanitize）
          </button>
        </div>
      </div>

      {subMode === "reflect" ? (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2">
              <span className="font-medium text-slate-500">反思样例：</span>
              <button
                type="button"
                onClick={() => loadSample("desk")}
                className="rounded-md border border-slate-200 bg-white px-3 py-1 font-medium text-slate-700 hover:border-slate-300"
              >
                升降桌盲推反思
              </button>
              <button
                type="button"
                onClick={() => loadSample("box")}
                className="rounded-md border border-slate-200 bg-white px-3 py-1 font-medium text-slate-700 hover:border-slate-300"
              >
                框架布箱盲推反思
              </button>
            </div>
            {snapshotNotice && <span className="font-mono text-emerald-700">{snapshotNotice}</span>}
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="flex flex-col rounded-lg border border-slate-200 bg-white">
              <div className="border-b border-slate-200 px-4 py-2.5 text-xs font-semibold text-slate-900">
                1. 视频盲推只读基线（spec_blind.json）
              </div>
              <textarea
                value={oldSpecText}
                onChange={(e) => setOldSpecText(e.target.value)}
                spellCheck={false}
                className="min-h-[210px] w-full resize-y p-4 font-mono text-xs leading-relaxed text-slate-800 focus:outline-none"
              />
            </div>

            <div className="flex flex-col rounded-lg border border-slate-200 bg-white">
              <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2">
                <span className="text-xs font-semibold text-slate-900">2. 当前 / 实测规格（spec.json）</span>
                <button
                  type="button"
                  onClick={freezeBlindSnapshot}
                  className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100 whitespace-nowrap"
                >
                  冻结为 spec_blind.json 快照
                </button>
              </div>
              <textarea
                value={newSpecText}
                onChange={(e) => setNewSpecText(e.target.value)}
                spellCheck={false}
                className="min-h-[210px] w-full resize-y p-4 font-mono text-xs leading-relaxed text-slate-800 focus:outline-none"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            {reflectErr ? (
              <span className="text-xs font-mono text-red-700">{reflectErr}</span>
            ) : (
              <span className="text-xs text-slate-500">
                偏差公式：<code className="font-mono">(盲推值 - 实测值) / 实测值 × 100%</code> · 自动预警阈值：&plusmn;5.0%
              </span>
            )}
            <div className="flex items-center gap-2">
              {reflectResult?.updatedScorecard && (
                <button
                  type="button"
                  onClick={() => onApplyScorecard(JSON.stringify(reflectResult.updatedScorecard, null, 2))}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 whitespace-nowrap"
                >
                  写入 Scorecard 账本
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              )}
              <button
                type="button"
                onClick={() => void runReflectAction()}
                className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 whitespace-nowrap"
              >
                <GitCompareArrows className="h-3.5 w-3.5" />
                核算偏差与联动修正
              </button>
            </div>
          </div>

          {reflectResult && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <div className="rounded-lg border border-slate-200 bg-white lg:col-span-7">
                <div className="border-b border-slate-200 px-4 py-3 text-xs font-semibold text-slate-900">
                  带符号估计偏差账本（Delta Ledger）
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                      <tr>
                        <th className="px-4 py-2.5 font-medium">尺寸键名</th>
                        <th className="px-4 py-2.5 font-medium text-right">盲推值</th>
                        <th className="px-4 py-2.5 font-medium text-right">实测值</th>
                        <th className="px-4 py-2.5 font-medium text-right">偏差</th>
                        <th className="px-4 py-2.5 font-medium">复核判定</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 tabular-nums">
                      {reflectResult.comparisons.map((c) => (
                        <tr key={`${c.group}.${c.key}`}>
                          <td className="px-4 py-2.5 font-mono text-slate-900">{c.key}</td>
                          <td className="px-4 py-2.5 text-right font-mono text-slate-600">{c.blind.toFixed(4)}</td>
                          <td className="px-4 py-2.5 text-right font-mono text-slate-900">{c.actual.toFixed(4)}</td>
                          <td
                            className={`px-4 py-2.5 text-right font-mono font-semibold ${
                              c.flagged ? "text-amber-700" : "text-emerald-700"
                            }`}
                          >
                            {c.delta_pct >= 0 ? "+" : ""}
                            {c.delta_pct.toFixed(1)}%
                          </td>
                          <td className="px-4 py-2.5 text-slate-700">
                            {c.flagged ? "需联动复核（>5%）" : "误差在 ±5% 内"}
                          </td>
                        </tr>
                      ))}
                      {reflectResult.comparisons.length === 0 && (
                        <tr>
                          <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                            未在 dimensions.overall 或 dimensions.key_surfaces 中找到可比对的数值项。
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="rounded-lg border border-slate-200 bg-white lg:col-span-5">
                <div className="border-b border-slate-200 px-4 py-3 text-xs font-semibold text-slate-900">
                  联动修正检查清单（Cascade Hints）
                </div>
                <div className="space-y-2.5 p-4 text-xs leading-relaxed text-slate-700">
                  {reflectResult.cascades.length > 0 ? (
                    reflectResult.cascades.map((hint, idx) => (
                      <div key={idx} className="rounded-md bg-slate-50 px-3 py-2 font-mono text-slate-800">
                        {hint}
                      </div>
                    ))
                  ) : (
                    <p className="text-slate-500">当前参数变化未触发联动耦合修正项。</p>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="flex flex-col rounded-lg border border-slate-200 bg-white">
              <div className="border-b border-slate-200 px-4 py-2.5 text-xs font-semibold text-slate-900">
                GPU 静态体检原始证据 JSON（Static）
              </div>
              <textarea
                value={staticRaw}
                onChange={(e) => setStaticRaw(e.target.value)}
                spellCheck={false}
                className="min-h-[210px] w-full resize-y p-4 font-mono text-xs leading-relaxed text-slate-800 focus:outline-none"
              />
            </div>

            <div className="flex flex-col rounded-lg border border-slate-200 bg-white">
              <div className="border-b border-slate-200 px-4 py-2.5 text-xs font-semibold text-slate-900">
                GPU 关节体检原始证据 JSON（Articulated）
              </div>
              <textarea
                value={artRaw}
                onChange={(e) => setArtRaw(e.target.value)}
                spellCheck={false}
                className="min-h-[210px] w-full resize-y p-4 font-mono text-xs leading-relaxed text-slate-800 focus:outline-none"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            {isaacErr ? (
              <span className="text-xs font-mono text-red-700">{isaacErr}</span>
            ) : (
              <span className="text-xs text-slate-500">
                自动剔除 <code className="font-mono">cuda_uuid</code>、<code className="font-mono">hostname</code> 以及本机 home/tmp/data 绝对路径，同时完整保留 OpenUSD Prim 路径。
              </span>
            )}
            <button
              type="button"
              onClick={() => void runSanitizeAction()}
              className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 whitespace-nowrap"
            >
              <Shield className="h-3.5 w-3.5" />
              脱敏并合并证据
            </button>
          </div>

          {sanitizedOut && (
            <div className="rounded-lg border border-slate-200 bg-white">
              <div className="border-b border-slate-200 px-4 py-2.5 text-xs font-semibold text-slate-900">
                脱敏合并输出（evidence/isaac_physx_selfcheck.json）
              </div>
              <pre className="max-h-[340px] overflow-auto p-4 font-mono text-xs leading-relaxed text-slate-800">
                {JSON.stringify(sanitizedOut, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
