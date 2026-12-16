# 8: viewport

**What to build:** Migrate all remaining entries in src/operators/ (view_writes, picture, rig_family, viewport_steps) to the typed catalog pattern in 04. Own picture.h and shared canvas helper, renderer bootstrap. Preserve late CLI/GUI device metadata, pick null data, ten fields, stateful viewport and set_view.

**Blocked by:** 04 accepted by lead

**Status:** resolved

- [x] Use op:: aggregates, typed body/rules/helpers, MMDM_BIND and single declaration for each argument. Do not reconstruct Params or search names. Preserve typed writes, avoid buffering streamed large answers, use shared projection for native reports.
- [x] Own listed implementations and their private headers, catalog/viewport.inc and group-specific headers. Shared edits limited to adding includes in calls.h/catalog.inc and removing your own assembly lines in table.cpp/table_internal.h. No GUI, host, other groups or common framework edits without coordination.
- [x] Build both targets via mise run build. Verify CLI and GUI --api-json and --python-stub against original, exercise representative normal/edge cases. No full tier. Record precise coverage and checks here.

## Answer

Migrated 24 entries (set_preview, set_render_device, attach_view, discard_candidate_pose, _move_view, play_pause, _select_bone, _select_key, _select_keys, clear_key_selection, _select_model, select_row, switch_panel, render_display, pick, render_frame, _pixel_of, properties, _handles, _model_usage, dump_bones, beat, _pointer_step, _drag_key); set_view stays on the shared framing helper. All take op:: aggregates and typed bodies with owned reports (or NoReport with report type) and declare_report; no Params reads remain in the four family files. Added viewport_catalog.h for report types and typed catalog metadata helpers, catalog/viewport.inc for single field declarations, typed canvas helper in picture.h, and CPU renderer bootstrap before render_frame device metadata. Removed the four family assembly functions from table.cpp/table_internal.h.

Checks:

- CMAKE_BUILD_PARALLEL_LEVEL=3 mise run build: CLI and GUI linked.
- CLI --api-json is byte-identical to .tmp/static-before.json; GUI --api-json is byte-identical to .tmp/static-before-gui.json; CLI --python-stub is byte-identical to .tmp/static-before.py.
- mise run test --no-build -j 3 --pattern 'test_113_*.py|test_115_*.py|test_169_*.py|test_171_*.py|test_186_*.py|test_97_*.py|test_140_*.py|test_102_*.py|test_103_*.py|test_112_*.py': 59 passed, 1 failed. The failure is the pre-existing core seam issue in test_186_the_signature_is_a_signature: it asserts only ['_call'] is a non-Python-function module attribute, while core already installs _invoke_camera_set_key/_invoke__no_op/_invoke_push_checkpoint/_invoke_undo/_invoke_redo; viewport adds more _invoke_* names of the same kind.
- A CLI Python probe exercised 64 normal and edge calls across all migrated entries including invalid names/modes/canvas/pixel, no-canvas refusals, set_view, render_frame CPU/part-colours refusal/empty output, beat stateful batch, pick 20 fields with t null on a miss, _pixel_of, dump_bones format refusal, drag keys and pointer steps. All 64 checks passed.
