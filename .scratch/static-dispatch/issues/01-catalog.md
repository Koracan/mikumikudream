# 01: catalog

**Type:** research
**Status:** resolved

Inventory the registered surface, including dynamic selection, heterogeneous parameters, capability metadata and answers. Identify what a single-source typed catalog must preserve.

- [x] Count the surface from source and available binaries; demonstrate difficult cases and give a verdict.
- [x] Record verdict and evidence here.

## Answer

**Go for a typed catalog; no-go for a mechanical version of the unary-integer prototype.** All registered operator names can be static. Runtime renderer capabilities, value-dependent defaults and refusals, and conditional/recursive answers cannot be flattened into compile-time scalar metadata. The full design is feasible on this inventory, not proven by a compiling prototype.

### Counts

At base `586c3266`, `src/operators/table.cpp:51–96` assembles 30 fixed families, then sorts and validates uniqueness. Counting constructors in all 30 functions gives 96 names (63 Visible, 33 underscore-prefixed per `operator.cpp:187`). The only non-literal constructor name is `kCheckpointOperatorName = "push_checkpoint"` (`history_family.h:12`); it is Visible. There are no loops or conditional operators added at registration, including in GUI. Python `getattr` and the GUI keymap select existing names, not new registrations (`src/python_scripts/mmdm_file/opening.py:31`, `src/gui/keymap.cpp:304`). Shared framing declarations are expanded into `camera_set_key` and `set_view`, not new operator names (`camera_family.cpp:29,59`, `view_writes.cpp:1084`).

Ran each existing development and staged portable `mmdm.exe` and `mmdm_gui.exe` with `--api-json`, supplying Qt 6.12.1 on PATH. All four exited 0, reported `mmdm.api/2`, version `0.2.0`, 96/63/33, and matched the exact source name set. Staged portable rows match the corresponding development rows. Only `render_frame.params[device].values` differs between CLI (`cpu`) and GUI (`cpu`, `gpu`); no operator names or other rows differ. The raw `build/portable-build` CLI/GUI are not runnable in place (`WinError 14001`, side-by-side configuration); the staged equivalents in `build/dist/MikuMikuDream-0.2.0-win64-portable/` were measured. No build or tests run.

Development table: 197 parameter declarations, 95 required / 102 optional; 25 operators have no parameters and 46 have optional parameters. Maximum is 10 (`_pointer_step`), not nine as the old comment in `operator.h` suggests. Types/counts: text 75, integer 56, number 26, switch 18, numbers 13, curves 4, texts 3, groups 1, poses 1. Declared writes: none 42, view 26, edit_data 18, edit_data+view 7, all three 2, history alone 1. Answer data has declared fields for 95; `_fail_on_purpose` has none. Neither legacy `shapeless` nor `one_key_two_kinds` is populated (`src/host/api_document.cpp:88`); their emptiness does not imply a fixed flat result layout.

### Difficult cases

- Types belong to the entry, not to the external field spelling. `bone` is integer in `_pixel_of` and text in other entries (`param.h:199–200`, `picture.cpp:644`); `held` is bool in `_pointer_step`, text in `beat` (`viewport_steps.cpp:621–650`). `external_parent` exposes Python `delete`, a C++ keyword; a symbol and published name need not be identical. That operator also distinguishes omitting both targets (unbind), supplying both (bind), and deleting a record; partial target pairs or a mixed delete/target request are refused inside the implementation (`external_parents.cpp:471–494`). A missing bool is not a supplied false: camera framing can retain its existing projection or explicitly request orthographic (`camera_family.cpp:29–44`).

- `motion_set_key` has required text + integer, optional 3-vector and 4-quaternion, a sparse four-channel map of four numbers per channel, and optional model identity (`edit_writes.cpp:852–881`). `camera_set_key` reuses the same `interpolation` spelling with six different channels (`camera_family.cpp:59–69`); omitted channels preserve existing curves. Use size- and channel-family-aware types, not a generic numeric vector/dict as the C++ interface. `crossings` combines required integer/real with optional real, grouped text and sparse pose candidate batches (8 groups/128 names, 32 candidates/96 turns), plus range/cross-field rules; an empty candidate map is a baseline pose, not absent data (`crossings_family.cpp:395–430,639–680`, `operator.h:65–126`). `ik_solve` accepts either of two optional 3-vectors, exactly one required by the door rule; Python must still report the existing refusal before running (`ik_solve.cpp:707–741`).

