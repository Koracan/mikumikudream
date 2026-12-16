# 9: analysis

**What to build:** Migrate all remaining entries in src/operators/ (bone_world_family, crossings_family, ik_chains_family, ik_driving, ik_snapshot, ik_solve, pose_cells, curve_plot_family) to the typed catalog pattern in 04. Preserve bounded groups, sparse vector validity, rules before landing, and all compound Python decoding.

**Blocked by:** 04 accepted by lead

**Status:** resolved

- [x] Use op:: aggregates, typed body/rules/helpers, MMDM_BIND and single declaration for each argument. Do not reconstruct Params or search names. Preserve typed writes, avoid buffering streamed large answers, use shared projection for native reports.
- [x] Own listed implementations and their private headers, catalog/analysis.inc and group-specific headers. Shared edits limited to adding includes in calls.h/catalog.inc and removing your own assembly lines in table.cpp/table_internal.h. No GUI, host, other groups or common framework edits without coordination.
- [x] Build both targets via mise run build. Verify CLI and GUI --api-json and --python-stub against original, exercise representative normal/edge cases. No full tier. Record precise coverage and checks here.

## Outcome

All eight entries migrated to `catalog/analysis.inc` through `MMDM_BIND`: `bone_world_matrices`, `crossings`, `ik_chains`, `_ik_driving`, `ik_snapshot`, `ik_solve`, `_hold_pose`, `curve_plot`. Shared edits are only the `analysis_calls.h` include in `calls.h`, the `analysis.inc` include in `catalog.inc`, and removal of the eight family assembly functions from `table.cpp`/`table_internal.h`. `analysis_calls.h` exposes `PlotPair`, `analysis_curve_help()` and the typed `PoseHeld` report (`rotation`, `projection`, `frame`) whose writer remains the single declaration and answer projection; projection still comes from `session::project_onto_fixed_axis`. Crossings and `ik_solve` rules stay on the rule path before landing; crossing groups/candidates bounds are validated before their sparse indices are read, and `bone_world_matrices` bounds its `Texts` count before indexing.

Checks:
- `CMAKE_BUILD_PARALLEL_LEVEL=3 mise run build`: CLI and GUI built.
- `--api-json`: CLI matched main `.tmp/static-before.json`; GUI matched main `.tmp/static-before-gui.json`; CLI `--python-stub` matched main `.tmp/static-before.py`.
- `mise run test --no-build -j 3 --pattern` over the analysis/IK/curve/hold tests: 22 modules, 182 passed, 0 failed/errored/skipped (including crossings, chains, IK snapshot/driving, hold pose, curve plots, answer help row and rest-of-surface).
- Typed C++ compile probe constructed and invoked all eight `op::` aggregates and checked `optional<PoseHeld>` readback; negative probes rejected missing required fields, integer given a float, bool/int type mismatches, wrong vector width, temporary string, and bool as number.
- CLI Python probes covered `curve_plot` normal/pointer/malformed length/range/handle, `ik_solve` neither/both/vector width/unknown chain and both goal forms on `arms-without-ik.pmx`, `crossings` rule values and Python decoder bounds, `bone_world_matrices`, `ik_chains`, and the `_hold_pose` report shape (normalized rotation + projection fields).
