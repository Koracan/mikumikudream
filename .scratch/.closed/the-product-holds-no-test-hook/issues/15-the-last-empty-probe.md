# 15: 最后一条空探针，并把三趟重新记一遍

**Status:** resolved

票 14 在清残影时发现一处边界外的遗留：`tests/test_141_a_run_keeps_no_window.py` 仍从 `test_111` 导入 `CONTINUE_RESET_ENV` 并设置 **已删掉的** `$MMDM_PHYSICS_CONTINUE_RESETS=1`，然后只断言 rc / JSON 非空——那是一条重复探针，判不到任何东西。

## 要做的

1. 删掉那条探针与它对 `CONTINUE_RESET_ENV` 的导入（若 `test_111` 里那个常量因此没人用，一并删；否则留着）。Report 写清：原来判什么、为什么它什么都没判、删掉之后谁保证同一件事（若有）。
2. 三趟整跑（独占机器）：`--tier fast`、`--tier self-test`、`--tier full`，各记 `counts:` 原样与结果文件名。`unknown` 也算不绿。
3. 在 `06-the-batch-closes.md` 末尾再追一小节「主控补记二：14/15 之后」，只写：三趟新读数、票 14 的第三份产物那一臂（含不存在时 skip 的口径）、以及本条探针的删除。不要重写前面的表。

## 边界

- 产品一行不动；只动 `tests/test_141*`、必要时 `tests/test_111*` 的一个常量、以及上面两份 `.scratch/` 文本。
- 不改读数、不改别的断言、不加任何 `$MMDM_*` 开关。
- 判据不读 `src/` 文本、不取钟、不 sleep；`mise run lint` 绿。

## 验收

三趟全绿（`-j 14`）；`mise run lint` 绿。

## 判不了什么

写清那条探针删掉之后有没有留下没人拦的东西。

## Report

状态：完成。分支 `hook-probe`，基点 `880ed58e`（与 `main` 同一提交），一个提交收下两个 `.py` 的删除与两页 `.scratch/`。

### 一、删掉的探针：原来判什么、为什么什么都没判、删完谁保证

- 原来：`tests/test_141_a_run_keeps_no_window.py` 的 `TheContinueOnTheSameFrameEntryTest.setUpClass` 先跑 `continue_probe()`，再跑 `continue_probe({CONTINUE_RESET_ENV: "1"})`（即 `$MMDM_PHYSICS_CONTINUE_RESETS=1`）；后者只断言 `returncode == 0` 与 JSON 非空，然后打印一行 `[T111] the reset counter-proof: world_frame=… steps_delta=…`。它想判的是"带这个开关跑一趟世界仍能继续、不重置"。
- 为什么什么都没判：票 11 把 `$MMDM_PHYSICS_CONTINUE_RESETS` 连同它那条分支一起删了，产品里已经没有这个变量；设一个不存在的环境变量是无操作，第二趟与第一趟走同一条命令、给同一份 JSON。它断言的两件事（rc=0、JSON 非空）第一趟里已经断言过，第二趟只是把同一条探针重跑一次；那行 print 不进任何断言。它也不改计数：删掉它，用例数一格不变。
- 删了：`cls.reset_proc, cls.reset = continue_probe(...)` 与紧随的那行断言、那行 print、import 里的 `CONTINUE_RESET_ENV`；`tests/test_111_one_world_machinery_two_policies.py` 的 `CONTINUE_RESET_ENV = "MMDM_PHYSICS_CONTINUE_RESETS"` 是最后一份引用（`INJECT_ENV_ALL` 里对它的引用在票 14 已清掉），常量本身一并删。没有改读数、没有改别的断言、没有加任何 `$MMDM_*` 开关。
- 删完谁保证同一件事：continue 那一半仍由同模块两条 `test_the_same_frame_*` 判（`continue_substeps`、`continue_world_frame`、`steps`、`continue_steps_delta`、`stepper_steps`，以及输出里没有 `world_rewound=1`）；"这个开关名不在交付产物里"由 `test_379` 的 A2 臂判（`CONTINUE_RESETS` 在那 7 个判成"删"的名字里，三份产物都是 0 处）。没有留下没人拦的东西：这个开关今天在产品里没有可达路径。`test_111` 与 `test_141` 里"重置与否的差别"今天没有反证人——原本也没有，那条探针在开关被删的那一刻起就不再有反证能力。

### 二、构建与三趟（`-j 14`，独占机器）

