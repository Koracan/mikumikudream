# 02: 一份规格、一条命令：骨架落到盘上

**What to build:** 一门只有字面量与原语的文本规格第一次走通整条脊梁：算子按规格写出一份 pmx 与一份 vmd，写完读回来与规格逐字段比，再由一个不引用产品代码的字节读者核出它该有的计数、材质字段与索引绕序。规格目录由算子参数指定（默认相对可执行文件定位），错误信息给出文件与行，未知字段被拒绝，算子只写它认识的规格、绝不覆盖已提交的字节。第一份规格取最小形状：一根骨、一块方块、一个静止键。

**Blocked by:** 01

**Status:** done

- [x] `mmdm generate_fixtures` 按指定的规格目录写出一份 pmx 与一份 vmd，退出 0，写后复核逐字段绿（`[OK]` 读数点名每一份）
- [x] 独立字节读者（不 import 产品代码）从这份 pmx 里读出顶点数、索引数、材质数、一处材质色、索引绕序；从 vmd 里读出骨键数、帧号与骨名
- [x] 反证：改掉规格里的一个材质色，写后复核红（说明判据不是对着自己点头）
- [x] 反证：规格里拼错一个字段名，生成失败并指出文件与行；未知字段不被静默忽略
- [x] 规格里出现 CJK 字面量时，源码卫生那一条判据红（规格目录纳入同一条词法规则）
- [x] 目标目录里已存在同名已提交样机时不覆盖，退出码与读数能说清是哪一份
- [x] 快档绿

## Comments

落地在分支 `t02/one-spec-one-command`。下面按「改了哪些文件 / 规格放哪 / 覆盖策略 / 每条判据的射程与反证 / 加一行表成立到什么程度 / 06 要翻的那一格 / 读数」记。

### 改了哪些文件

- `src/fixtures/dsl/spec_language.h`：值槽（`Value` 里现在只装字面量）、字段表（`FieldRow`/`FieldTable`）、记录表（`RecordRow`）、`SpecFile` 与诊断（路径 + 行 + 文本）。
- `src/fixtures/dsl/spec_tables.cpp`：六张字段表（pmx / bone / material / quad / vmd / bone_key）、记录表、符号名表（值只来自 `src/mmd/names.h`）。
- `src/fixtures/dsl/spec_parse.cpp`：词法与逐行解析、字段落点（按值域种类走，不按字段走）、`quad` 原语长出四个顶点与六个索引。
- `src/fixtures/dsl/spec_write.{h,cpp}`：读规格目录、沿用既有 writer 写字节、写后复核（`parse_*` 读回 + `compare_*` + `validate_*`）、不覆盖闸门、`default_spec_dir()`（默认规格目录的单点）。
- `src/fixtures/fixtures_operator.cpp`：`generate_fixtures` 多一个可选参数 `--spec-dir`；给了就走规格这条路，没给还是原来那 41 份配方（删旧路是另一票）。
- `src/fixtures/CMakeLists.txt`：把 `dsl/*.cpp` 收进 `mmdm_fixtures`。
- `fixtures/specs/one-bone-block.spec`：第一份规格（一根骨 + 一块方块 + 一个静止键）。
- `scripts/lint/source_hygiene.py`：扫描面从「src/ 的 C/C++」扩成「src/ 的 C/C++ + `fixtures/specs/` 的 `.spec`」，规格面有同样的「读到 0 份不是干净」下界。
- `scripts/githooks/pre-commit`：只动规格的提交也要走到那条规则（规格不进 clang-format 那一段）。
- `tests/test_232_a_spec_writes_the_first_sample.py`：新判据模块（独立字节读者在这里）。
- `tests/test_157_the_pre_commit_hook_judges_the_comments.py`：补「只动规格的提交被同一条规则判」与「整树读不到规格是红」两条。
- `docs/agents/source-hygiene.md`、`docs/adr/0014-text-is-not-contract.md`（加一句）、`mise.toml` 的 lint 任务描述：跟着扫描面走。

### 规格放哪、为什么

