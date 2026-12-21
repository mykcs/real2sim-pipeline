# real-to-sim-asset

Real-to-Sim Asset Skill v2.0 (`/no-prose` code-first edition) for producing reproducible G2/P2 simulation assets (OpenUSD + MuJoCo MJCF + GLB + transparent delivery card) from capture videos, with a guided blind-then-reflect workflow and mandatory dual-engine verification (MuJoCo + native Isaac Sim PhysX).

## Cloud-brain entry (2 files)

- [SKILL.md](./SKILL.md) — guided S0–S4 workflow, routing, split-brain handoff and hard commands
- [scripts/r2s_kit/contract.py](./scripts/r2s_kit/contract.py) — typed schemas, method disclosure keys and USD physics preflight thresholds

## Toolkit and scripts

- [scripts/r2s_kit/exporters.py](./scripts/r2s_kit/exporters.py) — reusable NumPy geometry builders and OpenUSD/MJCF/GLB/PNG exporters
- [scripts/check_usd_physics_preflight.py](./scripts/check_usd_physics_preflight.py) — fast static USD checks (prim names, inertia, physics materials, friction parity, gravity sag, usdchecker)
- [scripts/run_physics_gate.py](./scripts/run_physics_gate.py) — deterministic MuJoCo 500 Hz static/dynamic probes
- [scripts/audit_asset_bundle.py](./scripts/audit_asset_bundle.py) — bundle size, required artifacts, forbidden files and privacy scan
- [scripts/workflow_tools.py](./scripts/workflow_tools.py) — status badge, blind-vs-measured reflection, Isaac evidence sanitization and scorecard sync
- [scripts/render_delivery_card.py](./scripts/render_delivery_card.py) — validates the scorecard and renders the delivery card with dual-engine status banner
- [scripts/selftest_skill.py](./scripts/selftest_skill.py) — one-command skill self-test

## References, templates and evals

- [references/](./references) — G0–G3/P0–P3 definitions, friction & domain-randomization priors, modeling backend trade-offs
- [assets/](./assets) — `spec.template.json` and `provenance_scorecard.template.json`
- [evals/evals.json](./evals/evals.json) — evaluation cases
- [隐私与权限.md](./隐私与权限.md) — public content boundaries and contribution rules

## Quick verification

```bash
python3 -m py_compile scripts/r2s_kit/*.py scripts/*.py
python3 scripts/selftest_skill.py
```

MuJoCo PASS without native Isaac Sim PhysX is visibly stamped as an unfinished draft; both engines PASS for graduation.
