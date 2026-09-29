# 35: 把「插入键的曲线继承」收成一份实现（右邻 → 左邻 → 默认）

**What to build:** 「新插入的键，它的 4 条插值曲线从哪来」这条规则今天有**两份实现**，收成一份。

**Status:** ready-for-agent

**Blocked by:** None（票 32 已并入 master）

**发现于**：票 32 交货时**主动登记**的残余重复（它按边界只许"搬 + include"、没有顺手合并）。
两个实现点：
* `src/eval/collapse_operator.cpp` 的 `write_link_key`（整段折叠时给链节骨插键）；
* `src/eval/motion_edit.cpp` 的 `fill_inserted_curves`（`motion_set_key` 插键时）。
两处都在实现同一条规则（取**右邻**的曲线，没有右邻取**左邻**，都没有用 MMD 默认 `20,20,107,107`），
而且**两处各有测试盯着** —— 所以它不是"坏掉的代码"，是**ADR-0010『一份实现』的一个缺口**。

**为什么值得单独一张票**：这条规则决定**导出的字节**。将来有人改默认曲线（或改"取哪一侧邻居"），
只改一处就会让"折叠出来的动作"与"编辑出来的动作"对同一个键写出**不同的曲线** ——
而那种漂移在**两边各自的测试里都是绿的**。这正是 ADR-0010 要防的形状。

## 要做的事
- [ ] 把这条规则提成一个**唯一**函数（放 `src/eval/vmd_draft.{h,cpp}` 或 `motion_edit.{h,cpp}` 里，
      由你判断哪个是它的家；**理由写进票面**）。
- [ ] `write_link_key` 与 `fill_inserted_curves` **都只调它**，两处都不再各写一遍。
- [ ] ★ **判据（要有牙）** ★：**改那个唯一函数里的一条规则**（例如把默认曲线换成别的值，或把"右邻优先"改成"左邻优先"）
      ⇒ **两个调用点的用例都必须红**（折叠那条 + 编辑那条）。这才是"一份实现"的证据：
      如果只有一边红，说明另一边还在自己算。
- [ ] **搬迁不许改行为**（与票 32 的 D1 同一把尺子）：`collapse` 的产物与拒绝文本**逐字节相同** ——
      那份第三方动作见证 产物 `cmp` 源文件（数字按政策移除） `（摘要值按政策移除）`）；
      臂链产物 **（体积数字按政策移除）字节 / sha256 （摘要值按政策移除） /
      自检两条误差数（按政策移除）**；腿链拒绝 rc=1、日志**逐字节相同**（本机日志 4869 字节）、**不留产物**。
- [ ] **不许弄红**：全量（带 Qt）`Ran ≥934 + 你新增` / `OK` / `[SKIP-CENSUS] 0 条`；
      `test_10`（整段折叠）、`test_23`、`test_25`、`test_31`、`test_32_motion_edit` 全绿。

## 反证
1. 让两个调用点里的**一个**绕开那个唯一函数（自己再算一遍）⇒ 上面那条"两边都必须红"的判据**必须红**；
2. 让唯一函数把"右邻优先"写成"左邻优先"⇒ 折叠与编辑的**用例都必须红**（这是正控，证明它有牙）；
3. （可选）让新插入键的曲线取**自己**而不是邻居 ⇒ 也必须红。

## 边界
**拥有**：`src/eval/vmd_draft.{h,cpp}`、`src/eval/motion_edit.{h,cpp}`、`src/eval/collapse_operator.cpp`
（**只许把那条规则改成调用**，折叠的判据与日志一字不动）、`tests/test_35_*.py`（新）、
`tests/test_10_whole_motion_fold.py` 与 `tests/test_32_motion_edit.py`（**只许**加"两边都必须红"的判据）、
`.scratch/gui-motion-editing/issues/35-*.md`。
**不许碰**：`src/gui/**`（票 34 在改）、`src/operators/**`、`src/io/**`、`src/cli/**`、`src/core/**`、`src/bake/**`、
`cmake/**`、`tools/**`、`tests/run_all.py`、`tests/ground_truth.py`、别人的票面与用例、
**`assets/**`（一个字节都不许改）**、`docs/adr/**`、`docs/agents/**`、`AGENTS.md`。

---

# 实施记录（票 35，分支 impl/t35-curve-rule，一个提交）

（本记录与代码在**同一个提交**里；提交的 sha 写在给 tech lead 的报告里，票面不写死 —— 写死会互相指认。）

## 1. 规则的家：`src/eval/vmd_draft.{h,cpp}`（**理由**）

