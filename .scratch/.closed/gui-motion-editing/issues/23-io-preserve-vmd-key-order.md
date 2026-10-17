# 23: 读侧必须保住 VMD 文件里的键顺序 —— 「载入后未修改即写出」必须逐字节可复现

**What to build:** 把「无损兼容」里那句「**不重排序**」变成真的：`src/io` 的读→写往返必须对**任何**输入文件逐字节相同。

**Status:** resolved

**Blocked by:** None（`src/io` 与在飞的票 06 不重叠）

**发现于**：票 08 落地后，tech lead 独立普查了全部 12 份样机 VMD 的 `collapse`（不带约束图 = 纯复制路径）可复现性：

| 结果 | 样机 |
|---|---|
| 逐字节可复现（9 份） | single-body-drop / single-joint-pendulum / chain-hang / single-leg-ik / append-chain / append-translate / collision-pair / sdef-skin / pmx21-soft-body |
| **被拒 `collapse.source_not_reproducible`（3 份）** | **pendulum-free.vmd（首差 byte 54）**、**pendulum-tilt.vmd（首差 byte 54）**、**deform-after-physics.vmd（首差 byte 3495）** |

（原始日志：`build/t08verify/{pendulum-free,pendulum-tilt,deform-after-physics}.log`；
普查脚本 `build/t08_probe.sh` 的输出在会话记录里。）

**为什么 byte 54 是决定性的**：`30 字节 magic + 20 字节模型名 + 4 字节骨键数` = 第一条骨键记录从 **54** 开始。
这两份文件各有 **2 条键、2 条轨道、都在帧 0** ⇒ 差在**同帧两条轨道的先后**，不是数值。
算子自己点名了三条成因：「键没有按轨道分组排 / 非零 self shadow 或 light 段 / IK 段的 visible 字节不是 1」。

**为什么这是缺陷而不是口径**：`CONTEXT.md` 的「无损兼容 (Lossless Compatibility)」原文是
「对『载入后未加修改即写出』这一情形，保证语义等价、未识别字段原样保留、**不重排序**」。
读侧（nanoem 的全局排序/重新分组）把顺序丢了 ⇒ 那句承诺现在是**假的**。

**另一处已知的信息损失，同一条根因**：`tests/test_24_camera_interp_byte_order.py` 已经记账过
`cam-authored.vmd` 的相机键在文件里是**乱序**的（`0,15,7,26,30`），读进来再写出去会变成升序。
票 24 只能退而断言「逐键记录相同 + 键集合相同」。本票做对之后，那条限制**应当被撤销并改成整文件 `cmp`**。

## 要做的事

- [x] `src/io` 的读侧**保住源文件里的键顺序**（骨 / 形态 / 相机 / IK 四类轨道各自的原始出现顺序）。
      **不许**用「按帧号再排一次」绕过 —— 缺陷来自**非稳定排序 + 重新分组**，所以要按**原始字节顺序**修。
- [x] 写侧按读到的顺序写回（写侧已有唯一实现 `src/io/vmd_file.cpp`，别新造 writer）。
- [x] **正向验收**：全部 12 份样机 VMD，`mmdm collapse --model <对应 pmx> --motion <f> --output <o>`
      （**不带** `--bindings`）⇒ `cmp` **逐字节相同**、rc=0。给出 12 条的 rc 与 sha256。
