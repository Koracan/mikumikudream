# 05: 骨骼叠加层换成模板加实例

**What to build:** 骨骼叠加层改成静态圆环与方块模板 + 每骨一次实例；上传账补上叠加层那三格（重建几次、多少线顶点、那块动态顶点缓冲的容量）。今天每 draw 现展开整条叠加层（206 骨时约 1.5 MB）并整块重传，镜头一动就全废——缓存那条路因此被否，判据也不靠"镜头别动"。

**Blocked by:** 无（可以立刻开工）

**Status:** resolved

- [ ] 暂停且镜头不动：叠加层重建次数为 0，线顶点数不涨（今天每 draw 都重建）。
- [ ] 相机移动：重建次数可以涨，但这一拍 CPU 展开的顶点数与骨数成正比、与标记的段数无关（判据写成"展开顶点数不超过 c 乘骨数"；c 与模板段数无关——段数住在模板里，正是这一条要抓的东西；实测 c = 3，见下面"主控改的票面一处"）。
- [ ] 上传账多三格且都能读：重建次数、线顶点数、缓冲容量；容量是那块动态顶点缓冲的实际字节数。
- [ ] 像素侧与今天一致：既有那几条叠加层像素判据一字不改地绿着。
- [ ] 反证：把"模板加实例"退回成"每 draw 现展开"（`$MMDM_*` 注入），第一条必红。

## 判不了什么

不判 GPU 侧实例绘制的耗时。不为叠加层立顶点预算与截断语义——超限仍然按今天的样子失败或涨容量。实例属性是否被后端支持，只在本仓唯一那条 QRhi/D3D11 后端上证明（全仓今天没有任何实例绘制，这一票是第一个）。
(End of file - total 17 lines)

## Report

分支 bp-front（基线 e077f8bc，开工时 `git merge main` 一次：Already up to date），本票一次提交：实现 + 判据 + 本报告。

### 一、做了什么（逐条对验收点）

1. 验收点一（不动不重建、线顶点数不涨）：
   - 叠加层那一族搬出 `render_core.cpp`，成了自己的 `BoneOverlayLayer`（`src/gpu_render/bone_overlay_layer.{h,cpp}`，
     725 行；`render_core.cpp` 1650 -> 1312 行）。它的入口是 `record_the_beat(batch, facts, pixels, scale,
     view_projection, pixel_matrix)`：先按这一拍的全部输入算一个 64 位 FNV 身份（每根骨的头 / 子骨位置 / 轴 / 五个
     标志 + 相机矩阵 + 像素尺寸 + 逻辑缩放 + 选中组 + 主选中 + 控制器名与位置 + 拒绝串），与手上那一份相同就
     **一个字节也不重建**（不展开、不传缓冲、绘制次序原样），不同才重建。
   - 读数是这一层自己数的四格：`bone_overlay_beats`（画了几次）、`bone_overlay_rebuilds`（重建了几次）、
     `bone_overlay_expanded_vertices`（最后一次重建 CPU 写了几个顶点 / 记录）、`bone_overlay_capacity_bytes`
     （它那两块动态顶点缓冲的实际字节数之和）。出口两处：`render_frame` 答案那一行与 data 半
     （`src/render/render_frame_{operator,declaration}.cpp`、`OffscreenFrame`、`cgpu_render/renderer.h` 的
     `facts`），以及上传账那条具名读数（`viewport_ledger` 的 JSON + 那句话，经
     `Viewport::overlay_reading()` / `MainWindow::ViewportLedger`）。
   - 读数：test_337 A「beats 1 -> 2, rebuilds 1 -> 1, expanded 10 -> 10，两张图同一个 sha256」；test_338 B「still
     beats 7 -> 8, rebuilds 3 -> 3, expanded 10 -> 10, capacity 7912」。两处都先判 beats 涨了（那两拍真的各画
     了一次），否则"没重建"会判在一个没发生的拍上。
