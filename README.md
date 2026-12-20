# real-to-sim-asset

A 2026 `agentskills.io`-style skill for producing reproducible Real-to-Sim robot simulation assets (OpenUSD + MJCF + GLB), running deterministic bundle audits and MuJoCo physics gates, and rendering transparent delivery scorecards.

## Entry points

- Skill instructions: [SKILL.md](./SKILL.md)
- Deterministic scripts: [scripts/](./scripts)
- On-demand references: [references/](./references)
- JSON templates: [assets/](./assets)
- Evaluation cases: [evals/evals.json](./evals/evals.json)
- Privacy & permissions: [隐私与权限.md](./隐私与权限.md)

## Quick verification

```bash
python3 scripts/audit_asset_bundle.py --asset-dir <version-dir> --max-mb 10.0 --output <audit.json>
python3 scripts/run_physics_gate.py --mjcf <model.xml> --mode dynamic_prop --output <physics_selfcheck.json>
python3 scripts/render_delivery_card.py --scorecard <provenance_scorecard.json> --output <DELIVERY_CARD.md>
```

Isaac Sim native PhysX is reported as `NOT_RUN` unless explicitly executed in an Isaac Sim environment.
