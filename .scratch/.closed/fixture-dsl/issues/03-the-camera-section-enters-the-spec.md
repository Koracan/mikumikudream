# 03: 相机段进规格（写侧那 24 字节）

**What to build:** 相机动作可以完全由规格写出：位置、旋转、距离、视角与六组贝塞尔插值逐键落盘。判「写侧那 24 字节按 mmd_tools 的顺序打包」的那条用例，输入从「整套重造」换成「这份规格写出来的相机样机」；反证是把一组曲线里的一个数改掉，判据必红。这条票同时让「相机动作」这个类第一次有规格可写。

**Blocked by:** 02

**Status:** done（规格怎么写、射程、反证与读数见 Comments）

- [x] 一份只有相机键的规格写出 vmd，六个插值组逐字节按 mmd_tools 的顺序
- [x] 距离、视角、位置与旋转按规格逐字段落盘，键的帧号顺序与声明一致
- [x] 判相机字节序的那条用例，输入来自这份规格产出的文件，不再来自整套重造
- [x] 反证：改一组曲线里的一个数，那条判据红（读数指出哪一组、哪一字节）
- [x] 快档绿

## Comments

落地在分支 `t03/the-camera-section`（从 main `ec8b40cf` 起）。下面按「改了哪些文件 / 相机记录与六组曲线在规格里长什么样 / 每条判据的射程与它的反证 / 反证真跑一次的读数 / 读数 / 判不到的事与风险」记。

### 改了哪些文件

- `src/fixtures/dsl/spec_language.h`：新的值域 `FieldKind::kBezier`（四格 x1,y1,x2,y2 落在 `io::VmdBezier` 上）、`RecordElement` 多一格 `camera_key`、`RecordRow` 多一格 `complete`（这一行的每一格都必须被写出来）。
- `src/fixtures/dsl/spec_tables.cpp`：`camera_key` 那张 12 行的字段表（帧、距离、位置、旋转、视角、投影 + 六组 `curve_*`）、`camera_curve_slot<Channel>`（`&T::curve[i]` 不是合法的成员指针表达式，退一层函数指针）、记录表加一行 `camera_key`（`complete=true`）、符号名表加一行 `model.camera`（值仍只来自 `src/mmd/names.h` 的 `kSampleModelCamera`）。
- `src/fixtures/dsl/spec_parse.cpp`：`kBezier` 的落点（四个 0..255 的整数进 `VmdBezier` 的四格；不预先转置）、`complete` 的检查（缺哪几格就点名哪几格，parse 失败、一个字节都不写）。
- `fixtures/specs/camera-track.spec`：新规格。三个相机键，每键 12 格全写；只有相机键（没有骨键、没有形态键）。数值取自退场前那条配方相机轨道的同一批数（位置、旋转、距离、视角与六组曲线都一致），所以「老样机的相机键」这一事实被搬到了文本里，而不是换了一批新数。
- `tests/test_24_camera_interp_byte_order.py`：B 段的输入从 `generate_fixtures --output-dir`（7 份老样机）换成 `--spec-dir fixtures/specs` 写出的那份相机 vmd；新增 `interp_problems()`（逐键逐组给出「哪一组、组内第几字节」的读数）；docstring 记了这次换输入与新的射程。A 段（`assets/mmd-authored` 的真 MMD 产物）与 D 段（io 自检往返）一字未动；同时删掉了那 7 份样机的名单（`FIXTURE_VMDS`）。
- `tests/test_233_the_camera_section_enters_the_spec.py`：新判据模块（4 条）。放新模块而不是塞进 24 的理由：24 的射程一直是「每键那 24 字节的打包次序」一条，换输入已经是它能承受的最大改动；「另外 37 字节与键的次序、以及六组必须写全」是另一个事实（相机段进规格），用另一份 docstring 记它的射程更干净，两份都不会长成什么都判的大杂烩。
- `.scratch/fixture-dsl/issues/03-the-camera-section-enters-the-spec.md`：这张票。

### 相机记录与六组曲线在规格里长什么样

```
camera_key frame=20 distance=-40 position=(5.5,3,-12) rotation=(0.25,0.75,-0.05) fov=45 projection=0
           curve_x=(8,12,96,100) curve_y=(30,5,118,90) curve_z=(20,20,107,107)
           curve_rotation=(64,8,95,96) curve_distance=(12,44,88,100) curve_fov=(100,2,8,120)
```

（实际文件里是每条记录一行，上面为了读起来折了行。）

四个取舍：

