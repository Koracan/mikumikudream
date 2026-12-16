# 06: acceptance

**What to build:** Verify integrated static dispatch, document evidence on this ticket and close or stop honestly.

**Blocked by:** 05

**Status:** resolved

- [x] Record build, full-tier readings compare table, before/after dispatch measurements, coverage and every out-of-scope item against current files.
- [x] Record verdict and evidence here.

### Verdict
GO for the complete static operator dispatch. Final code commit `4998cfa8` (clean tree at test time); `mise run build` passes CLI and GUI, and `mise run test --tier full -j 12` (build parallelism 4) passes all 786 cases. All 96 operators are in one typed catalog with 96 unique binds; no static path searches names, builds generic `Params`, calls erased implementations, or exposes numeric IDs.

### Full-tier comparison
Baseline `build/test-results/20261216T153942Z-full-j2.jsonl` at `3f1f8817`: cases=786 passed=786 failed=0 errored=0 skipped=0 unknown=0. Final `build/test-results/20261216T182127Z-full-j12.jsonl` at `4998cfa8`: same 786/786 with zero failures/skips. `readings compare` folded 786 identical cases, 0 only in baseline, 0 only in candidate; the only contract value change is the runner jobs field (2 -> 12), and elapsed differences are outside the timing contract.

### Measurements
Paired ABBA `one_call_cost` on CPU 0 with 7 rounds x 51 calls, same build directory and session: `_no_op` Python median 0.7 us (baseline A1/A2: 0.7/0.7), 0.4 us (final B1/B2: 0.4/0.4). Unchanged/noisy arms medians baseline vs final: `_select_key` 9.7/9.6 vs 9.5/9.7 us; `set_frame` 5.2/5.1 vs 4.7/4.6 us; `motion_set_key` 14.5/14.5 vs 14.2/13.7 us. Native `_no_op` in one open scope with null sink, 7 x 200,000 calls on CPU 0: 115.1 ns by name, 33.7 ns pre-bound, 35.8 ns typed, recorded in ticket 04. Static dispatch removes lookup and does not claim to beat pre-binding. Exact files: `build/bench-results/20261216T182221Z`, `182224Z`, `182227Z`, `182229Z` `-one_call_cost.jsonl`.

### Coverage and out of scope audit
Catalog: `src/operators/catalog.inc` includes 8 group catalogs totaling 96 `MMDM_CALL` declarations and 96 `MMDM_BIND` definitions (63 promised names); metadata lookup remains only for table enumeration, CLI name classification, API/stub rendering, and one-time Python module binding. `getattr(mmdm.ops, name)` still supports runtime Python names through generated typed wrappers.

- Python contracts and API version: unchanged. CLI and GUI `--api-json` equal `.tmp/static-before.json` and `.tmp/static-before-gui.json`; CLI `--python-stub` equals `.tmp/static-before.py`; schema and version unchanged.
- Domain behavior, history, session semantics, visibility: unchanged. Full 786 cases pass; focused family probes in tickets 04 and 07–12 cover refusals, sparse curves, nested history/checkpoint, rollback, renderer availability, and GUI flows.
- Dynamic names and IDs: no numeric ID added; metadata `OperatorTable::find` remains for discovery/classification; Python runtime names use `getattr` on generated typed functions; the unused C++ generic `Params`/`Binding` dispatch was removed in `4998cfa8`.
- Prototype and unrelated changes: no prototype files are tracked on main (`src/operators/static_prototype` is absent); the original throwaway prototype remains only on branch `prototype/static-operators` at `9b33904a`. No unrelated optimization was added.
- Workspace cleanup: implementation worktrees removed; only main checkout and the retained prototype worktree/branch were present during verification.