`fixtures/specs/`（后缀 `.spec`）。`assets/fixtures/` 是已提交字节的地盘（31 个用例在读它、manifest 形状冻结），规格是产品的输入文本，不该进那棵树；`src/` 下的文本判据不许打开（`tests/src_read_audit.py` 在每个 worker 里判），所以也不能放 `src/`。剩下的落点就是与 `assets/` 平级的一个目录：`fixtures/specs/`。

### 覆盖策略（也写在错误信息里）

目标路径已存在时先比字节：与本次要写的字节逐字节相同 → 视为幂等通过，读数说 `already on disk with the bytes this spec writes (nothing was written)`；不同 → 失败、退出码 1，读数点名那份文件并给出两侧的字节数与 sha256，盘上的字节一个都不动。理由：已提交的字节是历史事实，跑错目录不许毁掉它们；同一份规格重跑本来就该是同一份字节，所以「相同」不算覆盖。

### 每条新判据的射程与它的反证

1. `test_232::test_the_command_ends_green_and_names_each_file`：判 `generate_fixtures --spec-dir --output-dir` 的退出码 0，与两条 `[OK]` 读数各点名一份产物、产物非空。射程只到「这条命令把这份规格写成了两份文件」，判不到字节内容。
2. `test_232::test_the_independent_reader_finds_the_counts_the_colour_and_the_winding`：一个不 import 产品代码的字节读者判 pmx 的模型名/顶点数 4/索引 6/绕序 `[2,1,0,3,2,0]`/四个角的位置/蒙皮到的骨/材质名/漫反射色/`index_count`/骨名，vmd 的模型名/骨键数 1/帧号 0/骨名与 pmx 那个名字相等。射程：判的是这份样机的字节事实；产品换一种同样正确的写法（比如换一个顶点顺序）会红，因为顶点顺序也是这份规格声明的事实。
3. `test_232::test_a_second_run_is_the_same_bytes_and_says_so`：同一份规格两次进同一个目录，退出 0、字节不变、读数说「already on disk」。
4. `test_232::test_a_motion_this_spec_does_not_write_is_named_and_left_alone`：盘上放另一份字节再跑，退出 1、读数点名 `one-bone-block.vmd: refusing to overwrite`、盘上那份字节不变、旁边那份 pmx 也不重写。
5. `test_232::test_a_misspelled_field_names_the_file_and_the_line`：拼错 `diffuse`，退出 1、读数点名 `one-bone-block.spec:<行>: material: unknown field "difuse"` 并列出这张表认识的字段、没有留下半份产物。
6. `test_232::test_a_spec_dir_that_does_not_exist_names_the_default_one`：规格目录不存在，退出 1，读数点名缺的那条路径与「默认应当是 `<exe dir>/fixtures/specs`」。
7. 源码卫生那条不进任何档位：`mise run lint` 现在扫 `fixtures/specs/*.spec`；`test_157`（自检档）补了「只动规格的提交被拒/被放行」与「整树读不到规格是红」。

反证（真跑红，读数见下）：

- 改掉规格里的材质色 0.8 → 0.9：a) 对同一个输出目录再跑 → 退出 1，`[FAIL] one-bone-block.pmx: refusing to overwrite: ... (on disk 428 bytes, sha256 4d4fa2283eef32fa1b384242a11cb9dda910cf80e2ace129aa8c0ad241bf1db0; this spec 428 bytes, sha256 a6f9e77e64a322c150d79eaebf1c0f972ae9499f2da2d172d6ee5f95b0dfedfb)`；b) 独立字节读者红：`Tuples differ: (0.8, 0.4, 0.2, 1.0) != (0.9, 0.4, 0.2, 1.0)`，判词是「the diffuse colour on disk is not the one the spec declares」。
- 拼错字段名：退出 1，`.../one-bone-block.spec:13: material: unknown field "difuse" (a material record takes: name, name_en, diffuse, specular, specularity, ambient, draw_flag, edge_color, edge_size, diffuse_texture_index, sphere_texture_index, sphere_mode, common_toon, toon_texture_index, memo, index_count)`，输出目录里一份文件都没有。
- 临时在规格里塞一个 CJK 字面量（未提交）：`mise run lint` 退出 1，`fixtures/specs/one-bone-block.spec:20: cjk-literal: "ブロック"`。

