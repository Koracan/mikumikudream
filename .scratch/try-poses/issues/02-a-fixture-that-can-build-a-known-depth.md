# 02: 样机：能造出已知深度的穿透

**What to build:** 按登记册登记一份样机：两个材质（法线同向，于是"图上两块颜色不同"只可能来自材质色）、一份表示枠把骨分成至少三组（其中一根骨不进任何枠）、至少一根被"物理演算"刚体驱动的物理骨骼、一个静置就交叠的裙腿对；配一份三十帧内的动作，让那处交叠在某一帧穿进一个能按几何手算出来的深度。

**为什么它是真事：** 部位、档位、顶点到骨的反向索引、静置基线都没有自己的算子，它们的可观察面只有判定的答案与染色的图。没有一份答案已知的样机，后面五张票就只能靠人看图说话。

**Blocked by:** 无（可以立刻开始；与 01 并行）

**Status:** done

- [x] 登记册里有它，别的用例按名字取得到；重跑生成器得到逐字节相同的产物。
- [x] 两个材质、法线同向；表示枠至少三组，且有一根骨不属于任何枠。
- [x] 至少一根骨被"物理演算"刚体驱动；存在一对静置就交叠的部位。
- [x] 动作的某一帧，那处穿透的深度能按几何手算出一个小数，并写进样机说明里。

## Report

### 改了什么（逐个文件）

- `fixtures/specs/leg-through-skirt.spec`（新）：一份规格就是一份样机。两条 `quad`（`normal=(0,0,-1)`、`winding=forward`）各由一条 `material` 管着；六个骨、三个 `frame`（体 / 足 / 物理）、一根不在任何 `frame_element` 里的骨；三个 `rigid_body`（`mode=dynamic`、`mode=dynamic_with_bone_position`、`mode=static`）与一个 `joint`；一份三键的模型动作（帧 0 / 12 / 24，只推腿骨）。文件头六行 `#` 注释，理由两条：其一，法线不是材质的一格而是逐顶点的，"两条 `quad` 同向"这件事在字段上只是两处相同的 `normal=`，从记录本身看不出它是这份样机的要点；其二，`bone.leg` 停在原点、无父、无旋转这件事只是三个字段，而把它"整理"成腿面的中心会静悄悄改变下面三个骨键的含义（骨键的 `position` 是位移还是绝对位置两种读法只在原点这一处重合）。第三件本来也写了一行（腿面整个落在裙面里），写完发现它与 `disciplines.md` 那段手算的前提是同一个事实，按"一处事实一处来源"删掉了：那件事从两个 `half=` 就看得出来，算式的出处只在 `disciplines.md` 那一处。
- `src/mmd/names.h`：六个新 CJK 名字（模型名、裙骨、袖骨、两个材质、一个枠）。
- `src/fixtures/dsl/spec_tables.cpp`：九行 `kSymbols`（模型名、五个骨、两个材质、一个枠）；其余符号复用已有的（`bone.leg`→左足、`bone.cloth`→布、`bone.anchor`→アンカー、`bone.loose`→未登録、`frame.body`、`frame.legs`、`rigid-body.*`、`joint.hinge`）。
- `assets/fixtures/leg-through-skirt.pmx`、`assets/fixtures/leg-through-skirt.vmd`（新）：生成器写出的字节，作为产物提交（ADR-0033：登记而不重造）。
- `assets/fixtures/manifest.json`：`fixtures` 尾部追加两条（键序照邻居；vmd 那条带 `vmd_kind`/`tracks`/`measures`/`pollution`）。顶部的 `generator` 与 `note` 一个字节没动，生成器不写这份文件。
- `assets/fixtures/disciplines.md`：新一节「已知深度的穿透样机（`leg-through-skirt`）」——两条 `quad` 的字段值、动作三帧的表、第 12 帧的已知深度 1.00（几何量）与减过静置基线 0.25 之后的 0.75，以及部位与档位要读的那几个分组。
- `tests/test_45_the_channel_discipline_moves_to_authoring_time.py`：`DECLARED` 加一行（`bone: 3`）。这是既有的、按名字登记 spec 的登记处，属于"适配到产品"。
- 本票：状态、四条勾选、这一节。

