# 06: 41 份配方与整套重造机制退场

**What to build:** 41 份样机的配方、污染登记与冻结锚、畸变样本的字节手术、README 模板与那条把它拷到可执行文件旁边的命令，全部删除。算子只剩「按规格写」这一条路；登记册不再被任何人写出，成为只登记已提交字节的事实（形状不变，措辞从「本跑的字节」改成「已提交的字节」，并说明为什么不再有第二个候选值）。通道纪律那条用例改读登记册。已提交的 71 条字节一个都不变。

**Blocked by:** 05

**Status:** done（删了什么、算子现在长什么样、每条判据的射程与反证、读数、风险与全量档见 Comments）

- [x] 生成器不再产出那 41 份：跑一次只写规格里点名的样机
- [x] 41 份配方、冻结锚、畸变手术、README 模板与拷贝命令都不在了
- [x] 已提交的 71 条字节一条都没变（登记册的 sha256 仍逐条相等，8 份 provenance 对账仍绿）
- [x] 通道纪律那条用例只读登记册，它自带的三条反证仍红
- [x] 登记册的措辞不再声称由生成器写出；读它的那 31 个用例一条都不用改形状
- [x] 快档与全量档都绿（读数见下）

## Comments

落地在分支 `t06/the-recipes-retire`（从 main `d8fb17d3` 起）。产品侧只留下一件事可做：按规格写。

### 删了什么（按文件与行数）

`src/fixtures` 从 23 个文件 5671 行降到 9 个文件 1403 行（dsl/ 不动，仍是 1089 行）。整份删除：

| 文件 | 行 |
|---|---|
| `fixture_specs_basic.cpp` | 587 |
| `fixture_specs_content.cpp` | 444 |
| `fixture_specs_semantics.cpp` | 395 |
| `fixture_specs_chain.cpp` | 300 |
| `fixture_specs_material.cpp` | 287 |
| `fixture_specs_builders.cpp` | 246 |
| `fixture_specs_reach.cpp` | 239 |
| `fixture_specs_toon.cpp` | 193 |
| `fixture_specs_structure.cpp` | 146 |
| `fixture_specs_sphere.cpp` | 127 |
| `fixture_specs_blending.cpp` | 115 |
| `fixture_specs_shading.cpp` | 112 |
| `fixture_specs_culling.cpp` | 104 |
| `fixture_specs_builders.h` | 30 |
| `fixture_specs_makers.h` | 47 |

那 13 份 `.cpp` 就是 41 条配方与它们抄来抄去的那几个 `quad_corner`/`add_block`；两个头是它们的原语表。同一条提交里删掉：

- `fixtures_operator.cpp` 734 → 45 行：`kFrozenAnchors` 冻结锚与 `frozen_anchors_match`、`make_malformed()` 的五段字节手术（`fixtures[3]`/`fixtures[6]`、`layout.bones + 20`、偏移 13/50、软体名宽的插入）、`manifest_json()`、`readme_md()` 与那个 `{{FIXTURES}}`/`{{MALFORMED}}` 缝表格、`verify_pmx_file`/`verify_vmd_file` 的对 41 份复核、整套 `record_vmd`/`make_fixtures()` 循环，一并消失。
- `fixture_specs.cpp` 233 → 59 行、`fixture_specs.h` 73 → 28 行：`Fixture`、`make_fixtures()`、`VmdSegment`/`VmdKind` 与通道纪律那两件判定函数（`channel_discipline_problem`/`vmd_class_problem`）随配方退场（纪律搬到写作时是 05 的事，判定函数的旧宿主没有第二个调用者）。剩下 `sha256_hex`/`counts_of`/`expected_vmd` 三件纯函数：`dsl/spec_write.cpp` 的 include 行不在本票的边界内，所以文件与名字留着、内容只剩这些。
- `assets/fixtures/README.md`（96 行）与 `README.template.md`（22 行）：README 是登记册的副本，按「一处事实」整份删掉。
- `src/fixtures/CMakeLists.txt` 28 → 12 行：那条「把模板拷到 exe 旁边」的 `add_custom_command` + `add_custom_target` 删掉，部署面少一个目录。

`src/fixtures/probe.cpp` 与 `probe.h` 一个字没改：它本来就没有一处是对着那 41 份写的（`validate_*`/`parse_*`/`read_file_bytes`/`compare_*` 全是通用件），所以这一刀在它身上没有落点。

### 算子现在只剩一条路

`generate_fixtures` 的参数还是两个，意思换了：

