"""CPU-only behavior probes: no real asset modification or native GPU execution."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from subprocess import CompletedProcess

from evidence_binding import snapshot, receipt_status
from workflow_tools import cmd_sync, cmd_run_bound
from render_delivery_card import main as render_card
from test_quality_review import fixture, save

ROOT = Path(__file__).resolve().parent.parent


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.v = Path(tmp.name)
        self.u = self.v / "models/usd/model.usda"
        self.m = self.v / "models/mujoco/model.xml"
        self.e = self.v / "evidence"
        for p in (self.u.parent, self.m.parent, self.e):
            p.mkdir(parents=True)
        self.u.write_text("#usda 1.0\n")
        self.m.write_text("<mujoco><worldbody/></mujoco>")
        self.sc = self.v / "provenance_scorecard.json"
        shutil.copy2(ROOT / "assets/provenance_scorecard.template.json", self.sc)
        self.raw = self.v / "fresh.json"

    def write(self, path, data):
        path.write_text(json.dumps(data))

    def mj(self, binding=True):
        data = {"overall_status": "PASS", "mode": "static_support", "mujoco_version": "fixture", "tests": {k: {"status": "PASS", "summary": "fixture"} for k in ("T1_rest_3s", "T2_top_load_stability")}}
        if binding:
            data["input_binding"] = {"engine": "mujoco", "model_sha256": snapshot(self.v)}
        self.write(self.e / "physics_selfcheck.json", data)

    def native(self):
        # A mocked native runner tests the adapter only; NOT native execution evidence.
        def run(*args, **kwargs):
            self.write(self.raw, {"run_id": "fixture-run", "runtime": {"isaacsim_version": "fixture"}, "isaac_physx": {"static": {"status": "PASS"}}})
            return CompletedProcess([], 0)
        with patch("workflow_tools.subprocess.run", side_effect=run):
            self.assertEqual(cmd_run_bound(self.v, self.raw, ["native-fixture", "--static-usd", str(self.u), "--out", str(self.raw), "--run-id", "fixture-run", "--strict-support"]), 0)

    def test_fresh_stale_and_skip(self):
        self.mj()
        self.native()
        cmd_sync(self.v)
        self.assertEqual(json.loads(self.sc.read_text())["physics_gate"]["isaac_native_physx"], "PASS")
        self.assertEqual(render_card(["--scorecard", str(self.sc), "--validate-only"]), 0)
        (self.v / "README.md").write_text("docs only")
        (self.v / "models/glb").mkdir()
        (self.v / "models/glb/preview.glb").write_bytes(b"preview")
        self.assertEqual(receipt_status(self.v, "physics_selfcheck.json", "mujoco"), "PASS")
        self.u.write_text("#usda 1.0\n# changed")
        self.assertEqual(render_card(["--scorecard", str(self.sc), "--validate-only"]), 1)
        cmd_sync(self.v)
        pg = json.loads(self.sc.read_text())["physics_gate"]
        self.assertEqual((pg["overall_status"], pg["isaac_native_physx"]), ("HOLD", "HOLD"))
        self.assertEqual(render_card(["--scorecard", str(self.sc), "--validate-only"]), 0)
        self.mj()
        cmd_sync(self.v, skip_mujoco=True)
        self.assertEqual(json.loads(self.sc.read_text())["physics_gate"]["overall_status"], "NOT_RUN")

    def test_legacy_and_stable(self):
        self.mj(False)
        self.write(self.e / "isaac_physx_selfcheck.json", {"overall_status": "PASS"})
        cmd_sync(self.v)
        pg = json.loads(self.sc.read_text())["physics_gate"]
        self.assertEqual((pg["overall_status"], pg["isaac_native_physx"]), ("HOLD", "HOLD"))
        sc = json.loads(self.sc.read_text())
        sc["asset"]["version_tag"] = "stable"
        self.write(self.sc, sc)
        before = self.sc.read_bytes()
        with self.assertRaisesRegex(ValueError, "stable"):
            cmd_sync(self.v)
        self.assertEqual(self.sc.read_bytes(), before)

    def test_stable_sync_requires_quality_decision_even_with_dual_pass(self):
        self.mj()
        self.native()
        sc = json.loads(self.sc.read_text())
        sc["asset"]["version_tag"] = "stable"
        self.write(self.sc, sc)
        before = self.sc.read_bytes()
        with self.assertRaisesRegex(ValueError, "quality_review"):
            cmd_sync(self.v)
        self.assertEqual(self.sc.read_bytes(), before)
        doc = fixture(self.v)
        doc["stop_reason"] = "target_met"  # false green: selected 5.93 > target 3
        save(self.v, doc)
        with self.assertRaisesRegex(ValueError, "target not met"):
            cmd_sync(self.v)
        self.assertEqual(self.sc.read_bytes(), before)
        doc["stop_reason"] = "tradeoff"
        save(self.v, doc)
        cmd_sync(self.v)
        self.assertEqual(json.loads(self.sc.read_text())["physics_gate"]["isaac_native_physx"], "PASS")

    def test_external_dependency_and_stale_raw(self):
        self.u.write_text("#usda 1.0\n@../../outside.usda@")
        with self.assertRaisesRegex(ValueError, "dependency"):
            snapshot(self.v)
        self.u.write_text("#usda 1.0\n")
        self.raw.write_text("{}")
        with self.assertRaisesRegex(ValueError, "fresh"):
            cmd_run_bound(self.v, self.raw, ["native-fixture"])

    def test_native_input_changes(self):
        def run(*args, **kwargs):
            self.u.write_text("#usda 1.0\n# changed")
            self.write(self.raw, {})
            return CompletedProcess([], 0)
        with patch("workflow_tools.subprocess.run", side_effect=run):
            with self.assertRaisesRegex(ValueError, "changed"):
                cmd_run_bound(self.v, self.raw, ["native-fixture", "--static-usd", str(self.u), "--out", str(self.raw), "--run-id", "fixture-run", "--strict-support"])
        self.assertFalse((self.e / "isaac_physx_selfcheck.json").exists())


if __name__ == "__main__":
    unittest.main()
