"""Independent decision-gate fixtures. No physical experiment or asset writes."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from quality_review import check_quality_review
from evidence_binding import local_model_hashes


def fixture(root):
    model = root / "models/usd/model.usda"
    model.parent.mkdir(parents=True, exist_ok=True)
    if not model.exists():
        model.write_text("#usda 1.0\n")
    path = root / "evidence/comparison.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text('{"baseline": 5.93, "candidate": 3.072}')
    rel = path.relative_to(root).as_posix()
    return {
        "schema": "r2s-quality-review/v1", "goal": "native relative brightness",
        "model_sha256": local_model_hashes(root), "max_trials": 2, "trials_run": 1, "budget_reason": "small local tuning trial",
        "metrics": [{"name": "gap", "unit": "%", "direction": "min", "baseline": 5.93,
                     "selected": 5.93, "acceptance": 15, "target": 3, "evidence": rel,
                     "threshold_reason": "fixture engineering acceptance and stronger target"}],
        "opportunities": [{"action": "vary light weights", "decision": "tested",
                           "reason": "candidate worsened another view", "evidence": rel}],
        "stop_reason": "tradeoff", "stop_explanation": "retain prior acceptable release",
        "evidence": {rel: hashlib.sha256(path.read_bytes()).hexdigest()},
    }


def save(root, doc):
    (root / "evidence/quality_review.json").write_text(json.dumps(doc))


class QualityReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.doc = fixture(self.root)

    def check(self, doc=None):
        save(self.root, self.doc if doc is None else doc)
        check_quality_review(self.root)

    def test_valid_tradeoff(self):
        self.check()

    def test_valid_target_and_max_direction(self):
        self.doc["metrics"][0].update(direction="max", unit="ratio", baseline=0.7,
                                      selected=0.9, acceptance=0.8, target=0.9)
        self.doc["stop_reason"] = "target_met"
        self.check()

    def test_simple_composition_no_extra_trial(self):
        self.doc.update(max_trials=0, trials_run=0, stop_reason="target_met")
        self.doc["metrics"][0].update(name="extra_shell_instances", unit="count",
                                      baseline=1, selected=0, acceptance=0, target=0)
        self.doc["opportunities"][0].update(decision="not_worthwhile", reason="exact removal; additional changes out of scope")
        self.check()

    def test_reject_false_green(self):
        cases = [
            ("mere pass", lambda d: d.update(stop_reason="acceptance_passed")),
            ("missing review", lambda d: d.update(opportunities=[])),
            ("pending opportunity", lambda d: d["opportunities"][0].update(decision="pending")),
            ("rounding hides target miss", lambda d: (d.update(stop_reason="target_met"), d["metrics"][0].update(selected=3.072))),
            ("relaxed target", lambda d: d["metrics"][0].update(target=16)),
            ("failed hard gate", lambda d: d["metrics"][0].update(selected=15.01)),
            ("regression", lambda d: d["metrics"][0].update(selected=6)),
            ("unbounded", lambda d: d.update(trials_run=3)),
            ("false exhaustion", lambda d: d.update(stop_reason="budget_exhausted")),
            ("false blocker", lambda d: d.update(stop_reason="blocked")),
            ("missing evidence", lambda d: d["metrics"][0].update(evidence="missing.json")),
            ("fake number", lambda d: d["metrics"][0].update(selected=True)),
            ("nonfinite", lambda d: d["metrics"][0].update(selected=float("nan"))),
            ("no threshold rationale", lambda d: d["metrics"][0].pop("threshold_reason")),
            ("no metrics", lambda d: d.update(metrics=[])),
        ]
        for title, mutate in cases:
            with self.subTest(title=title):
                doc = copy.deepcopy(self.doc)
                mutate(doc)
                with self.assertRaises(ValueError):
                    self.check(doc)

    def test_changed_model_rejects_copied_receipt(self):
        self.check()
        (self.root / "models/usd/model.usda").write_text("#usda 1.0\n# changed")
        with self.assertRaisesRegex(ValueError, "model input hash mismatch"):
            check_quality_review(self.root)

    def test_evidence_hash_and_missing_receipt(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            check_quality_review(self.root)
        self.check()
        (self.root / "evidence/comparison.json").write_text("changed")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            check_quality_review(self.root)


if __name__ == "__main__":
    unittest.main()