- `render_frame` is one typed call for both frontends, but provider names come from the installed registry; CPU is installed in `picture.cpp`, GUI adds GPU before the table is built (`src/gui/operator_table.cpp:16–25`). The call defaults to the session view’s device, checks current availability and `draws_part_colours`, and can write a PNG even though its answer lands no session cells (`picture.cpp:144–157,418–445,588–638`; `src/cpu_render/renderer_registry.cpp:38–70`). `values` is not blanket front-end validation: empty output is an invalid-params rule, unavailable device an implementation failure. A fixed CPU/GPU enum or adapter rejecting every text outside advertised values would break that distinction. `digest` likewise derives its three selector spellings/help from one table (`digest_family.cpp:23–44`); model/chain names depend on the session, not the catalog.

- `AnswerWith<...>` encodes landed cells, not typed report keys (`answer.h:108–168`, `operator.h:222–252`). The current implementation streams data via `OperatorData`, then the same writer renders its declaration. `set_frame` conditionally writes `written` or `no_op`; `crossings` has nested group/candidate/pair arrays and baseline-only keys; `pick.t` can be null or number, not omitted; `_json_echo` walks a recursive JSON node with branch-specific keys, while help uses a finite representative sample (`frame_family.cpp:41–73`, `crossings_family.cpp:341–393`, `picture.cpp:97–98`, `json_echo.cpp:62–158`). Typed readback is not obtained merely by exposing the existing return type or parsing JSON; preserve omitted/null/value and exact projection rather than assuming Python help fully specifies recursion. History authorization remains special: only the `HistoryWriterKey` holder registers `push_checkpoint`, `undo`, `redo` (`history_family.h:14–27`, `history_family.cpp:149–187); do not derive capability from naming or from whether an individual run changed anything.

### Proposed catalog seam

Declare one family-local typed entry per operation: published name, summary, ordered field declarations and typed implementation, deriving writes from the actual landed answer. Each field declaration owns spelling, type, presence and metadata provider; compose shared subsets such as camera framing. Generate (or instantiate) C++ named entry points and input records from those declarations, with required construction, optional presence and exact fills; keep C++ symbol spelling separate only where necessary (`delete_` vs `delete`). Keep behavioral defaults in the one place that evaluates them with the session, not in a second default table. Views must remain valid through synchronous listener delivery. Runtime providers supply metadata such as the installed renderer choices without imposing new admission rules. No new numeric public IDs.

Make implementation arguments typed; run them through the same `OperatorDoor` orchestration, without `Params`, a lookup, or erased implementation dispatch on the known path. Do not duplicate context checks, validation stages, snapshot-before-landing, last-write/history handling, scope-close/reentrant listener order, or failure/exception mapping (`door.cpp:135–185,225–295`). If existing dynamic listeners need the parameter projection, construct it on demand after listener selection (or offer a read-only synchronous projection from the typed record); do not build a generic `Params` on every typed invocation. The true dynamic adapter resolves a name to an entry only once, where decoding into that entry’s typed record and calling the same door are delegated to its bound thunk.

Bind each Python wrapper to that entry during module installation, preserving its generated signature (required fields first; invocation values in declaration order), optional `None` as absence, exception class/order, help, stubs, visibility and returned dict. Retain Python-specific decoding (bool is not int/float; curve dicts and bounded sequences must be decoded, not cast) in the adapter; do not let Python decoding run at a different validation stage (`src/host/python_ops_source.cpp:142–185`, `python_ops_module.cpp:48–114`, `python_params.cpp:144–495`). JSON table and Python documentation remain projections of the catalog and renderer provider, not manually duplicated lists.

Return a typed report alongside the separately landed cells. Existing value records such as `CrossingAnswer` and `json::Value` can be reused; move inline cases to typed reports. A single report projection (typed field visitor/writer with branch conditions) supplies Python and declaration sinks; reuse the same report members, not a separate C++ answer DTO copied field by field from the Python schema. Preserve `_json_echo`’s bounded help projection explicitly, and avoid forcing materialization of expensive unused reports on no-answer paths. Retain streaming timing where observable; if a prototype moves serialization or allocation across landing or event emission, require evidence that sink failures still have the same scope and ordering semantics. The next proof should exercise `motion_set_key`/`camera_set_key`, `crossings`, `ik_solve`, `render_frame`, `pick` or `_json_echo`, and `undo`/`push_checkpoint`, not just frame setters.

### Source registration inventory

Paths are relative to `src/operators/`; line numbers identify each family assembly.

| Source | Count | Names |
| --- | ---: | --- |
| `bone_world_family.cpp:199` | 1 | `bone_world_matrices` |
| `camera_family.cpp:47` | 1 | `camera_set_key` |
| `crossings_family.cpp:639` | 1 | `crossings` |
| `curve_plot_family.cpp:140` | 1 | `curve_plot` |
| `digest_family.cpp:365` | 2 | `digest`, `timeline` |
| `edit_writes.cpp:850` | 12 | `motion_set_key`, `motion_delete_key`, `keypose`, `motion_delete_morph_key`, `_delete_key`, `motion_set_morph_key`, `fold_records`, `camera_delete_key`, `set_profile`, `_switch_physics`, `set_preroll`, `reset_preroll` |
| `export_family.cpp:900` | 3 | `export_progress`, `cancel_export`, `export_baked_vmd` |
| `external_parents.cpp:468` | 3 | `external_parent`, `external_parents`, `_external_parent_targets` |
| `frame_family.cpp:192` | 3 | `set_frame`, `step_frame`, `set_start_frame` |
| `gesture_writes.cpp:645` | 6 | `_edit_pose`, `_edit_camera`, `_edit_morph`, `_hold_bone_curve`, `_hold_camera_curve`, `_hold_preroll_curve` |
| `history_family.cpp:149` | 3 | `push_checkpoint`, `undo`, `redo` |
| `ik_chains_family.cpp:251` | 1 | `ik_chains` |
| `ik_driving.cpp:111` | 1 | `_ik_driving` |
| `ik_snapshot.cpp:262` | 1 | `ik_snapshot` |
| `ik_solve.cpp:707` | 1 | `ik_solve` |
| `ik_writes.cpp:173` | 1 | `ik_set_key` |
| `json_echo.cpp:185` | 1 | `_json_echo` |
| `key_reads.cpp:290` | 4 | `motion_key`, `motion_morph_key`, `camera_key`, `_key_selection` |
| `ledger_family.cpp:214` | 6 | `_derived_store`, `_derived_store_budget`, `_world_diagnostics`, `_no_op`, `_fail_on_purpose`, `reset_physics` |
| `loaders_family.cpp:400` | 4 | `new_project`, `open_project`, `open_motion`, `open_camera` |
| `picture.cpp:588` | 3 | `pick`, `render_frame`, `_pixel_of` |
| `pose_cells.cpp:166` | 1 | `_hold_pose` |
| `rig_family.cpp:852` | 4 | `properties`, `_handles`, `_model_usage`, `dump_bones` |
| `row_model.cpp:375` | 1 | `row_model` |
| `scene_family.cpp:232` | 3 | `add_model`, `delete_model`, `move_model` |
| `state_family.cpp:407` | 4 | `state`, `_phases`, `_appearance`, `evidence` |
| `view_reads.cpp:76` | 3 | `_display_switches`, `_panel_switches`, `playback` |
| `view_writes.cpp:1018` | 15 | `set_preview`, `set_render_device`, `attach_view`, `discard_candidate_pose`, `set_view`, `_move_view`, `play_pause`, `_select_bone`, `_select_key`, `_select_keys`, `clear_key_selection`, `_select_model`, `select_row`, `switch_panel`, `render_display` |
| `viewport_steps.cpp:607` | 3 | `beat`, `_pointer_step`, `_drag_key` |
| `writing_family.cpp:490` | 3 | `save_project`, `export_camera`, `_generate_fixtures` |
