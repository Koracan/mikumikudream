# 22: 收尾：**行尾注释**里的票号与指向（17-A 只扫了整行注释）

**What to build:** 把 `src/**` 里**所有注释**（含**行尾注释**）中的历史与指向清掉，并按 ADR-0019 只留"看不出来"处的一句 why；配一条**词法**判据防止它再长回来。

**Blocked by:** 15（它正在改 `src/bake/bake_operator.cpp` 与 `src/gui/app_session.cpp`，而本票要动 43 个文件、包含那两个）

**Status:** done（见 Comments：票面的 **122 处 / 43 文件** 逐字复现；按 ADR-0019 决定第 3 条的 ①/② 又多扫了 47 处（`§NN` / 文档路径 / 过程词，连票面正则漏掉的 `票 C3/C5` 与不带编号的 `ADR` 也在内）⇒ 共 **169 处注释 / 69 个文件**；**95 条整条删、77 条留成不带标记的一句话**；证明换了介质 —— 剥注释后代码文本逐字符相同（词法，raw string 逐字符走；token 流与空行数也逐条相同），五类行为证据（`--help` sha256 / 探针 `[STEP]` 指纹与产物 / `generate_fixtures` 50 个产物 / 工程文件往返 / 真资产 0..120 烘焙）前后逐字相同；新判据 4 条用例（1601 → 1605，skip 0）+ 两条反证真做；基线整跑就命中票 15 那条真实资产偶发 1 次）

## 为什么（我自己的派工漏了，我来记账）

票 17-A 的判据与证据全部建立在"**整行**注释"上：它的词法计数是"整行每个非空白字符都在注释里"，它的删除账是 7508 **行**，它那条更强的证明是"**去掉整行注释后**代码逐字节相同"（票 17-B 也有同样口径，只是它另外手改了 16 条行尾注释）。
我派工时只说"把记录历史和指向文档的注释全部移除"，**没有点名行尾注释**；它回报"残留 = 0"用的也是整行口径 —— 于是**行尾注释整批漏过去了**。

## 实测（我自己的词法扫描器，`build/logs/scan_marker_residue.py`；字符串字面量单独计）

```text
命中「票 N | docs/ | .scratch | ADR-00」的：
  src/** 里**注释**中：122 处，落在 43 个文件
  src/** 里**字符串字面量**中：156 处，落在 29 个文件  ← 产品输出，ADR-0019 决定 4 豁免；`--help` 那一批用户之后另行重构
例：src/gui/shell.cpp 注释 16 处、src/gui/gizmo_session.cpp 注释 9 处、src/gui/main.cpp 注释 9 处、
    src/eval/vmd_draft.h 注释若干处（"票 23/25 的旧行为…"）、src/core/scene.h（"票 08 的报告会消费"）…
对照：17-B 那三个文件（app_session.cpp / project_file.cpp / timeline.cpp）注释命中 = 0（它手清过行尾）
```

## 交付物 / 验收