| 项 | 命令 | 读数 |
| --- | --- | --- |
| 开发版构建 | `mise run build` | rc 0；`build/mmdm.exe` 10809856 B（sha256 `ce29d7229296c38853989e2e5caf90c9b67f7ce32aae531330f2c56ccfd47eea`）、`build/mmdm_gui.exe` 13295616 B（`77be89cfd7c7f34127e65c049869fce11f9c9f1aa20f3cf72c59ee8c5a6bca9d`） |
| 便携构建（本票这棵树原先没有，全量档要这一份） | `mise run portable-build` | rc 0；`build/portable-build/mmdm.exe` 10810368 B（`299015490183141013c6f594ff3f236b8d1c88dff963ce50e58c8e3731626122`） |
| 窄跑 `test_141*` | `mise run test --tier fast --no-build --pattern 'test_141*' -j 14` | `counts: cases=67 passed=67 failed=0 errored=0 skipped=0 unknown=0 => green`；`build/test-results/20261031T001918Z-pattern-j14.txt` |
| 快档 | `mise run test --tier fast --no-build -j 14` | `counts: cases=2458 passed=2458 failed=0 errored=0 skipped=0 unknown=0 => green`；`build/test-results/20261031T003305Z-fast-j14.txt` |
| 自检档 | `mise run test --tier self-test --no-build -j 14` | `counts: cases=401 passed=401 failed=0 errored=0 skipped=0 unknown=0 => green`；`build/test-results/20261031T003514Z-self-test-j14.txt` |
| 全量档 | `mise run test --tier full --no-build -j 14` | `counts: cases=2633 passed=2633 failed=0 errored=0 skipped=0 unknown=0 => green`；`build/test-results/20261031T004433Z-full-j14.txt` |
| lint | `mise run lint` | rc 0，无输出 |

- 三份 header 都是 `@880ed58e … dirty=yes … exe-sha256=ce29d722…`（`stale=no`，`branch=hook-probe`）；dirty 是这次还没提交的两个 `.py` 与两页 `.scratch/`，提交在其后，三趟测的就是这份字节。
- 便携产物建起来之前先跑过一趟快档（`build/test-results/20261031T002338Z-fast-j14.txt`）：`counts: cases=2458 passed=2452 failed=0 errored=0 skipped=6 unknown=0 => green`，6 条 skip 是 `test_379` 整个模块缺 `build/portable-build/mmdm.exe`（理由行逐字点名缺哪份文件、三份候选的 present/missing、取回命令 `mise run portable-build`）。`mise run portable-build` 之后重跑才得 2458/0；上表记的是后者。
- 快档 / 自检 / 全量的数与 13 那趟（2458 / 401 / 2633）逐格持平。
- 全量档那一趟 `skipped=0`，说明 `test_379` 的第三份产物那一臂真的在场判过（三份 10809856 / 13295616 / 10810368 B，A2 对 7 个名字各 0 处、`TEST INJECTION` 0 处，B/B2 在偏移 5405184 塞进去必红、C/C2 同偏移仍绿）。

### 三、补记二

`.scratch/the-product-holds-no-test-hook/issues/06-the-batch-closes.md` 末尾追加了「主控补记二：14/15 之后」，只写三件事：上面三趟的 `counts:` 与结果文件名（外加便携缺席时那一趟 skip 的读数）、票 14 第三份产物那一臂今天的形状与"不存在时整个模块 skip"的口径、以及本条探针的删除与它删完谁接。前面 457 行一个字没改，`Status:` 仍是 `claimed`。

### 四、判不了什么

- 那条探针删掉之后没留下"没人拦的东西"；但"continue 入口若哪天真把世界重建了"今天只有正控读数（`steps_delta == k`、没有 `world_rewound`），没有一条能让世界真在 continue 时重建的注入做反证。这条反证在票 11 删开关时就一起没了，不是这次删除造成的。
- 三份产物是不是同一份源码构建的：判不了（产物字节里没有 provenance）。能说的只有同一棵树、同一 commit `880ed58e` + 本次未提交的删除、同一编译器、先后两次 `mise run build` / `portable-build`；便携那份多出的 `MMDM_PORTABLE_BUILD=ON` 只碰嵌入 Python 那一块，字节数因此差 512 B。
- 便携产物不存在时那一臂 skip 的不只是第三份：整个模块 6 条（含 `build/` 那一对的 A/A2/B/B2/C/C2）一起 skip，判不了 `build/` 那一对，也不以绿记账——这是 `artifact_bytes()` 既有规矩的下界。

### 五、边界

- 改动只有四个跟踪文件：`tests/test_141_a_run_keeps_no_window.py`、`tests/test_111_one_world_machinery_two_policies.py`、`.scratch/the-product-holds-no-test-hook/issues/06-the-batch-closes.md`，以及本页的 `Status` 与这份 Report。产品一行没动。
- 没有 `worktree` / `push` / `rebase` / `amend` / stash；一个提交收下全部改动。