- [x] **真实 MMD 产物也算**：`.dsh/ground/collect2/cam-authored.vmd`（已知乱序）与
      `.dsh/ground/collect2/cam-authored-2.vmd`、`.dsh/collect*/\*/.vmd\` 里能找到的那几份 ——
      读进来经相机写侧、再 `cmp` 整文件。真值现场走 `tests/ground_truth.py`（不许自己拼路径），
      不在本机就按票 01 的 skip 契约（原因 + 全部候选 + 取回命令）。
- [x] **手工造一份「最坏情况」样机**（不许改既有样机）：两条轨道**同帧**各有键、且轨道顺序与帧号顺序**不一致**；
      范围 0..30；断言读→写逐字节相同。这份文件进 `assets/fixtures/`（新增，别动老的）或放测试自己造
      （二选一，说清理由 —— `assets/fixtures` 的 sha256 被 provenance 钉着，新增要同步 manifest）。
- [x] **反证**：把「保住原始顺序」改回「按帧号排序后输出」⇒ 上面那条手工样机的用例**必须红**（先红 → 还原 → 绿）。
- [x] **撤销票 24 的降级断言**（如果本票真的修好了）：把 `cam-authored.vmd` 的整文件 `cmp` 从
      「不可能相同」改成「必须相同」，并在注释里写明这条限制是怎么被撤掉的。**如果做不到，不许改那条断言**，
      要在报告里说清为什么。
      ⇒ **已办**：那条降级断言其实在 tests/test_04c_camera.py（票面写成了 test_24）：重排限制已撤销
      （现在断言写回的帧序列 == 文件里的 0,15,7,26,30），但整文件 cmp 仍不成立，原因与键顺序**无关**
      （模型名字段里 NUL 之后的残串 + 灯光/自阴影两个段），改后的用例把这两条逐字节算清楚了。
- [x] **不许弄红**：`tests/test_12_key_order.py`（乱序骨轨/IK 轨给 MotionSampler 的那批）、
      `tests/test_03_motion.py`、`tests/test_io_vmd_curve_semantics.py`、
      `tests/test_24_camera_interp_byte_order.py`、`tests/test_08_*_e2e.py` 与所有 bake 的 golden。
      **求值结果一个 bit 都不许变**（键顺序不该影响求值；如果变了，说明求值器依赖了顺序 —— 那是**另一条**要报的发现，
      不要顺手"修"）。
- [x] 用例数只增不减，`skipped` 不许增（当前基线 5）。

## 边界

- **拥有**：`src/io/**`、`src/core/scene.h`（**只许追加**：若要给 Motion 加"原始顺序"字段）、
  `tests/**`（优先新建模块；允许改 `tests/test_24_camera_interp_byte_order.py` 的那两条降级断言）、
  `assets/fixtures/**`（**只许新增**）、`assets/fixtures/manifest.json`（新增样机时同步）、
  `.scratch/gui-motion-editing/issues/23-*.md`。
- **不许碰**：`src/eval/**`、`src/physics/**`、`src/report/**`、`src/bake/**`、`src/cli/**`、`src/operators/**`、
  `src/gui/**`、`cmake/**`、顶层 `CMakeLists.txt`、`tools/**`、`scripts/**`、`profiles/**`、`docs/adr/**`、
  `licenses/**`、`THIRD_PARTY_NOTICES`、`tests/run_all.py`、`tests/test_run_all_stale_guard.py`、
  `tests/ground_truth.py`、`tests/oracle_common.py`。
  （`third_party/nanoem/**` **不是**你的文件：nanoem 是 vendored 的只读第三方，**不许改**它。
  保住顺序要在**我们的**读侧做 —— 这正是本票的主要难点，报告里要说清你怎么做的。）

## Comments

**状态：待验收的完成版**（实现 + 用例 + 反证都在，见下）。分支 `impl/t23-io-key-order`，基线 `54de58c`。

### 修法（都在 `src/io`，一个字节都没动 nanoem）

1. **内部动作模型侧**（`src/io/vmd_reader.cpp` 的 `order_by_file_index`）：nanoem 在按帧号 qsort **之前**
   已经把「这条记录是段里的第几条」记在每个键对象上（`keyframe->base.index = (int) i`，公开 API
   `nanoemMotionKeyframeObjectGetIndex()`）。我们把它读回来当定序依据，并用**我们自己的字节走法**
   （`io::VmdFile` 快照）逐条核对「第 i 条记录是不是这一帧」；不一致就退回 nanoem 的顺序并记 warning
   `vmd.file_order_unavailable`（没有静默降级）。骨/形态/相机/IK 四类都按文件里的原始出现顺序建。
2. **文件级**（新增 `io::parse_vmd_bytes` / `io::read_vmd_file`，是 `io::write_vmd` 的读半边）：整份文件
   按出现顺序读进 `io::VmdFile`，并补上内部动作模型装不下的东西 —— 灯光段、自阴影段（`VmdFile` 新增
   `self_shadow_keys`，空 = 写 0 条 = 与旧输出逐字节相同）、模型名字段里 NUL 之后的残串、表示枠的
   `visible` 字节。自带一条自检：重新编码与输入原始字节逐字节比对，不一致就把两个长度与首差偏移报出来。
3. **判据没有放宽**：`collapse` 的基线仍然是「先重编码、再与源文件原始字节比」。新增用例
   `test_collapse_still_refuses_a_source_it_cannot_reproduce` 专门证明它还**会拒**（交错轨道的源文件）。

### 12 份样机（`collapse` 不带 `--bindings` ⇒ `cmp` rc=0）

| 样机 | 字节 | sha256 | 票 08 时 |
|---|---|---|---|
| single-body-drop | 539 | `2b453164b15c39cdf274f1aec16fe5c0de7d3f45d1483bfe9f2a1d46c29387f2` | 已可复现 |
| single-joint-pendulum | 539 | `2aa06659421b8070f52c62bfb29c9ce06808ccc2032a8cfc7ed3195b638c1f25` | 已可复现 |
| chain-hang | 539 | `6293cb57cf4986381c93fff38ad415ca6dac2877e9dee3521b1429577cb370de` | 已可复现 |
| single-leg-ik | 569 | `b8232d8c433840f145d43c23a76b4a98b285d212eb0ae7876d8eb110022a4ce7` | 已可复现 |
| append-chain | 650 | `d7db00874751b8ae0cecdaa9b84d38667d10b4347fe084116ab13feb3561e7fc` | 已可复现 |
| append-translate | 3515 | `c32657511611a90af3601919c0e11dc10641dafe4362fa74d5e4a8e1096ff303` | 已可复现 |
| collision-pair | 562 | `f667e3675128d6918b14ffb0dd535ba68dc91c5a6f9aafc4412aa4df8d7c66c3` | 已可复现 |
| sdef-skin | 4625 | `d8dcf289db147ac409010bdb942b1fee119efc1898e6b92c48499df28a4fb35e` | 已可复现 |
| pmx21-soft-body | 562 | `edfbb15d7b3636e02efadaaaab9e2f2c9267dcf1afabf29e4f62128bc60d5e7d` | 已可复现 |
| pendulum-free | 296 | `3c7c89eb9f0f5f480fd979a91c6da66adec005bb3a74b8ea3c4ec1c9e0c550f5` | **被拒（首差 54）** |
| pendulum-tilt | 296 | `3c7c89eb9f0f5f480fd979a91c6da66adec005bb3a74b8ea3c4ec1c9e0c550f5` | **被拒（首差 54）** |
| deform-after-physics | 13838 | `39c1739b32c77cc5badfdc8ce56a0fd1461139db5e98eb7fda040ab66ee3a308` | **被拒（首差 3495）** |

（`pendulum-free` 与 `pendulum-tilt` 本来就是同一份字节串 —— 两份样机内容相同。）

### 真实 MMD 产物

* `.dsh/ground/collect2/cam-authored.vmd`：416 字节，`sha256`
  `63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063`（与票 24 冻结的一致）。
  **整文件**读→写 `cmp` 相同：`io::read_vmd_file` → `io::write_vmd`（走 `mmdm_io_selftest.exe`，
  不经过 `src/eval`）。相机键顺序 `0,15,7,26,30` 原样保留（之前会被排成 `0,7,15,26,30`）。
* `cam-authored-2.vmd`：233 字节，sha256 `f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55`，整文件相同。
* `（已移除的本机第三方见证现场）` **不是**逐字节可复现，而且**故意**留在反证一侧：它的轨道是**交错**的
  （文件顺序 棒@10、支点@0… 混在一起），而内部动作模型是**按骨名分轨**的 ⇒ 拼不回文件顺序；
  它的 64 字节插值块里只有 16 个字节被建模、名字段有非法 CP932。这条走「自检必须点名报出来」，
  见 `test_the_self_check_reports_a_real_product_it_cannot_reproduce`。

### 手工最坏情况样机（在测试里造，没进 `assets/fixtures`）

`tests/test_23_vmd_key_order.py::worst_case_bytes()` 手写 518 字节（= 50 头 + 4 + 4x111 + 20 段计数）：

* 棒 @30、棒 @0（同一轨道内不按帧号升序）；支点 @15、支点 @0（另一条轨道，与「棒」在帧 0 上同帧）；
* 轨道先后（棒先出现）与帧号顺序相反（帧号最小的键属于「支点」）；范围 0..30；
* 期望值就是这段手写的字节（不是调写侧算的）；sha256 `5473817d22933745cefcc0c059a040bc2bc432bc3ca84030cb544d8e233bf4c8`。

**为什么不进 `assets/fixtures`**：那份目录的 sha256 被 provenance 钉着（`manifest.json`），而且
`tests/test_02_fixtures.py` / `test_fixture_channel_discipline.py` 会扫目录里的每一份样机
（要求配 `.pmx`、通道纪律、模型名一致…）。这份样机是**纯 io 字节级**的用例，不需要模型；
进目录会扰动「12 份样机」那份普查表。新增的**唯一**文件是测试模块本身。

### 反证（先红 → 还原 → 绿）

把 `order_by_file_index` 改回「按帧号排序」+ 让文件级读入也按帧号排序（两处临时改动，已还原）：

* `tests/test_23_vmd_key_order.py`：**5 红**（12 份样机 collapse、文件级往返、相机顺序、真实产物整文件、手工样机）；
  两条「判据没放宽」的用例仍绿（`collapse` 照旧拒交错文件、那份第三方动作见证 自检照旧点名） —— 这正是想要的分工。
* 具体形态：`pendulum-free: collapse 失败了（rc=1）` + `collapse.source_not_reproducible ... first difference is at byte 54`；
  `Lists differ: [0, 7, 15, 26, 30] != [0, 15, 7, 26, 30]`；手工样机的 `file: 棒@0 支点@0 支点@15 棒@30`
  vs `got: 棒@0 棒@30 支点@0 支点@15`。
* 还原后同一批用例 27 个全绿（`Ran 27 tests ... OK`）。

### 票 24 那两条降级断言的下场

* 票面说的那条其实在 `tests/test_04c_camera.py`（不是 `test_24_camera_interp_byte_order.py`）。原来的
  `test_real_mmd_unsorted_camera_keys_round_trip_as_records_but_get_reordered` 断言「写回的是升序」，
  票 23 之后**必须**红，所以已改写成 `..._are_handed_back_in_file_order`：断言写回的帧序列**等于文件**
  （`0,15,7,26,30`），并按下标逐条比对 61 字节记录与 24 字节插值块。
* **整文件 `cmp` 仍然不成立**，原因与键顺序**无关**（所以没有把那条断言放宽成「记录级相同即可」，
  而是把它算得更紧）：这条路径（`camera_dump --rewrite`）从内部动作模型出发，丢失
  （a）模型名字段里 NUL 之后的残串（源文件是「カメラ・照明」+ 0x00 + `on Data`）、
  （b）灯光段 1 条 + 自阴影段 1 条（内部动作模型没有这两个通道）。改后的用例把这两条**逐字节算清楚**：
  把源文件的模型名字段换成我们写出的 20 字节、把灯光/自阴影两段整段删掉之后，剩余字节与写回产物
  **逐字节相同**，并钉住「少了 37 字节 = 灯光 32 + 自阴影 13 - 两个段计数 8」。
  （要整文件逐字节相同，得让 `camera_dump --rewrite` 从 `io::read_vmd_file` 起手 —— 那是 `src/eval`，
  不在本票边界内；见报告的「希望裁决」。）

### 已知边界（没做成的）

* **交错轨道**的源文件（真实产物 `那份第三方动作见证`）用内部动作模型复现不了 —— 那是「按骨名分轨」这个内部表示
  的能力边界，不是排序策略问题。`collapse` 会正当地拒绝；要支持得改内部表示（超出本票边界）。
* `read_vmd_file` 的逐字节保证有四种已知例外（都在自检里如实报出来）：骨键 64 字节块里只有 16 个字节
  被建模（byte 63 的「物理演算後」位等写不回）、非法 CP932 名字段、`visible`/`enabled` 非 0/1、
  VMD 0001（写侧只产 0002）。

## Rulings (tech lead, 2026-09-28) —— 票 23 的四个待裁决问题

**我独立复核了本票的头号验收**（原始输出 `build/t23verify/*.log`，脚本 `build/t08_probe.sh` 的同一份普查）：
**12/12 样机 `collapse`（不带 `--bindings`）rc=0 且 `cmp` 逐字节相同** ——
上一轮（票 08 时）是 **9/12**；被拒的三份 `pendulum-free`（首差 byte 54）、`pendulum-tilt`（byte 54）、
`deform-after-physics`（byte 3495）现在**全部逐字节交还**。这条修好的是**读侧**，判据一个字没动。

**Q1 `camera_dump --rewrite` 也从文件级读入起手 —— 批准，开票 24。**
那是**接线**不是重新发明（`io::read_vmd_file` / `VmdFile::self_shadow_keys` 都已经做好了），
做完真实采集就能整文件 `cmp`，`test_04c` 那条 `assertNotEqual` 降级断言也就能升级成 `assertEqual`。

**Q2 交错轨道 —— 批准，开票 25，并注明它是票 10/11 的前置。**
你把它定性为「内部表示的能力边界，不是排序策略」——我同意，而且这条**比 Q1 重要**：
`那份第三方动作见证` 是**真实 MMD 采集**，它在文件里就是交错的；不做这一条，
「整段动作转换 → 塌陷导出」在真资产上仍然跑不通，票 11 的示例脚本只能拿样机演。票 25 里我明确写了
**判据不许放宽**：`collapse` 的基线检查照旧逐字节，并且要**保留一条仍然会被拒的用例**（你登记的四类已知例外之一）
来证明这条检查依然会红。

**Q3 `VmdFile::self_shadow_keys` + 公开 `parse_vmd_bytes` / `read_vmd_file` —— 认可。**
它就是**唯一写侧 `io::write_vmd` 的读半边**，符合「同一件事只有一份实现」；而且它自带
「重编码 vs 源文件原始字节」的自检并**报出两个长度 + 首差偏移**（而不是静默降级），这正是本仓库要的形状。

**Q4 提交 —— 不用 reset。** `b3e28bd` 已按交付纪律提交，我已合并（`b6a7f3a`），集成后 `Ran 690 tests` / `OK (skipped=5)`。

**两处我特别记下的：**
* 你把票面写的 `test_24_camera_interp_byte_order.py` 纠正成实际的 `tests/test_04c_camera.py`，
  并且**没有**把断言放宽，而是把「模型名残串 + 灯光/自阴影两段」**逐字节算清**（少了 37 字节 = 32 + 13 − 8）—— 这是对的做法。
* 「最坏情况样机写在测试里而不进 `assets/fixtures`」的理由（sha 被 manifest 钉着、且会被全目录纪律用例扫）成立，
  `manifest.json` 没动是对的。

## tech lead 收尾记账：已合并（merge commit b6a7f3a），集成后 Ran 690 tests / OK (skipped=5)。我独立复核：12/12 样机 collapse 逐字节相同（此前 9/12）。
