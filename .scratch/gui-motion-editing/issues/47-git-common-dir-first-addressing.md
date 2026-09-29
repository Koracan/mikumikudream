# 47: 把 `<git-common-dir>/../.dsh/` 做成**所有第三方资源的第一优先自动寻址位置**

**Status:** 实现完成，待审（分支 `impl/addr-via-git-common-dir`，worktree `.dsh/wt/addr`，实现 sha `a5cb6a8`；判据与真世界证明见文末 Comments）

**决定人**：用户（2026-09-29）。**由来**：tech lead 先提"给 miku 加一个 `<git-common-dir>/../.dsh/tda/miku.pmx` 候选以堵工作树在仓库外那个陷阱"，用户进一步要求：
★ **直接把 `<git-common-dir>/../.dsh/` 做成所有第三方资源的第一优先寻址位置** ★。

## 背景（为什么需要）

第三方资源**不能入库** ⇒ 只能放在 `.dsh/` 下（各机器一份）。今天四个定位器**各走各的文件系统祖先链**：

* `.dsh/tda/miku.pmx`（`tests/ground_truth.py` 的 `miku_candidates`/`miku_path`/`require_miku`；★ 缺 ⇒ **红** + bowlroll 链接，**不许 skip**）；
* `.dsh/vendor/**`（`tools/vendor_refs.py` 的契约表：缺 ⇒ `VendorRefUnavailable` ⇒ **响亮 skip**；显式指定却不在 ⇒ `VendorRefBroken` ⇒ **红**）；
* `.dsh/qt/**`（`tools/verify_qt.py` / `MMDM_QT_ROOT`）；
* `.dsh/ground/**`（真值现场；`$MMDM_GROUND_DIR` ⇒ 不在 ⇒ **响亮 skip**）。

★ **问题** ★：工作树若放在**仓库外**（历史里真发生过：`git worktree add --detach ../verify-t05`、`.dsh/t05b-verify`），祖先链**找不到主树的 `.dsh`** ⇒
会以"寻址不到"的名义报红/跳过，而**真正的原因**是"你还没下载这份资源"。

## 要做的（规格）

1. ★ **一个实现** ★：新建**唯一的**共享定位器（`tools/dsh_root.py`：`dsh_root()` / `candidates(sub)`），**四个定位器全部改用它** ⇒ 规矩只此一处，不许各写一份；
2. ★ **寻址顺序（写死，并写进 `docs/agents/dsh-layout.md` 的新一节「寻址顺序」）** ★：
   1. **显式覆盖**（最高，保持不变）：`$MMDM_TDA_MIKU` / `$MMDM_TDA_DIR` / `$MMDM_VENDOR_DIR` / `$MMDM_QT_ROOT` / `$MMDM_GROUND_DIR`；
   2. ★ **主检出的 `.dsh/`** ★ = `<git-common-dir>/..` + `/.dsh/<子路径>`（**新，第一自动候选**）：子路径 = `tda` / `vendor` / `qt` / `ground`；
   3. `<anchor>/.dsh/<子路径>`（anchor = 本测试树的仓库根，保持）；
   4. 祖先链（保持，级数上限不变）。
   ★ tech lead 的读法：**覆盖仍高于自动候选**（显式意图优先），主检出是**第一自动**候选；用户若要"连覆盖也压在其下"，改这一条即可 ★；
3. **鲁棒性**：`git rev-parse --git-common-dir` 可能给**相对路径**（相对 cwd）⇒ 必须解析成绝对；`.git` 可能是**文件**（worktree 常态）；**没有 git / 不是仓库** ⇒ 该候选**不存在**而非抛异常；候选一律**存在性检查**；
4. ★ **契约不许变** ★：miku 缺 ⇒ **红**；vendor/Qt/ground 缺 ⇒ **响亮 skip**（缺哪一份 + **全部**候选 + 取回命令 + 进 `[SKIP-CENSUS]`）。**只许改候选表与消息里的候选顺序，不许改红/skip 的判定**；
5. **判据（要有一条会失败的路）**：
   * 让"主检出"这一步**可注入**（仅供测试的 `$MMDM_DSH_ROOT`，或把 common-dir 解析做成可传参的纯函数）⇒ **不必真建工作树**就能测；
   * 新用例：模拟"工作树在仓库外" ⇒ 四个定位器**都**命中主检出 `.dsh/<子路径>`，且**消息候选表的第一自动项就是它**；
   * ★ **反证 = 去掉该候选（或测试里不让它出现）⇒ 必须红** ★；
   * **真世界证明**：在**仓库外**的真工作树里跑一遍（贴命令与输出），用完 `git worktree remove`；
   * 既有两个守卫（`tests/test_02_discipline_docs.py`、`tests/test_02_vendor_verify.py`）必须仍绿；**若期望文本要改，逐条报旧→新 + 为什么**，**不许**为绿放宽判据。

