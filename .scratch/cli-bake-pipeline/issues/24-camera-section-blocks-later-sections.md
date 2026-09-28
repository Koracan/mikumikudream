# 24: 非空相机段会让 MMD 读不到其后的段？（相机写侧的格式问题？）

**Status:** done（写侧字节序已修 `527a445`；用户裁决：混装相机帧违反 MMD 用法约定，见票 25 与 plan §21.5）

## 已确证的因果（plan §21.4，实测）

`ikoff-nocam` 与 `ik-toggle-off` **只差那 183 字节的相机段**（已逐字节验证：前缀相同、后缀相同，IK 段与骨键一字未动），结果从「MMD 照解 IK」翻成「MMD 遵守 IK-off」⇒ **我们的相机段让 MMD 读不到其后的 IK 段**。
（仍存的另一解：**任何**非空相机段都会这样。这两个分支的处理完全不同，必须分开。）

## 分支与各自的处理

| 若真实 MMD 的相机动作 VMD 与我们的相机段 | 结论 | 处理 |
|---|---|---|
| **字节布局/取值形态一致** | MMD 只是「模型动作里混了相机段就不读后面的段」 | 我方写侧**未必有错**；但要（a）记录这条 MMD 行为，（b）样机不再把两种通道混装，（c）若将来真要在一个文件里同时给模型与相机打键，必须实测 MMD 会不会丢后面的段 |
| **不一致** | **我们的相机段写错了**（这是产品级缺陷：导出相机动作会产出 MMD 不认的文件） | 按 MMD 的字节修正写侧，并加"相机段往返"用例 |

## 要用户做的一件事（约 1 分钟）

在真实 MMD 里：`ファイル → 新規作成` → 随便拖一下相机（或在相机面板里动几个值）→ 在**若干不同帧**上给相机打键（`カメラ` 面板的 `登録`）→ `ファイル → カメラ・照明・セルフ影を保存`（保存成 `*.vmd`）→ 把那份 VMD 交回来。
（这份文件**只含相机/照明/自阴影段**，正是我们要的对照。）

## 要做什么（拿到那份文件之后）

1. 用我们已有的解析代码（`src/io/vmd_reader.cpp` 的相机段）+ 一个独立脚本，把 MMD 那份的相机段**逐字段**解出来：帧号、distance、target、rotation、**24 字节插值块**、FOV、以及尾部那 1 个字节。
2. 与我们的相机段（样机生成器写的那 3 条，见 `src/fixtures/fixture_specs.cpp`）**逐字段对比**，特别注意：① 插值块的**固定/可变字节**规律（VMD 的 24 字节块里有若干字节是**固定**的，写错会让某些实现拒收）；② `distance` 的符号约定；③ FOV 与尾部字节的取值。
3. 给结论：**一致 / 不一致（列出每一处差异）**。若不一致，**先报告 tech lead 再改代码**（这是产品级能力，`grep -rn "camera" src/` 触及多处）。
4. 无论结论如何，都在票面写清「**样机不得再把相机段与模型 IK 段混装**」这条纪律的来由（plan §21.4 第 8 条），并检查 `assets/fixtures/**` 里现有的 7 份带相机段的 VMD：**它们都是给 oracle 采集用的**，凡是要测"段是否被读到"的（IK 段、乃至任何在相机段之后的段）都可能被污染 —— 列出受影响的清单（不必修，先记账）。

## 边界

- 只读 `.dsh/ground/**`；可写：`tools/**`（你新增的对比脚本）、`.scratch/cli-bake-pipeline/issues/24-*.md`、以及**只在结论是不一致且经 tech lead 同意后**才动 `src/io/**`；
- **不要动 `src/fixtures/**`**（会改已定稿样机与 manifest）；
- 绝对路径；用 `C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe`；不并发跑构建/测试。

## Comments

- 2026-09-28 建档（tech lead）：来自 `ikoff-nocam` vs `ik-toggle-off` 的单变量对照（plan §21.4）。**这是本会话唯一一次"改一个变量就翻转结论"的干净实验**。