### 写后复核判不到什么（照实写）

写后复核（算子自己那一遍 `parse_*` 读回 + `compare_*` 与规格逐字段比）与写入同源：同一个规格 POD 既写又比，所以它判不出「写侧把规格读错了」。那一半由不 import 产品代码的独立字节读者判（上面第 2 条）。第 4 条那个不覆盖闸门读的是盘上一次留下的字节，它判的是「这份规格不再等于盘上的事实」，不是写后复核。同一句话也写在测试模块的 docstring 里。

### 加一个字段等于加一行表：今天成立到什么程度

- 字段层面成立：`spec_tables.cpp` 里一行就是「名字 → 值域种类 → POD 里的那一格 → 个数」，解析与落点只有一份按值域种类走的实现（float / i32 / u32 / u16 / u8 / name / text / choice / bone），没有为哪个字段写分支。`PmxMaterial` 的 16 个字段与 `PmxBone` 的 17 个标量字段是整表填的，`VmdBoneKey` 填了 5 行。
- 三处不成立，老实记下来：1) 新增一种记录（不是字段）要一行记录表加两个一行的 open/close 函数（一个给字段落点，一个把它 push 进向量或长成几何）；2) 新增一种值域（布尔、双精度、有符号字节、枚举落在 u8 上）要加一个 `FieldKind` 分支，今天 `choice` 只写 int32；3) `PmxVertex` 没有字段表（顶点只由 `quad` 这一种原语产生，原语参数表不是 POD 的字段表），`PmxSetting` 的 7 个数、`PmxFile` 的 textures/morphs/frames/rigid_bodies/joints/soft_bodies、`VmdFile` 的 morph/camera/light/ik 段、`VmdBoneKey.raw_name_field`/`raw_interpolation` 都还没有表，那是后续两票的面。
- 所以今天准确的说法是：加一个已支持值域的字段 = 加一行表；加一个原语或一种值域还要一次很小的改动，而且它长在表的下一行，不在某个字段的分支里。

### `--spec-dir` 与那个默认值

`--spec-dir` 今天没有缺省值：没给这个参数时命令还是写那 41 份配方（`test_02`/`test_07`/`test_24`/通道纪律都还在那条路上，删旧路是下一票）。默认值的解析已经在代码里、也有判据看着它：`dsl::default_spec_dir()` 返回 `<exe dir>/fixtures/specs`，规格目录缺失时的读数会点名它。下一票要翻的就是这一格：把 `default_spec_dir()` 接成 `--spec-dir` 的缺省、删掉配方分支，`default_spec_dir_note()` 里那句「it is not in force yet」随之消失。

### 读数

- `mise run build`：通过（`[OK] ...\build\mmdm.exe`）。
- 窄跑 `mise run test --no-build --pattern test_232_a_spec_writes_the_first_sample.py`：`counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green`（在提交后的树上又跑了一次，头部是 `@de4d155e ... dirty=no`）。
- 窄跑（受影响的老模块一起）`--pattern 'test_232...|test_02_fixtures.py|test_24_camera_interp_byte_order.py|test_fixture_channel_discipline.py|test_143_the_operator_api_is_a_leaf.py'`：`passed 32, failed 0`，`=> green`。
- 自检档窄跑 `--pattern test_157_the_pre_commit_hook_judges_the_comments.py`：`counts: cases=11 passed=11 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 快档整跑 `mise run test -j 7`：`tier=fast jobs=7 pattern=test_*.py elapsed=222.8s`，`mise run readings -- verdict build/test-results/20261026T103019Z-fast-j7.txt` 的结论行是 `counts: cases=1683 passed=1683 failed=0 errored=0 skipped=0 unknown=0 => green [header verdict=green: the run judged and nothing is red]`。那一趟是在提交前跑的（头部 `dirty=yes`）；之后只改了两处非产品文本——钩子里那两行 echo 的 stderr 重定向，与这张票的正文——钩子自己的模块随后又跑了一次（11/11 绿），产品源码与判据一个字没动，所以没有为同一份内容再跑一趟整档。
- `mise run lint`（整树，含 `fixtures/specs/`）：退出 0。