`inserted_key_curves(count, frame, frame_at, curves_at)` + 一个字节形式的曲线类型（`KeyCurves` = 4 通道 × 4 个量化字节）。
三条理由：

1. **这条规则决定导出的字节**，它属于**写侧草稿**的语义（两个调用点都在「往草稿里插一条键」这件事上；
   `vmd_draft.h` 已经是「内部动作 → 文件级 VMD」那份实现的家，票 32 的 D1 就把它从 collapse 搬来这里）。
2. **不新增依赖边**：`collapse_operator.cpp` 早就 `#include "eval/vmd_draft.h"`（它用 `VmdDraft` / `draft_from_motion`）；
   `motion_edit.cpp` 现在多一条同方向的 include（两个模块都在 `src/eval/`，没有环）。
3. `motion_edit.{h,cpp}` 是**编辑核心**的家（语义 / 点名拒绝 / journal），把「编码侧的一条规则」放进去会让
   「谁在写字节」这件事再次分散；`fill_inserted_curves` 现在只是**转发**（4 行）。

为什么按**字节**而不是按某一侧的键类型：两个调用点的键类型不同（`io::VmdBoneKey` vs `core::BoneKeyframe`），
但曲线是同一份 4×4 字节。规则按字节写一次 ⇒ 两边都只能走这一条路；类型胶水（`curves_of_key` / `set_curves`
两个重载）不是规则，它是把「4 条通道」在两种结构体里读出来 / 写回去。

**默认曲线也搬进这条规则**（`kDefaultInsertedKeyCurves`）：这是关键的一步 —— 原来「没有邻居就用默认」那一档是靠
`io::VmdBezier{}` / `InterpolationCurve{}` 的**成员初值**表达的，即"默认值"其实写在**两处类型定义**里。
改默认曲线的人只会改一处 ⇒ 折叠与编辑又漂开。现在规则自己返回默认值，`(20,20,107,107)` 在 `src/eval/` 里只出现一处
（类型初值仍在 `src/io/vmd_file.h` 与 `src/core/scene.h`：那是**类型**的默认值，解析缺字节的键时也要用，不是这条规则）。

## 2. 改了什么

| 文件 | 变化 | 说明 |
|---|---|---|
| `src/eval/vmd_draft.h` | +53 | `KeyCurves` / `kDefaultInsertedKeyCurves` / `inserted_key_curves()`（★ 唯一实现 ★）+ 两个键类型的胶水声明 |
| `src/eval/vmd_draft.cpp` | +37 | 胶水实现（4 个函数），没有第二份规则 |
| `src/eval/collapse_operator.cpp` | −21 / +8 | `write_link_key` 里那 19 行内联选择换成 `set_curves(key, inserted_key_curves(...))`；注释指过去 |
| `src/eval/motion_edit.cpp` | −20 / +11 | `fill_inserted_curves` 变成 4 行转发；多一条 `#include "eval/vmd_draft.h"` |
| `tests/test_10_whole_motion_fold.py` | +118 | **折叠这一侧**的牙口（3 条：右邻档 / 默认档 / 判据非空自检） |
| `tests/test_32_motion_edit.py` | +64 | **编辑这一侧**的牙口（2 条：默认档 / 左邻档） |
| `tests/test_35_inserted_curve_rule.py` | +235（新） | census（一份实现）+ 两个调用点对同一个键写出同一组曲线（真资产）|

## 3. 判据（★ 要有牙 ★）：改一处规则 ⇒ 两个调用点一起红

三条源码级反证（`build/t35verify/reverse.py` + `reverse_driver.sh`；Windows 的 CopyFile 保留 mtime ⇒ 还原后 `os.utime` + 重建；
日志 `build/logs/t35-rev-<id>-{red,green}-{build,test}.log`）：

