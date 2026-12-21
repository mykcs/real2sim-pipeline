import { useState } from "react";
import { BookOpen, Check, CheckCircle2, Copy, Play, Terminal, XCircle } from "lucide-react";
import type { EvalCase, ReferenceDoc, SelftestReport, SkillContractMeta } from "../types.ts";

interface StandardsPanelProps {
  references: ReferenceDoc[];
  evals: EvalCase[];
  skillMeta: SkillContractMeta | null;
  selftestReport: SelftestReport | null;
  selftestRunning: boolean;
  onRunSelftest: () => void;
}

const LOCAL_HANDOFF_TEXT = `HANDOFF_TO_LOCAL — real2sim-pipeline v2.0 → v2.1 本地增量升级任务单

执行位置：本机公开仓库 real2sim-pipeline（严禁触碰私有资产仓）
目标：保留既有已调通的 Isaac Sim PhysX 逻辑，做小步增量升级并用本机 uv 缓存真机回归验收（暂不 git push）。

1. scripts/r2s_kit/contract.py
   - 新增 ASSET_MODES = ("static_support", "dynamic_prop")
   - CollisionPrim 扩展 sphere / capsule（米制全长约定）与 engine_override: Optional[Literal["mujoco_only", "usd_only"]] = None
   - PhysicsMaterialDef 扩展 mj_solref / mj_solimp / mj_condim=3 / mj_rolling_friction=0.0
   - JointDef 扩展 limits: Optional[tuple[float, float]] = None、mode="self_locking"|"driven"|"passive_free" 及 JointDef.passive_free(...) 工厂

2. scripts/r2s_kit/exporters.py
   - export_mujoco / export_usda 按 engine_override 过滤碰撞体，支持 sphere / capsule、柔顺 solref/solimp/condim/rolling 与 passive_free 关节
   - 维护顶部 PUBLIC_API 与完整类型注解 + 单行 docstring

3. scripts/check_usd_physics_preflight.py & 验证脚本 & scripts/workflow_tools.py
   - 预检仅对带驱动竖直 prismatic 检重力下沉，放行无驱动 passive_free 自由旋转关节，并支持 --mode dynamic_prop
   - Isaac Sim 验证脚本对齐 --mode dynamic_prop（0.15 m 跌落稳停 + 侧推滑停）
   - workflow_tools.py 新增 snapshot-blind 一键生成不可变 spec_blind.json

4. scripts/sync_skill_contract.py（--write / --check）
   - 自动从 contract.py / exporters.py PUBLIC_API / assets/*.template.json 提取实时契约写入 SKILL.md 围栏区
   - 严格校验逐字节一致、围栏外正文 <= 200 行且 SKILL.md 全文 <= 450 行

5. scripts/test_r2s_kit.py（临时产物放 /tmp/）
   - 用本机 uv 缓存的 mujoco / usd-core 跑通 5 项回归：防漂移、升降桌兼容、动态柔顺箱、自由滚轮跨引擎碰撞覆盖、全仓脱敏扫描`;

export function StandardsPanel({
  references,
  evals,
  skillMeta,
  selftestReport,
  selftestRunning,
  onRunSelftest,
}: StandardsPanelProps) {
  const [selectedDocId, setSelectedDocId] = useState<string>(references[0]?.id ?? "skill");
  const [copiedHandoff, setCopiedHandoff] = useState(false);
  const activeDoc = references.find((r) => r.id === selectedDocId) ?? references[0];

  function copyHandoff() {
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      void navigator.clipboard.writeText(LOCAL_HANDOFF_TEXT).then(() => {
        setCopiedHandoff(true);
        window.setTimeout(() => setCopiedHandoff(false), 1800);
      });
    }
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Skill v2.1 规范文档、本地交接与契约自检
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            云端大脑仅需读取 <code className="font-mono text-xs">SKILL.md</code> 单链接即可获取完整工作流与契约骨架；真实 Python 增量改造与 MuJoCo / Isaac Sim PhysX 物理回归由本地执行 Agent 在真实仓库中运行。
          </p>
        </div>

        <button
          type="button"
          onClick={onRunSelftest}
          disabled={selftestRunning}
          className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 whitespace-nowrap shrink-0 disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          {selftestRunning ? "自检运行中..." : "运行全套自检"}
        </button>
      </div>

      {/* SKILL.md 单链接入口体检条（无胶囊纯文本指标） */}
      {skillMeta && (
        <section className="rounded-lg border border-slate-200 bg-white px-5 py-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-sm font-semibold text-slate-900">
              SKILL.md v2.1 单链接入口体检
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600 tabular-nums">
              <span className={skillMeta.proseWithinLimit ? "font-mono font-semibold text-emerald-700" : "font-mono font-semibold text-red-700"}>
                正文（围栏外）：{skillMeta.proseLineCount} / {skillMeta.maxProseLines}
              </span>
              <span aria-hidden="true">·</span>
              <span className={skillMeta.withinLimit ? "font-mono font-semibold text-emerald-700" : "font-mono font-semibold text-red-700"}>
                全文：{skillMeta.lineCount} / {skillMeta.maxLines}
              </span>
              <span aria-hidden="true">·</span>
              <span className={skillMeta.singleFileEntry ? "text-emerald-700" : "text-red-700"}>
                {skillMeta.singleFileEntry ? "已启用单链接入口" : "缺少单链接入口"}
              </span>
              <span aria-hidden="true">·</span>
              <span className={skillMeta.hasContractFence ? "text-emerald-700" : "text-red-700"}>
                {skillMeta.hasContractFence ? "AUTO_CONTRACT 围栏就绪" : "缺少 AUTO_CONTRACT 围栏"}
              </span>
            </div>
          </div>
          <p className="mt-2 text-xs leading-relaxed text-slate-500">
            将本工作区更新后的 <code className="font-mono text-slate-700">SKILL.md</code> 合并回本地 Git 仓库后，在本地执行 <code className="font-mono text-slate-700">python3 scripts/sync_skill_contract.py --write &amp;&amp; python3 scripts/sync_skill_contract.py --check</code> 即可按真实 Python 源码逐字节锁定围栏区块。
          </p>
        </section>
      )}

      {/* 本机执行 Agent 交接卡（HANDOFF_TO_LOCAL） */}
      <section className="rounded-lg border border-slate-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Terminal className="h-4 w-4 text-slate-600" />
            <span>本机 Agent 增量升级交接单（HANDOFF_TO_LOCAL）</span>
          </div>
          <button
            type="button"
            onClick={copyHandoff}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 whitespace-nowrap shrink-0"
          >
            {copiedHandoff ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
            {copiedHandoff ? "已复制交接单" : "复制发给本地 Agent"}
          </button>
        </div>
        <pre className="max-h-[260px] overflow-auto whitespace-pre-wrap p-4 font-mono text-xs leading-relaxed text-slate-700">
          {LOCAL_HANDOFF_TEXT}
        </pre>
      </section>

      {/* 自动化自检结果 */}
      <section className="rounded-lg border border-slate-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
          <div>
            <span className="text-sm font-semibold text-slate-900">
              在线契约与结构自检套件（Companion Selftest v2.1）
            </span>
            <span className="ml-2 text-xs text-slate-500">
              仅校核静态结构、契约与脱敏；真机动力学门禁归属本机 MuJoCo 与 GPU Isaac Sim
            </span>
          </div>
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
            点击右上角「运行全套自检」，自动验证 SKILL.md 单链接入口与行数红线、升降桌向后兼容、动态柔顺布箱、自由滚轮跨引擎碰撞覆盖、盲推反思及隐私脱敏扫描。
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
