import { useEffect, useState } from "react";
import { ArrowRight, Box, CheckCircle2, Download, ShieldAlert, Wrench } from "lucide-react";
import type { AuditFileItem, ExportResponse } from "../types.ts";

interface ExporterPanelProps {
  onSendToPreflight: (usda: string, specJson: string) => void;
  onSendToAudit: (assetName: string, files: AuditFileItem[]) => void;
}

type PresetKey = "mini_desk" | "cardboard_box" | "fabric_frame_box" | "roll_cage";

const PRESET_DEFAULTS: Record<
  PresetKey,
  {
    label: string;
    subtitle: string;
    lengthX: number;
    depthY: number;
    heightZ: number;
    massKg: number;
    slidingMu: number;
    usdStiffness: number;
    articulated: boolean;
  }
> = {
  mini_desk: {
    label: "电动升降桌（Mini-Desk）",
    subtitle: "Z 轴移动副关节 + PhysicsDriveAPI",
    lengthX: 1.2,
    depthY: 0.6,
    heightZ: 0.88,
    massKg: 26.0,
    slidingMu: 0.45,
    usdStiffness: 1_000_000,
    articulated: true,
  },
  cardboard_box: {
    label: "瓦楞纸箱（Cardboard Box）",
    subtitle: "实测物流包裹（v0.2）",
    lengthX: 0.38,
    depthY: 0.28,
    heightZ: 0.27,
    massKg: 0.55,
    slidingMu: 0.68,
    usdStiffness: 1_000_000,
    articulated: false,
  },
  fabric_frame_box: {
    label: "框架布箱（Fabric Frame Box）",
    subtitle: "柔顺接触代理（solref/solimp）",
    lengthX: 0.6,
    depthY: 0.4,
    heightZ: 0.35,
    massKg: 1.2,
    slidingMu: 0.6,
    usdStiffness: 1_000_000,
    articulated: false,
  },
  roll_cage: {
    label: "物流笼车（Roll Cage）",
    subtitle: "镀锌钢网框 + 四脚轮底盘",
    lengthX: 0.85,
    depthY: 1.0,
    heightZ: 1.65,
    massKg: 38.0,
    slidingMu: 0.35,
    usdStiffness: 1_000_000,
    articulated: false,
  },
};

