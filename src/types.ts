export type WorkbenchTab =
  | "scorecard"
  | "preflight"
  | "exporter"
  | "reflect"
  | "audit"
  | "standards";

export interface ReferenceDoc {
  id: string;
  title: string;
  filename: string;
  content: string;
}

export interface EvalCase {
  id: string;
  title: string;
  scenario: string;
  input_context: Record<string, unknown>;
  expected_actions: string[];
  assertions: Array<{ id: string; kind: string }>;
}

export interface SkillContractMeta {
  lineCount: number;
  maxLines: number;
  withinLimit: boolean;
  proseLineCount: number;
  maxProseLines: number;
  proseWithinLimit: boolean;
  fenceLineCount: number;
  hasContractFence: boolean;
  singleFileEntry: boolean;
}

export interface BootstrapPayload {
  contract: {
    creationModes: string[];
    sourceTags: string[];
    tracks: string[];
    assetModes?: string[];
    methodKeys: Array<[string, string]>;
    usdPreflight: {
      max_gravity_sag_m: number;
      test_load_kg: number;
      gravity_mps2: number;
      friction_tol: number;
    };
  };
  skillMeta?: SkillContractMeta;
  templates: {
    spec: Record<string, unknown> | null;
    scorecard: Record<string, unknown> | null;
  };
  initialScorecardResult?: ScorecardValidateResponse | null;
  evals: {
    schema_version: string;
    skill: string;
    standard: string;
    evals: EvalCase[];
  } | null;
  references: ReferenceDoc[];
}

export interface ComputedDeltaEntry {
  item: string;
  metric: string;
  unit: string;
  baseline_label: string;
  baseline_value: number;
  reference_label: string;
  reference_value: number;
  note: string;
  delta_pct: number;
  flagged: boolean;
  threshold_pct: number;
}

export interface ScorecardValidateResponse {
  valid: boolean;
  errors: string[];
  computed_ledger: ComputedDeltaEntry[];
  status: {
    badge: string;
    tier: "pass" | "draft" | "fail";
    message: string;
  } | null;
  markdown: string;
}

export interface PreflightCheckDetail {
  id: string;
  label: string;
  status: "PASS" | "FAIL" | "SKIP";
  detail: string;
}

export interface PreflightResponse {
  status: "PASS" | "FAIL";
  effectiveMode?: "static_support" | "dynamic_prop";
  errors: string[];
  checks: PreflightCheckDetail[];
  usdchecker: string;
}

export interface ExportResponse {
  assetId: string;
  assetMode?: "static_support" | "dynamic_prop";
  rootName: string;
  spec: Record<string, unknown>;
  usda: string;
  mjcf: string;
  glbBase64: string;
  glbBytes: number;
  pngBase64: string | null;
  visualsCount: number;
  collisionsCount: number;
  preflight: PreflightResponse;
}

export interface ReflectResponse {
  comparisons: Array<{
    group: string;
    key: string;
    blind: number;
    actual: number;
    delta_pct: number;
    flagged: boolean;
  }>;
  cascades: string[];
  ledger: Array<Record<string, unknown>>;
  updatedScorecard?: Record<string, unknown>;
}

export interface AuditFileItem {
  id: string;
  path: string;
  content: string;
  sizeBytes?: number;
}

export interface AuditReportResponse {
  schema_version: string;
  tool: string;
  asset_dir: string;
  status: "PASS" | "FAIL";
  thresholds: { max_mb: number; max_video_mb: number };
  summary: {
    total_files: number;
    total_bytes: number;
    total_mb: number;
    fail_count: number;
    warn_count: number;
    info_count: number;
    privacy_scanned_text_files: number;
  };
  checks: {
    total_size: {
      status: string;
      total_mb: number;
      max_mb: number;
      largest_files_top5: Array<{ path: string; bytes: number; mb: number }>;
    };
    forbidden_files: {
      status: string;
      exr_files: string[];
      oversized_videos: Array<{ path: string; mb: number }>;
      small_evidence_videos: Array<{ path: string; mb: number }>;
    };
    required_artifacts: {
      status: string;
      items: Record<string, { status: string; paths: string[]; requirement: string; note?: string }>;
    };
    privacy_scan: {
      status: string;
      scanned_files: number;
      findings: Array<{ file: string; rule: string; line: number | null }>;
    };
  };
  findings: Array<{ level: "FAIL" | "WARN" | "INFO"; code: string; message: string }>;
}

export interface SelftestReport {
  overall: "PASS" | "FAIL";
  passed: number;
  total: number;
  steps: Array<{
    id: string;
    name: string;
    status: "PASS" | "FAIL";
    detail: string;
    durationMs: number;
  }>;
}
