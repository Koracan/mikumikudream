# 7: editing

**What to build:** Migrate all remaining entries in src/operators/ (edit_writes, key_writes, record_writes, value_writes, ik_writes, key_reads, external_parents, gesture_writes) to the typed catalog pattern in 04. Own edit_writes_internal.h and model_of_this_call. Preserve separate bone vs camera curve types, sparse maps, false vs omitted. Reserve delete_ spelling for external_parent.delete.

**Blocked by:** 04 accepted by lead

**Status:** resolved

- [x] Use op:: aggregates, typed body/rules/helpers, MMDM_BIND and single declaration for each argument. Do not reconstruct Params or search names. Preserve typed writes, avoid buffering streamed large answers, use shared projection for native reports.
- [x] Own listed implementations and their private headers, catalog/editing.inc and group-specific headers. Shared edits limited to adding includes in calls.h/catalog.inc and removing your own assembly lines in table.cpp/table_internal.h. No GUI, host, other groups or common framework edits without coordination.
- [x] Build both targets via mise run build. Verify CLI and GUI --api-json and --python-stub against original, exercise representative normal/edge cases. No full tier. Record precise coverage and checks here.

## Answer

All 26 entries of the eight assigned families moved to op:: aggregates, catalog/editing.inc, typed reports and MMDM_BIND; their old assembly registrations are removed. Reports are native types in editing_calls.h and write through the existing shared fact projections where one exists. Bone and camera curve inputs stay separate sparse typed maps (BoneCurves and CameraCurves), and optional switches keep presence distinct from false. model_of_this_call now takes the typed optional model. The key reads expose typed reports with found(), records, the optional key frame and interpolation_from_file() for the bone report; the GUI still reads the same JSON shape.

## Checks

- `CMAKE_BUILD_PARALLEL_LEVEL=3 mise run build` built CLI and GUI. `mise run lint` passed.
- CLI `--api-json` matched main `.tmp/static-before.json`; GUI `--api-json` matched `.tmp/static-before-gui.json` (the expected CPU/GPU device difference is in the baseline). CLI `--python-stub` matched `.tmp/static-before.py`.
- Targeted `mise run test --no-build -j 3 --pattern <module>` ran 35 modules, 272 cases passed, 0 failed, 0 errored, 0 skipped: test_51, 52, 86, 92, 97, 100, 101, 112, 113, 114, 120, 121, 122, 123, 124, 126, 132, 143, 144, 145, 146 (both), 147, 161, 162, 163, 164, 165, 166, 168, 169, 181, 185, 186, 187. test_186 was adapted to accept the generated `_invoke_*` native adapters beside `_call`. No full tier.
