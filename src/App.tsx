import { useEffect, useState } from "react";
import {
  BookOpen,
  Box,
  FileCheck2,
  FolderSearch,
  GitCompareArrows,
  Play,
  ShieldCheck,
} from "lucide-react";
import { AuditPanel } from "./components/AuditPanel.tsx";
import { ExporterPanel } from "./components/ExporterPanel.tsx";
import { PreflightPanel } from "./components/PreflightPanel.tsx";
import { ReflectPanel } from "./components/ReflectPanel.tsx";
import { ScorecardPanel } from "./components/ScorecardPanel.tsx";
import { StandardsPanel } from "./components/StandardsPanel.tsx";
import type { AuditFileItem, BootstrapPayload, SelftestReport, WorkbenchTab } from "./types.ts";

const NAV_ITEMS: Array<{
  id: WorkbenchTab;
  label: string;
  shortLabel: string;
  stage: string;
  icon: typeof FileCheck2;
}> = [
  { id: "scorecard", label: "体检卡与 Scorecard 校验", shortLabel: "交付体检卡", stage: "S3–S4", icon: FileCheck2 },
  { id: "preflight", label: "OpenUSD 物理预检", shortLabel: "USD 预检", stage: "S3 门禁", icon: ShieldCheck },
  { id: "exporter", label: "参数化 CAD 多引擎导出", shortLabel: "模型导出", stage: "S1 建模", icon: Box },
  { id: "reflect", label: "盲推反思与证据脱敏", shortLabel: "反思脱敏", stage: "S2 核对", icon: GitCompareArrows },
  { id: "audit", label: "资产包合规审计", shortLabel: "资产包审计", stage: "S3–S4", icon: FolderSearch },
  { id: "standards", label: "标准规范与自检", shortLabel: "规范与自检", stage: "参考文档", icon: BookOpen },
];