- `--output-dir`（必填）：写进哪。
- `--spec-dir`（可选，**现在有缺省值**）：不给时用 `dsl::default_spec_dir()` = `<exe dir>/fixtures/specs`。

缺省目录不存在时的读数是（真跑一次，`build/fixtures/specs` 在这棵树上就是不存在）：

```
[FAIL] no spec dir: D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t06\build/fixtures/specs is where this operator
       reads the .spec files when --spec-dir is absent (it sits next to the executable), and there is no such
       directory -- put the spec texts there, or name another directory with --spec-dir
```

退出 1，输出目录里一份文件都不留。给了 `--spec-dir` 而那条路径不存在时仍走规格那侧原来的读数（`no such spec dir: <路径> (the default spec dir is <缺省>, ...)`，test_232 那一条继续判它）。那个目录在、但里面有一份坏规格时，读数是规格解析器给的 `<file>.spec:<行>: <记录>: <问题>`（test_232 的拼错字段那条判它）。

### 登记册

`assets/fixtures/manifest.json` 形状一格没动（键名、条目字段、顺序、31 个读它的用例都不用改），只改了两处措辞：

- `generator`: `generate_fixtures` → `none: this file is a registry of the committed bytes, not an artifact of a run`；
- `note`: 从「sha256 is over the exact bytes THIS RUN produced」改成「sha256 is over the bytes committed in this repository, and nothing writes this file any more -- the recipes that could rebuild these samples are gone, so no run can produce a second candidate value to reconcile them against: the committed bytes are the fact」，并把 9 条 pollution 条目里那第二格值的来历改写成「what the retired writer produced for its recipe」（那些值一格没动：形状冻结，只许改措辞）。

那 9 条历史负例的 `sha256` 仍然与 `pollution.frozen_sha256` 不同，这是已存在的事实：前者是当年写侧产出的值，后者是提交的字节。登记册不再被任何人写出之后，这两格的关系从「候选值与事实」变成「一条记录与它的事实」，判据（`CommittedFixtureBytesTest` 的 pollution 半）仍按 `frozen_sha256` 判提交的字节。

### 每条判据的射程与它的反证

改的：

1. `test_02_fixtures.CommittedFixtureBytesTest`（射程不变：`assets/fixtures` 下已提交的 76 条 + 一份手写文件；不跑 exe、不读 src/）多一条 `test_committed_vmd_bone_names_are_the_pmx_original_names`：29 对 pmx/vmd，vmd 驱动的骨名必须是那份 pmx 的原名或它的 CP932 前缀、且不许是英文名。它是 `GeneratorOutputTest` 里唯一也判得动已提交字节的一条，随那一半退场时挪到这里，所以「vmd 的骨名来自它的 pmx」这条事实没有丢。读数：`[INFO] committed bone names: 29 pmx/vmd pairs, every vmd bone name is an original name of its model or its CP932 prefix`。
2. `test_02_fixtures` 新增 `TheOperatorWritesOnlyWhatTheSpecsNameTest`。射程：`generate_fixtures --spec-dir fixtures/specs` 这一次写出的**文件集合** —— 等于规格里 `fixture <id>` 点名的那几对 `<id>.pmx`/`<id>.vmd`，一样不多；`manifest.json`、`README.md`、`malformed/` 与任何一份退场的配方都不在里面。集合由规格文本算，不由被测实现说，所以 04 再加规格也不会让它误咬。判不到字节内容（那是 test_232/233）。读数：`[INFO] specs only: 2 .spec file(s) -> 4 sample file(s) written, no manifest, no README, no malformed`。
3. `test_02_fixtures` 新增 `TheDefaultSpecDirTest`。射程：不给 `--spec-dir` 时读的目录就是 `<exe dir>/fixtures/specs`。两种现场都说得出话：目录不在 → 退出 1、读数点名那条路径并说明它是缺省、输出目录空；目录在 → 这一次读的就是它（`[INFO] spec dir: <那条路径>`）且产物非空。本机读数：`[INFO] default spec dir absent: ...\build\fixtures\specs -> rc=1, nothing written, the reading names it`。重新立的条件写在类 docstring 里（缺省目录的定位方式换了）。
4. `test_02_fixtures.GeneratorOutputTest` 整条删除（7 条用例）：它的主语是「generate_fixtures 这一次重造那 41 份」，配方退场之后没有这个产物形状了。为什么删、它守的六件事各自去哪、重新立的条件，都写在模块 docstring 的账本里。
5. `test_fixture_channel_discipline.FixtureChannelDisciplineTest` 去掉唯一跑 exe 的那一半（`setUpClass` 里那次 `generate_fixtures --output-dir` 与它读的 fresh manifest），现在只读 `assets/fixtures/manifest.json`：纪律的两向不变量 + 9 条冻结值 + `-nocam` 两对、`camera-only`、`no vmd mixes bone keys with camera keys` 四条字节事实，共 10 条。读数是 `[INFO] registry: 41 vmd entries obey the channel discipline, 9 of them registered historical negatives`。
6. `test_143` 的 `mmdm_fixtures.lib` 那一行：`generate_fixtures 的声明` → `generate_fixtures 的声明（读一个规格目录，字节由 fixtures/dsl 与 io 写出）`。新事实是这条算子入口只剩转发；那一行的作用（它为什么要链算子 API 这个叶子库）没变。

