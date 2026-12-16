# 13: Remove the transition machinery

**What to build:** Keep the one complete typed catalog, remove pre-migration registrations, fallback Python _call, generic body/landing, old table assembly, redundant params and any dead declarations. Keep genuinely dynamic resolution and metadata. Own src/operators, src/session and src/host, not GUI.

**Blocked by:** 07–11

**Status:** resolved

- [x] All 96 operators have exactly one typed implementation and canonical descriptor. No legacy body, alternate landing, runtime branch on typed(), or broad caller-injected writes. No per-call Python lookup. Keep GUI-buildable transitional dynamic host interface until 12 lands.
- [x] Review dynamic adapter correctness including malformed inputs and native aggregate bounds for all families; eliminate dead fallback infrastructure and limit remaining generic Args to actual dynamic use.
- [x] Both builds and API/stub parity, focused tests, verify dynamic and static calls, permissions and failures. No full tier. Record evidence.

## Answer

The 96 catalog entries each keep one typed body, one descriptor and one adapter. Removed the legacy
`Operator` constructor/`install`/`implementation_`, `answer_of_implementation`, `writes_of_implementation`,
`rules_of_call`, `typed()`, the Python `_call` helper and `put_one_parameter`, dead `call_in_script`,
`model_of_this_call(const Params &, ...)`, the unused `Param` constants/readers/declaration methods, and
`table_internal.h` plus its includes. `Session::land` is private to `OperatorDoor` (the old `Operator` friend is
gone); `answer_of` moved into the door internals with only the three used body signatures.

The dynamic adapter validates aggregate bounds before decoding (Numbers count, Texts count, TextGroups/PoseGroups
ends, ChannelCurves mask, real values no longer fill integers) and shares `bounded_groups` with the crossings rule.
Native `Texts` bounds are also ruled by `export_baked_vmd` beside `bone_world_matrices`, covering every bounded
native aggregate family. Remaining generic `Params`/`put_param` usage is only the transitional dynamic GUI/host
edge and the door adapter; static C++ and Python entries pass typed records through `OperatorDoor::invoke` with
no table lookup, no `Params` and no erased implementation call.

Remaining dynamic paths: `OperatorDoor::bind`/`call(Binding, Params)` and `call(name, Params)` for runtime C++
names; `SessionHost::call(name, Params)` and `put_param` for src/gui until ticket 12; `OperatorTable` enumeration
and one-time `find` at Python module install plus metadata/CLI discovery. Python runtime names resolve through
`getattr(mmdm.ops, name)` to generated wrappers over their bound native adapters.

## Follow-up after ticket 12

With GUI on typed calls, removed the transitional string-name host/param seams: `SessionHost::call(name, Params, ...)`, `OperatorDoor::call(name, Params, ...)`, the `table.h` string-name `put_param` helpers, the `param.h` `Param`/`ParamKind`/`a_fill_for` declarations, constants and fill overload, and the deleted string-name overload in `operator.h`.

Kept the minimal runtime-name seam: `OperatorDoor::bind(name)` -> `Binding::descriptor()`, `OperatorDoor::call(Binding, Params, ...)`, `SessionHost::call(Binding, Params, ...)`, `Params`/`ParamValue` with `DynamicArguments`, `validate_params`/`given_param`/`given_as`, and descriptor-based `put_param(Params&, const Operator&, name, value)` fills. `param.h` keeps `ParamTypeOf`, `fills_as_*` and `a_fill_of` for typed calls.

Checks: `CMAKE_BUILD_PARALLEL_LEVEL=12 mise run build` passed for CLI and GUI. `mmdm --api-json`, `mmdm --python-stub` and `mmdm_gui --api-json` matched main `.tmp/static-before*` byte for byte. Focused `mise run test --no-build -j 12 --pattern 'test_185_*.py|test_186_*.py|test_187_*.py|test_104_*.py|test_105_*.py|test_100_*.py|test_101_*.py|test_112_*.py|test_113_*.py|test_51_*.py|test_52_*.py'` passed 55 cases, 0 failed/skipped. `mise run lint` passed. No full tier.

## Checks

- `CMAKE_BUILD_PARALLEL_LEVEL=7 mise run build` passed for CLI and GUI.
- CLI `--api-json` and `--python-stub` matched main `.tmp/static-before.json` and `.tmp/static-before.py` byte for
  byte; GUI `--api-json` matched `.tmp/static-before-gui.json` byte for byte.
- Focused `mise run test --no-build -j 7 --pattern` runs passed: 81 cases (185/186/187/44/91/100/105/140/141/142/
  148/173/174) and 84 cases (97/104/110/112/113/115/168/51/52/81/83/85/86), 0 failed/skipped. test_186 and
  operator_call_support comments adapted to the removed `_call` subject. No full tier.
- Temporary C++ probe linked against the built libraries verified dynamic and bound calls, unknown/missing/wrong
  Params, real-to-integer refusal, malformed Texts/TextGroups/PoseGroups/ChannelCurves, native export/bone/crossing
  aggregate bounds, body refusal and thrown-call propagation; static `_no_op`; `mise run lint` passed.
