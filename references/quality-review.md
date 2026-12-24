# Bounded quality review for new/revised releases

The Brain predeclares the goal, task-specific acceptance bounds, stronger optimization targets and a small trial budget before tuning. Start with existing evidence; passing the hard gate triggers an opportunity review, not automatic completion. Test a worthwhile, authorized improvement; never run extra physics merely for a visual metric if physical equivalence is established. A simple composition may have zero extra trials with a specific no-benefit rationale. Do not invent a universal percentage.

The Executor measures the selected result and candidate(s) under matched conditions, reports evidence, regressions and cost. The Brain judges relevance/tradeoffs, rejects bad candidates and chooses the best acceptable version (not automatically the smallest number). Do not relax acceptance, target or budget after seeing the result without a documented user decision; preserve prior plan and evidence. For a blocked mandatory requirement the release remains HOLD, regardless of this review.

Before S4 new/revised release, put this JSON at `evidence/quality_review.json` using real values and sanitized, package-relative evidence files. Existing frozen assets remain read-only; do not backfill fictional receipts. For a first asset, baseline is the first evaluated draft. Metrics may cover visual, geometric, physical or composition properties as appropriate; keep units/direction consistent. Individual required native gates still apply. A genuinely infeasible optional improvement can be blocked with evidence, not marked tested.

Example (synthetic values and placeholder hash, not a release receipt):
```json
{
  "schema": "r2s-quality-review/v1",
  "goal": "Match relative brightness without clipping the desk.",
  "model_sha256": {"models/usd/model.usda": "<SHA256>", "models/mujoco/model.xml": "<SHA256>"},
  "max_trials": 2,
  "trials_run": 1,
  "budget_reason": "One local render adjustment; second only if useful.",
  "metrics": [
    {"name": "max_ratio_gap", "unit": "%", "direction": "min",
     "baseline": 5.93, "selected": 5.93, "acceptance": 15, "target": 3,
     "threshold_reason": "Case-specific engineering tolerance and stretch goal; not a standard.",
     "evidence": "evidence/comparison.json"}
  ],
  "opportunities": [
    {"action": "Adjust direction-light weights", "decision": "tested",
     "reason": "Candidate 3.072% misses target and worsens another view; retain stable.",
     "evidence": "evidence/comparison.json"}
  ],
  "stop_reason": "tradeoff",
  "stop_explanation": "Remaining tuning has low task value relative to the regression risk.",
  "evidence": {"evidence/comparison.json": "<SHA256 of actual file>"}
}
```
Generate `model_sha256` from the actual version using `local_model_hashes(version_dir)` in `scripts/evidence_binding.py`; it hashes all local model files, including browser/Eden projections if present. This binds the review to selected local model bytes, not recursive World dependencies; the consumer closure gate still binds those. Explain each threshold and target source in `threshold_reason`, including why equality is appropriate. Use `direction: min|max`; every selected metric must pass its acceptance bound, and a worse-than-baseline selected value needs explicit `tradeoff`. The target cannot be weaker than acceptance (equality is valid for exact/discrete constraints). Every opportunity must be resolved as `tested`, `not_worthwhile` or `blocked` with reasons and evidence. A still-promising pending opportunity fails. If target is not met, explain which allowed stop reason applies. `target_met` requires every target; `budget_exhausted` requires the declared budget to be exhausted. Merely passing acceptance is not a reason.

Run `python3 scripts/workflow_tools.py quality-check --version-dir <ver>` before release; nonzero means HOLD. Standalone stable scorecard sync also enforces it before writing. For World/complex consumers invoke the same command at S4 in addition to the consumer's closure/physics/strict-package gate. Include the receipt in normal package checksums, not as an alternative to them. Read-only historical inspection is unchanged.

The checker verifies finite metrics, threshold arithmetic, decision completeness, trial count, selected model bytes and referenced evidence hashes. It cannot prove a rationale is honest, a measurement scientifically valid, a plan was frozen before the trial, or that a candidate was globally optimal. Brain/independent reviewer must inspect actual evidence and scope. Do not claim a fresh AI Studio behavioral improvement unless separately tested.