1. 六组的名字就是 `io::VmdCameraChannel` 那六格：`curve_x / curve_y / curve_z / curve_rotation / curve_distance / curve_fov`。组名不另造词汇（spec.md 那条「字段与结构体字段一一对应」）。
2. 一组四个数的次序是 `VmdBezier` 自己的 `(x1, y1, x2, y2)`，不是文件里的 `(x1, x2, y1, y2)`。规格描述的是 POD，转置是写侧的事——这也正是 B 段仍然有判别力的原因：谁把规格里的数照抄进文件，那 24 字节就红。若把规格写成文件次序，规格就成了字节的副本，判据只能对着自己点头。
3. 「不是默认值兜底」靠的是记录级的政策：`camera_key` 那一行记录 `complete=true`，解析时数这一行写了哪些格，缺一格即失败并点名缺的是哪几格（读数形如 `camera-track.spec:9: camera_key: this record names every field of its table (nothing is defaulted), missing: curve_fov`）。不是给六组各写一条特判，也不是让 `VmdBezier` 的默认值（20/20/107/107）静悄悄补上。
4. 键的次序：`close_camera_key` 只 `push_back`，没有排序器。规格里的声明次序就是盘上的次序（下面第 4 条判据判这一条）。

### 每条判据的射程与它的反证

1. `test_24::OurCameraWriterTest::test_our_writer_packs_all_six_camera_groups_in_mmd_tools_order`。射程：那份规格写出的 `camera-track.vmd` 的三个相机键，每键 24 字节里六组各四字节，是否等于本文件手抄的曲线表按 mmd_tools 次序（x1,x2,y1,y2）打出来的 72 字节。判不到：另外 37 字节（另一模块判）、写侧的读规格是否正确（算子的写后复核与写入同源）。反证：改规格里某组曲线的一个数。
2. `test_233::TheCameraSectionLandsOnDiskTest::test_the_command_ends_green_and_names_the_camera_motion`。射程：退出码 0，与 `[OK] camera-track.vmd: 0 bone keys, 0 morph keys, 3 camera keys` 这条读数，产物存在且非空。判不到字节内容。
3. `test_233::TheCameraSectionLandsOnDiskTest::test_the_independent_reader_finds_every_camera_field_per_key`。射程：一个不 import 产品代码的字节读者判 vmd 的模型名（规格里的符号名 → `カメラ`）、骨键与形态键为零、三个键逐字段（帧号、距离、位置、旋转、视角、投影）等于手抄表、插值块 24 字节。有判别力的是帧号 0/20/40、距离、位置、旋转、视角；投影那一格规格写的是 0，也是 POD 的默认值，所以那一条断言判不出「写侧根本没写这一格」——照实说。
4. `test_233::TheDeclarationOrderIsTheWriteOrderTest::test_reversed_keys_land_on_disk_in_the_order_they_are_declared`。射程：把规格里三条键的次序倒过来（40,20,0）再生成，盘上键的次序必须就是声明次序（一个排序器会给 0,20,40），且字段跟着各自那行走。反证就是这条用例自己：它把声明次序倒过来了，写侧一旦引入排序就红。
5. `test_233::ACameraKeyThatLeavesAGroupOutIsRejectedTest::test_the_failure_names_the_file_the_line_and_the_missing_group`。射程：从一个键里删掉 `curve_fov`，退出 1、读数点名文件、行与缺的那一组、输出目录里没有那份 vmd。判的是「记录必须写全」，不是「六组的字节对不对」。

### 反证（真跑一次红）

把 `fixtures/specs/camera-track.spec` 第二个键的 `curve_distance=(12,44,88,100)` 改成 `(12,44,89,100)`（未提交），跑 `mise run test --no-build --pattern test_24_camera_interp_byte_order.py`：

```
[RESULT] passed 3, failed 1, errored 0, skipped 0, unknown 0
[FAIL] test_24_camera_interp_byte_order.OurCameraWriterTest.test_our_writer_packs_all_six_camera_groups_in_mmd_tools_order:
       camera key 1 (frame 20): group distance, bytes 16..19 of the 24: expected 0c 58 2c 64, got 0c 59 2c 64
       (the bytes that differ: 17)
counts: cases=4 passed=3 failed=1 errored=0 skipped=0 unknown=0 => not green
```

恢复成 88 之后再跑：`counts: cases=4 passed=4 failed=0 errored=0 skipped=0 unknown=0 => green`。读数点名了第几个键、帧号、哪一组、组内哪一段、以及**第 17 个字节**（0-based，从这 24 字节的第 0 字节算起），期望与实得各四个字节都在那句里。

