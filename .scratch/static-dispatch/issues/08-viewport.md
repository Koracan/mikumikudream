# 8: viewport

**What to build:** Migrate all remaining entries in src/operators/ (view_writes, picture, rig_family, viewport_steps) to the typed catalog pattern in 04. Own picture.h and shared canvas helper, renderer bootstrap. Preserve late CLI/GUI device metadata, pick null data, ten fields, stateful viewport and set_view.

**Blocked by:** 04 accepted by lead

**Status:** ready-for-agent

- [ ] Use op:: aggregates, typed body/rules/helpers, MMDM_BIND and single declaration for each argument. Do not reconstruct Params or search names. Preserve typed writes, avoid buffering streamed large answers, use shared projection for native reports.
- [ ] Own listed implementations and their private headers, catalog/viewport.inc and group-specific headers. Shared edits limited to adding includes in calls.h/catalog.inc and removing your own assembly lines in table.cpp/table_internal.h. No GUI, host, other groups or common framework edits without coordination.
- [ ] Build both targets via mise run build. Verify CLI and GUI --api-json and --python-stub against original, exercise representative normal/edge cases. No full tier. Record precise coverage and checks here.
