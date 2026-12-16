# 10: files

**What to build:** Migrate all remaining entries in src/operators/ (export_family, loaders_family, scene_family, writing_family, json_echo) to the typed catalog pattern in 04. Keep recursive JSON and nested reentrant export calls; migrate operator bodies not GUI/host.

**Blocked by:** 04 accepted by lead

**Status:** resolved

- [x] Use op:: aggregates, typed body/rules/helpers, MMDM_BIND and single declaration for each argument. Do not reconstruct Params or search names. Preserve typed writes, avoid buffering streamed large answers, use shared projection for native reports.
- [x] Own listed implementations and their private headers, catalog/files.inc and group-specific headers. Shared edits limited to adding includes in calls.h/catalog.inc and removing your own assembly lines in table.cpp/table_internal.h. No GUI, host, other groups or common framework edits without coordination.
- [x] Build both targets via mise run build. Verify CLI and GUI --api-json and --python-stub against original, exercise representative normal/edge cases. No full tier. Record precise coverage and checks here.

## Coverage

Migrated `export_progress`, `cancel_export`, `export_baked_vmd`, `new_project`, `open_project`, `open_motion`, `open_camera`, `add_model`, `delete_model`, `move_model`, `save_project`, `export_camera`, `_generate_fixtures`, and `_json_echo` to `catalog/files.inc` with typed bodies and `MMDM_BIND`. Native reports live in `file_calls.h`: `ExportProgress`/`ExportProduct` moved from `reading_text.h` with shared `write(OperatorData)`, and `ExportProgress` is the typed report for the three export operators and the GUI popup reading. `_json_echo` stays a streaming `NoReport` writer with its existing recursive declaration shape. `ExportTable` includes `file_calls.h`; remaining users were not changed.

## Checks

- `CMAKE_BUILD_PARALLEL_LEVEL=2 mise run build` passed for CLI and GUI.
- CLI `--api-json` and GUI `--api-json` matched main `.tmp/static-before.json` and `.tmp/static-before-gui.json` byte for byte; CLI `--python-stub` matched `.tmp/static-before.py` byte for byte.
- `mise run test --no-build -j 2 --pattern` over 15 targeted modules covering files/project/export/fixtures/json/motion: 130 passed, 0 failed, 0 skipped.
- Direct CLI Python probe passed normal and edge cases for every migrated entry: new_project aspect 2 and aspect 0 refusal; recursive _json_echo plus odd-hex and malformed JSON refusals; _generate_fixtures over assets/specs (12 specs / 24 outputs); add_model, move_model (including same-position refusal), delete_model; open_motion/open_camera/export_camera with empty-path refusal; save_project binary, text, and bad-encoding refusal; open_project both encodings and empty-path refusal; export_progress/cancel_export no-flight refusals; export_baked_vmd empty-paths refusal and one-model bake reaching finished/ok with product and manifest.
- `git diff --check` clean.
