# 10k 全部 C++ 探针删除

用户裁决：把剩余的 C++ 探针全部删除，连同那台器械。覆盖率不是理由。技术负责原来留 13 族（10 族"门够不到"、
3 族"后继没写"）的判断被否：产品的测试手段是 `mmdm python` 与控制端口，不是进程内的第二种语言。

这一票只删，不补。

## 一、删了什么

| 路径 | 改动 |
| --- | --- |
| `tests/probes/`（28 份：`probe.h` + 13 族各一对 `.h/.cpp`） | 整目录删除，2930 行 |
| `tests/the_shadow_tree_runs.cpp` | 删除，116 行（`main` + 两条器械自己的写者） |
| `src/host/CMakeLists.txt` | 删 `shadow_tree_runs` 目标、它的 `file(GLOB MMDM_PROBE_SOURCES)` 与三行注释，−15 |
| `tests/test_85_link_determinism_flag.py` | `EXTRA_LINKED_EXES` 少 `shadow_tree_runs.exe` 一行，−1（不删的话那一臂会红：例外表里有一条不在图上） |
| `docs/agents/test-disciplines.md` | 删第 6 节"探针放哪"，−4（节标题、空行、正文） |

`git diff --cached --numstat`：**31 个文件、0 增、3066 删**。没有第三样东西：删掉的都是探针、探针的构建目标、
引用它的那一行例外表，和讲"探针放哪"的那一节。产品 `src/` 一行没动——`build/mmdm.exe` 的 sha256 前后都是
`b3a7ae03e1c9b619fc7ade9cfdefd3395556e6c29b7cd22e46a210d6ebc96b1d`。

基线那一趟器械自己的读数（删之前，`build/shadow_tree_runs.exe`）：`instrument done steps=342 failures=0`，
exit 0，945 行输出，13 族、233 条 `probe.check`。这 342 步、233 条断言就是这一票删掉的全部"看着"。

## 二、判据 1：引用为空

```
$ git grep -n 'shadow_tree_runs\|the_shadow_tree_runs\|tests/probes\|instrument done' -- src tests mise.toml mise-tasks docs scripts CMakeLists.txt
（空，exit 1）
$ grep -c shadow_tree_runs build/build.ninja
0
```

`tests/probes/` 不在盘上，`build/shadow_tree_runs.exe` 那枚旧产物也删了（`build/` 不进仓，删它只是不让盘上留一枚
没有目标的 exe）。

## 三、哪条判据从此"没人看着"——逐条点名

判据 2 的两半都没有对象可删、可改：`git grep -n 'shadow_tree\|probes/' ec054a48 -- tests` 在基线只有两处——
器械自己那 14 行 include，和 `test_85` 例外表里那一行。**没有一条 `test_*.py` 跑过这支 exe，也没有一条读过它的
`steps=`/`failures=`**；同样没有一条把器械当产品用（器械不是产品，它链的是 `mmdm_host`，产品两枚 exe 一条边都
不链它）。所以这一票的用例数一个也不会变，答案在第五节。

死的判据按族点名（步数/断言数取自删之前那一趟器械；"门"= `mmdm python` + 控制端口）：

