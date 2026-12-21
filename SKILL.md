---
name: real-to-sim-asset
description: Build physics-reliable (G2/P2) Real-to-Sim digital twin assets (OpenUSD + MuJoCo + GLB + transparent delivery card) from capture videos, with guided blind-then-reflect workflow and mandatory dual-engine verification (MuJoCo + native Isaac Sim PhysX).
---

# Real-to-Sim Asset Skill (v2.0 · `/no-prose`)

Cloud Brain Entry (only 2 files needed): read this `SKILL.md` + `scripts/r2s_kit/contract.py`.
All reusable geometry/USD/MJCF/GLB exporters live in `scripts/r2s_kit/exporters.py`; all quality rules are enforced by scripts, not prose.

## 1. Guided 5-Step Workflow (`S0 → S4`)

Always announce the current step in plain language before acting. Never overwhelm non-expert users with jargon.

- **`S0_INTAKE` (Ask for Video & Let User Choose Track)**
  - If no video is provided yet, ask in one plain sentence: *"请先发给我物体的环拍视频！"*
  - Once video is received, offer 3 clear choices:
    1. **Track 1 (`blind_then_reflect`, default for benchmarking)**: Build draft v1 purely from video first → disclose methods used/skipped → ask for real measurements → run `workflow_tools.py reflect` to report exact estimation errors & cascade fixes.
    2. **Track 2 (`direct_with_dims`)**: Video + real dimensions provided together for fastest single-pass build.
    3. **Track 3 (`blind_only`)**: No physical measurements available; honestly mark `blind_video_inference` + wide RL DR priors.
  - Identity rule: same physical object → increment version (`v0.2`, never edit `v0.1`); new physical object → new ID (`lowercase-kebab-001`).

- **`S1_DRAFT` (Video Forensics + Minimal Code Generation)**
  - Write `source/spec.json` (every dimension/mass/friction tagged `measured|provided|estimated|assumed`; unverified load capacity e.g. `50-60 kg` MUST be tagged `assumed` + `"未验证假设"`).
  - Write `source/build_<asset>.py` (~100–150 lines) importing `scripts/r2s_kit/exporters.py` (`make_box`, `make_cylinder`, `make_rounded_rect_prism`, `make_prism_xz`, `export_usda`, `export_mujoco`, `export_glb`, `render_mujoco_studio`). Do NOT overwrite existing repo-level `manifest.json` during geometry rebuilds.
  - Write `provenance_scorecard.json` (strictly matching `assets/provenance_scorecard.template.json`, filling ALL 11 `methods[]` with explicit adopted/skipped reasons — enforced by `workflow_tools.py sync`).
  - **Explicit user report after S1**: state current step, summarize which methods were used vs skipped and why (pure Python CAD vs Sculta vs Blender vs 3DGS, PBR texture, analytic collision separation, soft approximation), and list the top 3–5 dimensions to measure.

- **`S2_REFLECT` (Measurement Reveal & Cascade Correction — Track 1)**
  - Explicitly remind the user: *"初版模型和预览图已出，现在可以把真实测量尺寸发给我了，我来核算猜错多少并联动修正。"*
  - Run:
    ```bash
    python3 scripts/workflow_tools.py reflect \
      --old-spec <ver>/source/spec_blind.json \
      --new-spec <ver>/source/spec.json \
      --scorecard <ver>/provenance_scorecard.json
    ```
  - Apply cascade fixes (support height, telescoping overlap, joint limits, COM, camera targets) and rebuild.

- **`S3_VERIFY` (Mandatory Dual-Engine Physics Gates + Local Preflight)**
  - **Both MuJoCo AND Native Isaac Sim PhysX are MANDATORY** for graduation.
  - Local machine (e.g., MacBook) executes in `/tmp/` sandbox first (local agent auto-fixes mechanical venv/compiler errors up to 3 retries without interrupting the human):
    1. `python3 scripts/check_usd_physics_preflight.py --usd <ver>/models/usd/<name>.usda --spec <ver>/source/spec.json --builder <ver>/source/build_<name>.py`
    2. `python3 scripts/run_physics_gate.py --model <ver>/models/mujoco/<name>.xml --mode static_support --output <ver>/evidence/physics_selfcheck.json`
    3. `python3 scripts/audit_asset_bundle.py --asset-dir <ver> --output <ver>/evidence/audit_bundle.json`
    4. `python3 scripts/workflow_tools.py sync --version-dir <ver>`
    5. `python3 scripts/render_delivery_card.py --scorecard <ver>/provenance_scorecard.json --output <ver>/DELIVERY_CARD.md`
  - **Two-tier graduation rule**:
    - MuJoCo PASS + Isaac `NOT_RUN` → allowed for local visual preview ONLY; delivery card automatically stamps **`⚠️ 尚未完工（半成品草稿）：缺必考项 Isaac Sim 原生 PhysX 测试`**.
    - GPU server runs native Isaac Sim PhysX (static + articulated, `dt=0.002 s`, 1500 steps, 2.2 kg top load, `UsdPhysicsMaterial` check) → run `workflow_tools.py sanitize-isaac` (strips GPU UUIDs/paths) → re-run `sync` + `render_delivery_card.py` → stamps **`✅ 双引擎全通关完工`**.

- **`S4_DELIVER` (30-Second Human Review & Repo Landing)**
  - Present 3–4 multi-view renders + `DELIVERY_CARD.md`.
  - After human approval, copy verified sandbox bundle into target asset repo (never mutate archived versions, never commit raw videos / `.exr` / personal paths / private tokens, total bundle `<= 10 MB`).

## 2. Split-Brain Handoff Rule (Cloud Brain ↔ Local Executor)

When Cloud Brain has no local shell:
- Cloud Brain MUST end every turn with a single copy-pasteable `HANDOFF_TO_LOCAL` block + at most 4 image paths to return.
- Cloud Brain MUST NEVER fabricate physics results; unexecuted checks remain `NOT_RUN`.
- Local Executor handles mechanical fixes (venv selection, `py_compile`, file copying) autonomously and returns concise JSON/logs + renders.

## 3. References
- `scripts/r2s_kit/contract.py` (typed schemas & physics preflight limits)
- `references/gp-standards-and-gates.md` (G0–G3 / P0–P3 definitions)
- `references/friction-and-dr-priors.md` (material friction & RL DR intervals)
- `references/tech-radar.md` (modeling backends & trade-offs)
