# real-to-sim-asset

Real-to-Sim Asset Skill v2.1 (`/no-prose` single-file Cloud Brain entry) for producing reproducible G2/P2 simulation assets (OpenUSD + MuJoCo MJCF + GLB + transparent delivery card) across `static_support` (tables, racks, cage doors, flow-rack rollers) and `dynamic_prop` (cardboard boxes, compliant frame fabric boxes), with a guided blind-then-reflect workflow and mandatory dual-engine verification (MuJoCo + native Isaac Sim PhysX).

## Cloud-brain entry (single file)

- [SKILL.md](./SKILL.md) — guided `S0–S4` workflow, split-brain handoff, hard commands, AND auto-synced §4 contract block (all 6 Dataclasses, `exporters.py` `PUBLIC_API` signatures, and compact JSON schemas locked via `sync_skill_contract.py`)

## Toolkit and scripts

- [scripts/r2s_kit/contract.py](./scripts/r2s_kit/contract.py) — typed schemas (`ASSET_MODES`, `CollisionPrim` sphere/capsule & `engine_override`, `PhysicsMaterialDef` compliant/rolling fields, `JointDef.passive_free`), method disclosure keys and USD preflight thresholds
- [scripts/r2s_kit/exporters.py](./scripts/r2s_kit/exporters.py) — reusable NumPy geometry builders (`make_box`, `make_cylinder`, `make_sphere`, `make_capsule`, `make_rounded_rect_prism`, `make_prism_xz`) and OpenUSD/MJCF/GLB/PNG exporters
- [scripts/sync_skill_contract.py](./scripts/sync_skill_contract.py) — deterministic `--write` / `--check` syncer that locks `SKILL.md` §4 against live Python contracts and templates (`<= 200` prose lines, `<= 450` total lines)
- [scripts/check_usd_physics_preflight.py](./scripts/check_usd_physics_preflight.py) — fast static USD checks (`--mode auto|static_support|dynamic_prop`, prim names, inertia, physics materials, friction parity, vertical driven prismatic gravity sag, `passive_free` allowance, `usdchecker`)
- [scripts/run_physics_gate.py](./scripts/run_physics_gate.py) — deterministic MuJoCo 500 Hz `static_support` & `dynamic_prop` probes
- [scripts/audit_asset_bundle.py](./scripts/audit_asset_bundle.py) — bundle size, required artifacts, forbidden files and privacy scan
- [scripts/workflow_tools.py](./scripts/workflow_tools.py) — `snapshot-blind`, `reflect`, `sanitize-isaac`, `sync`, and `status` badge
- [scripts/render_delivery_card.py](./scripts/render_delivery_card.py) — validates the scorecard and renders `DELIVERY_CARD.md` with dual-engine status banner
- [scripts/test_r2s_kit.py](./scripts/test_r2s_kit.py) — v2.1 regression suite (contract sync, desk backward compat, dynamic compliant box, free roller + cross-engine collision override, full-repo privacy scan)
- [scripts/selftest_skill.py](./scripts/selftest_skill.py) — legacy v2.0 compatibility self-test

## References, templates and evals

- [AGENTS.md](./AGENTS.md) — repository rules for AI agents (Python Skill vs companion web workbench boundaries)
- [references/](./references) — G0–G3/P0–P3 definitions, friction & domain-randomization priors, modeling backend trade-offs
- [assets/](./assets) — `spec.template.json` and `provenance_scorecard.template.json`
- [evals/evals.json](./evals/evals.json) — evaluation cases
- [隐私与权限.md](./隐私与权限.md) — public content boundaries and contribution rules

## Companion web workbench (intentional root files)

The root directory intentionally keeps 8 frontend/server entries (`src/`, `server.ts`, `package.json`, `vite.config.ts`, `index.html`, `tsconfig.json`, `bun.lock`, `metadata.json`) so this repository can be opened, edited, and previewed directly in AI Studio Build. They do **not** affect the pure-Python Skill runtime; `SKILL.md` + `scripts/` remain the single source of truth for asset generation and dual-engine physics verification. Do not delete or move these files into a subfolder if AI Studio Build sync is still used.

## Quick verification

```bash
python3 -m py_compile scripts/r2s_kit/*.py scripts/*.py
python3 scripts/sync_skill_contract.py --check
python3 scripts/test_r2s_kit.py
```

MuJoCo PASS without native Isaac Sim PhysX is visibly stamped as an unfinished draft; both engines PASS for graduation.
