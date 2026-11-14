# 26: 存盘再打开，身份要回到原处

**What to build:** 一份工程存盘之后再打开，编辑数据的身份要回到存盘前的那一个——ADR 0058 的承诺是"同一内容同一字节、解析回来同一内容"，而票 11 的读数说今天**不是**：打开工程之后 `edit_identity=18cc7dd5…`，而用命令一路建出同样内容得到的是 `82c66e87…`。这一票先判"这是不是真的不相等，以及差在哪一叶"，再决定是修产品还是修承诺。

**Blocked by:** 11

**Status:** resolved

- [x] 先量：同一份工程①存盘前那一刻的身份；②存盘再打开之后的身份；③从空工程用命令建出同样内容之后的身份。三者两两比对，给出**不同的那一叶**（哪一份模型、哪一叶：动作/静态/图/物理档/镜头/顺序/工程其它段）
- [x] 若只是少数几叶不同（例如图文本、`model_path`、`session` 段），说清它们该不该进身份：进了身份就要求"读回来一字不差"，不进身份就是"存盘不改变内容"这条被放宽
- [x] 判据：存盘→打开之后 `edit_identity` 与存盘前**逐字节相同**；若最终裁定"某几叶不进身份"，那几叶要在 `compute()` 里明写不进，并由一条判据钉住"它们改了也不动身份"
- [x] 票 11 的 `test_426` 那一组（"工程的另一个实例"）落在这一票的结论上：要么并进"同一把键"，要么明确写成"同一份工程的两个实例"（今天的写法）

## Comments

来源：票 11 的最可能被推翻的那一条。它没有把"两个实例给出同一份字节"升级成"与命令建出来那份逐字节相同"，因为读数说两者身份不同——这是本票的入口证据。

## Answer

### 一、三份身份（读数走 `build/mmdm.exe python`，脚本在 `.dsh/t26/read.py`，参数在 `--` 之后）

前置：下面每一对读数的**内容**是同一份（行表逐字节相等，`dump_bones` 与 `render_frame` 的 sha256 相等：
摆锤那一对是 bones=6f436157… / picture=eda69ccf…），所以"身份不同"不是"内容不同"。

修之前（本工作树）：

- ① 存盘前那一刻（命令建出，绝对路径拼法）：`c872d72c64d0dc27…`；同一条命令换相对拼法是 `5b658602c78b0fbd…`
- ② 存盘再打开（另起一个进程 `open_project`）：`0ceb0f9da38e26ce…`（两种拼法存出来的文件打开都是它——文件把拼法换成了相对引用，值没有换）
- ③ 另一个进程从空工程建出同样内容：`c872d72c64d0dc27…`（与 ① 逐字节相同）
- 存盘本身不动身份：同一会话存盘前后两次问，同一个值（两种拼法都是）
- 票 11 的主 checkout 上同一条命令是 `82c66e87cbb6…`：同一份内容、另一个目录，两个身份

四种内容各量一次（修之前，建出 vs 打开）：

- 绝对拼法 `c872d72c…` vs `0ceb0f9d…`
- 相对拼法 `5b658602…` vs `0ceb0f9d…`
- 带一条镜头轨 `a321de28…` vs `9439751b…`
- 带一张约束图 `ef038ffb…` vs `30246e3c…`

修之后：绝对拼法与相对拼法都是 `e9bac18aa3d72ba2…`（拼法不再进身份），镜头轨 `b10d0ceb3446…`，
约束图 `4bd8d8caf4d0…`，四种内容的存盘前 = 存盘后 = 打开后，逐字节相同。

### 二、差在哪一叶

拿存盘出来的那份工程文件当探针，一次只改一格，打开之后问身份（修之前）：

