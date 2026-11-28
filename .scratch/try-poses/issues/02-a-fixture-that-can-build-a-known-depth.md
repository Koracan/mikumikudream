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
