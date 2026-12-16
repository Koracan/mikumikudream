# 11: readings

**What to build:** Migrate all remaining entries in src/operators/ (state_family, row_model, digest_family, ledger_family, frame_family, view_reads) to the typed catalog pattern in 04. Keep _no_op migrated; preserve heterogeneous data and cost. Provide typed frame reports sharing existing writer where sensible.

**Blocked by:** 04 accepted by lead

**Status:** resolved

- [x] Use op:: aggregates, typed body/rules/helpers, MMDM_BIND and single declaration for each argument. Do not reconstruct Params or search names. Preserve typed writes, avoid buffering streamed large answers, use shared projection for native reports.
- [x] Own listed implementations and their private headers, catalog/readings.inc and group-specific headers. Shared edits limited to adding includes in calls.h/catalog.inc and removing your own assembly lines in table.cpp/table_internal.h. No GUI, host, other groups or common framework edits without coordination.
- [x] Build both targets via mise run build. Verify CLI and GUI --api-json and --python-stub against original, exercise representative normal/edge cases. No full tier. Record precise coverage and checks here.
## Answer

Migrated state, _phases, _appearance, evidence, row_model, digest, timeline, _derived_store, _derived_store_budget,
_world_diagnostics, _fail_on_purpose, reset_physics, set_frame, step_frame, set_start_frame, _display_switches,
_panel_switches and playback into catalog/readings.inc with MMDM_BIND bodies. _no_op stays on its existing typed
binding. The six family assembly functions and their table_internal.h declarations/table.cpp adds are removed.
StateReport owns the projected SessionStateCells and save point and writes the existing session_state_cells_into
projection; state returns Result<StateReport> with report->cells.dirty available. set_frame, step_frame and
set_start_frame return typed reports that share the existing move/step/start-frame writers. Other answers stream
through their existing writers and declaring sinks. All descriptions, help text, defaults, choices and order match
the previous metadata.

Checks: CMAKE_BUILD_PARALLEL_LEVEL=3 mise run build passed both targets. CLI --api-json matched
.tmp/static-before.json byte for byte; GUI --api-json matched .tmp/static-before-gui.json byte for byte; CLI
--python-stub matched .tmp/static-before.py byte for byte; CLI vs GUI --api-json differed only in
render_frame.device (cpu versus cpu,gpu). Python smoke scripts calling every migrated entry in normal and refusal
paths matched the main executable (only timing counters and profile path length differed). mise run test --no-build
--jobs 3 --pattern: test_52, test_56, test_185, test_186, test_187, test_148, test_51, test_100, test_105, test_91
(67 passed, 1 failed); test_81, test_83, test_84, test_85, test_86, test_103, test_104, test_114, test_119,
test_139, test_140, test_141, test_142, test_143, test_144, test_145, test_148, test_163, test_167, test_168,
test_169, test_177, test_188 (151 passed). The sole failure is test_186's assertion that the ops module carries only
Python functions and _call; the typed generated defs install private _invoke_* fastcall adapters (already present
for the six static-core entries before this slice). No full tier was run.