| 族 | 步 | 断言 | 门够得到吗 | 从此没人看着的那几句（器械 check 里的原话摘要） |
| --- | --- | --- | --- | --- |
| rows | 6 | 4 | 够不到 | 两次 row model 读数只拼一次、由存储答第二次；把键改坏后存储重拼一次（要拿到存储本身） |
| rig | 15 | 10 | 够不到 | 空会话的 properties/handles/graph/bone exit 各自按名拒绝；相机 gizmo 视图没带像素对时按名拒绝、不猜；两次取姿态只算一次、改坏键后重算（`rig.changes` 不在账里） |
| writes | 10 | 12 | 够不到 | 一次落地只换它写的那一格、edit 与 history 逐字节不动；收尾时笔记本的两条被丢掉、存储收回到预算；量完的 cap 放回默认值 |
| scene | 28 | 22 | 够不到 | 每次 add_model 只问资产缓存一次（parse/hit 计数）；两个模型经工程文件往返是同一份 edit data；三种拒绝的 move 没动次序；删到空后 row model 回到空场景的行 |
| view-writes | 31 | 19 | 够不到 | 十个写视图的调用各自"只写视图"（从答案类型读）、逐字节没动 edit/history；选中与取消选中；playing 与 panels 两格 |
| gizmo | 20 | 25 | 够不到 | 指针按下/移动/松开三支；候选被 store 的 gesture 格缓存（同一位置 hit=yes、不重算）；释放保留候选、discard 丢掉候选；没有图的 ik_takeover 按名拒绝 |
| gesture-writes | 43 | 35 | 够不到 | edit_pose/edit_camera/edit_morph/ik_takeover/collapse_controllers 落在**候选**上的那一半——候选只有指针机器造得出来 |
| picture | 23 | 19 | 够不到 | 同一帧两次渲染出同一份字节；画面中央的 pick、角上没有 marker；render_display 四个开关与"不带开关按名拒绝" |
| fold | 54 | 7 | 够不到 | 折过之后 256×256 画布上那个像素落在 tip 的 marker 下、折之前不落；同一像素读同一个骨；两张图删掉 |
| batch | 16 | 10 | 够不到 | 同一个值、同一帧、三条机器历史（直接站过去、走回去、世界重建之后）给出同一个批名字与同一份字节（ADR 0063 立的那一条） |
| graphs | 48 | 33 | **够得到，后继没写** | build_ik_graph/build_controllers 第一次 build、第二次 hit、值动了计划失效重拼；camera_set_key/motion_set_key 落键与 end 跟着动；delete_model 后 end 回退到相机轨最后一键 |
| loaders | 24 | 18 | **够得到，后继没写** | open_session 的 timeline span/profile/aspect/保存点；save→load 是同一份 edit data 逐字节；非工程文件按名拒绝；取消 pin |
| motion-loaders | 24 | 19 | **够得到，后继没写** | open_motion/open_camera 落在模型与相机轨上；end 三个数跟着键走；经工程文件往返 |

读法：

- 头 10 族是**产品算子面的欠账**，不是探针的——门没有那一格读数（`derived_store` 的账里没有"拼过几次"、
  `rig.changes`、资产缓存的 parse/hit、`store.gesture` 的 builds/hits；没有收指针的算子；没有写视口那一对像素的
  调用；批的 identity/sha256 没有算子印）。从今天起这 10 族**一条都没有**，谁要看它们，得先在门上长出那一格。
- 后 3 族（96 步）不一样：**每一格都在答案里**，缺的只是一条 python 用例。10i 报告第 4 节点了材：照着
  `build_ik_graph`/`build_controllers` 的 hit 格、`open_session`/`open_motion`/`open_camera` 落在
  state/timeline/row_model 上的格、存盘再打开的身份，一族一条就能接走。这一票不动它们，所以这 96 步现在是欠账里
  最容易还的三笔。
- 两条跨族的：ADR 0043 里"器械也走这口——探针要一张画面时经口调 flush，它不自己踢一拍"这条**证明**随 picture/fold
  两族一起没了（门这一侧仍能经 flush 要画面，但没有一条判据再判"没有第二种取画面的写法"）；ADR 0063 里那一条
  批身份判据见 batch 行。
- 器械自己那两条纪律（10i 第 7 节：量完的 cap 要放回、拒绝路径的目录要先建出来）随器械消失——它们是器械之间的
  互相干扰，不是产品欠账。

**没丢的**：10i 已经换成 python 用例的七族（state、digest、ledger、account、world、edit-writes、history）现在只在
门这一侧看着：`test_427` 的保存点/脏位/工程路径、`test_431` 的检查点与撤销重做、`test_432` 的五条（存储的账、
检查点带几笔、世界、摘要与它的作用域、十三个写算子）。`digest` 的 `viewport_batch` 按名拒绝那一条也留在了
`test_432`。`test_85` 仍是"每一条链接边都带 `/brepro`"，只是例外表少一行——这不是判据的减少。

## 四、文档里刻意留下的三处

删干净的是"探针放哪"那一节。留下的是**决策记录**与**通用阶梯**，都不指这件器械的存在：

- `docs/adr/0020-judgement-discipline.md` 与 `docs/agents/test-disciplines.md` 第 2 节那格阶梯"器械 exe 的自报 /
  编译期断言 / 链接期事实"：讲的是判不了时按次序换形，`src/io/selftest` 与 `src/eval` 两枚自检 exe 仍在（`test_85`
  的例外表里还在），阶梯没有点名这台器械。要一起退休得改 ADR 0020，那是另一票。