### 反证

**一、深度是字段的函数，不是抄下来的常量。** 把 `.tmp/spec-mut/` 里那份 spec 的腿面从 z=0.25 挪到 z=0.5（一行 `sed`），重新生成到另一个目录，用同一个读数器读：

```
27:quad bone="bone.leg" center=(0,8,0.5) right=(1,0,0) up=(0,1,0) half=(1,0.5) normal=(0,0,-1) winding=forward
--- depths from the mutated bytes ---
leg quad rests at z=0.5000, skirt quad at z=0.0000
frame  0 key position=(0,0,0) depths=[-0.5, -0.5, -0.5, -0.5] max=0.500000 sum2=1.000000
frame 12 key position=(0,0,0.75) depths=[-1.25, -1.25, -1.25, -1.25] max=1.250000 sum2=6.250000
frame 24 key position=(0,0,0) depths=[-0.5, -0.5, -0.5, -0.5] max=0.500000 sum2=1.000000
mutated pmx sha256 36facb67764fdc2e6d5cf01103736eec097f48052b1f143d67b2860b26312970
committed pmx sha256 61b5938c535f88a800df4851a2b80ebb93bc6a50228de308f0f33b947c59203b
```

0.5 + 0.75 = 1.25，与写进 `disciplines.md` 的那条线性式（腿面所在平面 z 就是深度）一致；已提交的字节一个都没动（sha 仍是 61b5…）。我是怎么发现的：先怀疑"说明里那个 1.00 会不会只是我把常量抄了一遍"，于是换一个腿面高度重新生成，读数跟着公式走、不跟着常量走。

**二、登记册那条判据会咬。** 往 `assets/fixtures/` 里放一个没人登记的 `stray.pmx`：

```
[RESULT] passed 10, failed 1, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_04_fixtures.CommittedFixtureBytesTest.test_the_registry_and_the_tree_describe_the_same_files: + ['stray.pmx'] : assets/fixtures holds files the registry does not describe: stray.pmx
counts: cases=11 passed=10 failed=1 errored=0 skipped=0 unknown=0 => not green
```

删掉之后同一条回到 `passed 11, failed 0`（下面验收第 2 条的原文）。这一步说明"双向一一对应"不是靠人记得。

**三、`DECLARED` 那一行是必需的。** 把加的那一行临时删掉：

```
[RESULT] passed 8, failed 1, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=9 passed=8 failed=1 errored=0 skipped=0 unknown=0 => not green
```

加回去：`passed 9, failed 0` ⇒ 新 spec 被"按名字登记"这件事真的是这条判据在管。

### 验收

1. 生成器对新 spec 跑通，两次到不同 output-dir 的 sha256 相同（`build/mmdm.exe python .tmp/gen.py -- build/fixture-out-a` / `-b`）：

```
--- run a ---
ok: True error: ''
spec ok: True
  sample-pmx leg-through-skirt.pmx 1437 61b5938c535f88a800df4851a2b80ebb93bc6a50228de308f0f33b947c59203b
  sample-vmd leg-through-skirt.vmd 407 88a8c1e3df3b2f2804bb08333f0af68eee831e09ff94debc8b005645c32bd023
disk leg-through-skirt.pmx 1437 61b5938c535f88a800df4851a2b80ebb93bc6a50228de308f0f33b947c59203b
disk leg-through-skirt.vmd 407 88a8c1e3df3b2f2804bb08333f0af68eee831e09ff94debc8b005645c32bd023
--- run b ---
ok: True error: ''
spec ok: True
  sample-pmx leg-through-skirt.pmx 1437 61b5938c535f88a800df4851a2b80ebb93bc6a50228de308f0f33b947c59203b
  sample-vmd leg-through-skirt.vmd 407 88a8c1e3df3b2f2804bb08333f0af68eee831e09ff94debc8b005645c32bd023
disk leg-through-skirt.pmx 1437 61b5938c535f88a800df4851a2b80ebb93bc6a50228de308f0f33b947c59203b
disk leg-through-skirt.vmd 407 88a8c1e3df3b2f2804bb08333f0af68eee831e09ff94debc8b005645c32bd023
```

