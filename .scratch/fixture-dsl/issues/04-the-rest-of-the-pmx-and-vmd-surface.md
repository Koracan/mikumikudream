# 04: PMX 与 VMD 余下的段

**What to build:** 规格能写到构图结构与动作结构的每一个段：骨（含 IK 链与付与）、形态、显示枠、刚体（形状/组/掩码/阻尼/摩擦/反弹/模式）、关节（类型/限位/弹簧）、软体；动作侧补齐骨键的四条曲线、形态键、IK 开关键与光照键。一份覆盖这些段的规格落盘之后，独立字节读者核出各段的计数与三处字段，说明这条语言覆盖到了产品真正认的那一面。

**Blocked by:** 03

**Status:** done（规格怎么写、射程、反证与读数见 Comments）

- [x] 一条规格能同时写出：带 IK 的骨、带付与的骨、刚体、关节、软体、形态、显示枠
- [x] 独立字节读者核出各段计数，并至少核出三处字段（刚体的模式、关节的类型、软体的一处参数）
- [x] 动作侧能写骨键（含四条曲线）、形态键、IK 开关键、光照键，帧号与顺序与规格声明一致
- [x] 未知枚举值（形状/模式/关节类型/形态类别）被拒绝并指出行
- [x] 加一个字段等于加一行表：不需要为单个字段写新的解析分支（在票面记下这条是否成立）
- [x] 快档绿

## Comments

落地在分支 `t04/the-rest-of-the-surface`（从 main `d8fb17d3` 起）。下面按「改了哪些文件 / 一条记录怎么挂在父记录上（软体锚点与钉住顶点）/ 枚举、下标与 flags 在规格里长什么样 / 每条新判据的射程与反证 / 反证真跑一次的读数 / 加一个字段等于加一行表今天成立到什么程度 / compare_* 的覆盖面逐格核对 / 读数 / 判不到的事与风险」记。

### 改了哪些文件

- `src/fixtures/dsl/spec_language.h`：`Value` 多 `words`/`tuple`（一个元组要么全是数、要么全是符号词）；`FieldKind` 多 `kBool`/`kFlags`/`kRef`，`kChoice` 带 `width`（枚举是 1/2/4 字节的一格）；`FieldRow` 多 `width` 与 `ref`、`RefKind`；`RecordLine`（这一行写了哪几格）与 `close` 的新签名；`RecordElement` 装下每一条记录那一行的 POD。
- `src/fixtures/dsl/spec_sections.h`（新）：三张记录表的外部声明——记录表按段拆文件之后，关键字查找与关键字清单在 `spec_tables.cpp` 里把它们拼起来。
- `src/fixtures/dsl/spec_tables.cpp`：从「六张表 + 记录表 + 符号表」收回成两半之一：共用那一半（`find_field`/`field_names`/`named_field`/`find_record`/`record_keywords`/`lookup_symbol`/`symbol_names`）。符号表加 30 行，值仍然只来自 `src/mmd/names.h`。
- `src/fixtures/dsl/spec_tables_pmx.cpp`（新）：构图的前五条记录（pmx/material/bone/ik_link/quad），加上骨 flags 与绕序两张词表。
- `src/fixtures/dsl/spec_tables_pmx_structure.cpp`（新）：形态（与六种偏移）、显示枠（与元素）、刚体、关节、软体（与锚点、钉住顶点）十四条记录。
- `src/fixtures/dsl/spec_tables_vmd.cpp`（新）：动作侧七条记录（vmd/bone_key/morph_key/camera_key/light_key/ik_key/ik_enable）；骨键的四条曲线是四个 `kBezier` 行（替掉原来那一行 16 个数）。
- `src/fixtures/dsl/spec_parse.cpp`：元组可以是符号词（括号里的空格不再是字段分隔）；`kBool`/`kFlags`/`kRef` 的落点（含 `kChoice` 的 width）；下标字段的符号解析（含 `none`）；close 收 `RecordLine`。新字段没有一行在解析器里开分支。
- `src/fixtures/probe.cpp`：只动两处——`compare_vmd` 的相机曲线（六组 × 四格）与 `parse_vmd` 里相机 24 字节的读法（下面「compare_* 的覆盖面」）。
- `fixtures/specs/all-sections.spec`（新）：一份覆盖全部段的规格（11 骨、4 条 ik_link、6 形态各一种偏移、2 显示枠、3 刚体、2 关节、1 软体 + 2 锚点 + 2 钉住顶点、2 骨键 + 2 形态键 + 2 ik 键 + 1 光照键）。
- `fixtures/specs/README.md`（新）：三件事（声明顺序即写出顺序、一份规格里多种键的排序规则、字段名与 io 字段同词）。
- `fixtures/specs/one-bone-block.spec`：`parent_index=-1` 改成 `none`（下标字段收回成符号或 `none`）。
- `tests/test_234_the_rest_of_the_surface.py`（新）：18 条。
- 这张票。

