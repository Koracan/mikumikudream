# 01: 「PATH 里没有 Qt」那条用例在工作树里假红（它把 git 也藏掉了）

**What to build:** `tests/test_28_gui_screenshot.py` 的
`GuiScreenshotTaskTest.test_bat_writes_the_default_product_without_any_qt_on_path` 把子进程的 PATH
擦成 `C:\Windows\system32;C:\Windows`，判的是「Qt 没在 PATH 上时那条任务照样自己找得到 Qt」。
而 Qt 自动寻找的**第一自动候选是主检出**（`.git` 所在的那一棵树）的 `.dsh/qt`，那一候选由
`tools/dsh_root.py` 跑 **git** 才算得出来 —— 擦掉的 PATH 里连 git 都没有。于是这条用例在**工作树**里
判的不是「Qt 不在 PATH 上」，而是「没有 git 时能不能找到 Qt」，得到一次与它要判的事无关的红：

```
test_28_gui_screenshot.GuiScreenshotTaskTest.test_bat_writes_the_default_product_without_any_qt_on_path
[FAIL] fetch it with: mise run fetch_qt, then point MMDM_QT_ROOT at that prefix
```

要建的是**夹具那一格的修正**：把那条 PATH 改成「把 Qt 藏起来」，而不是「把整台机器藏起来」——
**找到 git 的那个目录留在 PATH 上**。

**Blocked by:** None (can start immediately)

**Status:** landed（落地：main `92071a53`，一笔）。tech lead 复核（独立于它的自测）——diff 只有那一处夹具（`shutil.which("git")` 那个目录留在 PATH 上 + 注释 + 找不到 git 时如实说清的一行），判词与断言一字未改；我在那棵树里**不带任何环境变量**复跑 `PYTHONPATH=tests python -m unittest test_28_gui_screenshot.GuiScreenshotTaskTest` ⇒ `Ran 4 tests … OK`；集成后这条用例在 `--tier full`（3022/0）与 `--tier self-test`（260/0）里都绿。

## 验收清单

- [x] PATH 那一栏 = `<找到 git 的那个目录>` + `C:\Windows\system32` + `C:\Windows`（`shutil.which("git")` 取目录；找不到 git 就如实说清并按同一句判词红，不许悄悄退回旧行为）
- [x] 那条 PATH 上**仍然没有 Qt**：这条用例的原意不变（`_subprocess_env()` 先把测试自己解析到的 `qt_bin` 顶到 PATH 上，覆盖那一栏把它顶掉）；判词与断言**一个字都不改**
- [x] 注释写清为什么那一格必须留：第一自动候选 = 主检出（`.git` 所在那棵树）的 `.dsh/qt`，靠 git 算出来；藏掉它，这条用例判的就是另一件事
- [x] 只动这一个测试文件与这张票面；产品代码（`tools/**`、`src/**`、`mise-tasks/**`）一个字不动；也不许把 `MMDM_QT_ROOT` 灌进那条环境去绕
- [x] 工作树里：**改前**同一棵树同一条命令红（原样贴）、**改后**绿（原样贴）
- [x] 反证（第二次真跑）：把那一格拿掉（还原成 `system32;Windows`）⇒ 工作树里仍然红并点名同一条判词，改回
- [x] 主检出里同一条命令仍绿，且那里的绿不靠这一票（对照臂）
- [x] 工作树里**不带** `MMDM_QT_ROOT` 的整跑这一条不再红（那一档的读数行写进本票）

## Comments

- **来历（2026-10-14，两条并行链的工作树里各命中一次）**：`mise run test` 在工作树里恰好红这一条；
  三条证据：① 单独复跑同一条红（同模块 29 pass / 1 fail）；② 把两条链各自的改动回退到 base 再跑，
  **还是**同一条红、同一句判词；③ 按判词自己给的办法 `MMDM_QT_ROOT=<主检出>/.dsh/qt/6.11.2/msvc2022_64`
  ⇒ 同一条命令 30/0。用户判：**这是测试的 bug** —— Qt 自动寻找的首选就是 `.git` 所在目录下的
  `.dsh/qt`，把 git 藏掉使那条首选不可达是夹具的问题，不是产品的问题。
- 主检出里这条用例一直是绿的（候选 ③ `<anchor>/.dsh/qt` 命中），所以它只在工作树里假红。

- **实施（分支 `tests/28-the-path-scrub-hides-git`，base `ea802eab`；只动这一条用例的夹具）**：那一栏改成
  `<shutil.which("git")> 所在目录` + `C:\Windows\system32` + `C:\Windows`（`git_exe` 拿不到时如实说清并照旧跑，
  不悄悄退回旧行为），注释写清为什么那一格必须留（第一自动候选 = 主检出、靠 git 算出来）。读数（全部真跑）：
  * 改前：`PYTHONPATH=tests python -m unittest test_28_gui_screenshot.GuiScreenshotTaskTest -v` ⇒
    `Ran 4 tests in 1.420s` / `FAILED (failures=1)`，红的正是 `test_bat_writes_the_default_product_without_any_qt_on_path`，
    判词 `[FAIL] fetch it with: mise run fetch_qt, then point MMDM_QT_ROOT at that prefix`，候选表里连主检出那一条都没有；
  * 改后：同一条命令 ⇒ `Ran 4 tests in 2.801s` / `OK`（rc=0，不靠任何环境变量）；
  * 反证：把那一格拿掉（还原成 `system32;Windows`）⇒ 又红、同一条判词；改回后 `git status --porcelain` 只剩这一处与本票面；
  * 整跑（不带 `MMDM_QT_ROOT`）：`mise run test -j 4` ⇒
    `[RUN] tier=fast jobs=4 elapsed=463.4s cases=2580 pass=2580 fail=0 error=0 skip=0 unknown=0`，
    结果文件 `build/test-results/20261014T111016Z-fast-j4.txt`（本用例 `status=pass elapsed=1.503s`）；
  * 对照臂（主检出，只读地跑）：同一条命令 ⇒ `Ran 4 tests in 2.545s` / `OK`。
