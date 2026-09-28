# 27: 参数表校验的失败码：Python 那条路要跟 CLI 同码

**What to build:** 把票 06 对「flag 适用域」做的事，同样做给**参数表校验**（`validate_params`）与**未知算子** ——
两条前端（CLI / Python）对同一次拒绝给**同一个退出码**、**同一行文本**。

**Status:** ready-for-agent

**Blocked by:** None（票 06 已经把机制建好了：`FlagScopeError` + 未捕获时映射进程码）

**发现于**：票 11。它的披露用例 `DisclosedInvalidParamsAsymmetryTest` 把现状钉住了（它就是这条票的「会失败的路径」）：

| 输入 | CLI | Python（`mmdm -b --python`，未捕获） |
|---|---|---|
| `fk_to_ik` 不给 `--model` | rc=**2** | 进程 rc=**1**（`KeyError`） |
| 调用不存在的算子 | rc=**2** | 进程 rc=**1** |
| flag 越界（票 06 已统一） | rc=2 | `FlagScopeError.exit_code=2`，未捕获 ⇒ 进程 rc=2，文本**逐字节相同** |

**为什么这是缺陷**：仓库的规矩是「**rc 的语义是判定结果**，不是「跑完了」」。同一个拒绝在两条前端给两种码，
等于把「参数写错了」和「脚本自己崩了」混成一类 —— 这正是票 06 在 flag 那条路上修掉的东西，参数这条路还没修。

## 要做的事

- [ ] 让 `InvalidParams`（参数表校验失败）与「未知算子」各自有一个**带 `exit_code` 的异常类型**，
      与 CLI 那条路的码一致；**未捕获时进程的退出码 = 那个码**（照票 06 在 `embedded_python.cpp` 里的做法：
      判据用**最后一个未捕获异常的种类**，不是「raise 时记标记」）。
- [ ] 文本一致：Python 侧 `str(exc)` 与 CLI 的 `[FAIL]` 行**逐字节相同**（票 06 已经证明这做得到）。
- [ ] 改掉 `tests/test_11_cli_closure.py::DisclosedInvalidParamsAsymmetryTest` —— 它现在**故意断言现状 2 != 1**，
      是这次对齐的**触发器**：对齐之后它会红，然后把它改成「两条路同码 + 同文本」。
- [ ] **反证**：把「未捕获 ⇒ 进程同码」的映射删掉（或把异常类型的 `exit_code` 改错）⇒ 对应用例必须红，
      并点名它在判什么、期望什么、实际拿到什么（先红 → 还原 → 绿，三次原始输出）。
- [ ] 不许弄红：`test_23_report_flag_scope.py`、`test_29_silent_flags.py`、`test_flag_scope_sinks_into_operators.py`、
      `test_01_cli.py`（含 batch/Python 那些既有断言）、`test_13_gui_shell.py`（GUI 的 `--python` 走同一条路）。

## 边界

- **拥有**：`src/cli/embedded_python.cpp`、`src/cli/main.cpp`、`src/operators/registry.{h,cpp}`、
  `tests/test_11_cli_closure.py`（只改那一条披露用例）、`tests/**`（新建）、`.scratch/gui-motion-editing/issues/27-*.md`。
- **不许碰**：`src/gui/**`、`src/eval/**`、`src/io/**`、`src/bake/**`、`src/report/**`、`src/physics/**`、
  `src/core/flag_scope.*`（那条路已经是对的，别动它）、`cmake/**`、顶层 `CMakeLists.txt`、`tools/**`、
  `scripts/**`、`assets/**`、`profiles/**`、`docs/adr/**`、`AGENTS.md`、`docs/agents/**`、
  `THIRD_PARTY_NOTICES`、`licenses/**`、`tests/run_all.py`、`tests/ground_truth.py`、`tests/oracle_common.py`、
  `tests/test_run_all_stale_guard.py`、`.scratch/gui-motion-editing/issues/` 里别人的票面。
