# 04: core

**What to build:** Implement the agreed typed operator catalog and single invocation door; detail and split after the research gate.

**Blocked by:** 01, 02, 03 and lead feasibility decision

**Status:** resolved

- [x] Compile representative complex static calls, reject invalid ones, preserve permissions and eliminate repeated lookup.
- [x] Record verdict and evidence here.

## Lead decision: GO for a production vertical slice only

Read 01–03. Establish the pattern that can scale to 96 entries without a second roster or duplicating field facts. Prefer named C++20 typed arguments, one fact per field used by metadata and CPython, and ordinary direct functions with out-of-line family bodies. Keep generated Python defs, pre-bind their native typed adapters. Derive writes from return types, keep one Door lifecycle, no caller-supplied executable or landing. Preserve streaming sinks and typed write packs; prove native payload access on a real mixed answer using the same projection. Keep runtime device metadata. No generic Params or erased body on migrated paths. Unmigrated paths temporarily coexist, not a permanent compatibility layer.

- [x] Migrate camera_set_key and shared helpers (including framing_as_a_key), checkpoint/undo/redo and a cheap read (_no_op). Exercise renderer capability validation in both executables.
- [x] Build CLI and GUI, compare API and Python shapes to main; demonstrate representative negative compile checks for malformed calls and write authority. Verify mixed Python values, history, scope order/rollback, a before/after one_call_cost measurement. Do not run full tier.
- [x] Leave repeatable instructions for other family owners, identify file seams, and report a concrete blocker if not scalable.

## Answer

Go for family migration. Six typed entries, not a claim about the remaining 90. The mixed write, nested close, rollback, interpreter adapters and both links work. `set_view` shares framing with `camera_set_key`; `keypose` uses the pure typed write helper rather than reentering Door. The history listener and window undo/redo now call typed entries. The renderer remains on its existing path until the picture family migrates.

## Recipe for 05

1. Add `src/operators/catalog/<family>.inc` to `catalog.inc`. These files are expanded repeatedly, not guarded headers. Follow `camera.inc` for fields and shared subsets. Use `X(Required|Optional, T, member, help[, choices])` in declaration order, with `delete_` for Python `delete`. Use `MMDM_EMPTY` for no fields. Add `MMDM_CALL(name, Report, FIELDS)` once per entry, then undefine family macros. New report types or provider declarations must be visible in `calls.h` before `namespace op`. Keep runtime providers in family source; when moving picture, initialize CPU before evaluating device choices and preserve GUI startup order.
2. Use `long long`, `double`, `bool`, `std::string_view`, `Triple`, `Quad`, `CameraCurves`, `Texts`, `TextGroups`, `PoseGroups`. Provide `Input<BoneCurves>` like `Input<CameraCurves>` for four channels. Field wrappers reuse strict fills: dereference required values with `*args.frame`; test optional presence before dereferencing, including switches. Do not bind temporary strings. Compound bounded values still require native count/bounds checks at construction or before indexing; CPython readers validate all nine wire kinds.
3. Include `operators/door_internal.h` in family source. Change the body to take `const op::name &` instead of `Params`. Retain `Answer` or `AnswerWith<...>` and const cells, with optional `State &`. For native readback take `ReportTo<Report>` and emit one owned report whose `write(OperatorData)` serves sinks and declaration; use `declare_report<Report>` in the binding. For streaming only use `NoReport`, ordinary `OperatorData` and the existing declaring writer. Bind via `MMDM_BIND(name, body, rule_or_nullptr, declaring_writer, summary)` at operators namespace scope. Rules take typed arguments and return a refusal string before snapshot, unlike body refusals. History keys are restricted to the three existing entries.
4. Remove each migrated registration. Once a family is empty remove its assembly function, its `table_internal.h` declaration and its `table.cpp` add line. Remove unused old parameter constants once all consumers have moved. Do not add a Python roster. Typed generated defs install the native fastcall adapters from the catalog. The private legacy helper and erased legacy implementation path can be deleted when the last family moves.
5. Use `host.call(operators::op::camera_set_key{.frame = 3, .perspective = false})` or window `call` / `land_a_call`; check status, ok/error and optional report. A dynamic client may hold `OperatorDoor::instance().bind(name)` and use its canonical `descriptor()` for fills, then `host.call(binding, params, result)`. Listener parameters are a synchronous variant of borrowed argument pointers.

## Checks

- `CMAKE_BUILD_PARALLEL_LEVEL=12 mise run build` passed (Windows clang-cl Release, CLI and GUI). `mise run test --no-build --pattern` with `test_5[12]_*.py`, `test_121_*.py`, `test_132_*.py`, `test_14[012]_*.py`, `test_18[57]_*.py`: 44 passed, none skipped. No full tier.
- Local probes: parsed CLI `--api-json` matched main; GUI matched with the expected `cpu,gpu` instead of `cpu`. CLI `--python-stub` matched main. Both interpreters checked all 96 public/internal signatures, defaults, summary docs, directory and visible list against metadata; exercised repeated bound Python calls, mixed and omitted camera values, sparse curves, conditional answers, undo/redo, malformed and nested values, conversion order, empty output vs unavailable device and CPU part-colour refusals. No GPU drawing claim.
- Temporary clang-cl probes: native typed report, repeated dynamic binding and invalid parameters, reserved field spelling, failure payload, observer reentry, nested checkpoint before close, doomed scope, listener and sink exception rollback passed. Rejected 18 malformed constructs: unknown operator/field, missing required field, bool/float as integer, int as switch, wrong vector/curve types, dangling text, forged history key or binding, external landing (both spellings), duplicate or alien cells, injected callable, legacy and typed unkeyed history writes.
- `mise run bench one_call_cost --mmdm <exe>` in ABBA order, pinned CPU 0, 7 × 51 calls per arm per run, main binary copied into this build tree. `_no_op` medians in microseconds: main 0.7, slice 0.4, slice 0.5, main 0.8 (provided main baseline 0.8). Individual minima noisy. Unmigrated medians for the same four runs: `_select_key` 9.7/9.7/9.8/9.8, `motion_set_key` 14.2/14.3/14.7/14.2, `set_frame` 5.0/5.2/5.1/5.4. Native `_no_op` in one open scope with null sink, same slice, CPU 0, seven warm batches of 200,000: median 115.1 ns by name, 33.7 ns bound, 35.8 ns typed. The typed path eliminates repeated lookup, not a claim of beating pre-binding.
