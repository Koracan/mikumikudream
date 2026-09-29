# 52: 把那 7 个 cam-authored 消费者改读**库内**副本（并顺手把读侧那句会烂的计数改成不会烂的话）

**Status:** in progress（分支 `impl/repoint-cam-consumers`，worktree `.dsh/wt/cam`）

**由来**：票 48 把 `assets/mmd-authored/cam-authored{-2}.vmd` 入库（零改动、`git cat-file blob` 逐项核过），
但**票面边界只允许"新增用例 + 计数钉子"** ⇒ 那 **7 个既有消费者仍在 `gt.require("collect2","cam-authored.vmd")`**：
`test_04c` / `test_17` / `test_23` / `test_24` / `test_32` / `test_34` / `test_36`。
★ **后果** ★：`.dsh/ground/collect2/cam-authored{, -2}.vmd` **现在还不能删**（删了那 7 个模块会以"现场在而文件缺"变红）⇒ 入库的"落地"只完成了一半。

## 要做的

1. ★ **改读库内** ★：那 7 个模块（以及你 grep 出来的任何别的 `collect2/cam-authored` 消费者）从 `gt.require("collect2", ...)` 改成读 `assets/mmd-authored/` 下的**库内**副本；
   * ★ **判据一个字都不许改** ★（sha256 钉、逐段/逐帧断言、反证全部保留）；**不许**放宽成"存在即可"；
   * 若某处原本依赖"真值现场在不在"来决定 skip/红 ⇒ 改成**库内文件在不在**（库内文件必须在 ⇒ 缺了就该红，不是 skip）；
2. ★ **谁删谁不删的证明** ★：改完之后，**模拟** `.dsh/ground/collect2/` 整体不存在（照票 28/48 的"换机器招"：把 `tests/`+`assets/` 拷到仓库外，或临时改名），
   ⇒ 相关模块**必须全绿、`[SKIP-CENSUS]` 0 条**（贴原始输出）★ —— 这就是"可以删了"的判据 ★；
3. **顺手（我裁的）**：`tests/oracle_common.py` 注释里"截至票 28 共 14 份"**已过期**（实际 18 份）。
   ★ tech lead 裁决：**注释可以改，行为一个字节都不许动** ★（票 28 的"读侧不许动"针对的是**规则**，不是注释；票 28 的跟进轮也已经改过这个文件的注释）。
   要求两条：(a) 用**AST 相等**（或等价的独立手段）证明**没有一行行为改动**；(b) ★ **改法要抗烂** ★ —— **不要再写一个会过期的数字**，改成"**实际份数以 `assets/oracle/status.json` 的记账表为准**"这类**指向唯一事实源**的写法。

## 边界

拥有：那 7 个（及 grep 出的其它）消费者模块、`tests/oracle_common.py`（**仅注释**）、票面。
不许碰：`src/**`、`assets/**` 的**字节**（只读）、`docs/adr/**`、`AGENTS.md`、`tests/run_all.py`、`tests/ground_truth.py`、`tests/test_run_all_stale_guard.py`、别人的票面。**不要 merge/push。**

## 回报

分支 + sha + diff + **每个模块 旧路径→新路径** + "`collect2` 整体不存在 ⇒ 全绿 0 skip"的原始输出 + `oracle_common.py` 的 AST 相等证明与新的那句注释 + 有没有改判据（若有，逐条旧→新 + 为什么）+ 窄跑 + 没做到的。