## 边界

不许碰 `src/**`、`assets/**`、`docs/adr/**`、`assets/oracle/**`；`tests/run_all.py` **只在必须时**动（动了单独说明）；**不许**用 `--allow-stale-binary`；**不要 merge/push**。## Comments

### 2026-09-29 实现轮（分支 `impl/addr-via-git-common-dir`，worktree `.dsh/wt/addr`，实现 sha `a5cb6a8da803d547fd177bed0c6bde3ccb0a96d1`）

★ **一个实现** ★：新 `tools/dsh_root.py`（`candidates(sub)` / `dsh_root(sub)` / `site()` / `render()` /
`main_checkout()` / `git_main_checkout()`）。四类资源的寻址顺序**只写在这里**，四个定位器全部改用它：

| 资源 | ① 显式覆盖（最高，**权威**、不回落） | ② **主检出**（第一自动候选）= `<git-common-dir>/..` + … | ③ anchor | ④ 祖先链（6 级不变） |
|---|---|---|---|---|
| tda（miku 缺 ⇒ **红**） | `$MMDM_TDA_MIKU`（文件）/ `$MMDM_TDA_DIR`（目录） | `<主检出>/.dsh/tda/miku.pmx` | `<anchor>/.dsh/tda/miku.pmx` | 逐级 |
| vendor（缺 ⇒ **响亮 skip**） | `$MMDM_VENDOR_DIR` | `<主检出>/.dsh/vendor` | `<anchor>/.dsh/vendor` | 逐级 |
| qt（缺 ⇒ **响亮 skip**） | `$MMDM_QT_ROOT` | `<主检出>/.dsh/qt/6.11.2/msvc2022_64` | `<anchor>/.dsh/qt/6.11.2/msvc2022_64` | 逐级 |
| ground（缺 ⇒ **响亮 skip**） | `$MMDM_GROUND_DIR` | `<主检出>/.dsh/ground`（旧布局那条仍是**最后**一名候选） | `<anchor>/.dsh/ground` | 逐级 |

**鲁棒性**（都是实测形态）：`--git-common-dir` 可能给**相对路径**（在仓库根跑就是 `.git`）⇒ 按 anchor 解析成绝对；
worktree 的 `.git` 是**文件**（由 git 自己认，我们只读 git 的输出）；**没有 git / 不是仓库** ⇒ 该候选**不存在**（不抛异常）；
anchor **不是**它那棵 git 树的顶层（`--show-toplevel` ≠ anchor）⇒ 该候选**跳过** —— 否则 `tests/test_29` 那条
「候选全空 ⇒ 红」会被**悄悄**变成「命中主树」（它就是这条的反证）；`<super>/.git/modules/<name>`（子模块）⇒
如实说「拿不到」，不猜一棵树。
★ **覆盖仍高于自动候选** ★：② 只是第一**自动**候选，压不过 ①（`$MMDM_VENDOR_DIR` 指错仍当场红，不静默改用②）。

**改的文件**：`tools/dsh_root.py`（新）、`tests/test_02_dsh_root.py`（新）、`tests/ground_truth.py`、
`tools/vendor_refs.py`、`tools/verify_qt.py`、`tests/test_13_gui_shell.py`、`tests/test_28_gui_screenshot.py`、
`tools/gui_screenshot.bat`、`docs/agents/dsh-layout.md`（新 §0.2 + §4 审计表那一行加注）、
`docs/build/vendor-refs.md`、`docs/build/qt-gui.md`、`tests/test_02_vendor_verify.py`（只改反证**装置**，见下）。
`AGENTS.md` 未动。

#### 判据 ① 正控：`tests/test_02_dsh_root.py`（22 条，新）

    <python> tests/test_02_dsh_root.py
    ----------------------------------------------------------------------
    Ran 22 tests in 1.105s
    OK

模拟「工作树在仓库外」= `$MMDM_DSH_ROOT=<假主检出>` + 假 anchor：四个定位器**都**命中主检出、消息里
**第一自动候选**就是它（并且文本位置排在 anchor 之前）、显式覆盖仍高于主检出、git 那一步的每种形态各一条。