- 不改：`0ceb0f9d…`
- `format` 写成 `"mmdm.project/03"`（同样的内容）：`b4cf5017…` —— 格式串在身份里
- `models[0].reference` 写成绝对路径（同一个模型文件）：`db0ed32c…` —— 拼法在身份里
- `models[0].motion_source` 清空：`e07555a9…`；写回同一个文件的绝对路径：`0ceb0f9d…` —— 身份里存的是解析后的绝对路径，而装动作那道门存的是用户打的拼法
- `models[0].identity` 1→7：`3f5713c7…`；动作里一个键的数值：`04878885…`；静态旋转：`1d21c3d4…`；重力：`7975dc18…`；`timeline.end` / `end_live`：`fdd303e4…` / `446529eb…`；`objects` 多一个：`5f66754a…`；根上多一段不认识的：`94c36e8b…` —— 这些都该进身份，也确实在
- `viewport.camera_aspect` / `viewport.frame` / `session.profile`：`0ceb0f9d…` —— 不在身份里（与 `compute()` 一致）

结论（差的那几叶，都是"来路的拼法"，不是内容）：

- 模型记录叶（`edit-data.model-record`）：`reference`（存盘时按工程文件位置重算的拼法）、`motion_source`（同一个动作文件的另一种拼法；用相对路径点时连模型的 `source_path` 也随门进来）。不该进身份：`reference` 是存盘时由 `source_path` 现算的派生副本，写出口根本不读它；`motion_source` 是"诊断用的来源"，动作本身在动作叶里。
- 工程叶（`edit-data.project`）：`format`（`""` ↔ `"mmdm.project/3"`）。不该进身份：它是写出口的常量，不是文档的一格——一份从文件来的值与一份没存过盘的值因此永远不相等。
- 镜头轨叶（`edit-data.camera-track`）：`source`（`camera(<路径>)` ↔ `project(<工程路径>)`）。不该进身份：键是内容，来源是拼法。
- 图叶（`edit-data.graph`）：`origin`（`model`/`file`/… ↔ 打开时一律 `project`）；`source` 这一趟恰好由工程文件原样带着走，但它是同一类拼法。不该进身份：图的字节是内容。
- 动作、静态、物理档、顺序、工程其它段（重力/对象/末尾记录/不认识的段）：回来了，一个字节不差；改它们身份就动。
  旁注（不当结论）：物理档这一叶今天是个常量——`write_the_profile` 没有调用者，会话的 `session.profile` 只落在世界的输入上，不进编辑数据；所以换 `session.profile` 不动身份。

### 三、裁定：修产品（被否掉的两条路）

- 否掉"修承诺"（把那几格写成"身份包含来路"）：那样同一份内容在另一个目录（`82c66e87` vs `c872d72c`）、
  换一种拼法（`c872d72c` vs `5b658602`）、存一次盘都会换身份，而这三种都不是编辑；ADR 0058 的
  "解析回来是同一份内容"就成了空话。
- 否掉"存盘把格式串/相对拼法写回值里"：那让存盘变成一次编辑（值变了、脏了）。这条用红证明了：
  存盘之后顺手写一次文档（改重力那一格）→ 四种内容全红，见下面第四条。

落地（产品侧四处，判据侧一处）：

- `ModelRecord::compute()` 不再写 `reference_` 与 `motion_source_`（只写 `source_path_` 与不认识的段）。
- `CameraTrackValue::compute()` 不再写 `source_`；`GraphValue::compute()` 不再写 `source_` 与 `origin_`。
- `ProjectValue::compute()` 不再写 `format_`（两个末尾记录仍在）。
- `asset_key_of()` 把模型文件的路径归一成绝对、词法规范、平台分隔符的那一个：记在模型记录上的路径与被
  资产缓存查的键是同一个字符串（这是 `source_path` 留在身份里的前提），并且同名的两种拼法只解析一次。

### 四、判据与红绿原文

新判据 `tests/test_427_a_saved_project_opens_on_its_own_identity.py`（9 例，编号从 427 起）：

- `test_the_save_moved_nothing`：存盘前后两次问，逐字节相同（四种内容各一次）
- `test_the_identity_came_back`：另起一个宿主打开存出来的文件，身份与存盘前逐字节相同
- `test_the_content_came_back`：打开之后的行表、`dump_bones`、`render_frame` 与建出来那一份逐字节相同
- `test_the_cells_that_stay_out_of_the_identity_do_not_move_it`：格式串 / `reference` 拼法 /
  `motion_source` / 约束图 `source` / 工程文件站在另一个目录 —— 改了都不动身份；反面四条对照
  （动作一个键、重力、模型号、静态变换）必须动