- [ ] 把 43 个文件里那些**行尾注释**按 ADR-0019 处理（删历史/指向/复述；只有"看不出来"才留一句 why，且**留的那句也要去掉票号**）。
- [ ] ★ **证明换了介质**（票 17-B 与票 19 的教训）：删行尾注释**必然**改动那一行代码文本，所以**不许**用"`git diff -U0` 过滤后零行"当判据。用**词法**证明：**把所有注释剥掉后，代码文本逐字符相同**（EOL 归一化；并复核"原本就是空行"的行数不变）。
- [ ] **行为逐字节不变**：`--help` 的 sha256、探针 `[STEP]` 指纹、工程文件 save/open 往返、夹具导出产物、真资产烘焙产物（短区间）—— 与改动前逐字相同（先量下来并排贴）。**不许**拿编译产物 raw sha256 当介质（MSVC 时间戳）。
- [ ] ★ **一条词法判据（防止再长回来）**：扫 `src/**/*.{cpp,h}` 的**注释**（必须用词法：跳过字符串与 raw string，票 17-A 证明过正则会把 `*out = value;` 与着色器里的文本误判）里不得出现 `票 N` / `docs/` / `.scratch` / `ADR-00`；命中 ⇒ 红并点名**文件 + 行 + 命中词**。字符串字面量**不在**这条判据的范围里（产品输出）。
- [ ] 反证（真做）：A 往一个行尾注释里塞回 `票 99` ⇒ 上面那条判据红并点名；B 把某个注释块改写成会改代码的形式（例如顺手改一个常量）⇒ "代码逐字符相同"那条红。
- [ ] 全量 ⇒ OK + `[SKIP-CENSUS] 跳过 0 条`；用例数只增**这一条**判据的模块那么多；不许新增 skip；不许改 docs/**；不许动主检出的 HEAD。

## 纪律

1. **删，不改指**（ADR-0019 决定第 3 条）；行尾注释与整行注释**同一条尺子**。
2. 判据要**词法**，不许正则扫原文（票 17-A 实测：正则会把 `*out = value;` 这类代码行和着色器文本一起误判）。
3. 新写的注释按 ADR-0019：不许票号、不许指 docs/票面/ADR 编号、不许复述代码。

## Comments

### 分支 / 基线 / 提交

* 工作树 `.dsh/wt/t-gui22`，分支 `impl/gui22-trailing-comments`，基线 **aeccc37**（= master；票面就是它上面那一提交）。主检出的 HEAD 一个字没动，别的工作树没碰。
* 实现提交：**IMPL_SHA**（69 个 `src/**` 文件 + 1 个新判据模块 `tests/test_71_comments_carry_no_ticket_or_doc_pointer.py`）。
* 票面提交：本提交（只动本文件）。

### 数字：票面复核 + 我自己多扫的两类

票面那个扫描器（`build/logs/scan_marker_residue.py`，它把仓库根写死在主检出里）在主检出（= 基线）上跑出来：

```text
$ python build/logs/scan_marker_residue.py
src files with a marker in a COMMENT: 43 | comment hits: 122
src files with a marker in a STRING: 29 | string hits: 156
```

与票面**逐字相同**。我自己写的词法扫描器（`src/gui/viewport.cpp` 的 HLSL 原始字符串按定界符逐字符走，不用正则扫原文）在同一棵树上得到同一个数（122 处 / 43 文件），所以下面以 **122 处注释 / 43 个文件** 为票面交付面。

**我多扫的两类（超出票面那 4 个词，按 ADR-0019 决定第 3 条的 ①/②）**：

* `§NN`（`plan §10.2` 这类小节号）、文档路径（`CONTEXT.md`、`README.md`）、过程词（`本票` / `票面` / `当时` / `本轮` / `那一轮`）；
* 票面正则漏掉的形态：`票 C3/C5`（票号不是数字）与不带编号的 `ADR`。
⇒ 扩展集在基线上是 **169 处注释 / 68 个文件**（含票面那 122 处），另外 1 个文件只为一句「见 cmake/README 的说明」而改。

| 量 | 基线 | 清扫后 |
|---|---|---|
| 票面 4 词在**注释**里 | 122 处 / 43 文件 | **0 / 0** |
| 扩展集在**注释**里 | 169 处 / 68 文件 | **0 / 0** |
| 票面 4 词在**字符串字面量**里 | 156 处 / 29 文件 | **156 / 29**（一行没动） |
| 动过的文件 | — | 69 个 `src/**` + 1 个新模块 |

清扫的账：**95 条注释整条删掉**（93 条行尾注释 + 2 行整行注释），**77 条改成不带历史/指向的那句话**。

### 逐文件账

| 文件 | 票面 4 词命中 | 扩展集命中 | 删掉的行尾注释 | 删掉的整行注释 | 留下的 why（票面集） | 留下的 why（扩展集） |
|---|---|---|---|---|---|---|
| `src/gui/shell.cpp` | 16 | 16 | 13 | 0 | 3 | 0 |
| `src/gui/app_session.h` | 7 | 10 | 6 | 0 | 1 | 3 |
| `src/gui/gizmo_session.cpp` | 9 | 10 | 8 | 0 | 1 | 1 |
| `src/gui/main.cpp` | 9 | 10 | 9 | 0 | 0 | 1 |
| `src/gui/timeline.h` | 8 | 8 | 6 | 0 | 2 | 0 |
| `src/physics/bullet_physics_stepper.cpp` | 2 | 5 | 1 | 0 | 1 | 3 |
| `src/fixtures/fixture_specs.cpp` | 0 | 4 | 0 | 0 | 0 | 4 |
| `src/gui/gizmo_session.h` | 4 | 4 | 4 | 0 | 0 | 0 |
| `src/gui/shell.h` | 4 | 4 | 4 | 0 | 0 | 0 |
| `src/gui/viewport.h` | 4 | 4 | 2 | 0 | 2 | 0 |
| `src/operators/interaction_context.h` | 3 | 4 | 3 | 0 | 0 | 1 |
| `src/core/scene.h` | 1 | 3 | 0 | 1 | 1 | 2 |
| `src/eval/eval_probe_operator.cpp` | 3 | 3 | 2 | 0 | 1 | 0 |
| `src/eval/internal_ik.h` | 3 | 3 | 0 | 0 | 3 | 0 |
| `src/eval/vmd_draft.h` | 3 | 3 | 0 | 0 | 3 | 0 |
| `src/gui/edit_seam.cpp` | 3 | 3 | 3 | 0 | 0 | 0 |
| `src/gui/edit_seam.h` | 1 | 3 | 1 | 0 | 0 | 2 |
| `src/gui/gizmo_cli.cpp` | 3 | 3 | 3 | 0 | 0 | 0 |
| `src/gui/usage_text.cpp` | 3 | 3 | 3 | 0 | 0 | 0 |
| `src/gui/viewport_scene.cpp` | 3 | 3 | 1 | 0 | 2 | 0 |
| `src/gui/viewport_scene.h` | 3 | 3 | 1 | 0 | 2 | 0 |
| `src/report/manifest.h` | 0 | 3 | 0 | 0 | 0 | 3 |
| `src/report/report_operator.cpp` | 1 | 3 | 1 | 0 | 0 | 2 |
| `src/bake/bake_operator.cpp` | 2 | 2 | 2 | 0 | 0 | 0 |
| `src/eval/motion_edit.cpp` | 2 | 2 | 2 | 0 | 0 | 0 |
| `src/fixtures/fixtures_operator.cpp` | 0 | 2 | 0 | 0 | 0 | 2 |
| `src/gui/file_dialogs.cpp` | 2 | 2 | 1 | 0 | 1 | 0 |
| `src/gui/file_dialogs.h` | 2 | 2 | 0 | 0 | 2 | 0 |
| `src/gui/timeline_cli.cpp` | 2 | 2 | 2 | 0 | 0 | 0 |
| `src/io/pmx_file.h` | 0 | 2 | 0 | 0 | 0 | 2 |
| `src/operators/registry.h` | 2 | 2 | 0 | 0 | 2 | 0 |
| `src/physics/physics_probe_operator.cpp` | 2 | 2 | 2 | 0 | 0 | 0 |
| `src/eval/camera.h` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/eval/camera_dump_operator.cpp` | 1 | 1 | 1 | 0 | 0 | 0 |
| `src/eval/collapse_operator.cpp` | 1 | 1 | 1 | 0 | 0 | 0 |
| `src/eval/dump_bones_operator.cpp` | 1 | 1 | 1 | 0 | 0 | 0 |
| `src/eval/ik_constraint_graph.h` | 1 | 1 | 1 | 0 | 0 | 0 |
| `src/eval/internal_ik.cpp` | 1 | 1 | 1 | 0 | 0 | 0 |
| `src/eval/math.h` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/eval/motion_edit_operator.cpp` | 1 | 1 | 0 | 0 | 1 | 0 |
| `src/eval/skeleton_evaluator.cpp` | 1 | 1 | 1 | 0 | 0 | 0 |
| `src/eval/skeleton_evaluator.h` | 0 | 1 | 0 | 1 | 0 | 1 |
| `src/export/abc_file.cpp` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/export/abc_file.h` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/export/abc_selftest_operator.cpp` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/fixtures/fixture_specs.h` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/gui/gizmo_cli.h` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/gui/properties_panel.cpp` | 1 | 1 | 0 | 0 | 1 | 0 |
| `src/gui/properties_panel.h` | 1 | 1 | 1 | 0 | 0 | 0 |
| `src/gui/session_camera.h` | 1 | 1 | 1 | 0 | 0 | 0 |
| `src/gui/timeline.cpp` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/gui/timeline_cli.h` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/gui/timeline_panel.cpp` | 1 | 1 | 1 | 0 | 0 | 0 |
| `src/gui/undo.cpp` | 1 | 1 | 1 | 0 | 0 | 0 |
| `src/gui/viewport_cli.cpp` | 1 | 1 | 1 | 0 | 0 | 0 |
| `src/gui/viewport_cli.h` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/io/pmx_file.cpp` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/io/selftest/io_selftest.cpp` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/io/vmd_file.h` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/io/vmd_reader.h` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/operators/physics_selftest_operator.cpp` | 1 | 1 | 1 | 0 | 0 | 0 |
| `src/operators/version_operator.cpp` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/physics/physics_profile.h` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/physics/physics_stepper_impl.h` | 1 | 1 | 1 | 0 | 0 | 0 |
| `src/report/compose.cpp` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/report/h1.cpp` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/report/paths.h` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/report/sha256.h` | 0 | 1 | 0 | 0 | 0 | 1 |
| `src/io/vmd_file.cpp` | 0 | 0 | 0 | 0 | 0 | 1 |
| **合计（69 个文件）** | **122** | **169** | **93** | **2** | **29** | **48** |

（「扩展集」= 票面 4 词 ∪ `§NN` ∪ 文档路径 ∪ 过程词；两个「留下的 why」列是改写成不带标记的注释数。）

### 留下的 why：票面那 43 个文件里的 29 条（逐条一句理由）

| # | 位置 | 留下来的那一行 | 为什么读代码看不出来 |
|---|---|---|---|
| 1 | src/core/scene.h:431 | // 机器可读的稳定标识 | SceneWarning::code 的契约（机器可读、稳定）不在类型里 |
| 2 | src/eval/eval_probe_operator.cpp:138 | // [实例][骨] 逐骨场景世界矩阵（含实例变换） | 两层 vector 的维序（哪个下标是实例）与「场景世界」的含义不在类型里 |
| 3 | src/eval/internal_ik.h:45 | // 迭代数由我们自己定：不必与 PMX 的 loop 一致 | 40 这个数是自己的口径：不取自 PMX 的 loop |
| 4 | src/eval/internal_ik.h:63 | // 解算后本节的总局部旋转 | final_local 到底是什么量（解算后的总局部旋转） |
| 5 | src/eval/internal_ik.h:86 | // 末端到目标点的位置误差 | residual 的定义（末端到目标；旁边那一格才是链根到目标） |
| 6 | src/eval/motion_edit_operator.cpp:291 | // 无头：不记录（记录是会话的事） | 为什么这一支的 journal 是空指针 |
| 7 | src/eval/vmd_draft.h:43 | // 原字节：NUL 之后的残串装不进 std::string | 为什么留原字节而不是 string |
| 8 | src/eval/vmd_draft.h:90 | // 按轨道分组，序号从 kGroupedOrderBase 起 | Grouped 的序号起点来自哪个常量 |
| 9 | src/eval/vmd_draft.h:91 | // file_record < 0 的键按同轨「按帧号」的邻居槽位摆 | Anchored 对没有文件记录的键怎么摆 |
| 10 | src/gui/app_session.h:49 | // 装载那一刻的末帧；编辑之后会与活末帧不同 | 两个末帧为什么会不一样 |
| 11 | src/gui/file_dialogs.cpp:58 | // 保存类：默认文件名由调用方按模型名给 | 这一支为什么不设默认文件名 |
| 12 | src/gui/file_dialogs.h:13 | // 「导入 PMX · VMD」：一个对话框，过滤器同时收 *.pmx 与 *.vmd | 一个枚举值为什么要同时收两种扩展名 |
| 13 | src/gui/file_dialogs.h:14 | // 只要 PMX（探针的 open-model: 留空走这条） | 为什么这一支只要 PMX、谁会走到它 |
| 14 | src/gui/gizmo_session.cpp:1496 | // 平移的键空间值（带付与量是错的） | 为什么平移取键空间值：带付与量会得到错的位置 |
| 15 | src/gui/properties_panel.cpp:149 | // 刷新结束；之后人来改数还是照常发命令 | 为什么在这里关掉刷新标志（之后的人工编辑仍要发命令） |
| 16 | src/gui/shell.cpp:230 | // 命令之前先把真控件的像素交给会话（装配的输入） | 为什么发命令前要同步一次视口尺寸 |
| 17 | src/gui/shell.cpp:245 | // 命令之前先把真控件的像素交给会话（装配的输入） | 同上（另一个回调） |
| 18 | src/gui/shell.cpp:327 | // 命令之前先把真控件的像素交给会话（装配的输入） | 同上（探针那条路） |
| 19 | src/gui/timeline.h:66 | // 起始帧（与 bake / dump_bones 的 --start 同义） | 这个字段与 CLI 的 --start 是同一个意思（跨文件契约） |
| 20 | src/gui/timeline.h:339 | // 相机轨的来源名（空串 = 没有相机轨） | 空串的约定 |
| 21 | src/gui/viewport.h:41 | // 真的建过几次资源：每一次 = 一次上传 | uploads 的语义（一次资源创建 = 一次上传） |
| 22 | src/gui/viewport.h:65 | // QtEvent 投递没进 handler 的次数（必须为 0） | 这个计数器必须是 0：不写就得去别处找这条不变量 |
| 23 | src/gui/viewport_scene.cpp:357 | // 装配只有一份实现 ⇒ 两条路报的是同一句话 | 两处为什么会出现同一句话（不是复制粘贴的重复） |
| 24 | src/gui/viewport_scene.cpp:519 | // 装配只有一份实现 ⇒ 两条路报的是同一句话 | 同上 |
| 25 | src/gui/viewport_scene.h:40 | // 与导出契约同一套语义参数 | 这套参数与导出契约同一来源 |
| 26 | src/gui/viewport_scene.h:43 | // 语义参数 → 矩阵（aspect 取上面那个） | 矩阵里的 aspect 取哪个字段 |
| 27 | src/operators/registry.h:78 | // 参数表校验没过 -> 拒绝，rc=2 | 拒绝理由与退出码的对应（同一枚举别的成员也这么写） |
| 28 | src/operators/registry.h:79 | // 算子声明不接受这个 flag 组合 -> 拒绝，rc=2 | 同上 |
| 29 | src/physics/bullet_physics_stepper.cpp:881 | // 本帧真的推进过 ⇒ end_frame 要回写姿态通道 | 这个标志为什么决定 end_frame 回写姿态 |

### 留下的 why：扩展集里的 48 条 + 2 行整行删除

| 位置 | 改之前 | 改之后 | 一句理由 |
|---|---|---|---|
| src/core/scene.h:25 | 时间轴帧率（CONTEXT.md） | 时间轴帧率 | 删掉指向 CONTEXT.md 的括号；留下的语义本身 |
| src/eval/camera.h:14 | 时间轴帧号（整数帧，CONTEXT.md 的「时间轴」） | 时间轴帧号（整数帧） | 删掉指向 CONTEXT.md 的括号；留下的语义本身 |
| src/eval/math.h:1 | 只搬语义、不搬坐标系（plan §10「求值顺序」）。 | 只搬语义、不搬坐标系。 | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/eval/skeleton_evaluator.h:28 | 行主序**场景世界**矩阵（平移在 3/7/11），含实例变换 —— 本票的验收对象 | 行主序**场景世界**矩阵（平移在 3/7/11），含实例变换 | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/export/abc_file.cpp:121 | 绕开 recon §2.2 里 cyclic 采样的两个坑（参数顺序、采样时间必须落在一个 cycle 内）。 | 绕开 cyclic 采样的两个坑（参数顺序、采样时间必须落在一个 cycle 内）。 | 删掉指向文档的那半句；留下的话本身还说明一件读代码看不出来的事 |
| src/export/abc_file.h:1 | （Blender 导入端的旋转走 XZY 欧拉重排且忽略 shear，是雷区，见 plan §11）。 | （Blender 导入端的旋转走 XZY 欧拉重排且忽略 shear，是雷区）。 | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/export/abc_selftest_operator.cpp:21 | 票面 30fps 整数帧 | 30fps 整数帧 | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/fixtures/fixture_specs.cpp:1058 | * 每一份都带 >= 1 个形态 + 一个 表情 表示枠（plan §20：真实 MMD 9.32 的硬要求）； | * 每一份都带 >= 1 个形态 + 一个 表情 表示枠（真实 MMD 9.32 的硬要求）； | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/fixtures/fixture_specs.cpp:1287 | 「它前面没有别的非空非必需段」（plan §21.4 第 8 条）—— 与文件名无关。 | 「它前面没有别的非空非必需段」—— 与文件名无关。 | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/fixtures/fixtures_operator.cpp:370 | （sha256 被 manifest 与已入库的真值 provenance 钉着），重造会断掉「真值 ↔ 它当时消费的输入」这条链； | （sha256 被 manifest 与已入库的真值 provenance 钉着），重造会断掉「真值 ↔ 它消费的输入」这条链； | 删掉过程叙述（当时 / 本轮）；留下的不变量本身 |
| src/fixtures/fixtures_operator.cpp:371 | 而「相机段的**内容**是否也参与决定 MMD 的读取行为」至今**没有定论**（plan §21.5：ikoff-goodcam 已取消）， | 而「相机段的**内容**是否也参与决定 MMD 的读取行为」至今**没有定论**（ikoff-goodcam 已取消）， | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/gui/app_session.h:177 | 变了但算子没跑 ⇒ 有人绕过了缝（票面禁止） | 变了但算子没跑 ⇒ 有人绕过了缝 | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/gui/app_session.h:23 | 0 = 本票实现；非 0 = 留给那一票（触发时**点名拒绝**，不是死项） | 0 = 已实现；非 0 = 留给将来（触发时**点名拒绝**，不是死项） | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/gui/edit_seam.h:29 | 骨下标（日志/不变量用；算子按**名字**找，与本票的拾取同一把尺子） | 骨下标（日志/不变量用；算子按**名字**找，与拾取同一把尺子） | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/gui/edit_seam.h:64 | 变了、但算子没跑 ⇒ 有人绕过了缝（票面禁止） | 变了、但算子没跑 ⇒ 有人绕过了缝 | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/gui/gizmo_cli.h:15 | 命令行里真的有本票的模式开关之一 | 命令行里真的出现了它的模式开关之一 | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/gui/gizmo_session.cpp:823 | 只是拾取（票面第 1 条） | 只是拾取，不进入拖拽 | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/gui/main.cpp:303 | 命令行里真的有本票的模式开关之一 | 命令行里真的出现了它的模式开关之一 | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/gui/timeline_cli.h:15 | 命令行里真的有本票的模式开关之一 | 命令行里真的出现了它的模式开关之一 | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/gui/viewport_cli.h:19 | 命令行里真的有本票的三个模式开关之一 | 命令行里真的出现了它的三个模式开关之一 | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/io/selftest/io_selftest.cpp:121 | （CONTEXT.md 的无损兼容）只能在**文件级**兑现。每个额外参数都是一份只做「读进来 + 写出去」的样机： | 无损兼容只能在**文件级**兑现。每个额外参数都是一份只做「读进来 + 写出去」的样机： | 删掉指向 CONTEXT.md 的括号；留下的语义本身 |
| src/io/vmd_file.cpp:35 | 其余是滑动重复的副本，还有几个位置固定是 0（见 src/io/README.md「VMD 插值块」一节）。 | 其余是滑动重复的副本，还有几个位置固定是 0。 | 删掉指向 cmake/README 的括号（那是设计文档）；留下的标志语义本身 |
| src/io/vmd_file.h:114 | （CONTEXT.md）。这条承诺只能在**文件级**兑现：read_vmd_file 读进来 → write_vmd 写出去。 | 这条承诺只能在**文件级**兑现：read_vmd_file 读进来 → write_vmd 写出去。 | 删掉指向 CONTEXT.md 的括号；留下的语义本身 |
| src/io/vmd_reader.h:19 | ——相机属场景，不属模型实例（CONTEXT.md「场景」）。 | ——相机属场景，不属模型实例。 | 删掉指向 CONTEXT.md 的括号；留下的语义本身 |
| src/operators/interaction_context.h:1 | ★ 所有权（本票最承重的一条）：**它只借用，不拥有** ★ | ★ 所有权：**它只借用，不拥有** ★ | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/operators/version_operator.cpp:8 | 编进来的必须是 vendored 的 Bullet 2.76：物理真值全靠它的行为（plan §4）。 | 编进来的必须是 vendored 的 Bullet 2.76：物理真值全靠它的行为。 | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/physics/bullet_physics_stepper.cpp:409 | offset = inverse(骨骼全局变换) * rbMat（plan §10.2）。骨骼全局变换用**建模姿态**（Bone::origin + 单位旋转）， | offset = inverse(骨骼全局变换) * rbMat。骨骼全局变换用**建模姿态**（Bone::origin + 单位旋转）， | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/physics/bullet_physics_stepper.cpp:410 | 注意这里的 bone_rest_world 是**静置**（CONTEXT.md 的「静置」）：它只是 offset 的基准，**不是**刚体初值。 | 注意这里的 bone_rest_world 是**静置**：它只是 offset 的基准，**不是**刚体初值。 | 删掉指向 CONTEXT.md 的括号；留下的语义本身 |
| src/physics/bullet_physics_stepper.cpp:51 | 刚体/关节的初始旋转：rotMat = Ry * Rx * Rz（plan §10.2，抄 saba 的刚体创建： | 刚体/关节的初始旋转：rotMat = Ry * Rx * Rz（抄 saba 的刚体创建： | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/physics/physics_profile.h:1 | 不吃 Bullet 2.76 的引擎默认值（plan §10.1 的清单）。字段 → Bullet 成员的对应见 profiles/README.md。 | 不吃 Bullet 2.76 的引擎默认值。 | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/report/compose.cpp:231 | 合成的时间戳由调用方决定：这里绝不自己塞墙钟（确定性，plan §6.1 硬要求 1）。 | 合成的时间戳由调用方决定：这里绝不自己塞墙钟（确定性）。 | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/report/h1.cpp:40 | rotMat = Ry * Rx * Rz（plan §10.2）。与 physics_stepper_impl.cpp 建世界时的定义**必须**一致， | rotMat = Ry * Rx * Rz。与 physics_stepper_impl.cpp 建世界时的定义**必须**一致， | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/report/manifest.h:121 | 绝不允许它混进别的字段，否则「同一输入连跑两次逐位相同」就没了（plan §6.1 硬要求 1）。 | 绝不允许它混进别的字段，否则「同一输入连跑两次逐位相同」就没了。 | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/report/manifest.h:3 | 不共享写入路径的任何假设（plan §13 的教训：和写入器共享假设的校验器抓不到写入器的错）。 | 不共享写入路径的任何假设（和写入器共享假设的校验器抓不到写入器的错）。 | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/report/manifest.h:85 | 路径统一成正斜杠（Windows 的 '\\' -> '/'）。plan §6.1 硬要求 6：跨机器比较时路径不变。 | 路径统一成正斜杠（Windows 的 '\\' -> '/'）：跨机器比较时路径不变。 | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/report/paths.h:2 | * 结果必须**确定**（同一输入两条路径 -> 同一字符串），也只处理正斜杠形式（plan §6.1 硬要求 6）； | * 结果必须**确定**（同一输入两条路径 -> 同一字符串），也只处理正斜杠形式； | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/report/report_operator.cpp:734 | manifest 记录的是"谁产生了这份产物"，两边各写各的名字就会漂（plan §6.1 硬要求 5）。 | manifest 记录的是"谁产生了这份产物"，两边各写各的名字就会漂。 | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/report/sha256.h:3 | 规范：FIPS 180-4。输出一律 64 位**小写**十六进制（plan §6.1 硬要求 2）。 | 规范：FIPS 180-4。输出一律 64 位**小写**十六进制。 | 删掉指向 plan 小节的括号；留下的那条要求本身读代码看不出来（确定性 / 顺序 / 跨文件一致） |
| src/core/scene.h:436 | （CONTEXT.md 的阶段二 spec：「模型实例拥有真正的 transform（平移 + 旋转，不支持非均匀缩放）」）。 | (整行删除) | 整行删：括起来的是 CONTEXT.md 的转述，下一行已经把语义写死了 |
| src/eval/skeleton_evaluator.h:49 | profiles/README.md 冻结、每个字段都必须出现、改动要连同 manifest 一起记），而起始帧是**这一次 | (整行删除) | 整行删：一句悬空的残句加一个 profiles/README.md 的指向，读代码看不出来它想说什么 |
| src/core/scene.h:326 | VMD 的「物理演算後」标志（见 cmake/README 的说明） | VMD 的「物理演算後」标志 | 删掉指向 cmake/README 的括号（那是设计文档）；留下的标志语义本身 |
| src/fixtures/fixture_specs.cpp:1742 | 相同、且落在资产自己的限位盒外）⇒ A 的 theta=0 **没有资格**当判据（本轮只把 A 用在 theta=10°）。 | 相同、且落在资产自己的限位盒外）⇒ A 的 theta=0 **没有资格**当判据（A 只用在 theta=10°）。 | 删掉过程叙述（当时 / 本轮）；留下的不变量本身 |
| src/fixtures/fixture_specs.cpp:2249 | 驱动的腿骨旋转，采到的就不是「曲线的形状」而是「IK 求解的结果」，这一票要判的东西会被冲掉。 | 驱动的腿骨旋转，采到的就不是「曲线的形状」而是「IK 求解的结果」，判据要看的东西会被冲掉。 | 删掉指向文档的那半句；留下的话本身还说明一件读代码看不出来的事 |
| src/fixtures/fixture_specs.h:67 | 服务哪几张票 | 服务哪几条用例 | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/gui/app_session.h:21 | 显示文本（中文；**没有**「（票 N）」这种占位时代的化石后缀） | 显示文本（中文；不留占位后缀） | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/gui/timeline.cpp:1475 | 会话是单实例形状（多实例是另一张票；装载时 >1 条直接拒绝） | 会话是单实例形状（装载时 >1 条直接拒绝） | 删掉指向文档的那半句；留下的话本身还说明一件读代码看不出来的事 |
| src/io/pmx_file.cpp:98 | QDEF 仍然拒绝（不是静默降级）：本轮没有 QDEF 的采集需求，多写一种类型等于多一个 | QDEF 仍然拒绝（不是静默降级）：没有 QDEF 的采集需求，多写一种类型等于多一个 | 删掉过程叙述（当时 / 本轮）；留下的不变量本身 |
| src/io/pmx_file.h:44 | SDEF：写侧**不再**拒绝（票 C3/C5 的资源准备）。PMX 里 SDEF 顶点 = 2 个骨索引 + 1 个权重 + | SDEF：写侧**不再**拒绝（资产准备需要）。PMX 里 SDEF 顶点 = 2 个骨索引 + 1 个权重 + | 删掉过程叙述（这是哪一票做的 / 票面怎么写）；留下的字段或判据语义本身 |
| src/io/pmx_file.h:46 | 写侧不支持（只读；本轮没有 QDEF 的采集需求） | 写侧不支持（只读；没有 QDEF 的采集需求） | 删掉过程叙述（当时 / 本轮）；留下的不变量本身 |
| src/report/report_operator.cpp:201 | 「我们交付的第 0 帧（起始帧）比 MMD 渲染路径少一步物理」是这条 ADR 明写的代价，不许只写在 ADR 里。 | 「我们交付的第 0 帧（起始帧）比 MMD 渲染路径少一步物理」是刻意的代价：必须在这里说出来。 | 删掉指向文档的那半句；留下的话本身还说明一件读代码看不出来的事 |
### 证明 ①：换介质（词法）—— 剥掉注释后代码文本逐字符相同

仪器 `.dsh/t22/prove.py`（**不进仓库**）：对每一份 `src/**/*.{cpp,h}` 做四件事 ——

1. 词法剥注释（普通字符串 / 字符字面量 / raw string 都跳过；`src/gui/viewport.cpp` 的 HLSL 文本按定界符逐字符走），EOL 归一化成 LF 之后再比；
2. 无归一化的 token 流比（字符串字面量算一个 token ⇒ 它也在证明范围内）；
3. 空行（只有空白）行数比；
4. 介质非空转（原文确实变了、注释字节确实少了）。

```text
$ python .dsh/t22/prove.py .dsh/t22/stage <worktree>
[P1] files=157  comment-stripped text identical=157  differing=0 []
[P2] token streams identical=157  differing=0
[P3] blank (whitespace-only) line count equal in 157 of 157 files
[P4] files whose line count changed: 2 [('src/core/scene.h', -1), ('src/eval/skeleton_evaluator.h', -1)]
[V ] raw bytes differ in 69 files; comment bytes removed=4993; comment-stripped bytes delta=506
[OK] 只是注释变了；注释外逐字符相同
```

读法（口径如实写在这里）：

* **P1 的归一化只有两项**：EOL、以及每行的**行尾空白**（删一条行尾注释必然留下它前面那串对齐空格；把这串空格一起删掉才是干净的提交）。剥掉注释后的字节差 **506 字节**，全部是那 93 条删除各自前面的空白。
* **P2 一点归一化都没有**：注释外的 token 序列（含每一个字符串字面量）逐条相同 ⇒ 行尾空白之外，注释外一个字符都没动。
* **行数**：只有 2 个文件各少 1 行，两行都是**整行注释**：`src/core/scene.h:436`（CONTEXT.md 的转述，下一行已经把语义写死）与 `src/eval/skeleton_evaluator.h:49`（一句悬空的残句 + profiles/README.md 的指向）。票面那 122 处**没有一条**是整行注释，所以那 43 个文件的代码行一行都没增没减。
* **P3**：空行数逐文件相同（原本就是空行的行数不变）。
* 票面给的那条式子（`git diff -U0` 过滤后零行）我**没有**用：删行尾注释必然改动那一行代码文本，那个式子会假绿。

### 证明 ②：行为逐字节不变（五类，前后并排）

仪器 `.dsh/t22/evidence.py` + `.dsh/t22/compare_evidence.py`（**不进仓库**）。五类：`--help` 的 sha256、`--window-probe` 若干 op 的 `[STEP]` 指纹与产物、`generate_fixtures` 的 50 个产物、工程文件 save/load/save 往返、真资产短区间烘焙 0..120。

下面这份是**最终树**（EOL 归一化 + 重建之后）的读数；改动前、改动后第 1 次（归一化之前）与最终这三份的结论同形。

```text
$ python .dsh/t22/compare_evidence.py before/fingerprint.json after2/fingerprint.json
--help (gui) sha256                                        SAME 18124 bytes
--help (cli) sha256                                        SAME 48566 bytes
generate_fixtures rc                                       SAME 50 files
generate_fixtures product bytes                            SAME 50 vs 50 files
probe_fixture rc                                           SAME 
probe_fixture [STEP] fingerprints                          SAME 12 vs 12 lines
probe_fixture [PROGRESS] minus the scheduler measurements  SAME 11 vs 11 lines
probe_help rc                                              SAME 
probe_help [STEP] fingerprints                             SAME 8 vs 8 lines
probe_help [PROGRESS] minus the scheduler measurements     SAME 3 vs 3 lines
probe_fixture product sha256                               SAME 
probe_fixture saved sha256                                 SAME 
probe_fixture resaved sha256                               SAME 
probe_fixture bones sha256                                 SAME 
project save -> load -> save round trip                    SAME 
bake real 0..120 rc                                        SAME 
bake real 0..120 products                                  SAME 2 vs 2 files
[OK] 五类证据逐字相同
```

| 证据 | 改动前 | 改动后 |
|---|---|---|
| `mmdm_gui.exe --help` | 18124 字节 `57518bd1…654e491` | 同 |
| `mmdm.exe --help` | 48566 字节 `920d5f7f…36232e1` | 同 |
| `generate_fixtures` 产物 | rc=0、50 个文件的 sha256 集合 | 逐条同 |
| 探针夹具那一串 op | 12 条 `[STEP]`（含 upload / viewport / 产物 sha256 `26bce40f…`） | 逐条同 |
| 工程文件往返 | 3450 字节 `0840bdaf…`（save == resave） | 同 |
| 真资产烘焙 0..120 | `miku_baked.vmd` 3040599 字节 `622924dc…` + `manifest.json` 1304 字节 `0c2f1e21…` | 逐字节同 |

**三处被抹平的字段（都是「测量」而不是「产物」，抹平前后都贴出来）**：

1. `[PROGRESS]` 行里的墙钟字段 `ticks=` / `op_ms=` / `first_event_ms=` / `last_event_ms=`：它们就是「这次机器跑了多久」（票 12/68 正是按区间判它们的）。例：op4 改动前 `ticks=5 op_ms=67`、改动后 `ticks=9 op_ms=65`；同一条里 `events=44 frames=41 frame_first=1 frame_last=41 stages=3 stage=final-check` 前后逐字相同。
2. 探针自报的**事件循环泵次数**：`[PROGRESS]` 里是 `session_pumps=2` vs `session_pumps=1`，`[STEP]` 那句日志里是「事件循环被请求转了 **2** 次」vs「**1** 次」——同一个数的两种写法（判据只要求「真的转过」，不要求次数）。同一条 `[STEP]` 里的 `upload=` / `viewport=` / 产物 9398 字节 sha256 `26bce40f…` / 物化动作 539 字节 sha256 `2aa06659…` / 41 条帧进度 / 3 条阶段事件 前后逐字相同。
3. 每次导出的**临时目录名**带进程号（票 15 之后的每进程一份 scratch）：`…-run-244284-0\session-motion.vmd` vs `…-run-297936-0\session-motion.vmd`；抹平 `-run-<pid>` 后其余逐字相同。

⇒ 除这三处之外，五类证据的**每一个字节**（含所有 sha256、字节数、计数、布尔、状态字段、日志正文）逐字相同。抹平这三处不是「放宽容差」：它们是调度/时钟/进程号的测量值，本来就不属于「行为逐字节不变」这条判据的通货。

STEP6_NOTE
### 判据：一条词法判据（防止再长回来）

新模块 `tests/test_71_comments_carry_no_ticket_or_doc_pointer.py`，**4 条用例**（都是正的，没有 skip）：

| 用例 | 判什么 |
|---|---|
| `TheScannerTellsCommentsFromLiteralsTest.test_a_marker_in_a_string_or_a_raw_string_is_not_a_comment` | 仪器自检：一份合成源码里放 4 处标记 —— 普通字符串里、`R"hlsl(...)hlsl"` 原始字符串里、`//` 注释里、`/* */` 注释里 —— 只能认出**注释里的那两处**（`票 99` / `票 96`）。这条同时钉住「原始字符串逐字符走」：跳过去就会把着色器文本当注释读（票 17-A 实测过）。 |
| `NoCommentInTheSourceNamesATicketADocOrAnAdrTest.test_no_comment_carries_a_ticket_number_or_a_document_pointer` | 本票的主判据：词法扫 `src/**/*.{cpp,h}` 的**注释**（字符串与 raw string 跳过），命中就红并**逐条点名文件 + 行 + 命中词**。 |
| `…test_the_criterion_names_a_marker_put_back_into_a_real_source_file` | 模块自带的反证（不写盘）：取**真实文件** `src/gui/shell.cpp`，先在控制组上判它当前是绿的（有分辨力），再把 `// 票 99` 塞进它的行尾注释 ⇒ 必须点出 `src/gui/shell.cpp:<行> 命中 '票 99'`。 |
| `…test_the_scan_covered_every_source_file` | 守卫不许变空洞：扫到的文件数 ≥ 150（实测 157）、点名 4 个具体文件必须在清单里、全树读到的注释段数 > 2000（实测 2877）。 |

