# 06: 小修与补判据 —— 那个没被解出的字节 + 探针的负数门

**What to build:** 两件互不相干的边界补漏，合在一票里交付。**其一**：VMD 每键那个本仓从不解出的字节——补一条"它非 0 时读→写逐字节相同"的判据（用样机造一个非 0 的键，当前造样机的那套松弛字节集合刻意排除了它），并把"烘焙产物每一键都写 0"钉住（这样将来若观测到它有用，改动是**可见的**而不是悄悄发生的），同时**停掉那条逐文件的噪声警告**（它对每个含骨轨的文件都一样地响、对具体文件没有可操作性），限制改由 ADR 一次性登记。**其二**：命令行探针的起始帧参数当前**漏了负数检查**（其余四个入口都拒负帧），补齐并加一条判据。

**Blocked by:** 01（那条限制必须先一次性登记，否则停掉警告会连信息一起丢掉）

**Status:** resolved

- [x] 样机里有一个字节非 0 的骨键，且有一条判据钉住它读→写逐字节相同
- [x] 有一条判据钉住"烘焙产物的每一键该字节为 0"（物理骨与非物理骨都查）
- [x] 那条警告不再逐文件发出；限制在 ADR 里能查到（含"本仓无法复核它的真实语义"）
- [x] 探针与其余入口一致地拒绝负的起始帧，带点名消息；有一条判据
- [x] 既有往返判据（读→写逐字节相同那族）保持绿
- [ ] 全量档绿（零失败、零跳过）

## Comments

**2026-10-02（impl/preroll-06-vmd-byte · 工作提交 9755d37 · 再往前一步是把基底 ff 到 master 的 4a07624）· Status: resolved。** 六个可勾项勾了五个；第六项（全量档）没勾，理由见下面「没勾 6」。本票只改样机、判据与一条警告，**没有任何源码路径开始解那个字节**：读侧仍旧只把 64 字节原块带着，diff 只删掉那条警告块与它那段失去下文的引导注释。

**勾 1 · 样机真的有一个 byte 63 非 0 的骨键，且读→写逐字节交还**

* 改动：`src/fixtures/fixture_specs.cpp` 的松弛位集合从 `{2,3,15,31,46,47,61,62}` 变成 `{2,3,15,31,46,47,61,62,63}`，注释与 content-rich 的 `★ 非规范插值块 ★` 说明同步改写（原文写着「byte 63 故意不写脏」）。每个键仍只写脏一个松弛位，值 = `1 + (salt*37) % 254`。
* 实测分布（`tests/fixture_bytes.py` 解析器）：`content-rich.vmd keys=119 byte63= {0:106, 9:1, 26:1, 43:1, 71:1, 88:1, 105:1, 122:1, 150:1, 167:1, 184:1, 201:1, 229:1, 246:1}`；`shrinkable-tail.vmd keys=111 byte63= {0:102, 9:1, 43:1, 71:1, 88:1, 105:1, 122:1, 184:1, 201:1, 246:1}`。全树样机 1072 个骨键里 22 个非 0。
* 判据（新模块 `tests/test_73_vmd_physics_byte.py`，10 条）原始输出：
  * `[t73] content-rich.vmd 骨键 119 个，byte 63 非 0 的 13 个，值 [9,26,43,71,88,105,122,150,167,184,201,229,246]（首个 左腕@50 偏移 1829）`
  * `[t73] content-rich.vmd 读->写 13373 字节 cmp=identical；其中 byte 63 非 0 的键 13 个全部原值交还`（走 `mmdm_io_selftest` 的文件级往返，输出行 `content-rich.vmd: file level read then write is byte for byte`）
  * 反证：`[t73] 反证：左腕@50 字节偏移 1829 由 0x58 改成 0x00，逐字节比对在同一个偏移上红`
* `run_all --tier fast --pattern 'test_73*.py'`：[RESULT] 通过 10，失败 0，出错 0，跳过 0，未判定 0。

**勾 2 · 烘焙产物每一键该字节为 0（物理骨与非物理骨都查）**

* 判据对两份产物逐键检查：`single-body-drop`（0..30，31 个稠密物理骨键 + 2 个稀疏 FK 键）与 `content-rich`（0..30，全部非物理骨键）。物理骨由 PMX 的刚体宿主推出来（`落下物`），不是写死的名字表。
* 原始输出：`[t73] 烘焙产物 byte 63 全 0（骨键数, 取值集合）：[('single-body-drop_baked.vmd', 33, [0]), ('content-rich_baked.vmd', 235, [0])]`；`[t73] single-body-drop_baked.vmd：物理骨键 31（['落下物']）/ 非物理骨键 2（['全ての親']），byte 63 全 0`。
* 反证（手改一个键的那一字节，同一判据必须红，并点名键与偏移）：
  * `GREEN check on the real baked product: []`
  * `RED check on the hand-edited copy: ['全ての親@0 的插值块 byte 63 = 7（记录偏移 54 / 字节偏移 164）']` 与 `['落下物@0 的插值块 byte 63 = 7（记录偏移 276 / 字节偏移 386）']`
  * `the criterion raises: 烘焙产物里有键在那个字节上不是 0`
  * 两条都在用例里跑：控制组（未改动的产物）本来就绿，改一个键之后同一个检查函数报一条并点名。

