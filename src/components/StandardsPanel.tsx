import { useState } from "react";
import { BookOpen, CheckCircle2, Play, XCircle } from "lucide-react";
import type { EvalCase, ReferenceDoc, SelftestReport } from "../types.ts";

interface StandardsPanelProps {
  references: ReferenceDoc[];
  evals: EvalCase[];
  selftestReport: SelftestReport | null;
  selftestRunning: boolean;
  onRunSelftest: () => void;
}

export function StandardsPanel({
  references,
  evals,
  selftestReport,
  selftestRunning,
  onRunSelftest,
}: StandardsPanelProps) {
  const [selectedDocId, setSelectedDocId] = useState<string>(references[0]?.id ?? "skill");
  const activeDoc = references.find((r) => r.id === selectedDocId) ?? references[0];

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Skill v2.0 自动化自检、评测用例与标准文档
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            一键执行 Skill v2.0 端到端回归自检，查看基准评测用例（<code className="font-mono text-xs">evals/evals.json</code>），并查阅 G0–G3 / P0–P3 分级标准、摩擦先验与 Tech Radar。
          </p>
        </div>

        <button
          type="button"
          onClick={onRunSelftest}
          disabled={selftestRunning}
          className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 whitespace-nowrap disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          {selftestRunning ? "自检运行中..." : "运行全套自检"}
        </button>
      </div>

      {/* 自动化自检结果 */}
      <section className="rounded-lg border border-slate-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
          <span className="text-sm font-semibold text-slate-900">
            自动化验证套件（selftest_skill）
          </span>
          {selftestReport ? (
            <span
              className={`inline-flex items-center gap-1.5 font-mono text-xs font-semibold tabular-nums ${
                selftestReport.overall === "PASS" ? "text-emerald-700" : "text-red-700"
              }`}
            >
              {selftestReport.overall === "PASS" ? (
                <CheckCircle2 className="h-4 w-4" />
              ) : (
                <XCircle className="h-4 w-4" />
              )}
              {selftestReport.overall} · {selftestReport.passed}/{selftestReport.total} 项通过
            </span>
          ) : (
            <span className="text-xs text-slate-500">尚未运行</span>
          )}
        </div>

        {selftestReport ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-4 py-2.5 font-medium">自检项目</th>
                  <th className="px-4 py-2.5 font-medium">状态</th>
                  <th className="px-4 py-2.5 font-medium">执行详情</th>
                  <th className="px-4 py-2.5 font-medium text-right">耗时</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 tabular-nums">
                {selftestReport.steps.map((s) => (
                  <tr key={s.id}>
                    <td className="px-4 py-2.5 font-medium text-slate-900 whitespace-nowrap">{s.name}</td>
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <span
                        className={`font-mono font-semibold ${
                          s.status === "PASS" ? "text-emerald-700" : "text-red-700"
                        }`}
                      >
                        {s.status}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-700">{s.detail}</td>
                    <td className="px-4 py-2.5 text-right font-mono text-slate-500">{s.durationMs} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-6 text-center text-xs text-slate-500">
            点击右上角「运行全套自检」，自动验证模板防漂移、参数化多引擎导出、低刚度重力下沉拦截、隐私路径脱敏、盲推反思与资产包审计。
          </div>
        )}
      </section>

      {/* 基准评测用例 */}
      {evals.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-base font-semibold text-slate-900">基准评测用例（evals/evals.json）</h2>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            {evals.map((ev) => (
              <div key={ev.id} className="flex flex-col rounded-lg border border-slate-200 bg-white p-4">
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span className="font-mono">{ev.id}</span>
                  <span className="tabular-nums">{ev.assertions.length} 条断言</span>
                </div>
                <h3 className="mt-1.5 text-sm font-semibold text-slate-900">{ev.title}</h3>
                <p className="mt-2 flex-1 text-xs leading-relaxed text-slate-600">{ev.scenario}</p>
                <div className="mt-3 border-t border-slate-100 pt-2.5 text-xs text-slate-500">
                  预期步骤：{ev.expected_actions.length} · 创建模式：{" "}
                  <code className="font-mono text-slate-700">{String(ev.input_context.creation_mode ?? "无")}</code>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* 规范文档阅读器 */}
      {references.length > 0 && (
        <section className="rounded-lg border border-slate-200 bg-white">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <BookOpen className="h-4 w-4 text-slate-600" />
              <span>核心规范与参考文档</span>
            </div>
            <div className="flex flex-wrap items-center gap-1 rounded-lg bg-slate-100 p-1">
              {references.map((doc) => (
                <button
                  key={doc.id}
                  type="button"
                  onClick={() => setSelectedDocId(doc.id)}
                  className={`rounded-md px-3 py-1 text-xs font-medium whitespace-nowrap ${
                    activeDoc?.id === doc.id ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {doc.title}
                </button>
              ))}
            </div>
          </div>

          {activeDoc && (
            <div className="p-5">
              <div className="mb-3 text-xs text-slate-500 font-mono">{activeDoc.filename}</div>
              <pre className="max-h-[460px] overflow-auto whitespace-pre-wrap font-mono text-xs leading-relaxed text-slate-800">
                {activeDoc.content}
              </pre>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