两条输出与 `assets/fixtures/` 里那两份逐字节相同（同一份可执行文件、同一份规格）。

2. 登记册自查（`mise run test --tier fast -j 8 --pattern 'test_04_fixtures.py'`）：

```
[RESULT] passed 11, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=11 passed=11 failed=0 errored=0 skipped=0 unknown=0 => green
```

3. 三个结构事实从已提交的字节读出来（`.tmp/read_bytes.py`，不引用产品代码的一次性 PMX/VMD 读者）：

```
counts: vertices=8 indices=12 materials=2 bones=6 morphs=0 frames=3 rigid_bodies=3 joints=1
vertex 0 position=(-2.0, 6.0, 0.0) normal=(0.0, 0.0, -1.0) bones=[0]
vertex 4 position=(-1.0, 7.5, 0.25) normal=(0.0, 0.0, -1.0) bones=[1]
material name=スカート地 diffuse=(0.2,0.4,0.9,1.0) index_count=6
material name=脚 diffuse=(0.9,0.4,0.2,1.0) index_count=6
indices [0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7]
frame name=体 special_flag=2 elements=[(0, 0, 'スカート'), (0, 2, '布')]
frame name=足 special_flag=2 elements=[(0, 1, '左足')]
frame name=物理 special_flag=2 elements=[(0, 3, '袖'), (0, 4, 'アンカー')]
unframed bones: [(5, '未登録')]
rigid_body 0 name=球 bone=2(布) mode=1 shape=0 mass=1.0 position=(3.0, 8.0, 0.0)
rigid_body 1 name=カプセル bone=3(袖) mode=2 shape=2 mass=2.0 position=(4.0, 8.0, 0.0)
rigid_body 2 name=薄板 bone=4(アンカー) mode=0 shape=1 mass=0.0 position=(5.0, 8.0, 0.0)
joint name=ヒンジ type=5 a=球 b=薄板 position=(4.0, 8.0, 0.0)
bone_key bone=左足 frame=0 position=(0.0, 0.0, 0.0) rotation=(0.0, 0.0, 0.0, 1.0)
bone_key bone=左足 frame=12 position=(0.0, 0.0, 0.75) rotation=(0.0, 0.0, 0.0, 1.0)
bone_key bone=左足 frame=24 position=(0.0, 0.0, 0.0) rotation=(0.0, 0.0, 0.0, 1.0)
```

两个材质、两条 `quad` 的八个顶点法线都是 `(0,0,-1)`；三个 `frame`，第五号骨（未登録）不在任何 `frame_element` 里；`rigid_body 0` 是 `mode=1`（PMX dynamic），`rigid_body 1` 是 `mode=2`。

4. 动作三键、最后一帧 24（≤ 30）；已知深度落在第 12 帧。算式与读数（同一个读者，对已提交字节；点—三角距离，符号取三角形法线那一侧）：

```
leg quad rests at z=0.2500, skirt quad at z=0.0000
frame  0 key position=(0,0,0) depths=[-0.25, -0.25, -0.25, -0.25] max=0.250000 sum2=0.250000
frame 12 key position=(0,0,0.75) depths=[-1.0, -1.0, -1.0, -1.0] max=1.000000 sum2=4.000000
frame 24 key position=(0,0,0) depths=[-0.25, -0.25, -0.25, -0.25] max=0.250000 sum2=0.250000
```