- `docs/adr/0043`、`docs/adr/0063`、`docs/glossary/operator-layer.md`：三处都是"为什么"里的举例。ADR 与词汇表
  是记录，不重写历史；它们描述的那两条判据在第三节点名了（picture/fold、batch）。
- `docs/agents/test-disciplines.md` 第 5 节"窗口那一侧的判据判什么"讲的是"探针每一步印出来的那一批"：对象搬到了
  控制端口（`beat_viewport`/`widgets` 的读数，`test_428` 还在用），纪律仍然成立，只是措辞还叫"探针"。

这三处若技负责认为也该改，都是文档行，不碰代码。

## 五、读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `git grep … 'shadow_tree_runs\|the_shadow_tree_runs\|tests/probes\|instrument done'` | 空（exit 1）；`build/build.ninja` 里 `shadow_tree_runs` 零命中 |
| 2 | `mise run build` | exit 0，无重编（这一票不碰产品源码）；`build/mmdm.exe` sha256 `b3a7ae03…` 与基线同一条 |
| 3 | `mise run test --tier fast --no-build -j 8` | `cases=139 passed=139 failed=0`（`20261114T030124Z-fast-j8`） |
| 4 | `mise run test --tier self-test --no-build -j 8` | `cases=383 passed=382 failed=1`（`20261114T030428Z-self-test-j8`），见下 |
| 5 | `mise run test --tier full` | `cases=201 passed=201 failed=0`（`20261114T031214Z-full-j8`，这一档自己建了 `build/portable-build`） |
| 6 | `mise run pack` | exit 0，77 entries，29467216 bytes，sha256 `d0fa34c6bf6d73e7623878998f6e6b03c8cfc1e830736481d45705fd53949c6f` |
| 7 | `mise run lint` | exit 0 |
| 8 | `--api-json` | `mmdm.exe` 72 条 `2cb8beaaf754cc5197bc071f71ed0cf82947be26e10bf8bd1c7940934cfa4fc4`、`mmdm_gui.exe` 111 条 `d275ccc9a663028ff891becedbb2dc78771269d268ebefbf2894e3b12b4b1ae5`；与 10g/11b/11c 记下的那两条逐字相同，schema `mmdm.api/2` |

三档用例数**前 → 后**：fast 139 → 139、self-test 383 → 383（382 绿 + 1 红，同一条）、full 201 → 201（基线那一趟
fast 与 self-test 都在 ec054a48 上实测过；full 没有在基线上重跑，这一票没删任何用例、也没改任何一条的断言，所以
前 = 后按构造成立）。用例数一个没变正是这一票的形状：删的是器械，不是判据的用例。

**self-test 那一条红是继承来的，与本票无关。** 基线 ec054a48 上就是 382/383：

```
[FAIL] test_scratch_files_have_one_root …test_the_tree_that_is_in_the_repository_is_clean
[ B ] tools/gui_repro/run.py:249: lands 'gui-repro' at the root of the build tree (it is neither a build product
      nor on the mise run clean whitelist): move it under tests/tmp_root.py
```

原因：`tools/gui_repro/` 是"merge stageii/10i"那次合并（`409608d5`）从 main 带进来的；main 自己后来用
`2cce61ae chore: remove gui_repro` 整目录删掉（913 行），而那一笔不在本分支的基线里。删前删后同一条用例、同一句
理由，delta 为零。按技负责的裁决：不 merge main、不顺手删 `tools/gui_repro`（那会是 diff 里的第三样东西）；
merge 之后 `2cce61ae` 在树上，这一条自然变绿。

## 六、判不了什么

- 判不了第三节那 10 族。这不是"暂时没写用例"：门今天没有那一格读数（账里没有建设次数、没有资产缓存的 parse/hit、
  没有收指针的算子、没有写视口像素对的调用、没有印批身份的算子）。谁要接，先在产品算子面长读数，再写用例。
- 判不了后 3 族（graphs/loaders/motion-loaders）：材料在答案里，用例还没写。这一票按裁决不留探针等它。
- 判不了"没有第二种取画面的写法"（ADR 0043 那条）：要判得有一条能伪造"第二种写法"的路，而今天没有。
- 判不了 self-test 全绿：那一条红在基线就有，修它在票面之外（见第五节）。

## 七、改动清单

见第一节的五行；`.scratch/the-session-is-three-values/10k-report.md` 是本文件。