| # | 破坏 | 红（原始行） | 绿 |
|---|---|---|---|
| R1 | 唯一实现里「右邻优先」翻成「左邻优先」 | `FAILED (failures=3)`：★ **两个调用点各红一条** ★ `test_an_inserted_link_key_takes_its_right_neighbours_curves`（折叠）+ `test_insert_splices_one_record_after_its_frame_neighbour`（编辑）+ `test_the_same_key_inserted_by_the_fold_and_by_the_edit_gets_the_same_curves`（cross-check）。断言原文：親@1 的新键没有取右邻（親@20）… / 插入的记录没有落在「同一轨按帧号的邻居」之间… / 折叠插入的曲线不是右邻（左腕@20）… | `Ran 15 tests … OK` |
| R2 | 唯一实现里的默认曲线换成 `(21,20,107,107)` | `FAILED (failures=2)`：★ **两个调用点各红一条** ★ `test_a_link_bone_with_no_source_keys_uses_the_default_curve`（折叠）+ `test_a_key_inserted_into_a_track_with_no_keys_uses_the_default_curve`（编辑）。断言原文：回転付与子@0 的默认曲线不对… / 没有邻居的新键没有取默认曲线… | `Ran 2 tests … OK` |
| R3 | **一个**调用点（collapse）绕开唯一实现、自己再算一遍 | `FAILED (failures=2)`：`collapse_operator.cpp 调用 inserted_key_curves() 的次数是 0（应当正好 1 次）` + `'source->curve[channel]' unexpectedly found` ⇒ census 抓住"另一边还在自己算" | `Ran 4 tests … OK` |

★ R1/R2 证明**规则有牙、两个调用点都吃这一份**；R3 证明 **census 能把"绕开唯一实现"抓出来**
（这一条就是 ADR-0010 的警报：如果只有一边红、另一边照样绿，说明规则又分成两份了）。

## 4. 搬迁不许改行为（与票 32 的 D1 同一把尺子）