#### 判据 ② 反证：把「主检出」那一步**拿掉** ⇒ 主钉那几条**必须红**

（a）测试里的常驻版本（`TheMainCheckoutStepIsLoadBearingTest`）：patch `dsh_root.main_checkout` 之后
断言四个定位器**回落到 anchor**、且消息里带「主检出那条候选不可用（原因）」。

（b）源码级：把 `dsh_root.candidates()` 里插②那三行注掉 ⇒

    <python> tests/test_02_dsh_root.py
    AssertionError: '...\wt\.dsh\vendor' != '...\main\.dsh\vendor'
    ...
    ----------------------------------------------------------------------
    Ran 22 tests in 0.559s
    FAILED (failures=6)

    还原（`git diff --exit-code -- tools/dsh_root.py` 干净）后再跑：
    Ran 22 tests in 6.097s
    OK

（c）把②从**所有**调用路径上摘掉（`patch dsh_root.main_checkout`）跑主钉那 6 条：

    <python> build/test-tmp/t47-counterproof.py
    FAIL: test_ground_and_miku_resolve_to_the_main_checkout / test_vendor_... / test_qt_... /
          test_every_message_lists_the_main_checkout_as_the_first_automatic_candidate /
          test_the_main_checkout_of_this_tree_resolves / test_the_first_automatic_candidate_is_that_main_checkout
    AssertionError: '...\wt\.dsh\qt\6.11.2\msvc2022_64' != '...\main\.dsh\qt\6.11.2\msvc2022_64'
    AssertionError: '...\main\.dsh\tda\miku.pmx' not found in '<anchor>/.dsh/tda/miku.pmx（anchor=...） -> ...'
    ----------------------------------------------------------------------
    Ran 6 tests in 0.043s
    FAILED (failures=6)
    [反证结果] ran=6 failures=6 errors=0

#### 判据 ③ 真世界证明：**仓库外**的真工作树（`D:/Koracan/source/cpp/verify-addr`）

    git worktree add --detach ../verify-addr a5cb6a8
    git -C ../verify-addr rev-parse --show-toplevel --git-common-dir
      D:/Koracan/source/cpp/verify-addr
      D:/Koracan/source/cpp/mikumikudream/.git

    <python> tools/dsh_root.py
      [INFO] anchor = D:\Koracan\source\cpp\verify-addr
      [INFO] 主检出 = D:\Koracan\source\cpp\mikumikudream
      [OK] tda/vendor/qt/ground = D:\...\mikumikudream\.dsh\*
      候选：<主检出>/.dsh/<子路径>(存在); <anchor>/.dsh/<子路径>(不存在); 祖先 D:\...\cpp|source|Koracan|D:\(不存在)

    <python> tests/ground_truth.py --require tok.vmd --require collect2/cam-authored.vmd
      [INFO] 真值现场 = D:\...\mikumikudream\.dsh\ground；…<主检出>…(存在); <anchor>…(不存在); 祖先…(不存在)…
      [OK] D:\...\mikumikudream\.dsh\ground\tok.vmd
      [OK] D:\...\mikumikudream\.dsh\ground\collect2\cam-authored.vmd

    <python> tools/vendor_refs.py --status | head -3
      [INFO] 主检出 = D:\Koracan\source\cpp\mikumikudream
      [INFO] vendor 根 = D:\...\mikumikudream\.dsh\vendor；…<主检出>…(存在)…

    <python> tools/verify_qt.py          # rc=3（构建仍只吃显式指定），但把全部候选与「其实在哪儿」打出来
      [FAIL] 没给 Qt 安装根目录：--root 或 MMDM_QT_ROOT 二选一（本脚本**不**自动采用下面那些候选…）
      [INFO] 自动候选里找到了一个：D:/.../mikumikudream/.dsh/qt/6.11.2/msvc2022_64（<主检出>/.dsh/qt/…；第一自动候选）

    <python> tests/test_02_dsh_root.py
      Ran 22 tests in 1.205s
      OK          # 含真布局那两条（真 --show-toplevel / --git-common-dir）

    tools\gui_screenshot.bat（**新**） MMDM_GUI_EXE=<外部树>\build\no-such.exe
      [FAIL] mmdm_gui.exe not found: …                    rc=1   ← Qt **找到了**（找不到时是 rc=3）
    tools\gui_screenshot.bat（**新**，配真 exe）
      [OK] gui screenshot: path=D:\...\verify-addr\build\screenshots\ext-addr.png size=1280x800 … rc=0
    tools\gui_screenshot.bat（**旧** = a5cb6a8^，同一棵树、同一个 exe 变量）
      [FAIL] Qt 6.11.2 / win64_msvc2022_64 not found. Candidates tried, in this order:
      [FAIL]   3) "D:\Koracan\.dsh\qt\6.11.2\msvc2022_64"     rc=3   ← 票面那个坑（只靠 ..\..\.. 猜深度）

    git worktree remove ../verify-addr --force