`src/io/**`、`assets/**`、`scripts/**`、`mise.toml`、`spec_write.cpp`、`fixtures_operator.cpp`、`fixture_specs*` 一个字节没动（后两者归同一时间的另一票）。

### 一条记录怎么挂在父记录上（软体锚点与钉住顶点）

一条子记录属于它上面最近的那一条父记录：`ik_link` 属于上面那条骨、`morph_*` 属于上面那个形态、`frame_element` 属于上面那个显示枠、`soft_body_anchor` 与 `pinned_vertex` 属于上面那个软体、`ik_enable` 属于上面那条 ik 键。规格里长这样：

```
soft_body name="soft-body.cloth" ... shape=tri_mesh material_index="material.bare" ...
soft_body_anchor rigidbody_index="rigid-body.ball" vertex_index=0 near_mode=true
soft_body_anchor rigidbody_index="rigid-body.capsule" vertex_index=3 near_mode=false
pinned_vertex vertex_index=1
pinned_vertex vertex_index=2
```

没有 `owner=` 字段，也没有第二遍解析：close 取 `<vector>.back()`，向量空的时候读数说「上面没有那条父记录」。理由：规格是 POD 的序列化，子向量在 POD 里就长在父记录里面；若改成显式写 `soft_body="..."`，一行的字段就有了两个 base（父下标在 `RecordElement` 上，自己的字段在自己的 POD 上），`FieldRow` 得再加一层「这一行的落点从谁算起」，而这门语言里只有子记录会用到它。代价是「子记录必须紧跟在父记录后面」这条只能靠读，不能靠语法：位置写错时读数点名「上面没有那个父记录」，不会静默成功；能挂错的情形是上面恰好有另一条同类父记录，而那要求作者先写了另一条父记录，规格原文里看得出来。

`frame_element` 的 `target` 是唯一没有行的一格：它由这一行写的是 `bone=` 还是 `morph=` 读出来（`PmxFrameElement` 的 target 是判别，不是第二个事实），两个都写或都不写都拒绝。软体的 `anchors` 与 `pinned_vertices` 两条都是子记录（不是字段）：一条锚点是三个数，一条钉住顶点是一个下标，长度由声明条数说。

### 枚举、下标与 flags 在规格里长什么样

- 枚举是一个词，来自那一格自己的词表：`shape=sphere`、`mode=dynamic_with_bone_position`、`type=generic6dof_spring`、`category=eye`、软体 `shape=tri_mesh`。未知词拒绝并列出这张词表。
- 下标字段（`parent_index`、`tail_bone_index`、`append_parent_index`、`ik_target_bone_index`、`ik_link.bone_index`、`morph_index`、`bone_index`、`rigidbody_index`、`rigidbody_a/b`、`material_index`）拿一个带引号的符号名，或 `none` 表示 -1。符号只解析「已经声明在上面」的记录；重名拒绝（一个下标指向一堆同名记录不是事实）。所以行序要照顾引用：`all-sections.spec` 里先写臂链再写 IK 骨、先写刚体再写冲量形态。顶点下标没有符号（quad 长出的顶点没有名字），仍是数字。
- `flags` 是一串词：`flags=(rotatable, movable, ik)`，位表就是那一格的词表（骨 12 位、软体 3 位）；未知词拒绝并列出位表。
- 值域新增四个分支（`kBool`、`kFlags`、`kRef`、`kChoice` 的 width）：本票新增的字段共 110 行表共用这四个分支。

### 每条新判据的射程与它的反证

