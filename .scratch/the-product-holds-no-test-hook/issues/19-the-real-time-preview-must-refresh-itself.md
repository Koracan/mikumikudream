# 19: 实时预览必须自己刷新（紧急）

**Status:** claimed

用户实测：**实时预览不实时了**——移动帧之后必须点一下视口，画面才继续刷新。这是产品的一大主要功能不可用。

元凶是我上一轮修 `test_110` 时派的那张票（bp-start）留下的那条门，`src/gui/the_catch_up_seam.cpp` 的 `resident_world_beat()`：

```cpp
if (!session_.resident_world_beat())
    return;                              // 实时预览才推世界
if (!the_appearance_was_named_)
    return;                              // ← 没人点过名，就一拍画面也不交
hand_over_the_beat();
```

实时预览的本义就是"看着它动"：它不该等有人先点名外观。`the_appearance_was_named_` 这条旗是**为了让一串判据（110/366/367）能说"没人点名之前窗口一位字节都没有"**而立的，而那条判据连**实时**窗口也这么要求——于是产品被改成了实时预览不刷新。

## 用户的话

> 这个问题非常严重，产品的一大主要功能不可用了。必须立即解决，哪怕 test_110 整个删掉

## 要做

1. **实时预览恢复自刷新**：`resident_world_beat()` 不再问那条旗——世界推了，就把手里那一批交出去。第一笔画由这一拍自己给出。
2. **导出预览保持"没人点名就一位字节都没有"**：那一半今天是**结构**保证的（导出预览没有常驻拍，`resident_world_beat()` 与 `resident_loop_wanted()` 都写着 `preview_ != kPreviewRealTime → false`，而画画的入口只有被点名的那几条路），不靠一条旗。
3. 因此 `the_appearance_was_named_` 这条旗**整条删掉**（`shell.h` 的字段 + `the_catch_up_seam.cpp` 的 4 处 + `shell.cpp:1141` 那处开机密门），让结构去保证。删完 `grep -rn the_appearance_was_named_ src/` 必须零命中。
4. **判据跟着改**（用户已授权删）：
   - `test_110`：它判的是"没人点名之前窗口一位字节都没有"。改成**导出预览**窗口来判（"打开一份夹具，`appearance` 之前 `viewport.identity` 空、instances 0、handovers 0；`appearance` 之后有一批"）——这在导出预览上是结构事实，不看机器忙闲。**若它的夹具根本设不到导出预览，就整条删掉**，Report 写清删了什么、原来拦什么、现在谁保证。
   - `test_366` / `test_367`：同一条前提，改成导出预览窗口；并**新增一臂判用户刚撞到的这个回归**——**实时预览窗口在没人点名的前提下自己画出画面**（`handovers` 从 0 涨起来），以及**移动一帧之后不点任何东西，画面继续刷新**（`handovers`/`viewport_beat_present` 继续涨）。这一臂必须能在忙机器上稳（用产品自己的计数格与有界轮询，不取钟、不 sleep）。
   - 这三条谁改谁留，Report 逐条写清"原来判什么 / 改成判什么 / 为什么不是弱化"。
5. 不许在产品里加任何 `$MMDM_*` 开关或 `TEST INJECTION` 字面量（三份交付产物由 `test_379` 的 A2 守着）。

## 边界

- 工作目录 `.dsh/wt/rt-preview`（分支 `rt-preview`，基于最新 main）。开工前不要 merge；主检出只读；不要 `worktree`/`push`/`rebase`/`amend`/`stash`。
- 可动：`src/gui/the_catch_up_seam.cpp`、`src/gui/shell.{h,cpp}`（只许删那条旗及它那处开机密门）、`tests/test_110*`、`tests/test_366*`、`tests/test_367*`、`tests/window_ledger.py`。别的一律不动。
- 判据不读 `src/` 文本、不取钟、不 sleep；`mise run lint` 绿；`-j 4`。
- 一次提交（产品改动 + 判据 + 票面 Report；Report 只追加，不改 Status）。

## 验收

`mise run build` 绿；`mise run portable-build` 绿；**真窗口出图**：实时预览窗口在**没有任何点名、没有任何点击**的前提下，连出两张相隔若干拍的 `screenshot(path)`，第二张必须与第一张不同（画面在动），把两张图的路径、`handovers`、`viewport.identity` 前后读数报上来；整档 `mise run test --tier fast --no-build -j 4` 绿且 `skipped=0 unknown=0`；`mise run lint` 绿。

## 判不了什么

写清："导出预览没人点名就没有画面"今天由哪一条结构保证（不再靠旗）、谁在判它；实时预览那条自刷新靠什么判；以及删掉的那条旗原本守的东西现在还有没有读者。
