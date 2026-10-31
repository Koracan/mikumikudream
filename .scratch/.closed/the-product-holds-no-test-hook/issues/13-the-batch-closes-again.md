# 13: 这一批再收一次尾

**Status:** resolved

票 06 收尾之后又落了三张票（09 实时预览接缝、11 那 12 个没打自称的开关、12 那条要求了不保证之物的判据），且 11 改了物理与烘焙的产品代码、12 改了帧判据，所以 06 那三趟读数不再代表今天。这一票把三趟重跑一遍，并把 06 的 Report 补成最终形状。

## 要做的

1. 三趟整跑（独占机器）：`--tier fast`、`--tier self-test`、`--tier full`；各记 `counts:` 原样与结果文件名。`unknown` 也算不绿。
2. 在 `06-the-batch-closes.md` 末尾追一节「主控补记：09/11/12 之后的最终形状」（只追加，不改原文），写清：三趟的新读数；两份产物里开关名的个数（票 11 量到：`mmdm.exe` 4 个名字 / 6 处，`mmdm_gui.exe` 5 个 / 8 处）；以及 09/11/12 新增的「没人拦」与「从今天起不担保」两条。
3. 归档 `06` 那两张清单里因 11/12 而变化的部分：只在补记里写「哪几条归属变了」，不重写原表。

## 边界

- 不改产品、不改判据；只动 `.scratch/the-product-holds-no-test-hook/issues/` 下的文本。
- 起点对照用 `build/test-results/20261030T145918Z-fast-j14.txt`（若不在主检出，去 `.dsh/wt/bp-close/` 取）。

## 验收

三趟全绿；补记写完；`mise run lint` 绿。

## Report

状态：完成。分支 `hook-close2`，基点 `718254f5`（与 `main` 同一提交；开工后没有 merge）。产品（`src/`）与判据（`tests/`）一个字节没动；`git status --porcelain` 里只有本页与 06 末尾那一节。

### 一、三趟整跑（`-j 14`，独占机器；开工前 `tasklist` 里没有别的 `mmdm*`）

| 趟 | counts（原样） | 结果文件 |
| --- | --- | --- |
| 快档 | `counts: cases=2458 passed=2458 failed=0 errored=0 skipped=0 unknown=0 => green` | `build/test-results/20261030T232342Z-fast-j14.txt` |
| 自检档 | `counts: cases=401 passed=401 failed=0 errored=0 skipped=0 unknown=0 => green` | `build/test-results/20261030T232552Z-self-test-j14.txt` |
| 全量档 | `counts: cases=2633 passed=2633 failed=0 errored=0 skipped=0 unknown=0 => green` | `build/test-results/20261030T233826Z-full-j14.txt` |

- 三趟 `unknown` 都是 0，三份日志里都没有 "the sources changed while the run was going"，没有一趟重跑。
- 逐趟 header 都是 `@718254f5 … dirty=no … exe-sha256=2e07835b6198926c377ba1cfe8fb33286e177504a2f68f23ad489ee583af7c9e`（`stale_binary=no`）。
- 与 06 那三趟（2460 / 401 / 2635）相比：快档 -2、自检档持平、全量档 -2，两个 -2 都是 11 的"删 6 条臂、补 4 条"。

### 二、两份交付产物里还留着的开关名（自己复核）

与票 11 量到的逐名一致（逐名那张表在 06 末尾补记第二节）：`build/mmdm.exe` 10809856 B，那 12 个名字里剩 4 个 / 6 处；`build/mmdm_gui.exe` 13295616 B，剩 5 个 / 8 处（其中 2 个是 07/08 判过的器械自检 / 外部模拟，不在 12 个里，按 12 个数是 3 个 / 6 处）；判成"删"的 7 个名字在两份里都是 0 处；`TEST INJECTION` 两份都是 0；两份字节数与 11 的"改之后"逐字节相同（12 只动判据）。

### 三、两张清单：写进 06 补记第三节

163 → 169、90 → 94，原表 253 条里 0 条离开；多出来的 6 条与 4 条全部是 11 的删与补。12 没有改用例名，它重写的是表 B 里 `test_367` 的 `test_the_two_arms_draw_the_same_bytes`（名字与归属不变，内容钉到 `--device cpu`）。

### 四、边界

- 只动了 `.scratch/the-product-holds-no-test-hook/issues/` 下的两份文本：`06-the-batch-closes.md` 末尾追加一节（`git diff --numstat` 是 74 增 0 删，原文与它的 Status 没动），以及本页的 Status 与这份 Report。
- 起点读数从 `.dsh/wt/bp-close/build/test-results/20261030T145918Z-fast-j14.txt` 取（主检出里没有那一份），06 那趟的读数从 `.dsh/wt/hook-close/build/test-results/20261030T212659Z-fast-j14.txt` 取；主检出只读。
- 没有 `worktree` / `push` / `rebase` / `amend`，也没有 stash。跑测试的日志落在仓库外的 `$TEMP/closerun/`。

### 五、`mise run lint`

`python scripts/lint/source_hygiene.py --all` 退出码 0，无输出。

### 六、发现的新问题

1. 11 记的 gui "5 个名字 / 8 处"把两个不在 12 个里的名字（`GIZMO_WIDGET_CORRUPT` / `SKIN_ARMS_CORRUPT`）算进了同一行；按 12 个数 gui 是 3 个 / 6 处。两份合起来是 7 个不同的名字 / 14 处，不是 9 个——读的人得知道分子是谁。
2. 三张票各自报的快档例数（09 的 2462、11 的 2458、12 的 2458）不在同一条线上：基点分别是 `cb160ace` / `3d4fd02b` / `74b9c4b2`，其中 `cb160ace` 与 06 的 `b8ceca94` 不成祖先关系。能相减的只有 06（`b8ceca94`，2460）与这一趟（`718254f5`，2458）。
3. 全量档还会建第三份产物 `build/portable-build/mmdm.exe`（10810368 B），它不在 `test_379` 的"那一对"里，也不在本票与 11 的"两份产物"里：它同样是 4 个名字 / 6 处、`TEST INJECTION` 0。若"交付"指的是 `mise run pack` 打出的 zip，那把尺子今天只量了 `build/` 那一对。
4. `src/core/physics_snapshot.h:189` 那三行注释（"只在 contact-lifecycle 那套状态开着时才量"）在 11 删掉那条开关之后是空话，而 `src/core` 不在任何一张票的可动边界里——下一批要有人接。
5. `src/eval/motion_edit.cpp` 仍 1505 行（06 §4.4），仍越过 1500 的硬线。
6. 11 删掉的 7 个名字仍出现在 `tests/` 的 9 个 `.py` 里（27 处）：清一个不存在的环境变量是无操作，但下一批若再按名字扫会再撞到它们。