算式：裙面 `center=(0,8,0)`、`half=(2,2)`、`normal=(0,0,-1)` ⇒ 平面 z=0；腿面 `center=(0,8,0.25)`、`half=(1,0.5)`、同法线 ⇒ 平面 z=0.25。腿的四个角 (±1, 7.5/8.5) 的投影严格落在裙面内（两个裙三角都能接住），所以每个角的深度就是它到 z=0 的距离：静置 0.25；第 12 帧腿骨键 `position=(0,0,0.75)`、腿骨在原点且无父无旋转 ⇒ 每个顶点加 (0,0,0.75) ⇒ 深度 1.00。深度平方和 4×1.00²=4.00，四个顶点同深度。与 `disciplines.md` 里写下的 1.00（几何量）/ 0.75（减过静置基线）逐位一致。

5. `mise run test --tier fast -j 8`：

```
[INFO] tier=fast jobs=8 pattern=test_*.py elapsed=32.3s perf=0
[RESULT] passed 667, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 69 cases (run them with: mise run test --tier full); self-test tier 413 cases (run them with: mise run test --tier self-test); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
counts: cases=667 passed=667 failed=0 errored=0 skipped=0 unknown=0 => green
```

同一条命令的第一次跑红了一条：`[FAIL] test_169_the_render_device_is_a_cell…: AssertionError: False is not true : … cannot open '…\.tmp\test-tmp\t169-the-render-device-is-a-cell\default.png' for writing`（`counts: cases=667 passed=666 failed=1`）。单跑该模块 `passed 7, failed 0`，整档复跑 `passed 667, failed 0` ⇒ 那一枪是同一模块两个 block 共用一个 scratch 目录的竞态，与本票无关，没有改它。

6. `git diff --stat main...HEAD`：

```
 .../02-a-fixture-that-can-build-a-known-depth.md   | 157 ++++++++++++++++++++-
 assets/fixtures/disciplines.md                     |  44 ++++++
 assets/fixtures/leg-through-skirt.pmx              | Bin 0 -> 1437 bytes
 assets/fixtures/leg-through-skirt.vmd              | Bin 0 -> 407 bytes
 assets/fixtures/manifest.json                      |  20 +++
 fixtures/specs/leg-through-skirt.spec              |  45 ++++++
 src/fixtures/dsl/spec_tables.cpp                   |  10 ++
 src/mmd/names.h                                    |   6 +
 ...e_channel_discipline_moves_to_authoring_time.py |   1 +
 9 files changed, 278 insertions(+), 5 deletions(-)
```

### 我够不着的文件 / 想改的（没有动）

- `assets/fixtures/` 里的其它样机没有重造（ADR-0033：已提交的字节是事实，不是生成器的输出）。这棵树上的生成器写出来的其它 id 与已提交字节是否逐字节相同，我没有比对，也不该拿它当判据。
- `manifest.json` 的 `serves` 我填的是 `"03,04,07"`（染色 / 判定 / 刚性跟随）。上一张票的编号若与此不同，改这一格字符串就够，字节一个都不动。
- `assets/fixtures/disciplines.md` 里写的是 1.00 与 0.75 两个数：1.00 是几何量，0.75 是减过静置基线的量。判据读哪一个由 04 自己声明——两个都由同一张表算出来，不需要改这份样机。
- 同一个规格里没有"同一部位内部的互相穿插"与"与被测顶点共用顶点的三角形"两件事。它们各自是**新增一个 spec id + 新增一条登记**，已有字节一个不动：`quad` 原语每次都长四个新顶点，所以"共用顶点"那种场景要新增一条原语或一条新记录字段（那会动 `src/`，但不会动已提交的字节）。
- `tests/` 里除了 `DECLARED` 那一行没有别的改动；`test_54_fixture_channel_discipline.py` 与 manifest 的通道读数一致性由既有判据覆盖，它在本票的改动下是绿的，我没有改它。