export default function App() {
  const [activeTab, setActiveTab] = useState<WorkbenchTab>("scorecard");
  const [bootstrap, setBootstrap] = useState<BootstrapPayload | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);

  // Cross-panel workflow handoff state
  const [handedOffScorecard, setHandedOffScorecard] = useState<string | null>(null);
  const [handedOffUsda, setHandedOffUsda] = useState<string | null>(null);
  const [handedOffSpecJson, setHandedOffSpecJson] = useState<string | null>(null);
  const [handedOffMode, setHandedOffMode] = useState<"auto" | "static_support" | "dynamic_prop">("auto");
  const [handedOffBundle, setHandedOffBundle] = useState<{ assetName: string; files: AuditFileItem[] } | null>(null);

  // Self-test state
  const [selftestReport, setSelftestReport] = useState<SelftestReport | null>(null);
  const [selftestRunning, setSelftestRunning] = useState(false);

  useEffect(() => {
    let active = true;
    fetch("/api/bootstrap")
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return (await res.json()) as BootstrapPayload;
      })
      .then((data) => {
        if (active) setBootstrap(data);
      })
      .catch((err) => {
        if (active) setBootError(err instanceof Error ? err.message : "工作台初始化失败");
      });
    return () => {
      active = false;
    };
  }, []);

  async function runSelftest() {
    setActiveTab("standards");
    setSelftestRunning(true);
    try {
      const res = await fetch("/api/selftest", { method: "POST" });
      if (res.ok) {
        const data = (await res.json()) as SelftestReport;
        setSelftestReport(data);
      }
    } finally {
      setSelftestRunning(false);
    }
  }

  function handleSendToPreflight(usda: string, specJson: string, mode: "auto" | "static_support" | "dynamic_prop" = "auto") {
    setHandedOffUsda(usda);
    setHandedOffSpecJson(specJson);
    setHandedOffMode(mode);
    setActiveTab("preflight");
  }

  function handleSendToAudit(assetName: string, files: AuditFileItem[]) {
    setHandedOffBundle({ assetName, files });
    setActiveTab("audit");
  }

  function handleApplyScorecard(scorecardJson: string) {
    setHandedOffScorecard(scorecardJson);
    setActiveTab("scorecard");
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* 严格三区顶栏 */}
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-14 max-w-[1440px] items-center justify-between gap-8 px-6">
          <a
            href="#top"
            onClick={(e) => {
              e.preventDefault();
              setActiveTab("scorecard");
            }}
            className="font-display text-base font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0"
          >
            Real-to-Sim 资产工作台
          </a>

          <nav className="hidden md:flex items-center gap-6 text-sm font-medium text-slate-600">
            {(["scorecard", "preflight", "exporter", "audit", "standards"] as const).map((tabId) => {
              const item = NAV_ITEMS.find((n) => n.id === tabId)!;
              const isCurrent = activeTab === tabId;
              return (
                <button
                  key={tabId}
                  type="button"
                  onClick={() => setActiveTab(tabId)}
                  className={`border-b-2 py-4 text-sm transition-colors whitespace-nowrap shrink-0 ${
                    isCurrent
                      ? "border-slate-900 text-slate-900"
                      : "border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-900"
                  }`}
                >
                  {item.shortLabel}
                </button>
              );
            })}
          </nav>

          <div className="flex items-center shrink-0">
            <button
              type="button"
              onClick={() => void runSelftest()}
              disabled={selftestRunning}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-slate-800 whitespace-nowrap shrink-0 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {selftestRunning ? "自检运行中..." : "运行全套自检"}
            </button>
          </div>
        </div>
      </header>

      {/* 左侧导航栏 + 主工作区 */}
      <div className="mx-auto flex max-w-[1440px] flex-col lg:flex-row">
        <aside className="w-full shrink-0 border-b border-slate-200 bg-white lg:min-h-[calc(100vh-3.5rem)] lg:w-64 lg:border-r lg:border-b-0">
          <div className="p-4">
            <div className="mb-3 px-2 text-xs font-medium text-slate-500">
              引导式工作流（S0–S4）
            </div>
            <nav className="flex flex-row gap-1 overflow-x-auto lg:flex-col">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setActiveTab(item.id)}
                    className={`flex items-center justify-between gap-2 rounded-lg px-3 py-2 text-left text-xs font-medium transition-colors whitespace-nowrap shrink-0 ${
                      active
                        ? "bg-slate-900 text-white"
                        : "text-slate-700 hover:bg-slate-100 hover:text-slate-900"
                    }`}
                  >
                    <span className="flex items-center gap-2.5">
                      <Icon className="h-4 w-4 shrink-0" />
                      <span>{item.label}</span>
                    </span>
                    <span className={`hidden font-mono text-[11px] lg:inline ${active ? "text-slate-300" : "text-slate-400"}`}>
                      {item.stage}
                    </span>
                  </button>
                );
              })}
            </nav>

            {/* 契约硬门槛摘要 */}
            {bootstrap && (
              <div className="mt-6 hidden border-t border-slate-200 pt-5 lg:block">
                <div className="px-2 text-xs font-semibold text-slate-900">契约硬门槛</div>
                <dl className="mt-3 space-y-2.5 px-2 text-xs">
                  <div className="flex items-center justify-between">
                    <dt className="text-slate-500">最大重力下沉</dt>
                    <dd className="font-mono text-slate-900 tabular-nums">
                      {(bootstrap.contract.usdPreflight.max_gravity_sag_m * 1000).toFixed(1)} mm
                    </dd>
                  </div>
                  <div className="flex items-center justify-between">
                    <dt className="text-slate-500">顶部测试载荷</dt>
                    <dd className="font-mono text-slate-900 tabular-nums">
                      {bootstrap.contract.usdPreflight.test_load_kg.toFixed(1)} kg
                    </dd>
                  </div>
                  <div className="flex items-center justify-between">
                    <dt className="text-slate-500">摩擦一致性容差</dt>
                    <dd className="font-mono text-slate-900 tabular-nums">
                      &plusmn;{bootstrap.contract.usdPreflight.friction_tol}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between">
                    <dt className="text-slate-500">方法透明矩阵</dt>
                    <dd className="font-mono text-slate-900 tabular-nums">
                      必填 {bootstrap.contract.methodKeys.length} 项
                    </dd>
                  </div>
                  <div className="flex items-center justify-between">
                    <dt className="text-slate-500">资产包推荐体积</dt>
                    <dd className="font-mono text-slate-900 tabular-nums">&le; 100 MB</dd>
                  </div>
                </dl>
              </div>
            )}
          </div>
        </aside>

        <main className="min-w-0 flex-1 p-6 lg:p-8">
          {bootError && (
            <div className="mb-6 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs font-mono text-red-800">
              工作台模板加载失败：{bootError}
            </div>
          )}

          {activeTab === "scorecard" && (
            <ScorecardPanel
              templateScorecard={bootstrap?.templates.scorecard ?? null}
              initialResult={bootstrap?.initialScorecardResult ?? null}
              externalScorecardJson={handedOffScorecard}
            />
          )}

          {activeTab === "preflight" && (
            <PreflightPanel
              incomingUsda={handedOffUsda}
              incomingSpecJson={handedOffSpecJson}
              incomingMode={handedOffMode}
            />
          )}

          {activeTab === "exporter" && (
            <ExporterPanel onSendToPreflight={handleSendToPreflight} onSendToAudit={handleSendToAudit} />
          )}

          {activeTab === "reflect" && (
            <ReflectPanel
              templateScorecard={bootstrap?.templates.scorecard ?? null}
              onApplyScorecard={handleApplyScorecard}
            />
          )}

          {activeTab === "audit" && <AuditPanel incomingBundle={handedOffBundle} />}

          {activeTab === "standards" && (
            <StandardsPanel
              references={bootstrap?.references ?? []}
              evals={bootstrap?.evals?.evals ?? []}
              skillMeta={bootstrap?.skillMeta ?? null}
              selftestReport={selftestReport}
              selftestRunning={selftestRunning}
              onRunSelftest={() => void runSelftest()}
            />
          )}
        </main>
      </div>
    </div>
  );
}
