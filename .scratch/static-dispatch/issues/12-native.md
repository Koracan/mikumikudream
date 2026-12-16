# 12: Native clients

**What to build:** Migrate all GUI C++ calls to op:: arguments and typed host/window entries. Remove GUI dynamic call wrappers, string parameter packing and per-beat lookup. Preserve last answer, errors, dispatch order and publication timing. See 03 for inventory. Own src/gui only.

**Blocked by:** 07–11

**Status:** resolved

- [x] No GUI Params, put_param, string-dispatched calls or operator table lookups. Finite selections use typed branches. No temporary text views that outlive a call.
- [x] Use native payloads instead of parsing intermediate JSON where available, especially curves, pose and export progress; retain text when itself required.
- [x] Build CLI and GUI and exercise UI actions, selectors, curve/pose/wheel and export progress. No full tier. Record exact checks.

Merged commit `160704c3` plus final removal `4998cfa8`. `src/gui` has no `Params`, `put_param`, dynamic `call(name, ...)`, or `OperatorTable::find`; all calls use typed `operators::op::` records and typed report fields (`StateReport`, key reports, `PoseHeld`, `ExportProgress`, beat). Build and 299 focused UI/runtime tests passed; CLI/GUI metadata and CLI stub match the baseline; final full-tier run passed 786/786.
