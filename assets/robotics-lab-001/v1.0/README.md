# Robotics lab shell · v1.0 stable

This is the calibrated matless shell. The OpenUSD package has four area lights and the MuJoCo package has five directional lights. The meshes, textures and 26 colliders retain the established shell geometry.

Use `models/usd/robotics_lab_001.usda` or `models/mujoco/robotics_lab_001.xml`. The images in `renders/` were produced by the indicated native engine. Relative visual checks passed. Absolute illuminance remains unmeasured.

The paired stable scene is `robotics-lab-world-001@v1.0`. Its composition and furniture dependencies are delivered through the lab asset collection. This public asset directory contains the standalone shell.

See `evidence/release_input_binding.json` for the current model hashes, native World tabletop receipt digest and previous public revision. The prior pinned World used the original shell bytes; this visual-only revision preserves physical fields and collision geometry. Earlier standalone support receipts are available in Git history.

2026-12-23 visual refinement: same-camera native engine render, UV-preserving wall/floor textures, and calibrated appearance. MuJoCo raw linear PNGs have _linear suffix; display PNGs use the standard sRGB transfer. Earlier physical receipts were not rerun; see evidence/visual_parity.json.
