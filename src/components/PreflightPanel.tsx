import { useEffect, useState } from "react";
import { CheckCircle2, MinusCircle, Play, ShieldAlert, ShieldCheck, XCircle } from "lucide-react";
import type { PreflightResponse } from "../types.ts";

interface PreflightPanelProps {
  incomingUsda?: string | null;
  incomingSpecJson?: string | null;
  incomingMode?: "auto" | "static_support" | "dynamic_prop";
}

const SAMPLE_SPEC = JSON.stringify(
  {
    asset_mode: "static_support",
    dimensions: { overall: { height_z_m: { value: 0.88 } } },
    mass_inertia: { body_masses_kg: { base_assembly: 10.0, lift_assembly: 16.0 } },
    friction: { sliding_mu: { value: 0.45 } },
  },
  null,
  2,
);

const SAMPLE_BUILDER = `#!/usr/bin/env python3
"""轻量参数化生成脚本（零 bpy / omni / isaacsim 重依赖）。"""
import json
from pathlib import Path
from r2s_kit import make_box, export_usda
`;

export function PreflightPanel({ incomingUsda, incomingSpecJson, incomingMode = "auto" }: PreflightPanelProps) {
  const [usdText, setUsdText] = useState("");
  const [specText, setSpecText] = useState(SAMPLE_SPEC);
  const [builderText, setBuilderText] = useState(SAMPLE_BUILDER);
  const [mode, setMode] = useState<"auto" | "static_support" | "dynamic_prop">(incomingMode);
  const [result, setResult] = useState<PreflightResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (incomingUsda) {
      setUsdText(incomingUsda);
      const nextSpec = incomingSpecJson ?? SAMPLE_SPEC;
      setSpecText(nextSpec);
      setMode(incomingMode);
      void runPreflight(incomingUsda, nextSpec, builderText, incomingMode);
    } else if (!usdText) {
      void loadExportedExample("mini_desk", 1_000_000, false, "static_support");
    }
  }, [incomingUsda, incomingSpecJson, incomingMode]);

  async function loadExportedExample(
    preset: "mini_desk" | "fabric_frame_box" | "flow_roller",
    stiffness: number,
    injectBadImport: boolean,
    targetMode: "auto" | "static_support" | "dynamic_prop",
  ) {
    setLoading(true);
    setErrorMsg(null);
    try {
      const payload =
        preset === "fabric_frame_box"
          ? { preset, lengthX: 0.6, depthY: 0.4, heightZ: 0.35, massKg: 1.2, slidingMu: 0.6, mjSolrefTime: 0.04 }
          : preset === "flow_roller"
            ? { preset, lengthX: 0.25, depthY: 0.12, heightZ: 0.06, massKg: 0.8, slidingMu: 0.3, articulated: true }
            : { preset, lengthX: 1.2, depthY: 0.6, heightZ: 0.88, massKg: 26.0, slidingMu: 0.45, usdStiffness: stiffness, articulated: true };

      const res = await fetch("/api/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      const nextSpec = JSON.stringify(data.spec, null, 2);
      const nextBuilder = injectBadImport
        ? `import bpy\nfrom omni.isaac.core import World\n# 违规重依赖示例\n`
        : SAMPLE_BUILDER;
      setUsdText(data.usda);
      setSpecText(nextSpec);
      setBuilderText(nextBuilder);
      setMode(targetMode);
      await runPreflight(data.usda, nextSpec, nextBuilder, targetMode);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "加载示例失败");
      setLoading(false);
    }
  }

  async function runPreflight(
    usda = usdText,
    specRaw = specText,
    builder = builderText,
    checkMode = mode,
  ) {
    setErrorMsg(null);
    let parsedSpec: Record<string, unknown> | null = null;
    if (specRaw.trim()) {
      try {
        parsedSpec = JSON.parse(specRaw) as Record<string, unknown>;
      } catch (err) {
        setErrorMsg(`spec.json 语法错误：${err instanceof Error ? err.message : "无效 JSON"}`);
        return;
      }
    }

    setLoading(true);
    try {
      const res = await fetch("/api/preflight", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ usdText: usda, spec: parsedSpec, builderText: builder, mode: checkMode }),
      });
      const data = (await res.json()) as PreflightResponse & { error?: string };
      if (!res.ok) {
        setErrorMsg(data.error ?? "预检请求失败");
      } else {
        setResult(data);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "网络请求异常");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            OpenUSD 静态物理预检（Preflight v2.1）
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            支持 <code className="font-mono text-xs">static_support</code> 与 <code className="font-mono text-xs">dynamic_prop</code> 双模式：仅对带驱动竖直移动副做重力下沉（&le; 1.0 mm）校核，自动放行无驱动的 <code className="font-mono text-xs">passive_free</code> 自由铰链门与滚轮。
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 rounded-lg bg-slate-100 p-1">
            {(
              [
                ["auto", "自动识别"],
                ["static_support", "static_support"],
                ["dynamic_prop", "dynamic_prop"],
              ] as const
            ).map(([mKey, mLabel]) => (
              <button
                key={mKey}
                type="button"
                onClick={() => {
                  setMode(mKey);
                  void runPreflight(usdText, specText, builderText, mKey);
                }}
                className={`rounded-md px-2.5 py-1.5 text-xs font-medium whitespace-nowrap ${
                  mode === mKey ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {mLabel}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => void runPreflight()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white whitespace-nowrap shrink-0 hover:bg-slate-800 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {loading ? "预检中..." : "运行预检"}
          </button>
        </div>
      </div>

      {/* 快捷对比测试用例 */}
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="font-medium text-slate-500">快捷场景：</span>
        <button
          type="button"
          onClick={() => void loadExportedExample("mini_desk", 1_000_000, false, "static_support")}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 font-medium text-slate-700 hover:border-slate-300 hover:text-slate-900 whitespace-nowrap"
        >
          合规升降桌 (1e6 N/m)
        </button>
        <button
          type="button"
          onClick={() => void loadExportedExample("mini_desk", 50_000, false, "static_support")}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 font-medium text-slate-700 hover:border-slate-300 hover:text-slate-900 whitespace-nowrap"
        >
          弱刚度拦截 (5e4 N/m)
        </button>
        <button
          type="button"
          onClick={() => void loadExportedExample("fabric_frame_box", 0, false, "dynamic_prop")}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 font-medium text-slate-700 hover:border-slate-300 hover:text-slate-900 whitespace-nowrap"
        >
          动态柔顺布箱 (dynamic_prop)
        </button>
        <button
          type="button"
          onClick={() => void loadExportedExample("flow_roller", 0, false, "static_support")}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 font-medium text-slate-700 hover:border-slate-300 hover:text-slate-900 whitespace-nowrap"
        >
          自由滚轮放行 (passive_free)
        </button>
        <button
          type="button"
          onClick={() => void loadExportedExample("mini_desk", 1_000_000, true, "static_support")}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 font-medium text-slate-700 hover:border-slate-300 hover:text-slate-900 whitespace-nowrap"
        >
          重依赖违规拦截
        </button>
      </div>

      {errorMsg && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs font-mono text-red-800">
          {errorMsg}
        </div>
      )}

      {result && (
        <div className="rounded-lg border border-slate-200 bg-white">
          <div
            className={`flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3 ${
              result.status === "PASS"
                ? "border-emerald-200 bg-emerald-50/60 text-emerald-900"
                : "border-red-200 bg-red-50/60 text-red-900"
            }`}
          >
            <div className="flex items-center gap-2 text-sm font-semibold">
              {result.status === "PASS" ? (
                <ShieldCheck className="h-4 w-4 text-emerald-600" />
              ) : (
                <ShieldAlert className="h-4 w-4 text-red-600" />
              )}
              <span>预检总判定：{result.status}</span>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600 tabular-nums">
              <span>
                生效模式：<strong className="font-mono text-slate-900">{result.effectiveMode ?? mode}</strong>
              </span>
              <span aria-hidden="true">·</span>
              <span>检查项：{result.checks.length}</span>
              <span aria-hidden="true">·</span>
              <span>错误数：{result.errors.length}</span>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-4 py-2.5 font-medium">门禁检查项</th>
                  <th className="px-4 py-2.5 font-medium">状态</th>
                  <th className="px-4 py-2.5 font-medium">诊断详情</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {result.checks.map((chk) => (
                  <tr key={chk.id}>
                    <td className="px-4 py-2.5 font-medium text-slate-900 whitespace-nowrap">{chk.label}</td>
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <span
                        className={`inline-flex items-center gap-1.5 font-mono font-semibold ${
                          chk.status === "PASS"
                            ? "text-emerald-700"
                            : chk.status === "FAIL"
                              ? "text-red-700"
                              : "text-slate-500"
                        }`}
                      >
                        {chk.status === "PASS" ? (
                          <CheckCircle2 className="h-3.5 w-3.5" />
                        ) : chk.status === "FAIL" ? (
                          <XCircle className="h-3.5 w-3.5" />
                        ) : (
                          <MinusCircle className="h-3.5 w-3.5" />
                        )}
                        {chk.status}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-700">{chk.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="flex flex-col rounded-lg border border-slate-200 bg-white lg:col-span-7">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2.5">
            <span className="text-xs font-semibold text-slate-900">OpenUSD 场景文件（.usda）</span>
            <span className="text-xs text-slate-500 tabular-nums">{usdText.length.toLocaleString()} 字节</span>
          </div>
          <textarea
            value={usdText}
            onChange={(e) => setUsdText(e.target.value)}
            spellCheck={false}
            aria-label="OpenUSD 场景源码"
            className="min-h-[420px] w-full flex-1 resize-y p-4 font-mono text-xs leading-relaxed text-slate-800 focus:outline-none"
          />
        </div>

        <div className="flex flex-col gap-6 lg:col-span-5">
          <div className="flex flex-col rounded-lg border border-slate-200 bg-white">
            <div className="border-b border-slate-200 px-4 py-2.5 text-xs font-semibold text-slate-900">
              source/spec.json（摩擦系数、质量与模式参考）
            </div>
            <textarea
              value={specText}
              onChange={(e) => setSpecText(e.target.value)}
              spellCheck={false}
              aria-label="spec.json 内容"
              className="min-h-[195px] w-full resize-y p-4 font-mono text-xs leading-relaxed text-slate-800 focus:outline-none"
            />
          </div>

          <div className="flex flex-col rounded-lg border border-slate-200 bg-white">
            <div className="border-b border-slate-200 px-4 py-2.5 text-xs font-semibold text-slate-900">
              可选生成脚本（零重依赖检查）
            </div>
            <textarea
              value={builderText}
              onChange={(e) => setBuilderText(e.target.value)}
              spellCheck={false}
              aria-label="生成脚本源码"
              className="min-h-[175px] w-full resize-y p-4 font-mono text-xs leading-relaxed text-slate-800 focus:outline-none"
            />
          </div>
        </div>
      </div>
    </div>
  );
}