2. 验收点二（镜头动了：重建涨，展开的顶点数与骨数成正比）：
   - 模板是**一块静态顶点流**（圆描边环 / 圆中环 / 圆实心 / 方描边环 / 方中环 / 方实心 / 叉 / 菱形三件 / 一段
     线角，共 1818 个 float），随逻辑缩放变才重建；每根骨只交**一份记录**（64 字节：起点、终点、法线、三族
     颜色），骨线的那两条边各再一份。GPU 那一侧按实例属性读记录（`QRhiVertexInputBinding(64, PerInstance)`），
     一次绘制读一条：`setVertexInput` 把顶点缓冲绑到那一块的起点、把记录缓冲绑到那一份记录的偏移，`draw(count,
     1, 0)`。这是全仓第一次实例绘制，走的是本机唯一那条 QRhi/D3D11 后端。
   - c = 3：**每一根骨最多三份记录** —— 一枚标记的一份，加上骨线两条边各一份（一条边一份记录，因为两条边的
     法向不同）。标记那一圈的 32 段住在模板里，不进这一笔：把 32 改成 64，这一格一个数也不动（今天它每骨
     约 492 个顶点，其中 480 个是标记）。
   - 读数：test_337 B「the moved beat rebuilt 1 -> 2 time(s) and expanded 10 vertex/vertices for 4 bone(s)
     (budget 12)」；test_337 C 八根骨那一臂 expanded 22 <= 24；test_338 C 同一条budget在真窗口上也是 10 <= 12。
   - 票面写"c 由模板段数决定"，与实现不符：c 是"每骨几份记录"，与模板有几段无关（正因为它无关，这条判据才
     抓得住"把段数搬回 CPU"）。这一条要请主控改票，见第六节。
3. 验收点三（上传账多三格且都能读）：
   - 三格 + 一格前提（beats）：`bone_overlay_rebuilds` / `bone_overlay_expanded_vertices` /
     `bone_overlay_capacity_bytes` / `bone_overlay_beats`，两处出口同一个来源（`BoneOverlayReading`）。
   - 读者：test_337 A/B/C 与 test_338 A/B/C 各读一遍；capacity 判的是"它是一块真的动态缓冲"（> 0）、"不动
     的一拍不涨"、"骨数翻倍才涨"（7912 -> 8680 字节，4 骨 -> 8 骨），**不判**它的精确字节数（那会把这一版
     两块缓冲的布局抄成判据）。
4. 验收点四（像素侧与今天一致，既有判据一字不改）：
   - `tests/test_189`、`test_196`、`test_220`、`test_221`、`test_231`、`test_270` 这六个模块的 21 条**一个
     字都没改**，全绿（投影、形状、颜色、拾取半径都还是原来那几条数字）。这一条是"换法不换图"的直接证据。
   - 像素为什么该逐位相同：标记的每个角现在是 `centre + local`（模板里存 `local`，着色器做一次 float 加法），
     今天 CPU 做的是同一件事的一次 float 加法；骨线的角是 `(起点或终点) + 法向 * u`（u = ±1，乘法精确），
     与今天 `from ± normal` 是同一次加法。所以两条路的顶点坐标逐位相同。
5. 验收点五（反证：退回每 draw 现展开，第一条必红）：
   - 产品级注入 `$MMDM_OVERLAY_EXPAND_EVERY_DRAW=1`（`session/bone_overlay.cpp`，与既有的
     `$MMDM_OVERLAY_SKIP_CROSSES` 同一族，未识别值不生效）：同一块模板、同一条算式，改由 CPU 在每一拍把整块
     模板展开成一条顶点流（等同这一票之前的形状），于是 rebuilds / expanded_vertices 每一拍都涨。
   - test_337 E 的注入臂：rebuilds 1 -> 2 -> 3 -> 4，expanded 696（4 骨 12 次绘制的整块展开）对干净那一臂的
     10；第一条判据在那一臂上红，红里点名判什么、期望什么、实际拿到什么（见第三节）。
   - 两臂的五张图（first / again / moved / moved-again / wide）逐字节相同：test_337 D「5 picture(s) identical
     across the two arms (6f660a3209768f67)」。注入换的是"谁来展开"，不是三角形。

写下的注释（都只在代码看不出"这一格回答的是哪件事"的地方）：

- `bone_overlay_layer.h`：`BoneOverlayReading` 四格各是哪件事；类那一句"模板 + 每骨一份记录、输入没变就
  不重建、注入退回每拍展开"；`OverlayPiece` 一句"块内是局部偏移或 (u, v)"。