绿（`mise run test --tier fast --no-build -j 12`）：

```
counts: cases=1475 passed=1475 failed=0 errored=0 skipped=0 unknown=0 => green
```

红（每条都只改一处、重编、跑本模块，跑完从副本还原；下面是原文，长的用 … 截断）：

一、把归一化撤掉（`wanted.path = path`）—— 相对拼法那一份打开之后回不到原处：

```
[FAIL] test_427_a_saved_project_opens_on_its_own_identity.ASavedProjectOpensOnItsOwnIdentityTest.test_the_identity_came_back: 'relative spellings': opening the file it was saved to answered identity=e9bac18aa3d72ba26cd5e610879aee63fb535e36a494dadbfdb6d08e939f1e92 where the value that was saved answers 39fdf374b734371bdbad16d1bb1a1f6f5805ff77924594cd82fb71cf09696b0e: the same content answered as another value after a save and an open …
```

二、把 `reference_` 放回 `ModelRecord::compute()`：

```
[FAIL] …test_the_cells_that_stay_out_of_the_identity_do_not_move_it: 'the reference spelled absolutely': this cell is not content, and rewriting it moved the identity from e7cafabbc6908a3aff7801ed18f5657f0f6ef5429b2a7d3f30fb36dc7e005558 to 93ab897f6648154980f9a3441795f9c2bf43901d215f7f9604ea60047413a68b: the same project answered as another value because a spelling of where something came from changed
```

三、把 `motion_source_` 放回去：`'the motion source erased': … moved the identity from b8ce988865ed6e4d… to e0ac6080d1567f87…`；
把镜头轨的 `source_` 放回去：`'the camera project in another directory': … moved the identity from 3837f3c96919e777… to 2d9be4bc0f66739d…`；
把图的 `source_`/`origin_` 放回去：`'the graph source named otherwise': … moved the identity from 092d9304d82b7b55… to eb141ba4f9b30d71…`；
把 `format_` 放回去：`'the format tag rewritten': … moved the identity from 8c679163c2001d60… to 056b90894d17185e…`。
每一条都同时红 `test_the_identity_came_back`（那一份内容的打开身份也对不上）。

四、让存盘顺手改一次文档（存盘之后把重力那一格写成 -9.8，模拟"存盘把档位写回值里"这条路）：

```
[FAIL] …test_the_save_moved_nothing: 'a constraint graph': the identity was 4bd8d8caf4d0f70c0a136dfe22515ed32a60ed8bcd4da1b33d49fb4ac4959b86 before the save and b03b70e137b7dd5ecb5008f48203f71b132d72011c0ff17077f68e313870328e after it: a save writes the document out, it does not edit it
```

"格式串写回值里"那条路今天连红都不红了（格式串已经不进身份）——这正是它被否掉的另一个理由：它买不到那条承诺。

票 11 的 `test_426`：那一组"工程的另一个实例"并进"同一把键"（五路七份读数一组，`GROUPS` 只剩一组），绿。
`tests/test_414_the_value_and_its_cell_never_fork.py` 的前提跟着改：`open_project` 那一步从"值必须动"改成
"值回到存盘那一份、历史从头开始"（前提变了，不是放宽）。

### 五、最可能被推翻的一个决定

模型文件的**解析后路径**仍留在身份里（`source_path`），只把它的拼法归一。另一种读法是"路径不是内容"：
ADR 0051 的叶子里没有点名"模型文件是哪一份"。留它的理由是一条真实的错答案风险：帧缓存按模型的编辑身份
作版本，而模型落在哪个槽由记录里的路径决定，若同一槽换成另一份 PMX 不算新版本，缓存会把上一份骨架的
姿态交给这一份。谁若能把"资产本身"放进世界/帧的键（而不是编辑数据的键），这一格就可以一并删掉。