- 2026-09-28 定案 + 落地（fix-camera-interp-order）：**相机键 24 字节块的组内字节序 = `(x1, x2, y1, y2)`**，
  我们先前按直觉写的 `(x1, y1, x2, y2)` 把每组的第 2、3 字节换位了（`y1` <-> `x2`）。证据链如下（两条代码路径 + 真实产物，
  真实产物是用户的 MMD v9.32 导出的相机动作）：

  **A. 组内字节序 `(x1, x2, y1, y2)`**（两条独立依据，都不依赖「两份文件对比」）：
  1. **mmd_tools 的两条独立代码路径互为逆**（本机装在 Blender 5.2 的 extensions 里）：
     - 导出 `core/vmd/exporter.py::__exportCameraAnimation`：语义控制点 `((x1,y1),(x2,y2))` 被打成
       `ix[0][0], ix[1][0], ix[0][1], ix[1][1]` ⇒ 文件里每组 4 字节 = **(x1, x2, y1, y2)**；
     - 导入 `core/vmd/importer.py:716`：`interp[idx:idx+4:2] + interp[idx+1:idx+4:2]` = 取字节 0,2,1,3
       ⇒ 还原成 (x1, y1, x2, y2)。两条路径互相独立且互为逆。
  2. **「MMD 的相机默认插值 = 线性」这条事实 + 默认块的字节**：线性在语义上是 (x1,y1,x2,y2)=(20,20,107,107)；
     文件里的 `14 6b 14 6b` = (20,107,20,107) **只有**按 (x1,x2,y1,y2) 读才能得到它 ——
     另一种读法解出 P1=(20,107)、P2=(20,107) 的 S 形，与「默认是线性」矛盾。

  **B. 组序 = X, Y, Z, 旋转, 距离, FOV**（依据 `cam-authored-2.vmd` **键内**的观察，与"两份是不是同一套动作"无关）：
  `.dsh/ground/collect2/cam-authored-2.vmd`（sha256 `f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55`）
  里帧 20 那个键：用户在 MMD 的相机插值面板只把 X 拉成反 S，**只有第 0 组（连续 4 字节）**从 `14 6b 14 6b`
  变成 `00 7f 7f 00`，其余 5 组不动。这同时也**否掉了「按列/转置」的读法**：单通道的改动落在连续 4 字节上，
  而不是转置读法会给出的字节 0/6/12/18。（nanoem 的 `nanoemMotionCameraKeyframeParseVMD` 走的正是转置读法。）

  **C. 如实登记的两条限制**：
  - `00 7f 7f 00` 交换中间两字节后**是同一个字节串（回文）** ⇒ 它对「组内字节序」**没有判别力**，只证明组序。
    组内字节序只由 A 支撑。
  - `.dsh/ground/collect2/cam-authored.vmd`（sha256 `63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063`，
    5 个相机键）与 `cam-authored-2.vmd`（2 个相机键）**不是同一套相机动作**（用户在不同场景导的），
    所以两份之间**不做任何按键位对齐的比较**。
  - 还没有实物：MMD 产的**非默认且非回文**的相机曲线。所以组内字节序没有"MMD 文件级"的判别证据 ——
    它靠 A 的两条。这一点在用例里也写着，不许当成已验证。

  **修了什么**：
  - 写侧 `src/io/vmd_file.cpp::put_camera_interpolation`：`(x1, y1, x2, y2)` -> `(x1, x2, y1, y2)`（只动相机路径；
    骨骼的 64 字节滑窗块**一字未动**）。
  - 读侧 `src/io/vmd_reader.cpp` 的相机键解包：nanoem 是按「列」读那 24 字节的（不能直接用），所以和骨键一样
    按偏移重走原始字节（相机键定长 61 字节），再按 (x1, x2, y1, y2) 解成 (x1,y1,x2,y2)；同帧重复的相机键记一次缺块
    并**明确告警** `vmd.camera_interpolation_block_not_found`（绝不假装）。读写两侧现在互为逆。
  - `src/io/README.md`「相机键的插值（24 字节）」一节按上面改写（组内字节序 + 读侧为什么不能直接用 nanoem）。

  **黄金字节（外部消费者，不是我们自己的期望值）**：
  - 默认（线性）曲线 ⇒ 每组 `14 6b 14 6b`（6 组 24 字节全等），来自 `cam-authored.vmd`（真实 MMD v9.32，
    5 键 × 6 组全是这 4 字节）；
  - X 取反 S `(x1,y1,x2,y2)=(0,127,127,0)` ⇒ `00 7f 7f 00`，其余 5 组保持默认，来自 `cam-authored-2.vmd`（同上，回文限制见 C）；
  - 有判别力的非回文值（mmd_tools 的打包规则，不是某份 MMD 文件）：语义 (10,30,120,100) ⇒ `0a 78 1e 64`
    （写反会得到 `0a 1e 78 64`）。

  **锚点用例**：`tests/test_24_camera_interp_byte_order.py`（8 个用例）
  - 三种状态都实测过：**改前红** `AssertionError: '14 14 6b 6b' != '14 6b 14 6b'`（整个 24 字节版：
    `14 14 6b 6b ...` vs `14 6b 14 6b ...`）；**改后绿**；用例里还带一条**判别力自检**（旧顺序必然被拒）。
  - 读写互为逆由 `src/io/selftest/io_selftest.cpp` 的往返段钉：写 VMD -> `load_motion_file` 读回 ->
    帧/距离/FOV/投影/look_at/angle + 6 条曲线逐字段相同（`mmdm_io_selftest.exe` 111 OK / 0 FAIL）；
    该 python 用例会把这个二进制一起跑掉。
  - 相机插值曲线目前**没有 CLI 出口**（`inspect` 的 camera_keyframes 不打印插值），所以往返只能钉在 io 自检里。
  - 骨骼曲线用例全绿：`tests/test_io_vmd_curve_semantics.py`（5/5）、`tests/test_io_docs_pins.py`（6/6）。

  **这条与「模型动作不该带相机帧」是两件独立的事**：后者是**约定**问题（MMD 的相机动作与模型动作本来就分开，
  plan §21.5 已由用户裁决，样机层面由另一票处理）；本票修的是**格式错误** —— 既然写了相机键，24 字节块的
  组内字节序就必须是 (x1, x2, y1, y2)。本票**不动**样机生成器、**不改**任何既有样机的字节。

  **⚠️ 留给 tech lead 的一条（本票没有越界处理）**：`tests/test_02_fixtures.py::test_committed_assets_match_the_current_code`
  现在红灯，因为 9 份 `assets/fixtures/*.vmd`（7 份样机 + `ik-toggle-on/off.vmd`）里嵌着相机段。逐字节核对过：
  每份**只差 32 个字节**，全部落在相机 24 字节块内（`14 14 6b 6b` -> `14 6b 14 6b`、距离通道
  `0c 2c 58 64` -> `0c 58 2c 64`），PMX 一个字节没变，`manifest.json` 因 sha256 而变化（532 字节）。
  修复方向是「重新生成样机 + 更新 manifest」（`mmdm generate_fixtures --output-dir assets/fixtures`），
  但那些 sha256 被 manifest 与已入库 provenance 钉着，属于 tech lead 的决策（可能与 §21.5 行动 1
  「样机不再写相机帧」一起做更省事：那一步同样要重造这批文件）。本票**没有**碰它们。

