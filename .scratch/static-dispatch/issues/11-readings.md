# 11: readings

**What to build:** Migrate all remaining entries in src/operators/ (state_family, row_model, digest_family, ledger_family, frame_family, view_reads) to the typed catalog pattern in 04. Keep _no_op migrated; preserve heterogeneous data and cost. Provide typed frame reports sharing existing writer where sensible.

**Blocked by:** 04 accepted by lead

**Status:** ready-for-agent

- [ ] Use op:: aggregates, typed body/rules/helpers, MMDM_BIND and single declaration for each argument. Do not reconstruct Params or search names. Preserve typed writes, avoid buffering streamed large answers, use shared projection for native reports.
- [ ] Own listed implementations and their private headers, catalog/readings.inc and group-specific headers. Shared edits limited to adding includes in calls.h/catalog.inc and removing your own assembly lines in table.cpp/table_internal.h. No GUI, host, other groups or common framework edits without coordination.
- [ ] Build both targets via mise run build. Verify CLI and GUI --api-json and --python-stub against original, exercise representative normal/edge cases. No full tier. Record precise coverage and checks here.