#### 判据 ④ 窄跑（[SKIP-CENSUS]）

    <python> tests/run_all.py --pattern "test_02_*.py"
    Ran 79 tests in 76.204s
    OK
    [SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
    [SKIP-CENSUS]   0 条：本机所有用例都真的跑了
    [OK] 79 个用例全部通过

    <python> tests/run_all.py --pattern "test_13_gui_shell.py"       → Ran 9 tests OK，[SKIP-CENSUS] 0 条
    <python> tests/run_all.py --pattern "test_28_gui_screenshot.py"  → Ran 19 tests OK，[SKIP-CENSUS] 0 条

（GUI 那两个模块**没有设** `MMDM_QT_ROOT` 也全绿 —— Qt 就是靠②主检出那条候选找到的。）

#### 判据 ⑤ 全量（带 Qt 构建，本工作树）

    <python> tests/run_all.py
    [INFO] 陈旧检查通过：…（构建图 ninja -t inputs + -t deps；mmdm.exe / mmdm_gui.exe / mmdm_io_selftest.exe /
           motion_edit_invoke_identity_test.exe / motion_sampler_key_order_test.exe）
    Ran 1200 tests in 729.282s
    OK
    [SKIP-CENSUS] 跳过 0 条
    [OK] 1200 个用例全部通过

（master 基线是 1178 条；+22 = 本票新用例。）

**既有两个守卫**：`tests/test_02_discipline_docs.py` 13/13 全绿、**期望文本零改动**；
`tests/test_02_vendor_verify.py` 12/12 全绿、**判据零改动**，只有两条反证的**装置**变了：

    旧：shutil.copyfile(os.path.join(TOOLS, "vendor_refs.py"), os.path.join(tree, "vendor_refs.py"))
    新：copy_shared_modules(tree)        # vendor_refs.py + dsh_root.py 一起拷
    为什么：`verify_*_vendor.py -> vendor_refs.py -> dsh_root.py` 的 import 链多了一层；副本旁边缺 dsh_root.py 时
            死因是 `ModuleNotFoundError` 而不是 pin —— 那两条反证会**空转**（@assertIn("[FAIL]", out)@ 抓不到）。
            「改了 pin 必须红」这条判据一个字没动。

**没做到 / 刻意不做（说清，不留盲区）**：

1. `tools/verify_qt.py` **自己**仍然只吃显式指定（`--root` / `$MMDM_QT_ROOT`；没给就是 rc=3）——
   这是**故意的**：票面第 4 条要求「不许改红/skip 的判定」。`qt_root_auto()` 只服务两件事：诊断消息
   （「其实就在这里，请 --root 指它」）与 GUI 侧候选表。
2. `tools/gui_screenshot.bat` 里那一步 git 是**batch 自己**写的（不是调 python）：因为 test_28 有一条
   「PATH 里只有系统目录」的用例，那个 bat 不能依赖 python。顺序与 `tools/dsh_root.py` 一致（覆盖 >
   主检出 > 树根 > 旧的深度猜测）；**取回**那句提示仍让人显式指 `MMDM_QT_ROOT`。
3. **取回目标**没动：`tools/fetch_qt.bat` 仍装到它自己那棵树的 `MMDM_QT_OUT / <repo>\.dsh\qt`（在仓库外
   工作树里跑它会把 Qt 装到那棵树），而**寻址**已经先看主检出。要让取回也默认落到主检出，是另一票。
   （vendor 那一路已经顺带如此：`vendor_refs.target_root()` 现在优先主检出的 `.dsh/vendor`。）
4. 旧布局那条轻量候选（`dirname(dirname(anchor))/ground`）**保持不变**、仍是 ground 的**最后**一名
   （`tests/test_ground_truth_location.py` 钉着它必须是最后一名）。