**勾 3 · 警告不再逐文件发出；限制在 ADR 里能查到**

* 代码改动：`src/io/vmd_reader.cpp` 删掉 `if (!result.bone_tracks.empty()) { model.warn("vmd.physics_flag_not_exposed", …) }` 以及它上面那段失去下文的引导注释；同文件其它 `model.warn` 一行未动。
* 同在 `docs/adr/0021-physics-purpose-and-criteria.md`「已知的读取侧限制」第一条（逐字引）：「**VMD 每键插值块里的那个字节**（MMD 的「物理演算後」）：本仓读侧从不把它解出来（vendored nanoem 解析骨键时跳过它），内部那个布尔因此恒为真且没有消费方；写侧规范块里它恒为 0，烘焙产物的每一个键都是 0（**有采集**：整个检出里的 VMD 无一非 0）。它**是不是** MMD 的逐键物理开关、以及 MMD 播放「物理骨上有逐帧稠密键、而那个字节为 0」的产物时是采用还是覆盖，**未裁决** —— 这需要本仓没有的观测通道。它当前那条逐文件的警告已经停掉，限制改由本 ADR 一次性登记。」
* 装载日志（`inspect --model content-rich.pmx --motion content-rich.vmd --format json`）：改前 `codes=['vmd.physics_flag_not_exposed']`，改后 `codes=[]`。
* 反证「没有顺手删掉别的警告」：把同一份动作的一个骨名首两字节改成非法的 `0x81 0x20`，装载后 `codes=['vmd.bone_name_not_cp932', 'vmd.bone_tracks_not_in_model']`。
* 措辞差异见下面「与派单/票面不一致」第 3 条。

**勾 4 · 探针与其余入口一致地拒绝负的起始帧**

* `src/physics/physics_probe_operator.cpp` 在解析 `--start` 之后加 `if (start < 0) return fail("--start must not be negative");`，与 `bake` / `dump_bones` / `export_abc` / `camera_dump` 四处负帧门的写法同形（解析完立刻判、消息 = 旗标 + 「must not be negative」）。
* 原始输出：`[FAIL] --start must not be negative`，rc=1，产物 `build/_final_neg.json` **不存在**；正控 `--start 0` rc=0、产物 11423 字节。判据行：`[t73] physics_probe --start -1：rc=1 行='[FAIL] --start must not be negative' 产物=False`。

**勾 5 · 既有往返判据保持绿**

* 逐模块单独跑（通过/失败）：`test_23_vmd_key_order` 10/0、`test_25_interleaved_tracks` 10/0、`test_20_project_file` 21/0、`test_32_motion_edit` 24/0、`test_17_undo` 20/0、`test_02_fixtures` 19/0、`test_55_fixture_shape` 19/0、`test_33_write_back` 22/0、`test_18_keyframing_loop` 22/0、`test_35_inserted_curve_rule` 5/0、`test_36_session_honesty` 8/0、`test_37_refuse_ik_solved_keys` 15/0、`test_03_motion` 12/0、`test_04c_camera` 19/0、`test_27_invalid_params_exit_code` 18/0、`test_71_comments_carry_no_ticket_or_doc_pointer` 4/0、`test_03_start_frame_semantics` 11/0、`test_08_manifest` 29/0、`test_06_bake` 11/0、`test_72_joint_limit_guard` 8/0、`test_65_physics_in_the_window` 25/0。
* 快档整跑 `--tier fast -j 4`：**通过 1562 / 失败 0 / 出错 0 / 跳过 13 / 未判定 0**（217.1s），结果文件 `build/test-results/20261002T105039Z-fast-j4.txt`；13 条跳过全是需要便携构建的打包面模块（`test_03_qt_whitelist` 4、`test_04_crt_app_local` 1、`test_06_portable_package` 6、`test_69_strings_point_at_real_things` 2；本 worktree 没有 `build/portable-build`），另 62 条属全量档专属的三个重模块。
* 附一笔环境噪声：同一次整跑在 `-j 8` 下出现过 3 条红，全在 `test_tools_build_bat`（build.bat 的 Qt 自动解析器临时文件 / `cl.exe` 环境），不碰任何产品；该模块单独跑（`-j 1`，21/0）与和 `test_tools_test_bat` 一起跑（`-j 2`，33/0）都绿，判为负载/并发下的仪器假红。

**没勾 6 · 全量档绿（零失败、零跳过）**