命中的词/式（**票面点名的 4 个是其子集**）：`票<号>`（含 `票 C3/C5` 这种非数字号）、`ADR-00NN` / 不带编号的 `ADR`、`docs/`、`.scratch`、`§NN`、`CONTEXT.md`、`本票|票面|上一轮|本轮|当年|当时|那一轮`。

基线（改动前）跑它：**红**，逐条点名 ——

```text
$ python tests/test_71_comments_carry_no_ticket_or_doc_pointer.py        # 在基线 src 上（.dsh/t22/probe_bad）
FAIL: test_no_comment_carries_a_ticket_number_or_a_document_pointer (__main__.NoCommentInTheSourceNamesATicketADocOrAnAdrTest.…)
AssertionError: Lists differ: ["src/bake/bake_operator.cpp:5 命中 '票 06'",[7097 chars]§6'"] != []
src/bake/bake_operator.cpp:5 命中 '票 06'
src/bake/bake_operator.cpp:14 命中 '票 12'
src/core/scene.h:25 命中 'CONTEXT.md'
src/core/scene.h:431 命中 '票 08'
src/core/scene.h:436 命中 'CONTEXT.md'
…（共 180 个命中词，落在 169 处注释 / 68 个文件上：一条注释里可能有两个词）
```

清扫后跑它：**绿** ——