1. `test_234::TheWholeSurfaceLandsOnDiskTest::test_the_command_ends_green_and_names_each_file`：判 `generate_fixtures --spec-dir fixtures/specs --output-dir <scratch>` 的退出码 0，与两条 `[OK]` 读数各点名一份产物、产物非空。射程只到「这条命令把这份规格写成了两份文件」，判不到字节内容。
2. `test_234::TheWholeSurfaceLandsOnDiskTest::test_the_independent_reader_finds_every_section_count`：一个不 import 产品代码的字节读者判 pmx 的十段计数（4/6/1/11/6/2/3/2/1/0）、模型头、索引绕序、蒙皮类型集合，vmd 的两个模型头相等、骨键/形态键/相机键/光照键/自阴影/ik 键的条数。射程：判的是这份样机的字节事实；产品换一种同样正确的写法（例如换顶点顺序）会红，因为那也是这份规格声明的事实。
3. `test_234::TheCompositionSectionsCarryTheirFieldsTest::test_the_bones_carry_their_ik_chains_and_their_append`：11 根骨逐根判父下标、flags 位、付与对（父骨 + 权重），两条 IK 链逐条判目标、循环数、角限、链上每一节的骨下标/限位开关/两个限位向量（含一节 `angle_limit=false`，那一节没有限位字节）。
4. `...::test_the_morphs_carry_one_offset_of_each_kind`：六个形态逐个数判 category 与 type，并逐句判六种偏移的每一格（group 权重、vertex、bone 的平移 + 四元数、uv 的四格、flip 的值、impulse 的刚体/局部/速度/力矩）。
5. `...::test_the_display_frames_list_their_elements`：两个显示枠判 special_flag 与元素列表（target 与下标），一个列骨、一个列形态。
6. `...::test_the_rigid_bodies_carry_shape_group_mask_and_mode`：三个刚体逐个数判骨下标、组、掩码、形状、尺寸、位置、质量、两种阻尼、反弹、摩擦、模式（三种形状与三种模式各出现过一次）。
7. `...::test_the_joints_carry_their_type_their_bodies_and_their_springs`：两个关节判类型（hinge 与 generic6dof_spring）、两个刚体、平移与旋转限位、两个弹簧。
8. `...::test_the_soft_body_carries_its_parameters_its_anchors_and_its_pinned_vertices`：软体判形状、材质、组、掩码、flags、两串参数（12 个 aero、6 个 cluster 系数、4 个迭代数、3 个形状参数）、锚点三条与钉住顶点两个。
9. `test_234::TheMotionSectionsCarryTheirKeysTest::test_the_bone_keys_carry_their_frame_and_four_curves`：两个骨键的帧号与次序、它们驱动的骨名（与 pmx 里那两根骨相等）、每键四组曲线按「每 16 字节通道块的第 0/4/8/12 字节读回 x1/y1/x2/y2」逐格等于规格声明；第一个键是线性默认、第二个不是，两者不相等（一个没转置的写侧会让这一条红）。
10. `...::test_the_morph_keys_the_ik_keys_and_the_light_key`：形态键的帧号/权重/驱动的形态名；光照键的帧号/颜色/位置；两条 ik 键的帧号、visible、两条 enable（骨名指向 pmx 里那两根 IK 骨，一位 true 一位 false 各不相同）。
11. `test_234::TheDeclarationOrderIsTheWriteOrderTest`：把两条 joint 与两条 bone_key 的声明次序倒过来再生成，盘上关节与骨键的次序必须跟着倒（排序器会给另一种次序），字段跟着各自那行走。反证就是这条用例自己。
12. `test_234::AnUnknownEnumIsRejectedWithItsLineTest` 六条：shape / mode / joint type / morph category 各换一个不存在的词、flags 里加一个不存在的位、记录关键字写成 `rigidbody`。每条判退出码 1、读数点名 `all-sections.spec:<行>` 与那一格、输出目录里没有产物。
13. `test_234::TheByteTheReaderReadsTest`：反证——字节读者自己报出两个关节类型字节的偏移，改其中一个数，读者读到的类型跟着变（见下一段）。

写后复核（算子自己那一遍 `parse_* + compare_* + validate_*`）与写入同源，判不出「写侧把规格读错了」——那一半由第 2~11 条那个不 import 产品代码的字节读者判。它判不到什么、以及本票为什么没有为它新立模块的账，记在 `test_234` 的 docstring 里。