export function ExporterPanel({ onSendToPreflight, onSendToAudit }: ExporterPanelProps) {
  const [preset, setPreset] = useState<PresetKey>("mini_desk");
  const [lengthX, setLengthX] = useState(1.2);
  const [depthY, setDepthY] = useState(0.6);
  const [heightZ, setHeightZ] = useState(0.88);
  const [massKg, setMassKg] = useState(26.0);
  const [slidingMu, setSlidingMu] = useState(0.45);
  const [usdStiffness, setUsdStiffness] = useState(1_000_000);
  const [articulated, setArticulated] = useState(true);
  const [showCollisions, setShowCollisions] = useState(true);

  const [codeTab, setCodeTab] = useState<"usda" | "mjcf" | "spec">("usda");
  const [exported, setExported] = useState<ExportResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    void generateAsset("mini_desk", 1.2, 0.6, 0.88, 26.0, 0.45, 1_000_000, true);
  }, []);

  function selectPreset(next: PresetKey) {
    const d = PRESET_DEFAULTS[next];
    setPreset(next);
    setLengthX(d.lengthX);
    setDepthY(d.depthY);
    setHeightZ(d.heightZ);
    setMassKg(d.massKg);
    setSlidingMu(d.slidingMu);
    setUsdStiffness(d.usdStiffness);
    setArticulated(d.articulated);
    void generateAsset(next, d.lengthX, d.depthY, d.heightZ, d.massKg, d.slidingMu, d.usdStiffness, d.articulated);
  }

  async function generateAsset(
    p = preset,
    lx = lengthX,
    dy = depthY,
    hz = heightZ,
    m = massKg,
    mu = slidingMu,
    stiff = usdStiffness,
    art = articulated,
  ) {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await fetch("/api/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          preset: p,
          lengthX: lx,
          depthY: dy,
          heightZ: hz,
          massKg: m,
          slidingMu: mu,
          usdStiffness: stiff,
          articulated: art,
        }),
      });
      const data = (await res.json()) as ExportResponse & { error?: string };
      if (!res.ok) {
        setErrorMsg(data.error ?? "模型导出失败");
      } else {
        setExported(data);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "网络请求异常");
    } finally {
      setLoading(false);
    }
  }

  function downloadText(content: string, filename: string, mime: string) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  function downloadGlb() {
    if (!exported) return;
    const binStr = atob(exported.glbBase64);
    const bytes = new Uint8Array(binStr.length);
    for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);
    const blob = new Blob([bytes], { type: "model/gltf-binary" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${exported.assetId}.glb`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function sendBundleToAudit() {
    if (!exported) return;
    const files: AuditFileItem[] = [
      { id: "f1", path: "README.md", content: `# ${exported.assetId}\n\n参数化 Real-to-Sim 数字孪生资产。\n` },
      {
        id: "f2",
        path: "manifest.json",
        content: JSON.stringify({ asset_id: exported.assetId, version: "v0.1", root: exported.rootName }, null, 2),
      },
      { id: "f3", path: "source/spec.json", content: JSON.stringify(exported.spec, null, 2) },
      { id: "f4", path: `source/build_${exported.assetId.replace(/-/g, "_")}.ts`, content: "// 参数化生成脚本\n" },
      { id: "f5", path: `models/usd/${exported.assetId}.usda`, content: exported.usda },
      { id: "f6", path: `models/mujoco/${exported.assetId}.xml`, content: exported.mjcf },
      { id: "f7", path: `models/glb/${exported.assetId}.glb`, content: "", sizeBytes: exported.glbBytes },
      { id: "f8", path: "previews/studio_front.png", content: "", sizeBytes: 4096 },
    ];
    onSendToAudit(`${exported.assetId}-v0.1`, files);
  }

  // 计算升降桌竖直重力下沉量
  const upperMass = massKg * 0.615;
  const sagMm = (((upperMass + 2.2) * 9.81) / Math.max(usdStiffness, 1)) * 1000;

  // 正视图 SVG 比例换算
  const maxDim = Math.max(lengthX, heightZ, depthY, 0.5);
  const scale = 150 / maxDim;
  const wPx = lengthX * scale;
  const hPx = heightZ * scale;
  const floorY = 190;
  const cx = 190;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            参数化 CAD 与多引擎模型导出
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            一键生成右手坐标系 Z-Up 的 OpenUSD（<code className="font-mono text-xs">.usda</code>）、MuJoCo MJCF（<code className="font-mono text-xs">.xml</code>）以及 Y-Up glTF 2.0（<code className="font-mono text-xs">.glb</code>），视觉网格与解析碰撞体 100% 分离。
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void generateAsset()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white whitespace-nowrap hover:bg-slate-800 disabled:opacity-50"
          >
            <Wrench className="h-3.5 w-3.5" />
            {loading ? "生成中..." : "重新生成导出"}
          </button>
        </div>
      </div>

      {/* 资产预设选择 */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {(Object.keys(PRESET_DEFAULTS) as PresetKey[]).map((key) => {
          const item = PRESET_DEFAULTS[key];
          const active = preset === key;
          return (
            <button
              key={key}
              type="button"
              onClick={() => selectPreset(key)}
              className={`flex flex-col rounded-lg border p-3.5 text-left transition-colors ${
                active
                  ? "border-slate-900 bg-slate-900 text-white"
                  : "border-slate-200 bg-white text-slate-900 hover:border-slate-300"
              }`}
            >
              <span className="text-sm font-semibold">{item.label}</span>
              <span className={`mt-1 text-xs ${active ? "text-slate-300" : "text-slate-500"}`}>
                {item.subtitle}
              </span>
            </button>
          );
        })}
      </div>

      {errorMsg && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs font-mono text-red-800">
          {errorMsg}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* 参数控制 + 正视图示意 */}
        <div className="space-y-6 lg:col-span-5">
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <h2 className="text-sm font-semibold text-slate-900">参数化尺寸与物理属性</h2>
            <div className="mt-4 grid grid-cols-2 gap-4">
              <label className="block">
                <span className="text-xs font-medium text-slate-600">长度 X (m)</span>
                <input
                  type="number"
                  step="0.02"
                  min="0.1"
                  max="3.0"
                  value={lengthX}
                  onChange={(e) => setLengthX(Number(e.target.value))}
                  className="mt-1 w-full rounded-md border border-slate-200 px-3 py-1.5 font-mono text-xs tabular-nums focus:border-slate-900 focus:outline-none"
                />
              </label>
              <label className="block">
                <span className="text-xs font-medium text-slate-600">深度 Y (m)</span>
                <input
                  type="number"
                  step="0.02"
                  min="0.1"
                  max="3.0"
                  value={depthY}
                  onChange={(e) => setDepthY(Number(e.target.value))}
                  className="mt-1 w-full rounded-md border border-slate-200 px-3 py-1.5 font-mono text-xs tabular-nums focus:border-slate-900 focus:outline-none"
                />
              </label>
              <label className="block">
                <span className="text-xs font-medium text-slate-600">高度 Z (m)</span>
                <input
                  type="number"
                  step="0.02"
                  min="0.1"
                  max="3.0"
                  value={heightZ}
                  onChange={(e) => setHeightZ(Number(e.target.value))}
                  className="mt-1 w-full rounded-md border border-slate-200 px-3 py-1.5 font-mono text-xs tabular-nums focus:border-slate-900 focus:outline-none"
                />
              </label>
              <label className="block">
                <span className="text-xs font-medium text-slate-600">总质量 (kg)</span>
                <input
                  type="number"
                  step="0.1"
                  min="0.1"
                  max="200"
                  value={massKg}
                  onChange={(e) => setMassKg(Number(e.target.value))}
                  className="mt-1 w-full rounded-md border border-slate-200 px-3 py-1.5 font-mono text-xs tabular-nums focus:border-slate-900 focus:outline-none"
                />
              </label>
              <label className="block">
                <span className="text-xs font-medium text-slate-600">滑动摩擦系数 &mu;</span>
                <input
                  type="number"
                  step="0.05"
                  min="0.05"
                  max="1.5"
                  value={slidingMu}
                  onChange={(e) => setSlidingMu(Number(e.target.value))}
                  className="mt-1 w-full rounded-md border border-slate-200 px-3 py-1.5 font-mono text-xs tabular-nums focus:border-slate-900 focus:outline-none"
                />
              </label>

              {preset === "mini_desk" && (
                <label className="block">
                  <span className="text-xs font-medium text-slate-600">驱动刚度 Stiffness (N/m)</span>
                  <input
                    type="number"
                    step="50000"
                    min="10000"
                    max="5000000"
                    value={usdStiffness}
                    onChange={(e) => setUsdStiffness(Number(e.target.value))}
                    className="mt-1 w-full rounded-md border border-slate-200 px-3 py-1.5 font-mono text-xs tabular-nums focus:border-slate-900 focus:outline-none"
                  />
                </label>
              )}
            </div>

            {preset === "mini_desk" && (
              <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-xs">
                <label className="flex items-center gap-2 text-slate-700">
                  <input
                    type="checkbox"
                    checked={articulated}
                    onChange={(e) => setArticulated(e.target.checked)}
                    className="rounded border-slate-300"
                  />
                  <span>启用 Z 轴移动副关节（Articulated）</span>
                </label>
                <span className={`font-mono tabular-nums ${sagMm > 1.0 ? "text-red-700 font-semibold" : "text-emerald-700"}`}>
                  预计下沉：{sagMm.toFixed(2)} mm
                </span>
              </div>
            )}
          </div>

          {/* 正视图示意 */}
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="mb-3 flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-900">正视图结构示意（X–Z，Z-Up）</span>
              <label className="flex items-center gap-1.5 text-xs text-slate-600">
                <input
                  type="checkbox"
                  checked={showCollisions}
                  onChange={(e) => setShowCollisions(e.target.checked)}
                  className="rounded border-slate-300"
                />
                <span>显示解析碰撞体</span>
              </label>
            </div>
            <svg viewBox="0 0 380 220" className="h-52 w-full rounded border border-slate-100 bg-slate-50">
              <line x1="20" y1={floorY} x2="360" y2={floorY} stroke="#94A3B8" strokeWidth="1.5" />
              <text x="26" y={floorY + 14} fontSize="10" fill="#64748B" fontFamily="IBM Plex Mono, monospace">
                z = 0.00 m（地面基准）
              </text>

              {preset === "mini_desk" ? (
                <g>
                  <rect x={cx - wPx * 0.42 - 5} y={floorY - hPx + 6} width="10" height={hPx - 6} fill="#334155" />
                  <rect x={cx + wPx * 0.42 - 5} y={floorY - hPx + 6} width="10" height={hPx - 6} fill="#334155" />
                  <rect x={cx - wPx * 0.42} y={floorY - hPx * 0.32} width={wPx * 0.84} height="6" fill="#475569" />
                  <rect x={cx - wPx / 2} y={floorY - hPx} width={wPx} height="8" fill="#E2E8F0" stroke="#475569" strokeWidth="1" />
                  {showCollisions && (
                    <g fill="rgba(22, 163, 74, 0.16)" stroke="#16A34A" strokeDasharray="3 2" strokeWidth="1.2">
                      <rect x={cx - wPx / 2} y={floorY - hPx} width={wPx} height="8" />
                      <rect x={cx - wPx * 0.42 - 6} y={floorY - hPx * 0.72} width="12" height={hPx * 0.72} />
                      <rect x={cx + wPx * 0.42 - 6} y={floorY - hPx * 0.72} width="12" height={hPx * 0.72} />
                    </g>
                  )}
                </g>
              ) : preset === "roll_cage" ? (
                <g>
                  <circle cx={cx - wPx * 0.4} cy={floorY - 7} r="7" fill="#1E293B" />
                  <circle cx={cx + wPx * 0.4} cy={floorY - 7} r="7" fill="#1E293B" />
                  <rect x={cx - wPx / 2} y={floorY - 18} width={wPx} height="5" fill="#94A3B8" stroke="#475569" />
                  <rect x={cx - wPx * 0.47 - 2} y={floorY - hPx} width="4" height={hPx - 14} fill="#64748B" />
                  <rect x={cx + wPx * 0.47 - 2} y={floorY - hPx} width="4" height={hPx - 14} fill="#64748B" />
                  {showCollisions && (
                    <g fill="rgba(22, 163, 74, 0.16)" stroke="#16A34A" strokeDasharray="3 2" strokeWidth="1.2">
                      <rect x={cx - wPx / 2} y={floorY - 18} width={wPx} height="6" />
                      <rect x={cx - wPx * 0.47 - 3} y={floorY - hPx} width="6" height={hPx - 14} />
                      <rect x={cx + wPx * 0.47 - 3} y={floorY - hPx} width="6" height={hPx - 14} />
                    </g>
                  )}
                </g>
              ) : (
                <g>
                  <rect
                    x={cx - wPx / 2}
                    y={floorY - hPx}
                    width={wPx}
                    height={hPx}
                    fill={preset === "fabric_frame_box" ? "#3B5775" : "#B28C60"}
                    stroke="#334155"
                    strokeWidth="1.2"
                  />
                  {showCollisions && (
                    <rect
                      x={cx - wPx / 2 - 2}
                      y={floorY - hPx - 2}
                      width={wPx + 4}
                      height={hPx + 4}
                      fill="rgba(22, 163, 74, 0.16)"
                      stroke="#16A34A"
                      strokeDasharray="4 2"
                      strokeWidth="1.5"
                    />
                  )}
                </g>
              )}

              <text x={cx} y={floorY - hPx - 8} textAnchor="middle" fontSize="10" fill="#0F172A" fontFamily="IBM Plex Mono, monospace">
                X = {lengthX.toFixed(2)} m · Y = {depthY.toFixed(2)} m · Z = {heightZ.toFixed(2)} m
              </text>
            </svg>

            {exported && (
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600 tabular-nums">
                <span>
                  视觉网格：<strong className="text-slate-900">{exported.visualsCount}</strong> · 解析碰撞体：{" "}
                  <strong className="text-slate-900">{exported.collisionsCount}</strong>
                </span>
                <span
                  className={`inline-flex items-center gap-1 font-mono font-semibold ${
                    exported.preflight.status === "PASS" ? "text-emerald-700" : "text-red-700"
                  }`}
                >
                  {exported.preflight.status === "PASS" ? (
                    <CheckCircle2 className="h-3.5 w-3.5" />
                  ) : (
                    <ShieldAlert className="h-3.5 w-3.5" />
                  )}
                  USD 预检：{exported.preflight.status}
                </span>
              </div>
            )}
          </div>
        </div>

        {/* 导出产物代码预览 */}
        <div className="flex flex-col rounded-lg border border-slate-200 bg-white lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
            <div className="flex items-center gap-1 rounded-lg bg-slate-100 p-1">
              {(
                [
                  ["usda", "OpenUSD (.usda)"],
                  ["mjcf", "MuJoCo (.xml)"],
                  ["spec", "spec.json"],
                ] as const
              ).map(([k, label]) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setCodeTab(k)}
                  className={`rounded-md px-3 py-1 text-xs font-medium whitespace-nowrap ${
                    codeTab === k ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {exported && (
                <>
                  <button
                    type="button"
                    onClick={() => downloadText(exported.usda, `${exported.assetId}.usda`, "text/plain;charset=utf-8")}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <Download className="h-3 w-3" />
                    下载 .usda
                  </button>
                  <button
                    type="button"
                    onClick={() => downloadText(exported.mjcf, `${exported.assetId}.xml`, "application/xml;charset=utf-8")}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <Download className="h-3 w-3" />
                    下载 .xml
                  </button>
                  <button
                    type="button"
                    onClick={downloadGlb}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 tabular-nums"
                  >
                    <Box className="h-3 w-3" />
                    下载 .glb ({(exported.glbBytes / 1024).toFixed(1)} KB)
                  </button>
                </>
              )}
            </div>
          </div>

          <pre className="max-h-[470px] flex-1 overflow-auto p-4 font-mono text-xs leading-relaxed text-slate-800">
            {exported
              ? codeTab === "usda"
                ? exported.usda
                : codeTab === "mjcf"
                  ? exported.mjcf
                  : JSON.stringify(exported.spec, null, 2)
              : "正在生成参数化多引擎模型产物..."}
          </pre>

          {exported && (
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-slate-50/70 px-4 py-3">
              <span className="text-xs text-slate-600">
                流水线衔接：将生成的 OpenUSD 送入静态预检，或打包送入资产包合规审计。
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => onSendToPreflight(exported.usda, JSON.stringify(exported.spec, null, 2))}
                  className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-100 whitespace-nowrap"
                >
                  送入 USD 预检
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={sendBundleToAudit}
                  className="inline-flex items-center gap-1.5 rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 whitespace-nowrap"
                >
                  送入资产包审计
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