```text
$ python tests/test_71_comments_carry_no_ticket_or_doc_pointer.py
----------------------------------------------------------------------
Ran 4 tests in 1.062s

OK
```

**计数账**：用例数 **1601 → 1605**（只多这 4 条）；skip 仍然 0 条（不新增 skip）。

### 反证（真做，两条）

**A：往一个行尾注释里塞回票号 ⇒ 主判据红并点名**

```text
$ python -   # 往 src/gui/shell.cpp 的一条行尾注释后追加 ' 票 99'（打在第 230 行）
patched at line 230
$ python tests/test_71_comments_carry_no_ticket_or_doc_pointer.py
AssertionError: Lists differ: ["src/gui/shell.cpp:230 命中 '票 99'"] != []
"src/gui/shell.cpp:230 命中 '票 99'"
- ["src/gui/shell.cpp:230 命中 '票 99'"]
$ cp <备份> src/gui/shell.cpp          # 回滚这一处
$ python tests/test_71_comments_carry_no_ticket_or_doc_pointer.py
Ran 4 tests in 0.927s
OK
```

**B：顺手改一个常量、同时把注释重排 ⇒ 「代码逐字符相同」红**

```text
$ python -   # src/eval/internal_ik.h：注释挪到上一行，迭代数 40 -> 41（同时改了两样）
$ python .dsh/t22/prove.py .dsh/t22/stage <worktree>
[P1] files=157  comment-stripped text identical=156  differing=1 ['src/eval/internal_ik.h']
[P2] token streams identical=156  differing=1
[P3] blank (whitespace-only) line count equal in 157 of 157 files
[P4] files whose line count changed: 3 [('src/core/scene.h', -1), ('src/eval/internal_ik.h', 1), ('src/eval/skeleton_evaluator.h', -1)]
[V ] raw bytes differ in 69 files; comment bytes removed=4998; comment-stripped bytes delta=511
[FAIL] 有注释外的差别
$ cp <备份> src/eval/internal_ik.h       # 回滚
$ python .dsh/t22/prove.py .dsh/t22/stage <worktree>
[V ] raw bytes differ in 69 files; comment bytes removed=4993; comment-stripped bytes delta=506
[OK] 只是注释变了；注释外逐字符相同
```

