# 02: setup 取回 PySide6

**What to build:** `mise-tasks/setup.py` 的步骤表里多一步，跑 `mise-tasks/fetch_pyside6.py`；在没有 wheel 记录的平台上
那一步响亮跳过并退 0，让 setup 在 Linux 上仍是绿的。

**Blocked by:** (none)

**Status:** open

- [x] `mise-tasks/setup.py`：加 `EXIT_PYSIDE6 = 7` 与一步
      `{"label": "the pinned PySide6 wheels", "script": "fetch_pyside6.py", "exit": EXIT_PYSIDE6}`，排在 saba harness 与
      Qt 之间（Qt 仍是最后一步，那句「the last one (Qt) is the long one」照旧成立）。
- [x] 同一个文件里的三处随步骤表走：模块 docstring 的退出码一行、`#MISE description` 那句「再取回 Qt、vendor 参考源、
      embeddable CPython 与 saba harness」、以及失败时给 Qt 的提示保持只对 Qt 生效。
- [x] `mise-tasks/fetch_pyside6.py`：取回之前先问 `tools/pyside6_wheels.py` 的 `records()`，本平台没有记录时打印
      `[SKIP] <为什么>` 并退 0（现在它把工具的 rc=2 当失败）；其余任何非 0 仍是失败。理由：Linux 上不带绑定是
      spec 里写明的状态，不是安装失败，setup 不该在那儿红。
- [x] 新增 `tests/test_117_the_setup_step_fetches_the_bindings.py`（自检档）：
      - `mise-tasks/setup.py --plan` 的打印里有 `fetch_pyside6.py` 这一步，且它排在 Qt 那一步之前、Qt 仍是最后一步；
      - 把 `pyside6_wheels.PLATFORM` 临时置空后 `fetch_pyside6.main()` 退 0 且打印一行 `[SKIP]`（跑完恢复）。
      它自带 `# SELF-TEST-MODULE: mise run setup -- ...` 一行，并在 `tests/run_all_collect.py` 的 `SELF_TEST_ONLY` 里
      登记一句实话（判什么、为什么不在快档）。
- [x] `mise run setup --plan` 亲眼看一遍（不跑真安装）。
- [x] `mise run fetch_pyside6` 跑一遍真安装（幂等：wheel 在 `.dsh/pyside6`，重跑只重新解包并过校验器）——
      这是这一步在产品里真的能通的那条读数。
- [x] `mise run test --pattern 'test_117*'` 与 `mise run test --pattern 'test_06*'` 绿（后者是 mise-tasks 的家规）。

## 不要做的

- 不动 `tools/pyside6_wheels.py` 的 pin、记录与退出码表（它的 `[SKIP]`/rc=2 已经是那份事实的唯一来源）。
- 不动 `src/`，不动打包脚本。
- 不在 setup 里手写平台判断：有没有 wheel 记录只问 `pyside6_wheels.records()`。

## 落地

- 提交：本条提交（分支 `pyside6-setup-step`，标题「mise: setup 也取回 PySide6；没有记录的平台上响亮跳过」；父提交 `57851aef`）。
  决定：本平台有没有 wheel 只问 `tools/pyside6_wheels.py` 的 `records()`，在起任何子进程之前于进程内问；没有记录就把
  工具的 `[SKIP] <为什么>` 打出来并退 0，有记录时行为不变，其余非 0 仍是失败。setup 的 `EXIT_PYSIDE6 = 7`，
  Qt 仍是最后一步（`EXIT_QT = 6`）。
- `mise run setup --plan`（不装东西；自报 `platform: windows; 6 steps, the last one (Qt) is the long one`）：