### 读数

窄跑（全部 `--no-build`）：

```
mise run test --no-build --pattern test_24_camera_interp_byte_order.py
  counts: cases=4 passed=4 failed=0 errored=0 skipped=0 unknown=0 => green
mise run test --no-build --pattern test_233_the_camera_section_enters_the_spec.py
  counts: cases=4 passed=4 failed=0 errored=0 skipped=0 unknown=0 => green
mise run test --no-build --pattern test_232_a_spec_writes_the_first_sample.py
  counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green
mise run test --no-build --pattern 'test_02_fixtures.py|test_fixture_channel_discipline.py|test_143_the_operator_api_is_a_leaf.py|test_24_camera_interp_byte_order.py|test_232_a_spec_writes_the_first_sample.py|test_233_the_camera_section_enters_the_spec.py'
  counts: cases=40 passed=40 failed=0 errored=0 skipped=0 unknown=0 => green
mise run test --no-build --tier self-test --pattern test_157_the_pre_commit_hook_judges_the_comments.py
  counts: cases=11 passed=11 failed=0 errored=0 skipped=0 unknown=0 => green   （规格目录进了那条卫生规则，这份规格没有让它的读数变红）
```

`mise run build`：通过（`[OK] ...\build\mmdm.exe`）。`mise run lint`（整树，含 `fixtures/specs/`）：退出 0。

整档快档 `mise run test -j 7`（提交前的树上跑的，头部 `dirty=yes`）：

```
[INFO] tier=fast jobs=7 pattern=test_*.py elapsed=222.5s
counts: cases=1696 passed=1696 failed=0 errored=0 skipped=0 unknown=0 => green
mise run readings -- verdict build/test-results/20261026T105632Z-fast-j7.txt
#20261026T105632Z-fast-j7 fast ...@ec8b40cf build\mmdm.exe (dirty=yes, branch=t03/the-camera-section, ... stale=no)
counts: cases=1696 passed=1696 failed=0 errored=0 skipped=0 unknown=0 => green [header verdict=green: the run judged and nothing is red]
```

提交之后同一条命令在干净树上又跑了一趟，结论同样是 `1696 passed / 0 failed / => green`（头部 `dirty=no`）；那一次没有改动任何字节，所以票面这一段的读数仍是上面那一份。

### 判不到的事、没做的事与风险

- 写后复核（算子自己那一遍 `parse_* + compare_* + validate_*`）判不到两件事：它既判不出「写侧把规格读错了」（同一个规格 POD 既写又比），也判不全六组曲线——`src/fixtures/probe.cpp` 的 `compare_vmd` 对相机曲线只比 `curve[ch].x1`（y1/x2/y2 挪位它看不见）。后者本票没有补：`probe.cpp` 不在本票的边界内。所以那 24 字节的次序与内容今天只有 `test_24` 的 B 段判——这正是这条判据不能降级成「对着老二进制点头」的理由。
- 那 7 份老样机的相机键不再有判据看着（覆盖面从 21 个键 × 24 字节降到 3 个键 × 24 字节）。有意的：它们的写侧（配方）随这次的路线退场，已提交的字节仍在 `assets/fixtures`，由登记册的 sha256 判「它们没被改动」。重新立的条件写在了 `test_24` 的 docstring 里。
- 投影那一格（`projection=0`）与 POD 的默认值同值，所以它在字节读者那条判据里不是有判别力的一格（见射程 3）。要让这一格也有判别力，得让某个键写成 1（正交投影），那会把这份样机变成一个「中途切换投影」的怪镜头，本票没有那么做。
- 这份规格写出的 pmx 是个空模型（0 顶点、0 骨骼、0 材质）：规格语言今天要求一份规格同时声明 `pmx` 与 `vmd`（「一份样机是一个模型和一段动作」），相机段的家也只能落在这条规则里。写后复核对空模型是绿的（`[OK] camera-track.pmx: 0 vertices, ...`）。将来若有判据要求「每份样机都有几何」，这份会红——那时应当改的是「相机样机要不要带模型」这条语言规则，不是给它塞一块方块。
- 通道纪律还没接上：今天一份规格可以同时写骨键与相机键，写出一个「相机段把后面的段挡住」的动作而不会被拒（那是下一票）。这份规格本身只有相机键，所以它不欠这条判据。
- `test_24` 里还留着票 18 之后就没有调用者的 `sha256_of` 与 `import hashing`：不是这一票的账，没有顺手删（删了会让「这条判据动过什么」的 diff 多出一段与相机无关的噪音）。