### 补齐：票 04 要的两个场景

票 04 的验收要两件场景：同部位内部的穿插不计、一个顶点被两个材质共用时的部位归属。上一节末尾写它们各自是
「新增一个 spec id + 新增一条登记」，这一节就是那两件，外加它们逼出来的一条 DSL 原语。

#### 先说一处口径：共用顶点那条几何排除撤掉了

派单原本要「拿掉『与被测顶点共用顶点的三角形不算』之后，共用顶点那个计数变多」。我按字面实现这条规则算了一遍：
三角形含被测顶点下标 ⇒ 被测顶点就是它的一个角，同一个顶点、同一次蒙皮、位置逐位相同 ⇒ 点—三角距离恒为 0，
而判定是「截断之后严格大于零才算穿过」⇒ 拿掉它计数一个不变。这不是实现选择，是恒等式。所以：
* 这条规则不实现，也不为它写注释（tech lead 裁决，ADR-0062 的正文与票 04 的验收条目由他改）。
* 跨材质共用顶点那份样机照造，但它的主语换成 ADR-0063 的另一半：一个顶点被多个材质的三角形共用时，取资产
  顺序里第一个引用它的材质。反证也跟着换成「把第一个换成最后一个，共用那个顶点的部位归属必须变」。
* 同部位那个场景的规则是真的（衣服自己的褶子互相穿），它的反证照原计划：拿掉规则，深度从 0 变正数。

#### 改了什么（逐个文件）

* `src/fixtures/dsl/spec_language.h`：`TriParams`（三个下标，默认 -1）与 `RecordElement::tri`、`emit_tri` 的声明，与 `QuadParams` / `emit_quad` 并排。
* `src/fixtures/dsl/spec_tables_pmx.cpp`：`kTriFields`（`indices` 三个 32 位整数）、`open_tri`、`close_tri`、`kPmxBodyRecords` 里 `quad` 之后的一行 `tri`。它是 `material` 的子记录——子记录属于上一条记录是既有约定。
* `src/fixtures/dsl/spec_parse.cpp`：`emit_tri`（把三个下标追加进索引流，与 `emit_quad` 同一个形状）；`kInt32` 的措辞按 `row.count` 说（多格整数域原先借「one 32-bit integer」，三格会被说成一格）。
* `src/mmd/names.h` + `src/fixtures/dsl/spec_tables.cpp`：九个新符号（两个模型名 `model.fold-within-one-part` / `model.shared-corner-across-parts`、四个骨 `bone.fold` / `bone.cross` / `bone.holder` / `bone.sharer`、三个材质 `material.fold` / `material.holder` / `material.sharer`），两边各一行。
* `fixtures/specs/fold-within-one-part.spec`、`fixtures/specs/shared-corner-across-parts.spec`（新）。
* `assets/fixtures/fold-within-one-part.{pmx,vmd}`、`assets/fixtures/shared-corner-across-parts.{pmx,vmd}`（新，生成器写出的字节）。
* `assets/fixtures/manifest.json`：`fixtures` 尾部追加四条（键序照邻居；vmd 那两条带 `vmd_kind`/`tracks`/`measures`/`pollution`）。顶部 `generator` 与 `note` 一个字节没动。
* `assets/fixtures/disciplines.md`：新两节（同部位内部的穿插、跨材质共用顶点），各带可手算的算式与数。
* `fixtures/specs/README.md`：`tri` 进「子记录属于上一条记录」那张清单，另加一句两条面原语的分工（`quad` 长顶点、`tri` 复用顶点）。
* `tests/test_45_the_channel_discipline_moves_to_authoring_time.py`：`DECLARED` 加两行（各 `bone: 2`），属于「按名字登记 spec」的既有登记处。
* 本票：这一节。

#### DSL 原语：`tri indices=(a,b,c)`