## Comments（2026-09-28 收尾）

**写侧已修 + 约定已判**，票可关。

### 1. 写侧修复（票 24 的实现部分）

`src/io/vmd_file.cpp::put_camera_interpolation`：每组 4 字节由 `(x1,y1,x2,y2)` 改为 **`(x1,x2,y1,y2)`**（等价 `(v0,v1,v2,v3)→(v0,v2,v1,v3)`）；**骨骼 64 字节滑窗块一字未动**。默认线性曲线现在写 `14 6b 14 6b`（旧代码 `14 14 6b 6b`）。
证据链（三方）：① **mmd_tools 导出/导入两条互为逆的路径**（`core/vmd/exporter.py::__exportCameraAnimation` 打 `[x1,x2,y1,y2]`；`core/vmd/importer.py:716` 解包取字节 0,2,1,3）；② **MMD 自己的默认块 + 「默认是线性」**：`cam-authored.vmd`（sha256 `63d71f84…`，真实 MMD v9.32）5 键 × 6 组全是 `14 6b 14 6b`，线性要求 x1==y1 且 x2==y2，只有 `(x1,x2,y1,y2)` 这一种读法自洽；③ **组序 X/Y/Z/旋转/距离/FOV** 来自 `cam-authored-2.vmd` 的**键内**观察（用户只动了 X ⇒ 只有第 0 组变）。
**限制（必须记住）**：`cam-authored-2.vmd` 里那个 X 值是 `00 7f 7f 00`，**交换中间两字节后是同一个字节串（回文）** ⇒ 它对**组内字节序没有判别力**，不许当字节序证据。**仍缺**一份 MMD 产的「非默认且非回文」相机曲线实物。