### 反证（真跑一次红）

A) 未知枚举值（刚体形状）。把 `all-sections.spec` 里一个 `shape=sphere` 改成 `shape=pyramid` 放进临时规格目录：

```
[INFO] spec dir: ...\build\test-tmp\t04-red
[INFO] output dir: ...\build\test-tmp\t04-red\out
[FAIL] ...\build\test-tmp\t04-red/all-sections.spec:43: rigid_body: shape: no such word: "pyramid" (this field takes: sphere, box, capsule)
[FAIL] generate_fixtures: verification failed
exit 1; products on disk: []
```

B) 关节类型那一段改一个数。字节读者在写出来的 pmx 上报出两个关节类型字节的偏移（第一个是 1732，读到 5 = hinge）；把那一个字节改成 3：

```
joint type byte at offset 1732 reads 5 (hinge)
after flipping one byte: the reader reports 3 (cone_twist)
the declared expectation is 5 -> expectation vs bytes differ: True
```

也就是说「期望 5」这条断言读的正是那一格，不是对着自己点头。同一件事在用例里是第 13 条（它自己也翻一次、自己再读一次）。

### 加一个字段等于加一行表：今天成立到什么程度

- 成立：一条**已支持的记录**里加一个**已支持值域**的字段 = 表里一行（本票新增 110 行字段表，解析器里没有为任何一行开分支；四个新值域分支是值的种类，不是字段）。
- 一条新记录（子向量或一条向量）= 一行字段表 + 两行 open/close + 一行记录表。本票 19 条（pmx 侧 14 条结构记录 + ik_link，vmd 侧 4 条新记录）。若这条记录有「父记录必须是某种 type」的约束（六种形态偏移），close 里多两三行判据；若父记录必须带着某个 flags 位（ik_link），同理。
- 记录表按段拆文件之后，新的一段 = `spec_sections.h` 里一行数组 + 组表里一格。`spec_tables.cpp` 从 240 行长到三段分居（157 + 404 + 155 行），没有一份撞 1500 行。
- 三处不成立，老实记下来：1) `PmxFrameElement.target` 没有行（由 `bone=`/`morph=` 派生，见上）；2) `PmxFile.setting` 的 8 格、`textures`、`VmdSelfShadowKey`、`PmxMorphType::Material` 今天没有行（语言写不到，不是漏了表）；3) 顶点仍只由 `quad` 原语长出，没有字段表。
- 所以今天准确的说法是：**已支持的段 + 已支持的值域**里，加字段是一行；加一段、加一种值域、加一个原语仍要一次小改动，但那个改动长在表的下一行，不在某个字段的分支里。

### compare_* 的覆盖面：逐格核对（票面第 6 条）

`compare_pmx`（对着 `src/io/pmx_file.h` 逐格）：header（version + 8 个 setting + 4 个名字）、vertices（position/normal/uv/additional_uv/skinning 的 type + 4 下标 + 4 权重 + sdef_c/r0/r1 + edge）、indices、textures、materials 16 格、bones 17 格 + ik_links 4 格、morphs 4 格 + 六种偏移每一格、frames 3 格 + elements 2 格、rigid_bodies 15 格、joints 13 格、soft_bodies 37 格 + anchors 3 格 + pinned_vertices。**没有洞**。两处用 `eq_floats(..., 12)` / `(..., 3)` 连续比（soft body 的 aero 十二个、lst/ast/vst 三个）：比的是每一格，只是不逐格点名——本票没有改它（probe.cpp 只许补覆盖面，不做顺手重构）。

`compare_vmd` 补之前只有一个洞：相机六组曲线只比 `curve[ch].x1`。补的时候发现洞底下还有一层：`parse_vmd` 把相机那 24 字节按 `(x1,y1,x2,y2)` 读，而文件里的次序是 `(x1,x2,y1,y2)`（`io` 的 `read_camera_interpolation` 与写侧都按后者），所以 `y1` 与 `x2` 一直是被换过位置的——正因如此，只比 `x1` 才看不出差别。本票把读法改对，四格都进比较。补之后 `camera-track.spec` 的写后复核仍然绿。