三条反证（通道纪律）没有删，读法改成对着登记册的深拷贝：每一条先确认原样登记册干净，再改一格，要求 invariant 红并点名那份文件。三条各自红过一次，读数是本模块自己打印的：

```
[INFO] counter-evidence 1: one camera key added to ik-toggle-off-nocam.vmd -> 2 red line(s):
       ik-toggle-off-nocam.vmd declares itself a model motion (vmd_kind=model_motion) yet carries the camera
       segment -- a camera motion and a model motion are two different files in MMD ...
[INFO] counter-evidence 2: one bone key added to camera-only.vmd -> 1 red line(s):
       camera-only.vmd declares itself a camera motion (vmd_kind=camera_motion) yet carries the model channel bone ...
[INFO] counter-evidence 3: single-leg-ik.vmd declares the ik segment and carries only bone -> 1 red line(s):
       single-leg-ik.vmd declares it measures the ik segment, but tracks has no such segment (the declaration does
       not match the content)
```

### 反证：登记册里改一个字符 → 对账红（在临时拷贝上做）

把 `assets/fixtures` 整树拷到 `build/test-tmp/registry-red/fixtures`，把对账的左边指到那份拷贝（`test_02_fixtures.COMMITTED`），仓里的字节与登记册一个都不碰：

```
== pristine byte-for-byte copy of assets/fixtures: cases=4 failures=0 errors=0
changed one hex character of assets/fixtures/single-body-drop.pmx:
  19ea251c...a31244 -> 09ea251c...a31244
== one hex character of single-body-drop.pmx sha256 changed: cases=4 failures=1 errors=0
   red: test_every_entry_reconciles_with_the_committed_bytes
        single-body-drop.pmx: the committed bytes are not the bytes the registry records
```

同一条反证打在 pollution 那一半（另一份干净拷贝，只改 `single-leg-ik.vmd` 的 `pollution.frozen_sha256` 一个字符）：

```
== one hex character of single-leg-ik.vmd frozen value changed: cases=4 failures=1 errors=0
   red: test_every_entry_reconciles_with_the_committed_bytes
        single-leg-ik.vmd: the committed bytes drifted away from the frozen value — this file is a registered
        historical negative case ...
```

### 已提交的 71 条字节没有动（读数）

- `git status --short assets/fixtures` 只有三项：`D README.md`、`D README.template.md`、`M manifest.json`。71 个 pmx/vmd 一个都没进 diff。
- 登记册逐条对账：`[INFO] registry reconciled with the committed bytes: 71 entries with a sha256, 9 of them judged on pollution.frozen_sha256 (registration-only), 62 on the entry's own sha256`。
- 8 份 provenance 对账：`[INFO] ground-truth bytes: 8 samples, 15 records, every recorded sha256 equals the committed bytes`；`[INFO] ground-truth coverage: 8 named samples in 15 provenance records, from append-translate, ikoff-nocam, ikon-nocam, sdef-skin, single-leg-ik, single-leg-ik-vertex-0, single-leg-ik-vertex-1, single-leg-ik-vertex-full-0, single-leg-ik-vertex-full-1, t11-two-key-attribution`。
- 畸变样本仍在仓里且仍被拒（`test_the_committed_malformed_width_samples_are_rejected` 绿）。

### 读数

`mise run build`：通过（`[OK] ...\build\mmdm.exe`）。`mise run lint`（整树，含 `fixtures/specs/`）：退出 0。

窄跑（`--no-build`，exe 是本次 `mise run build` 的产物）：