★ **反证 A 的第一次回滚我写错了，记在这里**：当时用 `git checkout -- src/gui/shell.cpp` 回滚 —— 而这一处的清扫**还没提交**，于是 `git checkout` 把清扫一起回滚了，回滚后那条「应当转绿」的读数反而 2 个失败（判据红 + 控制组红）。这是**错的回滚**（回滚错了对象），不是产品缺陷。我把那两个文件从清扫后的副本复原、改用**备份副本回滚**重做了一遍，上面贴的是重做后的原始输出。

### 边界 / 如实登记（本票没做或没判成的东西）

1. **多扫的两类是我按 ADR-0019 决定第 3 条扩的，不是票面点名的**：票面给的正则只认 `票` 后跟数字与 `ADR-00`，因此**漏掉了** `票 C3/C5`（票号不是数字）与不带编号的 `ADR` —— 票面的 122 是**下限**。我把 §NN、文档路径、过程词一并扫了（多 47 处注释 / 25 个文件 + 1 个只为 README 指向而改的文件），判据的命中集也相应扩到上面那 9 个词/式。**票面点名的 4 个是其子集**，所以票面那条验收照旧成立。
2. **与 ADR-0019 决定第 5 条的张力，如实登记**：ADR 写「不设『注释里不许出现某词』的用例（拿代码钉文本弊大于利）」，而本票面明确要求一条词法判据。我按**票面**执行（用户口径也要求防它长回来）；这条判据只钉**注释的形态**，行为那半的牙在证明 ①②（删注释不改任何字节）。
3. **字符串字面量一处没动**：`--help` / 报错 / 日志里的 156 处标记是**产品输出**（ADR-0019 决定 4），`--help` 那一批用户之后另行重构。不是自述：用词法把带标记的**运行时字符串**行抓出来、去掉行号后逐行 diff ⇒ 空。