一条 `material` 之后的子记录，把三个**已经存在的**顶点下标追加到当前材质那一段索引流里。它不长生顶点，
所以三处具名拒绝（都在写第一个字节之前，产物一个不留）：

```
tri-index-out-of-range  ...spec:21: tri: indices=(a,b,c) names a vertex this line does not have: the model has 8 vertices above this line, got 99
tri-index-negative      ...spec:21: tri: indices=(a,b,c) names a vertex this line does not have: the model has 8 vertices above this line, got -1
tri-without-indices     ...spec:21: tri: needs indices=(a,b,c): three vertex indices of vertices already written above this line
tri-without-material    ...spec:11: tri: there is no material above this line for the triangle to belong to
tri-two-numbers         ...spec:21: tri: indices: takes 3 32-bit integers, got 2 number(s)
products left on disk: []   （五次都是）
```

`material` 的 `index_count` 仍原样写出、产品不对账，所以两个新 spec 的这一格是照索引流核过的：
`fold` 一条材质 12 个（两条 `quad`），`holder` 6 个（一条 `quad`）、`sharer` 9 个（一条 `quad` + 一条 `tri`）。

#### 两个场景的算式与数

同部位（`fold-within-one-part`）：两条 `quad` 一个材质，都是菱形、都过原点、互成直角——折面在 z=0，
四角 (0,-2,0) (2,0,0) (0,2,0) (-2,0,0)；交面在 y=0，四角 (0,0,-2) (2,0,0) (0,0,2) (-2,0,0)。每个菱形恰好
一个角落在对面平面的远侧（折面的 (0,2,0)、交面的 (0,0,-2)），垂足都是原点、落在对面菱形内部 ⇒ 那个角到
对面三角形的距离就是它到那个平面的距离 = 2.00。

```
=== assets/fixtures/fold-within-one-part.pmx
counts: vertices=8 indices=12 materials=1 triangles=4 bones=2
material 0 name_en=fold index_count=12 range=[0,12) indices=[0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7]
no part pair carries a penetration: 0 vertices, depth 0
```

共用顶点（`shared-corner-across-parts`）：`holder` 的菱形四角 (2,0,0) (0,2,0) (-2,0,0) (0,-2,0) 在 z=0（法线 +z，内侧 z<0）；
`sharer` 的方片四角 (-1,0,-1) (1,0,-1) (1,0,1) (-1,0,1) 在 y=0（法线 +y，内侧 y<0）；`sharer` 那条 `tri`
用的是 `holder` 的下标 0、2、3，与菱形同面。于是：`holder` 的 (0,-2,0) 在方片内侧、垂足是原点落在方片那条
对角线上 ⇒ 2.00；`sharer` 的 (±1,0,-1) 在菱形内侧、垂足 (±1,0) 落在菱形两半共用的那条对角线上 ⇒ 各 1.00。

```
=== assets/fixtures/shared-corner-across-parts.pmx
counts: vertices=8 indices=15 materials=2 triangles=5 bones=2
material 0 name_en=holder index_count=6 range=[0,6) indices=[0, 1, 2, 0, 2, 3]
material 1 name_en=sharer index_count=9 range=[6,15) indices=[6, 5, 4, 7, 6, 4, 0, 2, 3]
pair (holder, sharer) count=1 deepest=2.000000 sum2=4.000000 counted=[(3, 2.0)]
pair (sharer, holder) count=2 deepest=1.000000 sum2=2.000000 counted=[(4, 1.0), (5, 1.0)]
over every pair: vertices=3 deepest=2.000000 sum2=6.000000
```

`vertex 0, 2, 3 referenced by materials [0, 1]` 是这份字节的结构事实：同一批顶点被两个材质的三角形引用，
归属 `holder`（资产顺序里第一个）。

#### 反证

一、拿掉「同一部位内部不算」（一次性脚本里把同材质的那一对留下）：

