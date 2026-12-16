# 12: Native clients

**What to build:** Migrate all GUI C++ calls to op:: arguments and typed host/window entries. Remove GUI dynamic call wrappers, string parameter packing and per-beat lookup. Preserve last answer, errors, dispatch order and publication timing. See 03 for inventory. Own src/gui only.

**Blocked by:** 07–11

**Status:** ready-for-agent

- [ ] No GUI Params, put_param, string-dispatched calls or operator table lookups. Finite selections use typed branches. No temporary text views that outlive a call.
- [ ] Use native payloads instead of parsing intermediate JSON where available, especially curves, pose and export progress; retain text when itself required.
- [ ] Build CLI and GUI and exercise UI actions, selectors, curve/pose/wheel and export progress. No full tier. Record exact checks.