```text
$ python .dsh/t22/strings_diff.py stage <worktree> strings_before.txt strings_after.txt
before literals with a marker: 156 lines / 29 files
after  literals with a marker: 156 lines / 29 files
content identical (line numbers dropped): True
$ sed 's/^[^:]*:[0-9]*\t//' strings_before.txt > a.txt; sed 's/^[^:]*:[0-9]*\t//' strings_after.txt > b.txt; diff a.txt b.txt
STRING CONTENT DIFF: empty
```
4. **2 处 `README` 注释留着**：`src/fixtures/fixture_specs.h:66` 与 `src/fixtures/fixtures_operator.cpp:111` —— 它们指的是**生成物** `assets/fixtures/README.md`（夹具算子自己写出来的那份清单），不是设计文档；删掉反而看不出那个字段会被写进哪里。
5. **26 处 `见 <代码符号>` 的指路没动**：ADR-0019 禁的是指向 `docs/**` / `.scratch` / ADR 编号 / `§NN`；指向**代码与测试**是允许的落点（票 14/18 也这么留）。
6. **`docs/**` 一个字没动；`tests/**` 只加了一个新模块**；主检出 HEAD 没动；没新增 skip；`--allow-stale-binary` 一次都没用。
7. **全量前的前置**：`MSYS_NO_PATHCONV=1 MMDM_QT_ROOT=<主检出>/.dsh/qt/6.11.2/msvc2022_64 cmd /c "tools\pack.bat --build-only"`，然后**同一个 `MMDM_QT_ROOT`** 跑 `cmd /c "tools\test.bat"`（`test.bat` 内部再调 `build.bat`，环境变量随进程传下去 —— 票 23 那条坑）。
8. **票 15 那条真实资产偶发**：基线整跑**就**命中 1 次（`test_70_atomic_bake_products.TwoProcessesOneRelativeTargetTest.test_the_poller_never_saw_a_complete_but_not_final_product`，poller 读产物路径时 `[Errno 13] Permission denied`）——与本次改动无关，也不判成「环境性」；细节与改动后的读数见下一节。
### 全量（`pack.bat --build-only` → `test.bat`，同一个 `MMDM_QT_ROOT`）