`bash build/t35verify/run_fold_evidence.sh before|after`（`build/logs/t35-before.log` / `t35-after2.log`），
比较**按字节**（Python 读 `rb` + sha256；git-bash 的 `diff <(sed …)` 在这台机器上会伪造"全文都不同"，见 test-disciplines）：

    那份第三方动作见证.collapse.vmd     before=（数字按政策移除） after=（数字按政策移除）  IDENTICAL  sha=（摘要值按政策移除）
    arm.collapse.vmd     before=（体积数字按政策移除） after=（体积数字按政策移除）  IDENTICAL  sha=（摘要值按政策移除）
    arm.collapse.log     before=273489 after=273489  IDENTICAL  （整份日志：基线行 / 自检两条 / output 行都在里面）
    leg.collapse.log     before=4869  after=4869    IDENTICAL  （拒绝文本逐字节相同）
    那份第三方动作见证.collapse.log     before=（数字按政策移除）  after=（数字按政策移除）    IDENTICAL
    leg 产物：不存在（拒绝不留产物）

    [INFO] collapse.baseline: re_encoded=（体积数字按政策移除） bytes source=（体积数字按政策移除） bytes identical=true (the untouched frames are the source file's own bytes -- verified, not assumed)
    [INFO] collapse.selfcheck: frames=（数量按政策移除） samples=（数量按政策移除） max_position_error=（数字按政策移除） max_rotation_error=（数字按政策移除）
    [INFO] collapse.output: ... bytes=（体积数字按政策移除） (source=（体积数字按政策移除） bytes, difference=+（体积数字按政策移除）) bone_keys=（数量按政策移除） morph_keys=（数量按政策移除） camera_keys=0 ik_frames=0 pmx_ik_fold=on

（`arm.collapse.log` 整份逐字节相同 ⇒ 折叠的**判据与日志一字未动**，符合边界里「只许把那条规则改成调用」那一条。）

## 5. 新增的判据（两边各自的牙口）

* **折叠这一侧**（`tests/test_10_whole_motion_fold.py::InsertedLinkKeyCurvesTest`，样机 `append-chain`）：整段接管 → 塌陷，
  然后**独立解析产物**、按规则自己算 64 字节块：
  * 親（源键在帧 0 与 20，两条曲线**不同**）的 19 条新键（帧 1..19）**全部**等于**右邻 親@20** 的曲线；
  * 回転付与子（源里一条键都没有）的 21 条新键（帧 0..20）**全部**是**默认**曲线块；
  * 判据非空自检：親@0 ≠ 親@20 ≠ 默认；本文件的规范块布局另钉在票 25 的黄金 4x16 滑窗上。
* **编辑这一侧**（`tests/test_32_motion_edit.py::FixtureRecordScriptTest`，样机 `single-leg-ik`）：
  * 往**一条源键都没有的轨**（左足）插 @15 ⇒ 整份产物 = 源字节 + 一条**默认曲线**的记录（逐字节比对）；
  * **没有右邻**时取左邻：手工样机给 左つま先 补一条帧 40 的记录（max_frame 变 40）⇒ 往 左足ＩＫ@35 插键，
    新键取**左邻 左足ＩＫ@30** 的曲线（不是默认），槽位落在帧 30 那条之后、左つま先@40 那条之前。
* **一份实现本身**（`tests/test_35_inserted_curve_rule.py`）：
  * census：两个调用点各**恰好一次** `inserted_key_curves()`；两处都没有旧的内联代码
    （`source->curve[channel]` / `io::VmdBezier{}` / `source->ix` / `key.ix = `）；
    默认曲线字面量在 `src/eval/` 的这 5 份文件里**只出现在 `vmd_draft.h`**，且规则仍然 `return kDefaultInsertedKeyCurves;`。
  * **两个调用点对同一个键写出同一组曲线**（真资产）：折叠臂链（`fk_to_ik → ik_takeover --frames all → collapse`）
    与 `motion_set_key --bone 左腕 --frame 10`，两条产物里 左腕@10 那条记录的 64 字节块**逐字节相同**，
    且都等于从源文件独立推出来的右邻 左腕@20 的曲线（`14140000141414006b6b6b446b6b6b7f…`）。
    判据非空自检：左腕@0 ≠ 左腕@20 ≠ 默认。

## 6. 顺手查过的一处（**不是**第三份实现）

`src/bake/bake_operator.cpp` 里也有 `curve[channel] = io::VmdBezier{}` 与 `key.curve[channel] = source.curve[channel]`，
但那是**另一条规则**：`derive_dense_curves` 从**烘焙出来的实际轨迹**推曲线（逐帧稠密的骨用推导出来的曲线，
不是"继承邻居"），`fill_bone_key` 只是把已经算好的 `BakedKey::curve` 抄进 `io::VmdBoneKey`。
⇒ 它不在本票的规则里（本票只收「往草稿里插一条键时曲线从哪来」这一条）；`src/bake/**` 也在边界之外，没碰。

## 7. 全量

命令（带 Qt，与基线同一条）：

    MMDM_QT_ROOT=D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64 cmd //c "tools\test.bat"

    Ran 944 tests in 286.739s
    OK
    [SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
    [SKIP-CENSUS]   0 条：本机所有用例都真的跑了
    [OK] 944 个用例全部通过

* 基线（本树起点 master a0ddcd5）**934** ⇒ 现在 **944**（票 35 新增 **10**：test_10 +3 / test_32 +2 / test_35 +5），
  只涨不降 ✓；skip **0 条**（不许涨）✓。
* 票面点名的那几批全绿：test_10（整段折叠 + 本票的曲线判据）、test_23、test_25、test_31、test_32_motion_edit（现在 24 条）。
* 完整日志：build/logs/10-full-tests.log。

## 8. 没做 / 没证 / 交出去的

* **没做**（按边界）：`src/gui/**`（票 34）、`src/operators/**`、`src/io/**`、`src/cli/**`、`src/core/**`、`src/bake/**`、
  `cmake/**`、`tools/**`、`tests/run_all.py`、`tests/ground_truth.py`、别人的票面与用例，一律没碰。
* **没证**：① 这条规则**没有 MMD 真值**（MMD 自己插键时写什么曲线，我们没有可对照的采集）；本票证的只是
  「**只有一份实现** + 两个调用点行为一致 + 折叠的字节一个都没变」；
  ② 三个新用例判的是**我方**的规则与产物；「右邻优先」这条规则本身是否正确，仍是 `eval/motion_sampler.h` 的
  「插值曲线归属」那条论证（票 18）撑着的，本票没有再加真值；
  ③ census 是**源码级**的（按文本断言），它能抓住"把旧代码抄回来"，抓不住"换个写法再实现一遍"
  （例如不写 `io::VmdBezier{}` 而用别的构造）—— 那一层要靠 review。
* **交出去**：无（票 32 登记的那条残余重复，本票已收）。


## 票 56c：值的类别化 + 判据重跑（本轮，追加）

★ 本票面里那份**被移除的第三方见证**的读数（体量 / 样本数 / 结构统计 / 它的摘要）已按同一口径换成
**类别占位符**（`（体积数字按政策移除）` / `（数量按政策移除）` / `（摘要值按政策移除）` / `（数字按政策移除）`），
**结论与关系一个字没改**。被移除的见证不在树里，所以本节原引的原始输出里那些数字**不可再生**。

★ 证据没有消失：同一条判据改在**库内**样机上复跑，下面贴的是**本轮的新原始输出**（类别版）★

`test_10_whole_motion_fold` 本机复跑：`Ran 28 tests` / `OK` / `[SKIP-CENSUS] 0 条`
（"搬迁不改行为"的判据一个字没改：现在比的是**库内**样机上的产物体积与日志逐字节相同）。
