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

**Status:** ready-for-agent

## 验收清单

- [ ] PATH 那一栏 = `<找到 git 的那个目录>` + `C:\Windows\system32` + `C:\Windows`（`shutil.which("git")` 取目录；找不到 git 就如实说清并按同一句判词红，不许悄悄退回旧行为）
- [ ] 那条 PATH 上**仍然没有 Qt**：这条用例的原意不变（`_subprocess_env()` 先把测试自己解析到的 `qt_bin` 顶到 PATH 上，覆盖那一栏把它顶掉）；判词与断言**一个字都不改**
- [ ] 注释写清为什么那一格必须留：第一自动候选 = 主检出（`.git` 所在那棵树）的 `.dsh/qt`，靠 git 算出来；藏掉它，这条用例判的就是另一件事
- [ ] 只动这一个测试文件与这张票面；产品代码（`tools/**`、`src/**`、`mise-tasks/**`）一个字不动；也不许把 `MMDM_QT_ROOT` 灌进那条环境去绕
- [ ] 工作树里：**改前**同一棵树同一条命令红（原样贴）、**改后**绿（原样贴）
- [ ] 反证（第二次真跑）：把那一格拿掉（还原成 `system32;Windows`）⇒ 工作树里仍然红并点名同一条判词，改回
- [ ] 主检出里同一条命令仍绿，且那里的绿不靠这一票（对照臂）
- [ ] 工作树里**不带** `MMDM_QT_ROOT` 的整跑这一条不再红（那一档的读数行写进本票）

## Comments

- **来历（2026-10-14，两条并行链的工作树里各命中一次）**：`mise run test` 在工作树里恰好红这一条；
  三条证据：① 单独复跑同一条红（同模块 29 pass / 1 fail）；② 把两条链各自的改动回退到 base 再跑，
  **还是**同一条红、同一句判词；③ 按判词自己给的办法 `MMDM_QT_ROOT=<主检出>/.dsh/qt/6.11.2/msvc2022_64`
  ⇒ 同一条命令 30/0。用户判：**这是测试的 bug** —— Qt 自动寻找的首选就是 `.git` 所在目录下的
  `.dsh/qt`，把 git 藏掉使那条首选不可达是夹具的问题，不是产品的问题。
- 主检出里这条用例一直是绿的（候选 ③ `<anchor>/.dsh/qt` 命中），所以它只在工作树里假红。