- `bone_overlay_layer.cpp`：顶点记录三处布局常量各一句（多少格、哪几格是什么）；"一条有宽度的线段"那一条
  算式与绘制处同源；`the_point` 一句"与着色器那一支逐字相同"（这是"两臂像素相同"的根据，读代码看不出）；
  `record_the_beat` 里"进着色器的是像素到 NDC 的矩阵，不是相机矩阵"（这一处踩过一次，读代码看不出来）。
- `render_core.cpp` 那一句：叠加层那一拍"输入没变就一次也不重建，更新记进同一个 batch"。
- `session/bone_overlay.h`：注入那一条"三角形逐字相同，换的是谁来展开"。

### 二、改判据的清单与理由

- **没有改任何既有判据。** 这一票的像素面消费者（test_189/196/220/221/231/270）与上传账面消费者
  （test_177/178/266/62/329/326/327/328）一个字都没动，全绿。
- `src/session/identity_table.cpp` 里那句散文（"the render_frame answer line's four counts"）是**这一行**的
  读者说明：这一票给那一行加了四格，原文因此过期，我把它改成"设备那四格 + 叠加层那四格"。这是删掉一份过期
  副本，不是加一条判据（test_289 只判每行答得出那四件事，不判措辞）。
- `tests/window_ledger.py` 加两条登记（不是判据）：test_337 两次启动、test_338 一次启动，各带一句为什么。
- 新增判据两条模块：`tests/test_337_the_overlay_is_a_template_and_an_instance.py`（离屏那一帧，两次启动：干净
  臂 + 注入臂）与 `tests/test_338_the_ledger_carries_the_overlay_cells.py`（真窗口，上传账那三格）。

### 三、反证那一枪的原始红输出

注入臂（`$MMDM_OVERLAY_EXPAND_EVERY_DRAW=1`）上的第一条判据，原样：

```
[T337] E: nothing changed between the two pictures, and the layer rebuilt its stream 1 time(s) more
(bone_overlay_rebuilds 1 -> 2, bone_overlay_expanded_vertices 696 -> 696): a beat whose inputs are the ones the
layer already holds rebuilds nothing
```

产品自己那一行（stderr，注入时打一次）：

```
[WARN] overlay: $MMDM_OVERLAY_EXPAND_EVERY_DRAW=1 is injected: the layer expands its whole template into one
vertex stream on the CPU on every draw instead of uploading one record per bone, so 'a beat whose inputs did not
change rebuilds nothing' must go red in the reading (the triangles themselves are the same ones, byte for byte).
This is a TEST INJECTION, not a normal path.
```

改答案里的值那一枪（真窗口那条账，把"不动那一拍"的 rebuilds 改成涨过的样子）：

```
[T338] D: nothing changed between the two still beats and the layer rebuilt its stream 1 time(s) more
(bone_overlay_rebuilds 3 -> 4, bone_overlay_expanded_vertices 10 -> 13): a beat whose inputs are the ones the
layer already holds rebuilds nothing
```

### 四、关键读数长什么样（这一趟真跑的）

```
[T337] A: beats 1 -> 2, rebuilds 1 -> 1, expanded 10 -> 10, one picture 6f660a3209768f67
[T337] B: the moved beat rebuilt 1 -> 2 time(s) and expanded 10 vertex/vertices for 4 bone(s) (budget 12)
[T337] C: capacity 7912 -> 8680 bytes (4 bones -> 8 bones), expanded 10 -> 22
[T337] D: 5 picture(s) identical across the two arms (6f660a3209768f67)
[T338] A: {'bone_overlay_beats': 7, 'bone_overlay_rebuilds': 3, 'bone_overlay_expanded_vertices': 10,
          'bone_overlay_capacity_bytes': 7912}
[T338] B: still beats 7 -> 8, rebuilds 3 -> 3, expanded 10 -> 10, capacity 7912
[T338] C: the moved beat rebuilt 3 -> 4 time(s) and expanded 10 vertex/vertices for 4 bone(s) (budget 12)
```