故意不比的三格：`VmdBoneKey::raw_interpolation`（64 字节）、`VmdMorphKey::raw_name_field`、`VmdFile::raw_model_name_field`。它们是「这一格的字节不是规范编码」时的原始字节，规格根本没有写它们的表行；那 64 字节的插值块本来就是由 `curve[4]` 派生的，四组曲线本身在比。规格写不到的段（自阴影键、`setting`、`textures`、材质形态）没有格可比。`validate_*` 一个字没动：io 自检与已提交字节的复核还在用它。

### 读数

`mise run build`：通过（`[OK] ...\build\mmdm.exe`）。

窄跑（全部 `--no-build`，exe 是本次 `mise run build` 的产物）：

```
mise run test --no-build --pattern test_234_the_rest_of_the_surface.py
  counts: cases=18 passed=18 failed=0 errored=0 skipped=0 unknown=0 => green   (1.6s)
mise run test --no-build --pattern test_232_a_spec_writes_the_first_sample.py
  counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green
mise run test --no-build --pattern test_233_the_camera_section_enters_the_spec.py
  counts: cases=4 passed=4 failed=0 errored=0 skipped=0 unknown=0 => green
mise run test --no-build --pattern test_24_camera_interp_byte_order.py
  counts: cases=4 passed=4 failed=0 errored=0 skipped=0 unknown=0 => green
mise run test --no-build --pattern test_02_fixtures.py
  counts: cases=14 passed=14 failed=0 errored=0 skipped=0 unknown=0 => green
mise run test --no-build --pattern test_fixture_channel_discipline.py
  counts: cases=8 passed=8 failed=0 errored=0 skipped=0 unknown=0 => green
```

六份一起跑：`counts: cases=54 passed=54 failed=0 errored=0 skipped=0 unknown=0 => green`。

整档快档 `mise run test -j 7`（提交前在脏树上跑的那一趟）：

```
[INFO] tier=fast jobs=7 pattern=test_*.py elapsed=229.1s perf=0
counts: cases=1714 passed=1714 failed=0 errored=0 skipped=0 unknown=0 => green
mise run readings -- verdict build/test-results/20261026T112752Z-fast-j7.txt
#20261026T112752Z-fast-j7 fast ...@d8fb17d3 ... (dirty=yes, branch=t04/the-rest-of-the-surface, stale=no)
counts: cases=1714 passed=1714 failed=0 errored=0 skipped=0 unknown=0 => green [header verdict=green: the run judged and nothing is red]
```

提交之后在干净树上又跑了一趟（`mise run test -j 7`，`elapsed=233.8s`，头部 `@4694209a ... dirty=no, stale=no`）：同样是 `cases=1714 passed=1714 ... => green`（`build/test-results/20261026T113730Z-fast-j7.txt`）。干净树与脏树之间只差这张票的正文，产品源码与判据一个字节没动。

`mise run lint`（整树，含 `fixtures/specs/` 的三份 `.spec`）：退出 0。

### 判不到的事与风险

- 子记录靠「最近一条父记录」：位置写错会挂到另一条同类父记录上。读数在这种情况下仍然绿（只要那条父记录的 type/flags 对得上），所以这是一条纪律而不是一条判据。要变成判据，唯一的出路是给 `FieldRow` 加一层「这一行的落点从谁算起」，票面把这条记在这里而不是先做。
- `all-sections.spec` 里的软体要 `version=2.1`：写成 2.0 时写侧会报 `soft bodies require PMX 2.1`，那是一条没有行号的读数（io 自己的错）。规格这一层没有为它加判据。
- 本票没有为「41 份老样机的相机键与 ik 键」补新旧对比：它们的写侧随另一票退场，已提交的字节仍由登记册的 sha256 判「没被改动」。
- `PmxMorphType::Material` 在 io 里存在而语言里没有这个词：写侧本来也不为它出力（`PmxMorph` 没有装它的向量），所以拒绝是对的；哪天写侧支持了，这里要加一行词 + 一个向量 + 一个 `morph_material` 记录。
- 字节读者是第二份实现（`test_234` 里那份 Python）：它按 `src/io/*_file.h` 的字段次序走，两边一起错时它看不出来。它的射程写在自己 docstring 里：判的是「盘上的字节等于规格声明的事实」。
