# 01: 一次全树格式化，被「绑在源码写法上的锚点」挡住 —— 格式化正是它们最便宜的探测器

**What to build:** 对 `src/` 全树跑一次只含格式化的提交（给 `tests/` 之外的东西归一，先把这件事做完，钩子之后才不会每次把整份文件重排混进功能差异里）。它今天做不了，因为一条命令就能摊出十几份判据里的源码锚点。

**证据（实测一遍，已撤回）**

```
git ls-files 'src/**/*.cpp' 'src/**/*.h' | xargs -n 25 clang-format -i --style=file
mise run build && mise run test --no-build -j 6
counts: cases=3059 passed=2839 failed=20 errored=200 skipped=0 unknown=0 => not green
```

一条格式化命令红了 220 条，按模块：`test_87_gui_entries` 45、`test_89_session_source_group` 26、`test_126_the_account_and_the_front_end_record` 23、`test_137_the_interface_layer_is_absent` 22、`test_141_the_sources_say_it` 15、`test_88_viewport_entries` 14、`test_125_the_readings_are_their_own_operators` 14、`test_123_session_state_shape` 12、`test_146_the_window_paths_are_whitelisted` 10、`test_141_the_command_line_declares_its_answers` 9、`test_131_the_old_face_is_deleted` 8、`test_148_the_session_actions_are_the_library_private` 7、`test_122_operator_answer_carries_data` 5、`test_145_one_row_is_a_declaration_and_its_implementation` 4、`test_142_operators_install` 3、`test_94_cjk_literals` 2、`test_83_operator_declarations` 2，其余零散。

红的方式只有两类，都很说明问题：

- **锚在源码的逐字写法上**：例如 `test_122` 要求 `src/session/session_decls.cpp` 里能逐字找到 `const std::vector<SessionDecl>& session_decls()` —— `clang-format` 把它排成 `const std::vector<SessionDecl> &session_decls()`，判据当场红，产品一个字节没变。
- **锚在「某个记号只出现在某个文件」上**：格式化把同一处写法搬到另一行，携带者集合就变了。

**Blocked by:** 无（这张票自己就是那条阻塞的解法，但它比 `shape-criteria-read-the-product` 那张大：那张只清了票面点名的十几处，这张要把上面十几份模块里的锚点全部换掉）。

**Status:** ready-for-agent

## 做法（顺序不能反）

1. 先跑一次格式化（不提交），把红全部收下来 —— 这份红名单就是待办清单，比人眼看源码准。
2. 逐模块把锚点换成 `docs/agents/test-disciplines.md` §7 允许的形状：读产品自己的机读读数（`--api-json`、注册表读数、状态那几格）、编译期断言（类型 / `static_assert`）、或「形状本身就是承诺」的那三种。换完之后**判据仍然要能红**：把那一件事真弄坏必须红并点名。
3. 反复第 1、2 步，直到格式化不再红任何一条。
4. 最后一条只含格式化的提交（`src/` 全树，不夹任何语义改动），报告里贴上第 3 步的两档 verdict。

## 验收

- [ ] 格式化提交之后：`mise run test -j 6` 与 `mise run test --tier self-test -j 6` 与格式化之前同绿（自检档那一条 `test_140` 的既有红属于另一条票，不算在这里）。
- [ ] `clang-format --dry-run --Werror`（同一份 `.clang-format`）对 `src/` 全树无输出。
- [ ] 每一个被换掉的锚点，报告里逐条写「它原来拦什么 / 现在由谁拦」，并有「真弄坏 → 红并点名」的原始输出。
- [ ] 不许把任何一条判据改宽成永远绿；拿不准的就地留一条「判不了」的说明，别删。
