# 07: 可见性一次性翻正

**What to build:** 可见性按"控制端口用户是否需要它"重排。九条转 visible：`beat_viewport`、`refresh_widgets`、`properties`、`playback`、`timeline`、`discard_candidate_pose`、`keymap`、`window_key`、`window_pointer`。七条转 internal：`select_bone`、`select_model`、`switch_physics`、`model_usage`、`appearance`、`dump_bones`、`pixel_of`。其余控件门与控件读数保持 internal。

**Blocked by:** 01、03（这两个票会删掉一批名字，可见性清单要在名字定下来之后一次翻完）

**Status:** resolved

- [x] `--api-json` 的 visible 集合与这张清单逐条相符，没有多也没有少
- [x] 转 internal 的那七条仍可调用、答复不变，只是不再出现在包内 PYTHON-API
- [x] 转 visible 的九条在包内 PYTHON-API 里各有自己的一节，参数与数据格由表渲染
- [x] 包内文档里不再有"脚本收尾时那两个算子"这种只在 internal 里成立的句子
- [ ] 算子表版本号已加一（由主线在合并时加）

## Comments

### 做了什么

- 九条转 visible：`beat_viewport`（`interface_viewport.cpp`）、`refresh_widgets` / `window_key` / `window_pointer`（`interface_window.cpp`）、`playback`（`interface_panels.cpp`）、`keymap`（`keymap.cpp`）改走这一层本来就有的 `a_visible_call(_with_data)`；`properties`（`rig_family.cpp`）、`timeline`（`digest_family.cpp`）、`discard_candidate_pose`（`view_writes.cpp`）把注册时的可见性参数改成 `Visible`。
- 七条转 internal：`select_bone`、`select_model`（`view_writes.cpp`）、`model_usage`、`dump_bones`（`rig_family.cpp`）、`appearance`（`state_family.cpp`）把参数改成 `Internal`；`switch_physics`（`edit_writes.cpp`）在注册后把 `declaration.visibility` 置 `Internal`（那一层的 `a_write` 只造 visible）；`pixel_of` 本来就是 internal，一个字没动。
- `a_visible_call_with_data` 的实参顺序是 `(name, params, summary, …)`，与新转过去的那五处原来的 `(name, summary, params, …)` 不同，所以这五处的声明顺序跟着挪了（内容一字未改）；`keymap` 同理。
- `tools/api_doc_prose.md`：把"An internal entry (an acceptance instrument) is registered and callable"那句改成"An internal entry is registered and callable, but this document does not list it: what a build keeps to itself is not a part of this promise."——收尾之后 internal 那一半里有 `select_bone` / `switch_physics` / `model_usage` 这些不是验收器械的名字，那句 characterization 是错的。

### 判据在哪

`tests/test_100_the_visibility_sweep_turns_sixteen_names.py`：一份窗口程序的 `--api-json`（它也是两份包内文档渲染用的那一份）+ 一台无窗口宿主（七条门各自真调一次）+ 在测试进程里就地渲染两份文档。五个用例：

1. `test_the_nine_are_visible_and_the_seven_are_not`：九条 visible、七条 internal。
2. `test_no_other_name_changed_side`：visible 的全集与本分支收尾时钉下的那 65 个名字逐条相等——"其余不变"就落在这条上（清单不当整张表用）。
3. `test_the_seven_still_answer_the_cells_the_table_declares`：七条里能在无窗口宿主上跑的那六条各调一次，都答 yes，且答复的每一格都在表声明的字段里（形状没变；`pixel_of` 要一扇画出来的视口，只由第 4、5 条判它在文档里的位置）。
4. `test_the_package_document_holds_the_nine_and_none_of_the_seven`：`api_doc_text` 与 `api_doc_internal_text` 各自渲染，两份都没有问题；九条在包内文档里各有一节，七条一节不剩且在内部文档里各有一节。
5. `test_the_package_document_promises_nothing_about_its_own_internal_half`：包内文档里没有 `acceptance instrument` 那句话，也没有一处用反引号引这七个名字。

```
mise run test --tier fast --pattern 'test_100*' -j 7
counts: cases=5 passed=5 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --tier fast -j 7
counts: cases=223 passed=223 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --tier self-test -j 7
counts: cases=385 passed=385 failed=0 errored=0 skipped=0 unknown=0 => green

mise run lint
[lint] 65 backend call(s) under src/gui/qml, all of them callable
```

表：`mmdm_gui.exe --api-json` = `schema mmdm.api/16`（版本号由主线加），110 条算子，visible 从 62 变成 65（九条上来、六条下去；`pixel_of` 本来就在下面）。

### 越界与跨票

- 票面第 4 条点的那句散文在 `tools/api_doc_prose.md` 里对应的就是上面那句 characterization；`tools/api_doc_internal_prose.md` 读了一遍，"not a compatibility promise"那几句仍然成立，没动。另一处"脚本收尾时 `refresh_widgets` 与 `beat_viewport` 各被自动调一次"在 `docs/agents/operator-usage.md`，说的是宿主自动调用、不是可见性，仍然成立，没动。
- 九条转 visible 之后包内文档多出九节，参数与数据格全由表渲染（`api_doc_problems` 空）；这条判据就是第 4 条用例。
- 六条仍在窗口宿主之外可调（`select_bone` / `select_model` / `switch_physics` / `model_usage` / `appearance` / `dump_bones`）；`pixel_of` 只有窗口里才有视口。
- 包内 PYTHON-API 与版本号由主线渲染/加一。