一份四根骨的链：标记 4 份记录 + 骨线 3 根骨 x 2 份 = 10；容量 7912 字节 = 模板 7272 + 10 x 64。今天同一份骨架
是 4 x (圆环 192 + 实心 96) 量级的顶点（约 1.2 万字节），206 骨那份样机是 1.5 MB 量级。

### 五、验收读数（这一趟真跑的，命令与原样的行）

```
$ mise run build
[OK] ...\build\mmdm.exe
$ mise run lint
[lint] $ python scripts/lint/source_hygiene.py --all
（无命中行）

$ mise run test --tier fast --no-build -j 3 --pattern 'test_221*|test_231*|test_270*|test_189*|test_220*|test_196*'
[RESULT] passed 21, failed 0, errored 0, skipped 0, unknown 0

$ mise run test --tier fast --no-build -j 3 --pattern 'test_177*|test_178*|test_289*|test_326*|test_327*|test_328*|test_329*|test_266*|test_126*|test_299*|test_337*|test_338*'
[RESULT] passed 67, failed 0, errored 0, skipped 0, unknown 0

$ mise run test --tier fast --no-build -j 2 --pattern 'test_337*|test_338*'
[RESULT] passed 9, failed 0, errored 0, skipped 0, unknown 0

$ mise run test --tier full --no-build -j 2 --pattern 'test_62*|test_14_viewport*'
[RESULT] passed 34, failed 0, errored 0, skipped 0, unknown 0
```

真窗口那两条（test_338 与 test_337 的两次启动）都在本机 `QT_QPA_PLATFORM=windows` 上跑了；冷启动预算表已登记
（337 两次、338 一次）。

### 六、留了什么旧账与判不了什么

- 票面"c 由模板段数决定"与实现不符：c = 3 是"每骨几份记录"，与模板有几段**无关**（这正是这条判据要抓的
  东西）。请主控改这一句。
- **骨线那两条边仍由 CPU 每拍展开**：每根骨两份记录，而标记那一族（每骨约 480 个顶点）整块搬到了 GPU。
  于是每拍 CPU 写的是"每骨 1 份标记记录 + 每骨线 2 份"，不是零：这一票换掉的是那一族的大头（约 40 倍），
  没有把它做成"每拍零顶点"。判不了"每拍零顶点"这件事。
- 容量那一格是**两块**动态顶点缓冲之和（顶点流 + 记录流），不是一块；名字里说了它是什么，判据只判它是一块
  真的缓冲、不动不涨、骨多了才涨。
- 模板在逻辑缩放变了时重建，那一次也算一次重建（它真的是一次重建）。
- 判不了 GPU 侧实例绘制的耗时；判不了顶点预算与截断语义（超限仍然按今天的样子涨容量）；判不了别的后端上
  的实例属性（只在本机这条 QRhi/D3D11 上证明过）。
- 判不了物理驱动的那几拍"不重建"：那里骨真的在动，重建是对的。另外顺带发现一件与这一票无关的事：
  **同一份工程、同一个相机摘要、同一个尺寸，帧 0 的离屏图在两次启动之间会不同**（物理在帧 0 上不是历史的
  稳定量）；两条新判据因此都用自己写下的、没有刚体的骨架，不拿物理当画面判据。这一条可能值得单独记一笔。
- 会话那一侧的老入口 `AppSession::note_viewport_ledger` 没有视口，不答这三格（它今天已经没有产品调用方，
  只有测试名表里提到它）；三格只住在那条活的 `viewport_ledger` 读数上。
- 身份是一个 64 位 FNV 哈希：碰撞概率名义上的事，没有为它立判据。
- 没有改 `checklist.md`、没有动别的票、没有写 ADR、没有搬 `.scratch/performance/`，票面 Status 一字未改。


## 主控改的票面一处（随 05 落地）

原第 2 条写"c 由模板段数决定"。落地时的实现是反过来的：标记那一族（圆环/方环/实心/叉/菱形）整块住在模板里，
CPU 每拍只写每骨一份记录（加骨线两条边各一份），所以 c = 3 与模板段数无关——段数变多而这一格不动，正是这条判据要证的事。
票面按实测改成“c 与模板段数无关”，判据仍判：展开顶点数 ≤ 3 × 骨数（八骨那一臂 22 ≤ 24）。
