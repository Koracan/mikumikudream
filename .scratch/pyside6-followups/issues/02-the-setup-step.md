# 02: setup 取回 PySide6

**What to build:** `mise-tasks/setup.py` 的步骤表里多一步，跑 `mise-tasks/fetch_pyside6.py`；在没有 wheel 记录的平台上
那一步响亮跳过并退 0，让 setup 在 Linux 上仍是绿的。

**Blocked by:** (none)

**Status:** open

- [ ] `mise-tasks/setup.py`：加 `EXIT_PYSIDE6 = 7` 与一步
      `{"label": "the pinned PySide6 wheels", "script": "fetch_pyside6.py", "exit": EXIT_PYSIDE6}`，排在 saba harness 与
      Qt 之间（Qt 仍是最后一步，那句「the last one (Qt) is the long one」照旧成立）。
- [ ] 同一个文件里的三处随步骤表走：模块 docstring 的退出码一行、`#MISE description` 那句「再取回 Qt、vendor 参考源、
      embeddable CPython 与 saba harness」、以及失败时给 Qt 的提示保持只对 Qt 生效。
- [ ] `mise-tasks/fetch_pyside6.py`：取回之前先问 `tools/pyside6_wheels.py` 的 `records()`，本平台没有记录时打印
      `[SKIP] <为什么>` 并退 0（现在它把工具的 rc=2 当失败）；其余任何非 0 仍是失败。理由：Linux 上不带绑定是
      spec 里写明的状态，不是安装失败，setup 不该在那儿红。
- [ ] 新增 `tests/test_116_the_setup_step_fetches_the_bindings.py`（自检档）：
      - `mise-tasks/setup.py --plan` 的打印里有 `fetch_pyside6.py` 这一步，且它排在 Qt 那一步之前、Qt 仍是最后一步；
      - 把 `pyside6_wheels.PLATFORM` 临时置空后 `fetch_pyside6.main()` 退 0 且打印一行 `[SKIP]`（跑完恢复）。
      它自带 `# SELF-TEST-MODULE: mise run setup -- ...` 一行，并在 `tests/run_all_collect.py` 的 `SELF_TEST_ONLY` 里
      登记一句实话（判什么、为什么不在快档）。
- [ ] `mise run setup --plan` 亲眼看一遍（不跑真安装）。
- [ ] `mise run fetch_pyside6` 跑一遍真安装（幂等：wheel 在 `.dsh/pyside6`，重跑只重新解包并过校验器）——
      这是这一步在产品里真的能通的那条读数。
- [ ] `mise run test --pattern 'test_116*'` 与 `mise run test --pattern 'test_06*'` 绿（后者是 mise-tasks 的家规）。

## 不要做的

- 不动 `tools/pyside6_wheels.py` 的 pin、记录与退出码表（它的 `[SKIP]`/rc=2 已经是那份事实的唯一来源）。
- 不动 `src/`，不动打包脚本。
- 不在 setup 里手写平台判断：有没有 wheel 记录只问 `pyside6_wheels.records()`。

## 落地

（做完填：提交、读数、`--plan` 的原样输出）