```
reading: depth metric=projected, shared-vertex part rule=first, same-material pairs kept
=== assets/fixtures/fold-within-one-part.pmx
pair (fold, fold) count=2 deepest=2.000000 sum2=8.000000 counted=[(2, 2.0), (4, 2.0)]
```

同一个脚本、同一条规则在时是 0 个顶点、深度 0 ⇒ 那条规则的贡献是 0 ⟶ 2 个顶点 / 2.00 / 8.00，量出来的。

二、把「共用顶点取第一个引用它的材质」换成「取最后一个」（一次性脚本里的 `--rule=last`）：

```
reading: depth metric=projected, shared-vertex part rule=last, same-material pairs dropped
=== assets/fixtures/shared-corner-across-parts.pmx
pair (sharer, holder) count=2 deepest=1.000000 sum2=2.000000 counted=[(4, 1.0), (5, 1.0)]
over every pair: vertices=2 deepest=1.000000 sum2=2.000000
```

下标 3 不再是 `holder` 的顶点、而是 `sharer` 的：它到菱形自己那个平面的距离是 0，于是 3 个顶点 / 2.00 / 6.00
变成 2 个顶点 / 1.00 / 2.00。归属不是一个声明，是两个不同的读数。

#### 验收

1. 生成器对新 spec 连跑两次（不同 output-dir），sha256 逐条相同，且与已提交字节逐字节相同：

```
--- run a rc 0
  sample-pmx fold-within-one-part.pmx 651 3c45e86bdda9f103a8da98bd1c24b650bcd55b5e5157f6cd7e911404e2ae4db8
  sample-vmd fold-within-one-part.vmd 296 aae9968b6d5fa47dcdf7501493c565a5dc1728ca7c4d2ab907a1da4ecf135415
  sample-pmx shared-corner-across-parts.pmx 795 af763a796af3293aa913d629c54be622eac07f41fa05e0b9762faa1753283bb7
  sample-vmd shared-corner-across-parts.vmd 296 7166f363cac90797f5db6fc002fc094ffd910eb8206ddcc4eaa1d22aa9fa2428
--- run b rc 0
  sample-pmx fold-within-one-part.pmx 651 3c45e86bdda9f103a8da98bd1c24b650bcd55b5e5157f6cd7e911404e2ae4db8
  sample-vmd fold-within-one-part.vmd 296 aae9968b6d5fa47dcdf7501493c565a5dc1728ca7c4d2ab907a1da4ecf135415
  sample-pmx shared-corner-across-parts.pmx 795 af763a796af3293aa913d629c54be622eac07f41fa05e0b9762faa1753283bb7
  sample-vmd shared-corner-across-parts.vmd 296 7166f363cac90797f5db6fc002fc094ffd910eb8206ddcc4eaa1d22aa9fa2428
--- byte compare committed vs both runs
identical: fold-within-one-part.pmx
identical: fold-within-one-part.vmd
identical: shared-corner-across-parts.pmx
identical: shared-corner-across-parts.vmd
```

2. `mise run test --tier fast --pattern 'test_04_fixtures.py'`：`passed 11, failed 0`（green）。
3. `mise run test --tier fast --pattern 'test_45_...'`：`passed 9, failed 0`（green）。
4. 结构事实由独立字节读者（`.tmp/read_parts.py`，不 import mmdm）从已提交字节读出：见上面两段 `counts/material/indices` 与 `vertex ... referenced by materials [0, 1]`。
5. 两条反证见上一节。
6. `mise run test --tier fast -j 4`（机器上还有别的子代理，按派单用 4 核）：

```
[INFO] tier=fast jobs=4 pattern=test_*.py elapsed=63.1s perf=0
[RESULT] passed 667, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 69 cases (run them with: mise run test --tier full); self-test tier 413 cases (run them with: mise run test --tier self-test); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
counts: cases=667 passed=667 failed=0 errored=0 skipped=0 unknown=0 => green
```
