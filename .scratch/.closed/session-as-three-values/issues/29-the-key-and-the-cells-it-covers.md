# 29: 键说全了，比对的格也要说全

**What to build:** `test_426`（"同一把键给同一份字节"）今天只比 `STATE_CELLS` 里点名的那些格，而 `AppStateStamp` 覆盖的格比它多。凡是**在键里**的格，都必须是这把键的函数，因此都该被比对；只有**不在键里**的格才可以不比，并逐格写清它为什么不在这把键里。

**Blocked by:** None

**Status:** done

实测（票 12 的报告）：`AppStateStamp` 十四格，答案里**不在键里**的只有 (s        ) => Q + s + Qchanges(s        ) => Q + s + Q（派生存储自己的重算计数）；(s        ) => Q + s + Qsurface(s        ) => Q + s + Q（哪条门问的）也不在键里。而今天不比对的格里有：

- (s        ) => Q + s + Qdirty(s        ) => Q + s + Q（键：存盘点）、(s        ) => Q + s + Qundo_depth(s        ) => Q + s + Q / (s        ) => Q + s + Qundo_cursor(s        ) => Q + s + Q（键：撤销几格与游标那格值的身份）、(s        ) => Q + s + Qhistory_cell_identity(s        ) => Q + s + Q（同上）、
- (s        ) => Q + s + Qrender_device(s        ) => Q + s + Q（键：同名格）、(s        ) => Q + s + Qproject_path(s        ) => Q + s + Q（键：同名格）、(s        ) => Q + s + Qfrom_project(s        ) => Q + s + Q（键：编辑身份）、
- (s        ) => Q + s + Qload_end(s        ) => Q + s + Q（装载记录）、(s        ) => Q + s + Qmodel_reference(s        ) => Q + s + Q（工程文件写下的引用）。

- [x] 逐格判：它在不在这把键里（键的哪一格盖住它）—— 见下：11 格没有一格是这把键的函数
- [x] 在键里的**加进比对**；不在键里的逐格写一句为什么 —— 加进比对的是"整份答案减去点名说清的那些"，今天仍是 32 格；12 条理由写在 `NOT_THE_STATE_KEY` 旁边
- [x] 每加一格，给一条**从外面伪造**的反证 —— 逐格驱动表见下，产品一行没改
- [x] 判据主张不变（同一把键同一份字节），只是把"格"说全；件数净增减 ≤ 0 —— 快档 1490 → 1490，自检 398 → 398，`test_426` 的用例 7 → 7

## Comments

票 12 的原文：「不比较的格逐格写理由（(s        ) => Q + s + Qchanges(s        ) => Q + s + Q、(s        ) => Q + s + Qdirty(s        ) => Q + s + Q、(s        ) => Q + s + Qundo_depth(s        ) => Q + s + Q、(s        ) => Q + s + Qundo_cursor(s        ) => Q + s + Q、(s        ) => Q + s + Qhistory_cell_identity(s        ) => Q + s + Q、(s        ) => Q + s + Qfrom_project(s        ) => Q + s + Q、(s        ) => Q + s + Qproject_path(s        ) => Q + s + Q、(s        ) => Q + s + Qmodel_reference(s        ) => Q + s + Q、(s        ) => Q + s + Qload_end(s        ) => Q + s + Q、(s        ) => Q + s + Qrender_device(s        ) => Q + s + Q、(s        ) => Q + s + Qsurface(s        ) => Q + s + Q）」。其中多数在键里——键里有的却不比，等于"键说全了，没人验"。

## 逐格判：这 11 格没有一格是这把键的函数

这把键是**这一次调用面对的两份输入**：编辑数据（`edit_identity`）与视图（`frame`、`start_frame`、`preview`）。`AppStateStamp` 比它细——它还把这一份**会话自己的事实**盖进键里（存盘点、会话代号、会话序号、渲染设备、工程路径、姿态序号、世界步数），因为状态的答案里也有那几格。这条判据的五路读数正是靠"命令建出来"与"打开工程"两种**来路**对着问，所以五路在那些会话事实上必然不同（open_project 一开，工程路径、来路、装载记录、撤销史各自换一份）。把那些格当"同一把键的答案"逐格比，等于断言这五路是同一段来路——那是断言这一条判据怎么搭起来的，不是产品的事实，而且会咬住任何合法的搭法。

七份读数逐格打印（`one`、`again`、`second`、`dropped`、`process`、`instance`、`instance`；四格键七份全同）：