```text
$ MSYS_NO_PATHCONV=1 MMDM_QT_ROOT=D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64 cmd /c "tools\pack.bat --build-only"
[OK] portable build only        PACK_RC=0
$ MSYS_NO_PATHCONV=1 MMDM_QT_ROOT=<同一个> cmd /c "tools\test.bat"
```

**改动前**（基线 aeccc37，日志 `.dsh/t22/baseline.log`）：

```text
Ran 1601 tests in 1539.123s

FAILED (failures=1)
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[FAIL] 1601 个用例，1 个失败/出错
TEST_RC=3
```

**改动后**（日志 `.dsh/t22/after_run.log`）：

```text
Ran 1605 tests in 1556.790s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1605 个用例全部通过
TEST_RC=0
```

**计数账：1601 → 1605** —— 只多新判据模块那 4 条用例；两次都是 **skip 0 条**，没有新增 skip。

**改动前那 1 条红，如实写在这里（不判成「环境性」）**：

* `FAIL: test_70_atomic_bake_products.TwoProcessesOneRelativeTargetTest.test_the_poller_never_saw_a_complete_but_not_final_product`
* `AssertionError: Lists differ: [(1790875870.9953792, "[Errno 13] Permission denied: '…\build\test-tmp\t70-atomic-bake\real-cli-out\miku_baked.vmd'")] != []`
* 这是票 15 那条真实资产（83 MB 产物）的窗口/共享冲突家族：poller 在算子写产物时去读它被拒。**改动后那次整跑没有重复它**（整跑绿），所以它既不是本票引入的、也没法在这台机器上稳定复现；这条仍归票 15。

