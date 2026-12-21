# AGENTS.md — Repository Rules for AI Agents

This repository (`real-to-sim-asset`) hosts two intentionally co-located layers at the root directory. Every AI agent (Cloud Brain, Local Executor, Codex, Claude Code, or AI Studio Build) MUST respect these boundaries:

## 1. Single Source of Truth (Python Skill)
- **Authoritative entry**: `SKILL.md` (single-file Cloud Brain entry; §4 is auto-locked by `scripts/sync_skill_contract.py`).
- **Authoritative implementation**: `scripts/` (`scripts/r2s_kit/`, `check_usd_physics_preflight.py`, `run_physics_gate.py`, `audit_asset_bundle.py`, `workflow_tools.py`, `render_delivery_card.py`, `sync_skill_contract.py`, `test_r2s_kit.py`), `assets/`, `references/`, and `evals/`.
- After ANY edit to `scripts/r2s_kit/` or `assets/*.template.json`, run:
  ```bash
  python3 scripts/sync_skill_contract.py --write
  python3 scripts/sync_skill_contract.py --check
  python3 scripts/test_r2s_kit.py
  ```
- Keep `SKILL.md` prose outside the `<!-- BEGIN:AUTO_CONTRACT -->` fence `<= 200` lines and total lines `<= 450`.

## 2. Companion Web Workbench (Intentionally Kept at Root)
- The following 8 root-level entries are **intentionally retained** for visual development and live preview inside AI Studio Build:
  `src/`, `server.ts`, `package.json`, `vite.config.ts`, `index.html`, `tsconfig.json`, `bun.lock`, `metadata.json`.
- **DO NOT delete or move** these 8 entries into a subdirectory (AI Studio Build requires them at the repository root to boot and sync).
- The web workbench is a companion UI only — it MUST NOT replace or diverge from the authoritative Python contracts in `scripts/r2s_kit/`.

## 3. Bidirectional Sync & Privacy Guardrails
- **Never drop `scripts/`** when syncing from AI Studio Build to GitHub, and **never drop the 8 workbench files** when pushing from local Git unless explicitly instructed by the maintainer.
- **Public privacy redline**: Never commit personal paths, device names, private repository/org identifiers, raw capture videos, `.exr` files, or API keys/tokens.
