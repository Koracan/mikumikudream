# 47: 把 `<git-common-dir>/../.dsh/` 做成**所有第三方资源的第一优先自动寻址位置**

**Status:** in progress（分支 `impl/addr-via-git-common-dir`，worktree `.dsh/wt/addr`）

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

不许碰 `src/**`、`assets/**`、`docs/adr/**`、`assets/oracle/**`；`tests/run_all.py` **只在必须时**动（动了单独说明）；**不许**用 `--allow-stale-binary`；**不要 merge/push**。