### 2. ★ 读侧也有假设，方向相反（比「换两个字节」更严重）

读侧走 nanoem，而 `third_party/nanoem/vendor/nanoem/nanoem.c::nanoemMotionCameraKeyframeParseVMD` 是**按列**读那 24 字节的（字节 `6*i + j` 进通道 `j` 的 `values[i]`）⇒ 通道 `j` 拿到 `b_j, b_{6+j}, b_{12+j}, b_{18+j}` 四个**互不相邻**的字节，**不是**真实布局。（nanoem 在插值块上**第二次**出错：第一次是骨骼块的 16 字节/滑窗布局。）
⇒ `src/io/vmd_reader.cpp` 新增 `collect_camera_interpolation_blocks`（相机键定长 61、块在记录内偏移 32、按**帧号**配对；配对失败退回 nanoem 的列读法并告警 `vmd.camera_interpolation_block_not_found`）+ `camera_curve_of_block`。读写互逆钉在 `src/io/selftest/io_selftest.cpp` 的往返段（相机插值**没有 CLI 出口**，故只能钉在 io 自检里）：`mmdm_io_selftest.exe` = **111 OK / 0 FAIL**。

### 3. 黄金字节用例与三态

`tests/test_24_camera_interp_byte_order.py`（8 条）：**改前红** `14 14 6b 6b != 14 6b 14 6b`；**反证红**（还原旧顺序重建）同 3 条红 + io 自检 **84 OK / 27 FAIL**（含 `camera default (linear) 24 bytes == real MMD block` 与往返 `read 20,107,20,107 / wrote 20,20,107,107`）；**改后绿** 8 OK + io 自检 111 OK。非回文判别值 `(10,30,120,100) ⇒ 0a 78 1e 64`，注明来自 **mmd_tools 的打包规则**（不是某份 MMD 文件）。

### 4. 「非空相机段挡住其后的段」这条：**不是 MMD 的怪癖，是我们违反了约定**

用户裁决：MMD 里**相机动作与模型动作是两个文件，模型动作里不该有相机帧** ⇒ MMD 在相机段处不再往后读是**符合约定**的行为。⇒ 本票里「任何非空相机段都会这样 vs 我们写错」这个二选一**作废**（`ikoff-goodcam` 那次采集已取消，不再需要用户时间）；相机字节序是**另一件独立的格式问题**，由本票修复。

### 5. 未证项

- 组内字节序**没有 MMD 文件级的判别证据**（缺「非默认且非回文」的真实相机曲线）。
- **没在真实 MMD 里实测**新写的相机段被认（本会话跑不了 MMD）。
- `src/fixtures/probe.cpp::compare_vmd` 的相机逐字段比对**只比 `curve[ch].x1`** ⇒ 样机内置校验器抓不到这类回归（本票未动它，新黄金字节用例补的就是这个缺口）。
- distance 符号 / FOV / 尾部投影字节**未复核**。

  **后续（票 26，已收尾）**：上面那条「留给 tech lead 的一条」已由票 26 处置 —— 那 9 份历史负例**不重造**，
  锚从「等于生成器输出」改成**按值锚定**（冻结值唯一活副本 = manifest 的 `pollution.frozen_sha256`；
  生成器侧 `kFrozenAnchors[]` + 对账门 `frozen_anchors_match()`）；唯一**再生**的是 `camera-only.vmd`
  （未冻结、无真值引用、是下一次 oracle 采集要用的合法相机动作）。见
  `.scratch/cli-bake-pipeline/issues/26-frozen-fixture-value-anchoring.md`（提交 `3aa98b3` / `a482e3b`）。