* 按本次派单，全量档（零跳过、含三个重模块与打包前置阶段）由 tech lead 串行跑认证；本票没有跑它。

**被改动的记录字节（重钉，逐条点名 + 理由）**

* 理由：生成器的松弛位集合现在包含插值块最后一个字节，于是「每 9 个松弛盐值里有一个键」在这一位带上非 0 值——这正是本票要的载体，两份样机因此移动；**没有放松任何容差**。
* `assets/fixtures/content-rich.vmd`：`3e6ed14a6c7f52ba05ca1a849bd4b5373a7927c71c383e9869d0a105ab25e6c2` → `a669e29c70f729fefeda8be75bdfc5481e27bba1e8d8128980d10280c8d3d9a0`
* `assets/fixtures/shrinkable-tail.vmd`：`f86a4cbcc419a95be36cab940a7cbb290c38a5a213d581adbd33108f0978beda` → `25e1d591cbf8bdf69e0c0779deb029c9ea21c1748679493e08868bd244c25875`
* `assets/fixtures/manifest.json`（上面两条 `sha256` 与 content-rich 的那条 note 同步重录）、`assets/fixtures/README.md`（同一条 note）。
* 那 9 份「登记在案的历史负例」没有被重钉：就地重造会把它们覆盖，跑完用 `git checkout --` 逐份还原；再生成一次与提交树的差异仍然只有这 9 份 + `.gitattributes`。
* 生成幂等（三次：A、另起一个 B、再覆盖 B 一次）：`files per tree: 52 52 same file set: True`；三次整树 `sha256` 都是 `84f9315bccbe36acd145c33c302ab6e4acbcab62eeaa1d09744d4f9e4737874d`，`identical A==B==B_again: True`。`test_02_fixtures.test_two_runs_are_bit_identical` 绿（19/0）。

**与派单 / 票面不一致的地方（报告，不静默选一条）**

1. **探针的拒绝消息**：其余四个入口写的是 `--start/--end must not be negative`；探针没有 `--end`，照抄会点名一个它不接受的旗标，所以取 `--start must not be negative`（守门形状与用词相同，只是只点它真有的那个）。tech lead 已接受这个取舍。
2. **基底 ff**：票面说 ADR-0021「已落在你的基底上」，但本分支原本基于 `560e751`（早于票 01），ADR-0021 只在 master（`4a07624`）；本票 `Blocked by: 01` 且第 3 条要引那条登记，于是先 `git merge --ff-only master`（`560e751 → 4a07624`，纯文档：ADR-0021/0022、0004/0009 的修订、CONTEXT.md），工作提交 `9755d37` 落在它上面。
3. **票面第 3 条的括注**：票面要求 ADR 里「含『本仓无法复核它的真实语义』」，ADR 实际登记的字样是「**未裁决** —— 这需要本仓没有的观测通道」（语义等价、非逐字）。这条不改（tech lead 会在集成时连同票 08 那条一起处理 ADR 措辞，本票不碰 `docs/`）。
4. **消息措辞之外的第二个文件面**：本票的判据落在新模块 `tests/test_73_vmd_physics_byte.py`（10 条）——全量档与快档都收录它（它不在 `FULL_TIER_ONLY` 里）；它的 skip 只绑在「`build/mmdm.exe` / `build/mmdm_io_selftest.exe` 不存在」上，带路径与取回命令。
5. tech lead 独立复核结论（原文要点）：读侧 diff 只删警告块与引导注释、`kSlack` 确实含 63、manifest 里两条摘要与盘上文件一致（`a669e29c…` / `25e1d591…`）、旧摘要除 `.scratch/gui-motion-editing/issues/55-…`（历史，保持原样）外没有残留、探针守卫与其余入口同形。

### 2026-10-02 tech lead 集成：那条括注按更窄、更有量的话落了

票面第 3 条要的括注是「本仓无法复核它的真实语义」。票 08 把观测通道做出来了，所以集成时落进 ADR-0021 的话比这更窄、也更有量：**「采用还是覆盖」的答案是覆盖**（MMD 覆盖物理骨上的键，10 次物理开运行一次都没取到键写的姿态；物理关的对照臂恰好 0.000000），**那个字节不是「采用这个键」的开关**（0 / 1 / 0x40 三种值都没让骨取回键写的姿态），而**剩下的**——这个字节还有没有别的作用——登记为**未裁决（分辨率不足）**：同一构造下同一条输入跑三次，帧 0 的 y 在**同值之内**就散布 5.6..11.1 单位，比 0 与 0x40 两组的差（7.07）还大。

所以「本仓无法复核」这四个字没有原样落进去：**通道已经有了**，卡住的是噪声比候选效应大。这个偏差是集成时定的，记在这里；`docs/` 的改动由 tech lead 落在 ADR-0021 的修订段（原文一个字不删）。