**EOL 归一化（我自己留下的工件，如实登记）**：

* 我的清扫按 `\n` 切行、而一条行尾注释的段包含它前面的 `\r`，所以被改的那 94 行在**工作副本**里从 CRLF 变成了 LF（其余行不动）。
* 这不是产品差异、也不是提交差异：`core.autocrlf=true` ⇒ 提交里的 blob 一律是 LF。我把两种状态各 `git add -A` 一次，`git ls-files -s` 的 **70 条 blob 哈希逐条相同**（`diff` 输出为空）⇒ 提交内容逐字节相同。
* 归一化（把那 94 行补回 CRLF、新模块也一并改成 CRLF）之后，我**重建**（`build.bat` + `pack.bat --build-only`）并在最终树上重跑了判据模块、证明 ① 与五类证据：五项全部与上面一致：`build.bat` rc=0、`pack.bat --build-only` rc=0、判据模块 `Ran 4 tests / OK`、证明 ① `[OK] 只是注释变了；注释外逐字符相同`、残渣扫描 `extra 0 / ticket-word 0 / any-biao 0`、五类证据 compare **逐条 SAME**（`COMPARE_RC=0`，输出见证明 ②）。
* 没有为了消 `git status` 的 LF 警告去改任何元数据 / 时间戳 / 环境变量（那是「让检查恰好通过」）。

### 12. 收（tech lead 的独立验收）

**合并**：master 上的合并提交（no-ff；基线 aeccc37；69 个 `src/**` + 新判据模块 + 本票面）。

**我自己复核（不靠它的脚本）**：词法剥注释后**代码文本逐行相同**（尾随空白忽略）：**69/69 文件相同、0 不同**。
★ 我第一次量出"38 个文件不同" —— 那是**我的仪器**：我剥掉注释却没忽略注释前留下的尾随空白，而清扫顺手把它们去掉了。**它早就声明过这 506 字节**（"剥注释后只差 506 字节，全是那 93 条删除前面的行尾空白"）⇒ 我量到的正是它已经披露过的东西。

**它的判据**（`tests/test_71_comments_carry_no_ticket_or_doc_pointer.py`）我读过词法部分：`MARKER = re.compile(r"票\s*[0-9A-Za-z/]*|ADR[-\s]*[0-9]*|docs/|\.scratch|§\s*[0-9]+|CONTEXT\.md")`，四条用例里有一条**仪器自检**（字符串/raw string/块注释里的同样文本**不算**）、一条**主判据**（点名文件+行+命中词）、一条**模块自带反证**（往真实 `src/gui/shell.cpp` 塞回标记必须红）、一条**防空洞守卫**（≥150 文件 / >2000 注释段）。基线树上红（180 个命中词逐条点名），清扫后绿。

## ★ 我做的裁决：票面要求"设一条禁用词判据"，而 ADR-0019 决定第 5 条写着"不设注释禁用词用例"

这是**票面与 ADR 的正面冲突**，由我裁。**裁定：保留判据，并把 ADR 决定第 5 条的射程收窄**（已写进 `docs/adr/0019-comments-explain-only-what-code-does-not.md` 的「补记」）。理由：
1. **事实**：决定第 3 条禁的三类内容，在票 17 那一轮**整批漏掉了行尾注释**（122 处 / 43 文件），而那一轮的"残留 = 0"是**整行口径**的自证 ⇒ **没有牙的规矩在一轮之内就长了回来**；
2. **区分两种"钉文本"**：（a）**钉措辞/钉正确性**的判据（文档正文、帮助里必须出现某句话）⇒ **仍然禁**（ADR-0018 决定 5，它们会漂）；（b）**词法地禁一类标记**（票号/文档路径/ADR 编号/§NN）⇒ **允许且应当有** —— 它禁的正是决定第 3 条已经禁的东西，票号不会"重新变对"，所以它不判措辞、不会漂；
3. **条件（缺一不可）**：词法（字符串与 raw string 不算；票 17 实测正则扫原文会误判 `*out = value;` 与着色器文本）、点名文件+行+命中词、自带反证、防空洞守卫 —— 它这四条**都做到了**。

**我接受的披露**：① 它的命中集**超出**我票面的 4 个词（多 47 处：`§NN`、文档路径、过程词、`票 C3/C5`、不带编号的 ADR），判据的命中集随之扩大（票面 4 词是其**子集**）—— 我认，因为它走的是 ADR-0019 决定第 3 条的 ①②，而不是自创规矩；② 留下 2 处 README 指路（指的是**生成物** `assets/fixtures/README.md`）与 26 处"见 <代码符号>"（**指向代码是允许的**）；③ 它的第一次反证回滚用了 `git checkout --`，把**未提交的清扫一起回滚了**，它从备份副本复原那两个文件后重做并**如实记进票面** —— 这种自报正是我要的。

**全量**：改动前 `Ran 1601 / FAILED (failures=1) / 跳过 0 条`（那条红是**票 24** 的 poller 偶发，已在修）；改动后 `Ran 1605 / OK / 跳过 0 条`。计数账 1601 → 1605（+4 = 只多它新加的判据模块）。