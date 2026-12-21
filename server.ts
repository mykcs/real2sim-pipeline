import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import express from "express";
import { auditVirtualBundle, type VirtualBundleFile } from "./src/lib/audit.ts";
import { ASSET_MODES, ASSET_ROLES, BUNDLE_RECOMMENDED_MAX_MB, CREATION_MODES, METHOD_KEYS, SOURCE_TAGS, TRACKS, USD_PREFLIGHT } from "./src/lib/contract.ts";
import { renderDeliveryCard, validateScorecard } from "./src/lib/deliveryCard.ts";
import { buildPresetAsset, type ParametricExportConfig } from "./src/lib/exporters.ts";
import { checkUsda } from "./src/lib/preflight.ts";
import { inspectSkillContractMeta, runSkillSelftest } from "./src/lib/selftest.ts";
import { getStatusBadge, runReflect, sanitizeIsaacEvidence, syncScorecard } from "./src/lib/workflow.ts";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = __dirname;
const PORT = Number(process.env.PORT) || 3000;
const IS_PROD = process.env.NODE_ENV === "production";

function safeReadText(relPath: string): string {
  const full = path.join(ROOT, relPath);
  if (!fs.existsSync(full)) return "";
  return fs.readFileSync(full, "utf-8");
}

function safeReadJson(relPath: string): unknown {
  const text = safeReadText(relPath);
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

function buildBootstrapPayload() {
  const specTemplate = safeReadJson("assets/spec.template.json");
  const scorecardTemplate = safeReadJson("assets/provenance_scorecard.template.json");
  const evalsData = safeReadJson("evals/evals.json");
  const skillMeta = inspectSkillContractMeta(ROOT);

  let initialScorecardResult: {
    valid: boolean;
    errors: string[];
    computed_ledger: ReturnType<typeof validateScorecard>["computed_ledger"];
    status: ReturnType<typeof getStatusBadge> | null;
    markdown: string;
  } | null = null;

  if (scorecardTemplate && typeof scorecardTemplate === "object" && !Array.isArray(scorecardTemplate)) {
    const val = validateScorecard(scorecardTemplate);
    const status = getStatusBadge(scorecardTemplate as Record<string, unknown>);
    const markdown = val.valid
      ? renderDeliveryCard(scorecardTemplate as Record<string, unknown>, val.computed_ledger)
      : "";
    initialScorecardResult = {
      valid: val.valid,
      errors: val.errors,
      computed_ledger: val.computed_ledger,
      status,
      markdown,
    };
  }

  const references = [
    { id: "skill", title: "SKILL.md (v2.1 单链接入口)", filename: "SKILL.md", content: safeReadText("SKILL.md") },
    { id: "agents", title: "AGENTS.md (AI 协作边界规则)", filename: "AGENTS.md", content: safeReadText("AGENTS.md") },
    { id: "readme", title: "README.md (仓库中文总览)", filename: "README.md", content: safeReadText("README.md") },
    {
      id: "gp-standards",
      title: "G/P 分级与门禁标准",
      filename: "references/gp-standards-and-gates.md",
      content: safeReadText("references/gp-standards-and-gates.md"),
    },
    {
      id: "friction-dr",
      title: "摩擦先验与 RL DR 区间",
      filename: "references/friction-and-dr-priors.md",
      content: safeReadText("references/friction-and-dr-priors.md"),
    },
    {
      id: "p2-to-p3",
      title: "P2 → P3 受控微交互标定协议",
      filename: "references/p2-to-p3-calibration.md",
      content: safeReadText("references/p2-to-p3-calibration.md"),
    },
    {
      id: "tech-radar",
      title: "技术演进雷达（Tech Radar）",
      filename: "references/tech-radar.md",
      content: safeReadText("references/tech-radar.md"),
    },
    {
      id: "privacy",
      title: "隐私与权限边界",
      filename: "隐私与权限.md",
      content: safeReadText("隐私与权限.md"),
    },
  ];

  return {
    contract: {
      creationModes: CREATION_MODES,
      sourceTags: SOURCE_TAGS,
      tracks: TRACKS,
      assetModes: ASSET_MODES,
      assetRoles: ASSET_ROLES,
      bundleRecommendedMaxMb: BUNDLE_RECOMMENDED_MAX_MB,
      methodKeys: METHOD_KEYS,
      usdPreflight: {
        max_gravity_sag_m: USD_PREFLIGHT.max_gravity_sag_m,
        test_load_kg: USD_PREFLIGHT.test_load_kg,
        gravity_mps2: USD_PREFLIGHT.gravity_mps2,
        friction_tol: USD_PREFLIGHT.friction_tol,
      },
    },
    skillMeta,
    templates: {
      spec: specTemplate,
      scorecard: scorecardTemplate,
    },
    initialScorecardResult,
    evals: evalsData,
    references,
  };
}

async function createServer() {
  const bootStart = performance.now();
  const app = express();
  app.use(express.json({ limit: "15mb" }));

  // Pre-cache static templates & reference docs once in memory (0 disk I/O per request)
  const cachedBootstrap = buildBootstrapPayload();

  // Health endpoint
  app.get("/api/health", (_req, res) => {
    res.json({ ok: true, service: "real-to-sim-asset", version: "2.1.0" });
  });

  // Bootstrap templates, contract metadata, eval cases, and reference docs
  app.get("/api/bootstrap", (_req, res) => {
    res.json(cachedBootstrap);
  });

  // 1. Scorecard Validation & Delivery Card Render
  app.post("/api/scorecard/validate-render", (req, res) => {
    try {
      const scorecard = req.body?.scorecard;
      const result = validateScorecard(scorecard);
      const status =
        scorecard && typeof scorecard === "object" && !Array.isArray(scorecard)
          ? getStatusBadge(scorecard as Record<string, unknown>)
          : null;
      const markdown = result.valid
        ? renderDeliveryCard(scorecard as Record<string, unknown>, result.computed_ledger)
        : "";
      res.json({
        valid: result.valid,
        errors: result.errors,
        computed_ledger: result.computed_ledger,
        status,
        markdown,
      });
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : "Invalid scorecard payload" });
    }
  });

  // 2. Scorecard Sync
  app.post("/api/scorecard/sync", (req, res) => {
    try {
      const { scorecard, auditReport, mujocoReport, isaacReport } = req.body ?? {};
      if (!scorecard || typeof scorecard !== "object") {
        res.status(400).json({ error: "Missing scorecard object" });
        return;
      }
      const synced = syncScorecard(scorecard as Record<string, unknown>, {
        auditReport: auditReport ?? null,
        mujocoReport: mujocoReport ?? null,
        isaacReport: isaacReport ?? null,
      });
      res.json(synced);
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : "Sync failed" });
    }
  });

  // 3. Static OpenUSD Physics Preflight
  app.post("/api/preflight", (req, res) => {
    try {
      const { usdText, spec, builderText, mode } = req.body ?? {};
      if (typeof usdText !== "string" || !usdText.trim()) {
        res.status(400).json({ error: "usdText must be a non-empty OpenUSD (.usda) string" });
        return;
      }
      const resolvedMode = mode === "static_support" || mode === "dynamic_prop" ? mode : "auto";
      const result = checkUsda(
        usdText,
        spec && typeof spec === "object" ? (spec as Record<string, unknown>) : null,
        typeof builderText === "string" ? builderText : null,
        resolvedMode,
      );
      res.json(result);
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : "Preflight failed" });
    }
  });

  // 4. Blind -> Measured Reflect
  app.post("/api/reflect", (req, res) => {
    try {
      const { oldSpec, newSpec, scorecard } = req.body ?? {};
      if (!oldSpec || typeof oldSpec !== "object" || !newSpec || typeof newSpec !== "object") {
        res.status(400).json({ error: "Both oldSpec and newSpec JSON objects are required" });
        return;
      }
      const result = runReflect(
        oldSpec as Record<string, unknown>,
        newSpec as Record<string, unknown>,
        scorecard && typeof scorecard === "object" ? (scorecard as Record<string, unknown>) : null,
      );
      res.json(result);
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : "Reflect failed" });
    }
  });

  // 5. Sanitize Isaac Evidence
  app.post("/api/sanitize-isaac", (req, res) => {
    try {
      const { staticEvidence, articulatedEvidence } = req.body ?? {};
      if (!staticEvidence || typeof staticEvidence !== "object" || !articulatedEvidence || typeof articulatedEvidence !== "object") {
        res.status(400).json({ error: "Both staticEvidence and articulatedEvidence objects are required" });
        return;
      }
      const combined = sanitizeIsaacEvidence(
        staticEvidence as Record<string, unknown>,
        articulatedEvidence as Record<string, unknown>,
      );
      res.json(combined);
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : "Sanitization failed" });
    }
  });

  // 6. Deterministic Asset Bundle Audit
  app.post("/api/audit", (req, res) => {
    try {
      const { assetName, files, maxMb } = req.body ?? {};
      if (!Array.isArray(files)) {
        res.status(400).json({ error: "files must be an array of { path, content?, sizeBytes? }" });
        return;
      }
      const report = auditVirtualBundle(
        typeof assetName === "string" ? assetName : "v0.1",
        files as VirtualBundleFile[],
        typeof maxMb === "number" && maxMb > 0 ? maxMb : BUNDLE_RECOMMENDED_MAX_MB,
      );
      res.json(report);
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : "Audit failed" });
    }
  });

  // 7. Parametric Asset Export (USDA + MJCF + GLB + Preflight)
  app.post("/api/export", (req, res) => {
    try {
      const body = (req.body ?? {}) as Partial<ParametricExportConfig>;
      const preset = body.preset ?? "mini_desk";
      if (!["mini_desk", "cardboard_box", "fabric_frame_box", "roll_cage", "flow_roller"].includes(preset)) {
        res.status(400).json({ error: `Unsupported preset: ${String(preset)}` });
        return;
      }
      const cfg: ParametricExportConfig = {
        preset: preset as ParametricExportConfig["preset"],
        lengthX: Number(body.lengthX ?? 1.2),
        depthY: Number(body.depthY ?? 0.6),
        heightZ: Number(body.heightZ ?? 0.88),
        massKg: Number(body.massKg ?? 26.0),
        slidingMu: Number(body.slidingMu ?? 0.45),
        usdStiffness: body.usdStiffness !== undefined ? Number(body.usdStiffness) : 1_000_000.0,
        articulated:
          body.articulated !== undefined
            ? Boolean(body.articulated)
            : preset === "mini_desk" || preset === "roll_cage" || preset === "flow_roller",
        mjSolrefTime: body.mjSolrefTime !== undefined ? Number(body.mjSolrefTime) : 0.04,
      };
      const built = buildPresetAsset(cfg);
      const preflight = checkUsda(built.usda, built.spec, null, built.assetMode);
      res.json({
        assetId: built.assetId,
        assetMode: built.assetMode,
        rootName: built.rootName,
        spec: built.spec,
        usda: built.usda,
        mjcf: built.mjcf,
        glbBase64: built.glb.toString("base64"),
        glbBytes: built.glb.length,
        pngBase64: built.png ? built.png.toString("base64") : null,
        visualsCount: built.visualsCount,
        collisionsCount: built.collisionsCount,
        preflight,
      });
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : "Export failed" });
    }
  });

  // 8. One-Click Skill Self-Test
  app.post("/api/selftest", (_req, res) => {
    try {
      const report = runSkillSelftest(ROOT);
      res.json(report);
    } catch (err) {
      res.status(500).json({ error: err instanceof Error ? err.message : "Selftest failed" });
    }
  });

  // Prefer prebuilt dist/ (instant port open & 2-file load, zero Vite cold-start overhead since HMR is disabled)
  const distDir = path.join(ROOT, "dist");
  const distIndex = path.join(distDir, "index.html");
  if (IS_PROD || fs.existsSync(distIndex)) {
    app.use(
      "/assets",
      express.static(path.join(distDir, "assets"), {
        immutable: true,
        maxAge: "1y",
      }),
    );
    app.use(express.static(distDir));
    app.get("/{*splat}", (_req, res) => {
      res.sendFile(distIndex);
    });
  } else {
    const { createServer: createViteServer } = await import("vite");
    const vite = await createViteServer({
      server: { middlewareMode: true, hmr: false },
      appType: "spa",
    });
    app.use(vite.middlewares);
  }

  app.listen(PORT, "0.0.0.0", () => {
    const bootMs = Math.round(performance.now() - bootStart);
    const mode = fs.existsSync(distIndex) ? "prebuilt-dist" : "vite-middleware";
    console.log(`[real-to-sim-asset] Listening on http://0.0.0.0:${PORT} (${mode}, ready in ${bootMs}ms)`);
  });
}

createServer().catch((err) => {
  console.error("Failed to start server:", err);
  process.exit(1);
});