| 格 | 判 | 理由与实测 |
| --- | --- | --- |
| `changes` | 不在 | 派生存储自己重算了几次的计数；同一把键的两次读数答 6 与 12。 |
| `dirty` | 不在（键只盖它的一半） | 手上的值与**存盘点**比出来的，存盘点是这一份会话自己的事实：同一个宿主、同一把键，存一次盘 true → false。 |
| `undo_depth` | 键里那一格本身 | 撤销了几格：1 / 2 / 2 / 2 / 0 / 0 / 0。比它等于比"七路各自走了几步撤销"。 |
| `undo_cursor` | 键里那一格本身 | 游标站在第几格：1 / 1 / 1 / 1 / 0 / 0 / 0。 |
| `history_cell_identity` | 不在 | 撤销游标站着那一格**值的身份**；键里只有"几格"与"第几格"，没有史里那些值。实测：两台宿主编辑身份相同、`undo_depth` 与 `undo_cursor` 都是 0，这一格答 86bd… 与 7d12…。 |
| `from_project` | 不在 | 这一份编辑数据是谁写下的：命令建出来的答 false，打开工程那一份答 true，两份编辑身份完全相同。 |
| `project_path` | 键里那一格本身 | 命令建出来的会话答 ""，存过一次或打开一份工程之后答那条路径。 |
| `model_reference` | 不在 | 工程文件给这一份模型写下的来源：命令建出来写绝对来源，打开的那一份写文件里的相对引用（同一份编辑身份）。 |
| `load_end` | 不在 | 这一次是怎么开出来的装载记录的末帧：命令建出来 40，打开工程那一份 0（同一份编辑身份）。 |
| `render_device` | 键里那一格本身 | 而这一版无窗口宿主只答 cpu（`set_render_device gpu` 是具名拒绝），比它等于比一个常量。 |
| `surface` | 不在 | 哪条门问的这一次：七份读数都从控制口来，答的都是 `control_port`；它说的是这次调用，不是状态。 |
| `edit_identity`（原先连名字都没列） | 键里那一格本身 | 键那一侧已经在逐格比它；放进值比对是重言式。 |

## 改了哪一处

比对的格从"点名比这 32 格"（`STATE_CELLS`）改成"**整份状态答案减去点名说清的那些**"（`NOT_THE_STATE_KEY` + `the_state_the_key_answers`）：答案 44 格减 12 格 = 32 格，与旧表一格不差，所以今天的读数不变；差别在**多出来的那几格**——答案里将来新长出一格，它默认被比，谁要它不比就得在旁边写清理由。逐格理由（12 条）写在 `NOT_THE_STATE_KEY` 旁边：这是这一票要求的"不在键里的逐格写一句为什么"，代码本身说不出"为什么不比"，docs 又不收这种逐格记录，所以那 12 行注释是必须写的。

## 从外面伪造的反证（产品一行没改；键的四格每次都相同）

| 从外面驱动 | 答案里那一格 | 读数 |
| --- | --- | --- |
| `save_project`（改存盘点） | `dirty` | true → false |
| | `project_path` | "" → …/outside.mmmproject |
| | `changes` | 6 → 7 |
| `motion_set_key` + `push_checkpoint` + `undo`（走一步撤销） | `undo_depth` | 1 → 2 |
| | `changes` | 7 → 9 |
| `set_render_device device=cpu`（换渲染设备） | `render_device` | cpu → cpu（这一版只有 cpu，换不动） |
| 另一个宿主 `open_project`（换工程路径） | `project_path` | "" → …/outside.mmmproject |
| | `from_project` | false → true |
| | `load_end` | 40 → 0 |
| | `model_reference` | 绝对来源 → ../../../assets/fixtures/single-joint-pendulum.pmx |
| | `undo_depth` / `undo_cursor` | 1 / 1 → 0 / 0 |
| 两台宿主（同一份编辑身份，撤销 0 / 0） | `history_cell_identity` | 86bd… / 7d12… |

## 一个边界：键确实**没**说全（没到产品缺陷，所以没有停）

状态答案里有 6 格不在 `AppStateStamp` 里：`changes`、`surface`、`from_project`、`history_cell_identity`、`load_end`、`model_reference`。票 12 那张表说"编辑数据的身份盖住 reference 与 `from_project`、会话序号盖住 `load_end`、撤销深度/游标盖住 `history_cell_identity`"——实测四句都不成立（数在上面那张表里）。

今天够不到"同一把键两种答案"：这几格每动一次，键里总有一格跟着动（开工程动会话代号与工程路径，装载动作动编辑身份，检查点与撤销动撤销深度/游标），所以派生存储不会交出一份过期的答案。要收紧得让这几格各自在键里有一格（或者不让状态答它们）——那是产品的改动，不是这一票的；这一票只在判据这一侧把"格"说全。

## 件数与三样绿（原文）

快档 **1490**（主干 1490，净 0）、自检 **398**（主干 398，净 0）、`test_426` 的用例 **7 → 7**（不新增用例，比对的格扩在既有的 `test_one_key_gives_the_same_bytes` 上）。

    $ mise run build
    [OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-v29\build\mmdm.exe

    $ mise run test --tier fast --no-build -j 3
    [INFO] tier=fast jobs=3 pattern=test_*.py elapsed=458.6s perf=0
    counts: cases=1490 passed=1490 failed=0 errored=0 skipped=0 unknown=0 => green

    $ mise run test --tier self-test --no-build -j 3
    [INFO] tier=self-test jobs=3 pattern=test_*.py elapsed=254.8s perf=0
    counts: cases=398 passed=398 failed=0 errored=0 skipped=0 unknown=0 => green

这三趟都在收尾 rebase 之后、这一份源码上跑（主干 `d3f03c4e`，两趟测试的读数文件头里 `dirty=no`），3 核。

比对的格确实不是空比：把 `candidate_poses` 或 `end_frame` 改坏，得到 `one call, twice answered state=… where the same key answered …: one key gave two different values (the cell(s): candidate_poses=7 != 0)`；把被排除的 `project_path` 改坏，一条问题都不出（排除表照它自己生效）。