```
[INFO] (0/6) the commit hook
[INFO]        "C:\Program Files\Git\mingw64\bin\git.EXE" config core.hooksPath scripts/githooks
[INFO] (1/6) the toolchain tools mise.toml pins
[INFO]        C:\Users\korac\AppData\Local\Microsoft\WinGet\Links\mise.EXE install
[INFO] (2/6) the vendor reference sources (nanoem, bullet-2.76, Vulkan-Headers)
[INFO]        C:\Users\korac\AppData\Local\mise\installs\python\3.14.7\python.exe D:\Koracan\source\cpp\mikumikudream\.dsh\wt\pyside6-setup\mise-tasks\fetch_vendor_refs.py
[INFO] (3/6) the embeddable CPython archive
[INFO]        C:\Users\korac\AppData\Local\mise\installs\python\3.14.7\python.exe D:\Koracan\source\cpp\mikumikudream\.dsh\wt\pyside6-setup\mise-tasks\fetch_python_embed.py
[INFO] (4/6) the saba oracle harness
[INFO]        C:\Users\korac\AppData\Local\mise\installs\python\3.14.7\python.exe D:\Koracan\source\cpp\mikumikudream\.dsh\wt\pyside6-setup\mise-tasks\fetch_saba_harness.py
[INFO] (5/6) the pinned PySide6 wheels
[INFO]        C:\Users\korac\AppData\Local\mise\installs\python\3.14.7\python.exe D:\Koracan\source\cpp\mikumikudream\.dsh\wt\pyside6-setup\mise-tasks\fetch_pyside6.py
[INFO] (6/6) Qt
[INFO]        C:\Users\korac\AppData\Local\mise\installs\python\3.14.7\python.exe D:\Koracan\source\cpp\mikumikudream\.dsh\wt\pyside6-setup\mise-tasks\fetch_qt.py
[INFO] --plan: nothing was run
```

- `mise run fetch_pyside6`（本工作树起初没有 `.dsh/pyside6`，第一次跑从 PyPI 取回并记下字节；下面是第二次的幂等读数，
  wheel 已在盘上，只重新解包并过校验器）：

```
[INFO] pyside6_essentials-6.11.2-cp310-abi3-win_amd64.whl is already here and its bytes match: D:\Koracan\source\cpp\mikumikudream\.dsh\wt\pyside6-setup\.dsh\pyside6\pyside6_essentials-6.11.2-cp310-abi3-win_amd64.whl
[INFO] the previous install was removed first: PySide6, pyside6_essentials-6.11.2.dist-info
[OK] pyside6_essentials-6.11.2-cp310-abi3-win_amd64.whl -> 2469 files under C:\Users\korac\AppData\Local\mise\installs\python\3.14.7\Lib\site-packages
[INFO] shiboken6-6.11.2-cp310-abi3-win_amd64.whl is already here and its bytes match: D:\Koracan\source\cpp\mikumikudream\.dsh\wt\pyside6-setup\.dsh\pyside6\shiboken6-6.11.2-cp310-abi3-win_amd64.whl
[INFO] the previous install was removed first: shiboken6, shiboken6-6.11.2.dist-info
[OK] shiboken6-6.11.2-cp310-abi3-win_amd64.whl -> 70 files under C:\Users\korac\AppData\Local\mise\installs\python\3.14.7\Lib\site-packages
[OK] the bindings are pinned to the Qt pin: PySide6-Essentials / shiboken6 both at 6.11.2, both abi3, both readings agree (dist-info METADATA and the package's own __version__)
[OK] PySide6 and shiboken6 are pinned to the Qt pin and installed in the embedded CPython prefix
```

- 判据：`mise run test --pattern 'test_117*' --no-build -j 7` -> `passed 2, failed 0, errored 0, skipped 0, unknown 0 => green`
  （`build/test-results/20261122T040058Z-pattern-j7.txt`）；`mise run test --pattern 'test_06*' --no-build -j 7` ->
  `passed 5, failed 0, errored 0, skipped 0, unknown 0 => green`（`build/test-results/20261122T040120Z-pattern-j7.txt`）。
  runner 每次起跑都要求盘上有 `build/mmdm.exe`（本模块自己不用产物），所以这个工作树先跑了一次 `mise run build`。
- 编号：这一条起初叫 `test_116_…`；同一天另一条改动（标题栏的关窗改走 quit 脚本）也落了 `test_116_…`，合并时把
  这一条挪到 `test_117_…`，判据与登记表的键跟着改，跑的仍是同一份代码。
