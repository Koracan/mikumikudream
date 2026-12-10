# 08: 内部算子带下划线

Parent: ../spec.md

**What to build:** 注册表里 32 个内部条目改名成下划线开头，名字只在注册表改一处；C++ 调用点、探针、用例跟着改。mmdm.ops 上它们以 _ 开头且不在 __all__ 里；可见那 63 个名字一个都不动。包内内部文档只列带下划线的那些。

**Blocked by:** 04, 07

**Status:** resolved

- [x] 内部条目在 mmdm.ops 上以 _ 开头，不在 __all__ 里，dir() 看得到
- [x] 可见的 63 个名字一个都没变
- [x] 包内内部文档只列 _ 名，与导出逐个对上
- [x] 驱动窗口、探针、验收那几类用例全绿

## Comments

分支 `pas-08`：认领 `ace3220d`，改名提交 `76a548f6`（103 个文件，416 增 422 删）。

读数：

- `mise run build` 过。
- 两份 `--api-json`（`build/mmdm.exe` 与 PATH 上有 Qt 的 `build/mmdm_gui.exe`）：各 95 条算子，visible 63 / 63，内部 32 / 32；可见名集合两份的差集为空，内部名集合两份的差集也为空；内部 32 条全部以 `_` 开头，可见 63 条没有一条带 `_`。
- 临时脚本 `build/probe_ops_module.py`（未提交）用 `./build/mmdm.exe python` 跑：`mmdm.ops._no_op()` 答 `{'no_op': True}`；`mmdm.ops.no_op` 报 AttributeError；`mmdm.ops.ik_key` 报 AttributeError；`mmdm.ops.ik_set_key` 在；`"_no_op" not in __all__`；`__all__` 63 条；`dir(mmdm.ops)` 里 32 个 `_` 名且 63 个导出名一个不缺。判据问题列表为空。
- 内部文档渲染 32 节（`### _appearance` 到 `### _world_diagnostics`），`api_doc_internal_problems` 为空；散文里「另一半」那一整段删掉，换成一句下划线约定。
- `mise run test --tier fast -j 12` 719/719 绿（51.9s）；`--tier self-test -j 12` 392/392 绿（136.9s）。提交后 clang-format 只改了 `src/operators/view_writes.cpp` 的折行，重跑两档仍旧全绿。

差点误改的词，一个字没动：

- `no_op` 同时是答复里的键：C++ 20 处 `data.key("no_op")`（另加 `io_selftest` 里 `paths[3].path == "no_op"`），Python 侧 20 处 `['no_op']` / `.get('no_op')` / `'no_op': …`，分布在内置脚本、插件、用例与 benchmark。只有注册表那一处、benchmark 的 arm 名与它的说明改成 `_no_op`。
- 这份树里没有 `try{...} no_op{...}` 那种 DSL 记号（`grep 'no_op{'` 为空），那一类陷阱不存在。
- `handles` / `appearance` / `phases` 在答复里都不是键名；`handles` 在注释与 i18n 里是「手柄」、`phases` 是「指针的四个阶段」，那些没动。`appearance` 除了算子本身，只在求值那一份词表里指画面自己那一半，也没动。
- C++ 标识符与文件名没动：`derived_store()`、`DerivedStore`、`model_usage()`、`drag_key_of`、实现函数 `json_echo()` / `generate_fixtures()` / `fail_on_purpose()` 与它们的头文件。
- `test_147` 脚本前奏里的本地包装 `def select_key(row, frame)` 没改名：它不是交给算子口的名字，它调的是 `call('_select_key', …)`。

偏差：

- 点名旧名的散文跟改：`docs/adr/0011` 的 `select_model` → `_select_model`，`docs/glossary/interface.md` 的 `**appearance**` → `**_appearance**`。
- 可见文档里解释「内部算子不列在这里」的那句改成一句下划线约定（`tools/package_docs/api_doc_prose.md` 末段）。
- `test_126` 里那条按名字排序的期望表改成字典序（`_hold_*` 排在 `curve_plot` 之前），这是改名带来的唯一一处顺序修正。
- `docs/glossary/operator-layer.md` 的「可见性」词条今天只说 Internal「有名字、有参数、也有一份清单」，与改名后的形状不冲突，所以没动；要给它加一句「以 `_` 开头」是另一笔。