```
mise run test --no-build -j 5 --pattern 'test_02_fixtures.py|test_fixture_channel_discipline.py|test_02_fixture_provenance_pins.py|test_143_the_operator_api_is_a_leaf.py|test_07_export_abc.py|test_232_a_spec_writes_the_first_sample.py|test_233_the_camera_section_enters_the_spec.py'
  counts: cases=48 passed=48 failed=0 errored=0 skipped=0 unknown=0 => green
```

快档整跑 `mise run test -j 5`（318.8s）：

```
[INFO] tier=fast jobs=5 pattern=test_*.py elapsed=318.8s
counts: cases=1695 passed=1695 failed=0 errored=0 skipped=0 unknown=0 => green
mise run readings -- verdict build/test-results/20261026T112511Z-fast-j5.txt
counts: cases=1695 passed=1695 failed=0 errored=0 skipped=0 unknown=0 => green [header verdict=green: the run judged and nothing is red]
```

（1695 而本票之前是 1696：`GeneratorOutputTest` 的 7 条删掉、其中 1 条（骨名）挪进已提交字节那一半，新增 3 条算子入口的，通道纪律 8 条 → 10 条 —— 净 -1。）

### 风险、没做的事、全量档

- `fixture_specs.{h,cpp}` 这两个名字留下来了（内容只剩三件纯函数）。理由只有一条：`dsl/spec_write.cpp` 的 `#include "fixtures/fixture_specs.h"` 不在本票能改的那几行里（`spec_write.cpp` 只许动 `default_spec_dir_note()`）。合并 04/05 之后顺着把这三件挪进 `dsl/` 或 `probe` 的名字下，这两个文件就能真的删掉。
- `dsl/spec_write.cpp` 动了 4 行（`default_spec_dir_note()` 的函数体：把「it is not in force yet / 还写配方集」换成「它就是不给 --spec-dir 时读的那一个」），`dsl/spec_write.h` 动了 2 行注释（同一件事的说明）。没有别的改动；`generate_from_spec_dir` 的签名没有动（缺省值在算子那一侧解析，因为「缺省目录不存在」需要一条专门的读数）。
- 通道纪律的判定现在有两处宿主：写作时在 DSL 那侧（05），登记册这一侧是本票这条用例。两处不共用实现（一侧是 C++ 的 `channel_problems` 等价的检查，一侧是本模块的 Python 函数），这是有意的：判据不该调用产品代码。
- 五处旧话指向已经删掉的东西，都不在本票边界内，没有改：`assets/fixtures/disciplines.md:3`（`README.md 只记从字节读出来的事实`，那份文件已删，事实现在只在 manifest.json）、`tools/check_portable_window.py:148` 与 `tools/saba_harness/selftest.py:57`（注释里指向同一份 README）、`tests/test_19_ik_grab_key_space.py:89` 与 `tests/test_c3c5_collect_assets.py:302` 的失败消息（还写着「跑一次 generate_fixtures 把它取回来」，那条路已经不能造出那两份）。

### 全量档（只跑一次，放在最后）

跑之前确认过没有别人的整档在跑（`wt\t04` 那一趟 `mise-tasks/test.py -j 7` 结束时我等它全部 worker 退干净才起），按 -j 4 跑一趟，全程 573.9s：

```
[INFO] tier=full jobs=4 pattern=test_*.py elapsed=573.9s perf=2
[RESULT] passed 1874, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run self-test tier 325 cases (run them with: mise run test --tier self-test); foreign build 0 cases
mise run readings -- verdict build/test-results/20261026T114424Z-full-j4.txt
#20261026T114424Z-full-j4 full D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t06@d8fb17d3 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t06\build\mmdm.exe (dirty=yes, branch=t06/the-recipes-retire, exe-sha256=3261c24f0348263a0abfcf018ddc8015d119f863c7adc643eff571bfafed050b, cpus=14, stale=no)
counts: cases=1874 passed=1874 failed=0 errored=0 skipped=0 unknown=0 => green [header verdict=green: the run judged and nothing is red]
```

提交之后同一组窄跑在干净树上又跑了一趟（头部 `dirty=no`）：`counts: cases=25 passed=25 failed=0 errored=0 skipped=0 unknown=0 => green`（test_02_fixtures 11 + 通道纪律 10 + test_143 3，`--no-build`；产品源码与判据一个字节没动）。

没有任何一条「窗口 / 屏幕截图 / 时长」那类靠机器速度的模块红，所以那一条复跑规则这次没有触发。头部 `dirty=yes` 的原因是这一次跑在提交之前（与 01/02/03 三票同一个形状）：跑之前与跑之间产品源码与判据一个字节都没有再动，跑完之后改的只有这张票的文本。
