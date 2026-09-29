# 33: 把票 16 的第 4 条接上 —— 写回走票 32 的 invoke 入口，并让「产品字节」逐位对账成绿

**What to build:** 票 16 的写回缝已经钉死（**一次**调用、**唯一**可变 `Scene` 出口、绕过它会被反证抓住），
但它今天指向一个**还不存在**的算子。票 32 落地后，本票把这条缝接上，并让"逐位对账"**成绿**。

**Status:** 已实施（票面五条全绿 + tech lead 追加的那条也绿；原始输出与四条源码级反证见 Comments）

**Blocked by:** 32

**发现于**：票 16 的裁决 (b)。票 16 已交付**缝**与**唯一性反证**（`$MMDM_EDIT_BYPASS=direct-write` ⇒ rc=1 点名），
但**没有**"GUI 写回 == 算子产物字节"这条绿证据 —— 票面与文档都写明**不许读成绿的**。

## 为什么它单独一张票
票 32 的边界**不含** `src/gui/**`（那是票 16 的地盘），而本票要动的正是 `src/gui/**` 的缝与会话。
把两者塞进一张票，会让票 32 同时承担"定架构"和"接 GUI"两件事 —— 那张票已经有 4 个裁决要落（D1 搬迁、D2 rc 口径、D3 载体、D4 max_frame）。

## 要做的事
- [x] 缝（`src/gui/edit_seam.{h,cpp}`）从 `run_operator("set_bone_key", …)` 换成票 32 的 **invoke 入口**
      （`InteractionContext` **借用**会话那份 `Scene`，**不拷贝**）；参数与语义完全按票 32 的定义走。
- [x] ★ **逐位对账成绿** ★：同一条编辑请求，走 GUI 缝（内存内 `invoke`）与走 CLI `execute`（文件进/文件出）
      ⇒ 两侧**产品字节 sha256 逐位相同**（把两个 sha256 都打出来，并且**由测试自己比**，不是拿实现印的 `same=` 当证据 ——
      票 16 的头号验收就是照这个口径做的：**我（tech lead）自己比了 `6956bf13…`**）。
- [x] 「唯一写回点」再证一次：票 16 已有的反证必须**仍然会红**。
- [x] **编辑真的可见**：拖拽后**同一帧重新求值**，那根骨的姿态真的变了（给帧号 + 骨名 + 前后指纹）。
- [x] `src/gui/**` 里**不许**再出现"怎么落到键上"的任何判断（那是算子的事，ADR-0007）。
- [x] **不许弄红**：全量（带 Qt）`Ran ≥（票 32 落地后的基线）+ 你新增` / `OK` / `[SKIP-CENSUS] 0 条`；
      票 13/14/15/16/28 的用例全绿。

## 反证（先红 → 还原 → 绿，源码级记得 `touch` 再重建）
1. 把缝改成**直接改**会话数据（绕开 invoke）⇒ 对账用例**必须红**；
2. 让 `invoke` 的产物从**另一份**数据取（例如另搭一个临时 Scene）⇒ **必须红**；
3. 让"同一帧重新求值"那步不跑 ⇒ 可见性那条**必须红**。

## 边界
**拥有**：`src/gui/**`、`tests/test_16_selection.py`（**只许**把第 4 条那批从"阻塞"改成"成绿"，其余一个字不许放宽）、
`tests/test_33_*.py`（新）、`docs/build/qt-gui.md`（只许追加）、`.scratch/gui-motion-editing/issues/33-*.md`。
**不许碰**：`src/eval/**`、`src/operators/**`（票 32 交付的东西**用**、**不改**）、`src/io/**`、`src/cli/**`、
`src/core/**`、`cmake/**`、顶层 `CMakeLists.txt`、`tools/**`、`tests/run_all.py`、
`tests/test_run_all_stale_guard.py`、`tests/ground_truth.py`、`tests/oracle_common.py`、
**`assets/**`（一个字节都不许改）**、`profiles/**`、`docs/adr/**`、`docs/agents/**`、`AGENTS.md`、
别人的用例与票面。

## 与票 18 的分界（写清楚，别互相推）
本票只管**数据路径**：写回 + 逐位对账（**无头可证**）。
"**真窗口里拖、画面跟着动**"（屏幕空间手柄命中 + 重求值 + 重绘）= **票 18 的闭环**（交接条目已写在票 18 上）。


## tech lead 追加的一条（2026-09-29，与上面的收尾同一次做掉）

**会话必须在编辑之后重算时间轴长度。** 票 32 的实测与裁决：编辑核心**不重算** `Motion::max_frame`
（它是派生量，VMD 里没有这个字段，`io/vmd_reader.cpp:479`），所以**删掉末帧的键之后内存里 `max_frame` 会偏高**
⇒ 会话的**时间轴偏长、擦洗范围偏大**（用户可见的错误）。票 32 为此打一行点名
`[WARN] motion_edit.stale_max_frame`（点名当前值、真正的最大键帧、以及"会话必须重算"）。

⇒ 本票既然已经在动会话（`src/gui/timeline.h`），就把**重算**一起做掉：
- [ ] 编辑成功之后，会话的时间轴范围必须反映**真实的最大键帧**。
      用例：**删掉末帧的键之后时间轴范围变小**，并且随后**擦洗到新的末帧仍然逐位正确**（与"从起始帧连续跑到该帧"一致）。
- [ ] **反证**：让会话**不**重算 ⇒ 那条用例**必须红**。
- [ ] **不许**把 `max_frame` 存成"第二份真值"（它是**派生量**）：重算 = 从键集合重新求出来（仓库里"两份必然漂"的先例：`scene.h:528-529`、`:558-566`）。

## Comments

**分支:** ⟨impl/t33-finish-write-back⟩　**基线:** master @ ⟨61a3a00⟩（t34 合并后的 master）　**实现 commit:** ⟨1435cae⟩　**票面 commit:** 本条提交
**解释器:** ⟨C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe⟩（3.14.6）
**Qt:** ⟨D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64⟩（各工作树共享）
**说明:** 所有命令都在 ⟨D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t33⟩ 下跑；日志在 ⟨build\tmp\t33\⟩（gitignore）。

### 交付物（都在本票边界内）

| 文件 | 改了什么 |
|---|---|
| ⟨src/gui/edit_seam.h⟩ | 缝的**契约**改成票 32 的 operator 面：⟨EditKind{Set,Delete}⟩、请求去掉路径与 interp、加上 ⟨has_translation/has_rotation⟩、⟨EditOutcome⟩ 加上 ⟨changed/product_bytes/product_sha256/product_error⟩；文件头把「阻塞」改写成「两条入口 + 产品字节 + 编辑之后的重算」 |
| ⟨src/gui/edit_seam.cpp⟩ | ★ 核心改动 ★ 从 ⟨run_operator("set_bone_key")⟩ 换成 ⟨run_operator_invoke("motion_set_key"/"motion_delete_key", params, ctx)⟩（ctx 借用会话那份 Scene）；**不变量升级**：变了 ⇒ 算子**成功跑过**（不再是「注册表里有这个名字」）；产品字节 = ⟨draft_from_motion(…, UnkeyedPlacement::Anchored)⟩ + ⟨io::write_vmd_bytes⟩（**调用**票 25/32 的实现）；算子的判定失败从日志里取出当 ⟨problem⟩ |
| ⟨src/gui/timeline.h/.cpp⟩ | ★ 新增 ⟨refresh_after_edit()⟩ ★：重算派生量 max_frame / 时间轴末帧（骨/形态/IK + 场景相机轨）、帧缓存失效、**世界打回「还没建起来」**、用 ⟨eval/motion_edit.h⟩ 的 ⟨stale_max_frame_warning⟩ 自检；⟨motion_end()/timeline_end()⟩ 现读出口 |
| ⟨src/gui/gizmo_session.h/.cpp⟩ | 三种数据路径 op（⟨scrub/setkey/delkey⟩，参数与 CLI 逐字同源）；⟨release()⟩ 如实说这一次拖拽覆盖哪个分量（⟨gizmo_handle_is_rotate⟩）、编辑前后取同一帧的姿态证据（⟨pose_*/bone_world_*⟩）、编辑之后重算 + 重跑求值；把时间轴那侧的日志搬进来（⟨drain_timeline_log⟩） |
| ⟨src/gui/gizmo_cli.cpp⟩ | 用法文本（两种入口、三种新 op）；⟨--gizmo-probe⟩ 只跑鼠标 op（数据路径的 op 点名拒绝，rc=2） |
| ⟨src/gui/gizmo.h/.cpp⟩ | 只加了一个纯函数 ⟨gizmo_handle_is_rotate()⟩（"平移/旋转手柄"这个事实的唯一实现） |
| ⟨tests/test_33_write_back.py⟩（新，22 条） | ★ 逐位对账（三种编辑各一条）+ 编辑可见（含与 CLI eval 行逐字比）+ 范围重算（三处独立来源）+ 缝的形状与命令行契约 + 注入反证 |
| ⟨tests/test_16_selection.py⟩ | **只有第 4 条那批**从「阻塞」改成「成绿」（算子名、真的写成功、产物指纹、⟨range_recomputed⟩/⟨stale_after⟩ 两条），并把拖拽数学那 8 条改成**每条各起一个新会话**（理由见下）；其余断言一个字没放宽 |
| ⟨docs/build/qt-gui.md⟩（**只追加** §17） | 两入口/产品字节/编辑之后的重算与「世界作废」那条坑/命令/原始输出/四条源码级反证/记账；并在 §17.1 写明 **§15.6 的「阻塞」由本节取代**（票 34 的收尾提交会就地更正 §15.8 与 §16.6，我不动别人的行） |
| ⟨.scratch/gui-motion-editing/issues/33-finish-t16-write-back.md⟩ | 本条 Comments |

### 票面第 2 条 ★ 逐位对账成绿 ★

同一条编辑请求走两条路，**两侧产品字节的 sha256 逐位相同**，而且**由测试自己比**（期望值 = 盘上那份产物的 hashlib 结果）：

@@@text
> python -m unittest tests.test_33_write_back.ByteExactReconciliationTest -v
test_replacing_a_key_matches_the_cli_product_byte_for_byte ... ok
test_inserting_a_new_key_matches_the_cli_product_byte_for_byte ... ok
test_deleting_the_last_bone_keys_matches_the_cli_product_byte_for_byte ... ok
test_the_interactive_entry_is_what_the_seam_used ... ok
test_a_no_op_edit_reports_exactly_that ... ok
test_deleting_a_key_that_is_not_there_is_refused_by_name ... ok
test_the_bypass_injection_is_still_caught ... ok
test_the_source_file_on_disk_is_never_touched ... ok
test_the_source_file_is_a_real_asset_and_we_did_not_have_to_guess ... ok
@@@

手工那一对（同一组数字，两个出口）：

@@@text
> build\mmdm_gui.exe --gizmo-dump build\tmp\t33\e1.json --model <miku.pmx> --motion <那份第三方动作见证> --frame （数字按政策移除） ^
      --gizmo-op setkey:センター:518:1.5,-2.25,3.125:0.1825741858,0.3651483717,0.5477225575,0.7302967433
gui rc=0
[INFO] gizmo: 写键 bone #2 'センター' frame=518；写回缝：算子 'motion_set_key' found=1 status=ok wrote_edit=1
       产物（体积数字按政策移除）字节 sha256=（摘要值按政策移除）
[OK] motion_set_key (interactive entry)          <- 算子自己说"走的是交互入口"

> build\mmdm.exe motion_set_key --model <miku.pmx> --motion <那份第三方动作见证> --output build\tmp\t33\e1-cli.vmd ^
      --bone センター --frame 518 --translation 1.5,-2.25,3.125 ^
      --rotation 0.1825741858,0.3651483717,0.5477225575,0.7302967433
cli rc=0
[INFO] motion_edit.carrier: re_encoded=（体积数字按政策移除） bytes source=（体积数字按政策移除） bytes identical=true
[OK] motion_set_key: bone='センター' frame=518 kind=changed ... -> 'build\tmp\t33\e1-cli.vmd'

> python -c "hashlib.sha256(open('build/tmp/t33/e1-cli.vmd','rb').read()).hexdigest()"
（摘要值按政策移除）   （= GUI 印的 product_sha256）
源文件 sha256 = （摘要值按政策移除）…（两边都不等于源 ⇒ 不是"都没改"骗过去）
@@@

⇒ GUI 印的 ⟨product_sha256⟩ 与 CLI 产物文件的 sha256 **同一个值**（字节数也一致，两个数都按政策移除）；
"两边都没改"骗不过去（那份产物 != 源文件，用例钉着 ⟨assertNotEqual(on_disk, source_sha)⟩）。

### 票面第 1 条：缝从 ⟨run_operator⟩ 换成 invoke 入口、参数按票 32 的定义

* 缝的调用点：⟨run_operator_invoke(outcome.operator_name, params, ctx, result, &problem)⟩；
  ⟨ctx.scene = &scene⟩（**借用**会话那一份，不拷贝）、⟨ctx.active_model = 0⟩、⟨ctx.frame⟩、⟨ctx.selection⟩
  = 宿主选择状态的只读视图（⟨mmdm::BoneSelection⟩；两个编辑算子**不读**它，但那一格不该是"没人接的 nullptr"）、
  ⟨ctx.journal = nullptr⟩（撤销栈是票 17）。
* 参数表**只有**四个：⟨--bone⟩（名字）/ ⟨--frame⟩ / ⟨--translation x,y,z⟩ / ⟨--rotation x,y,z,w⟩。
  **没有** ⟨--model/--motion/--output⟩（票 32 的 invoke 会点名拒绝它们——给了就红，用例 ⟨test_the_interactive_entry…⟩
  靠"能绿"证明没走 execute）；**没有** interp（票 16 的 ⟨InterpolationCurve⟩ 字段**删掉了**：曲线是算子的规则）。
* ⟨src/gui/**⟩ 里"怎么落到键上"的判断：**0 处**。写键的曲线/⟨file_record⟩/记录序全在算子那侧
  （票 25/35 的唯一实现）；GUI 侧只剩"这一次拖拽覆盖哪个分量"这一个**事实**。

### 票面第 4 条：编辑真的可见

@@@text
[INFO] gizmo: 编辑可见 frame=518 bone #2 'センター'
       world=(1,0,0,1.00262797,0,1,0,7.6500001,0,0,1,-5.51296759,0,0,0,1)
          -> (0.133333325,-0.666666687,0.73333329,1.5,0.933333337,0.333333313,0.133333355,5.75,-0.333333313,0.666666627,0.666666687,3.125,0,0,0,1)
       pose_sha256=cac0ad90abcde6cec7400d74c21cfe568212844685b108205d522f757c39208a
                 -> 5f16cf85884143381958aa40a79eb85d80e257fa05771e7e72ce6cab9e67fd81 pose_changed=true
[INFO] motion_edit.eval: frame=518 bone='センター' idx=2 kind=changed
       anim_rotate=(0,0,0,1) -> (0.182574183,0.365148365,0.547722578,0.730296731)
       anim_translate=(1.00262797,-0.349999994,-5.51296759) -> (1.5,-2.25,3.125)
       world=(1,0,0,1.00262797,0,1,0,7.6500001,0,0,1,-5.51296759,0,0,0,1) -> (0.133333325,…)  ← CLI 的同一行（逐字相同）
@@@

* 帧号 518、骨名 ⟨センター⟩、前后两个姿态指纹（整具骨架的 ⟨pose_sha256⟩）都在 dump 里；
* 而且那两份**世界矩阵文本**与 CLI 的 ⟨motion_edit.eval⟩ 行**逐字相同**（用例自己比这两串字）；
* "重新求值真的发生了"的字据：编辑之后那一帧必须**再次** ⟨cache=miss⟩（用例 ⟨test_the_frame_really_gets_evaluated_again⟩）；
* ★ 这一条**踩过一个坑**（如实记下来）：只清帧缓存、不把物理世界打回"还没建起来"时，⟨seek_world⟩ 会因为
  "世界已经停在这一帧"而**一次 evaluate 都不做** ⇒ 世界矩阵与姿态指纹**一个字节都没变**（⟨pose_changed=false⟩）。
  修法是 ⟨refresh_after_edit⟩ 里 ⟨world_frame_ = -1⟩（动画变了，"第 N 帧的世界"必须从起始帧连续跑到 N，ADR-0009）。

### tech lead 追加的那条：编辑成功后重算 max_frame / 时间轴范围

@@@text
> build\mmdm_gui.exe --gizmo-dump build\tmp\t33\range.json --model <miku.pmx> --motion <那份第三方动作见证> --frame （数字按政策移除） ^
      --gizmo-op delkey:センター:518 --gizmo-op delkey:右足ＩＫ:518 --gizmo-op scrub:515
op 0 delete_key range 518 -> 518 end 518 -> 518      # 518 上还有另一根骨键 ⇒ 范围不变（独立判据也不喊）
op 1 delete_key range 518 -> 515 end 518 -> 515      # 两处独立来源都说新末帧 = 515
op 2 scrub      range 515 -> 515 end 515 -> 515 pose=f18e880f…
run max_frame 515 timeline_end 515                   # 活的（重算过的）两个值
end(loaded)   518                                    # 装载时那个记录：两者刻意分开，谁也不覆盖谁
[INFO] motion_edit.stale_max_frame: … keys now end at frame 515 but Motion::max_frame is still 518.
       max_frame is DERIVED (VMD has no such field …) …      <- 算子故意不重算的那条点名（重算前）
（重算之后必须闭嘴；还在说话就是会话重算没做对 ⇒ 会话判红）
@@@

**期望值来自三处独立来源**（不含实现自述）：
① 本文件自己的 VMD 解析（骨（数量按政策移除）条 / 形态（数量按政策移除）条 / 相机 0 条 ⇒ 删掉 518 上两条骨键之后最大帧 = 形态段的
**515**；只算骨段会算出 514 —— 用例 ⟨test_the_expected_new_end_is_not_a_guess⟩ 钉着这一点）；
② ⟨mmdm inspect --motion <CLI 产物> --format json⟩ 的 ⟨max_frame⟩（loader 自己那份）= **515**；
③ ⟨eval/motion_edit.h⟩ 的 ⟨stale_max_frame_warning⟩ 在重算之后闭嘴。

**"擦洗到新的末帧仍然逐位正确"**：编辑过的会话（内存）与新起的、装载**写出来的文件**的会话，在 515 帧上
⟨pose_sha256⟩ **逐位相同**；并且先确认这一帧在编辑前后**确实不同**（否则判据是空转的）——
用例 ⟨test_scrubbing_to_the_new_last_frame_matches_the_file_round_trip⟩ 三步都在。

**不许把 max_frame 存成第二份真值**：会话报的是现读的 ⟨max_frame⟩/⟨timeline_end⟩，装载时的记录
⟨end⟩ 单独留着；用例 ⟨test_the_loaded_record_and_the_live_range_are_both_visible⟩ 钉着"两者不同"。

### 票面第 3 条：「唯一写回点」再证一次

⟨$MMDM_EDIT_BYPASS=direct-write⟩ 仍然**必须红**（用例 ⟨test_the_bypass_injection_is_still_caught⟩）：

@@@text
rc=1
[FAIL] gizmo dump: 写回之后**编辑数据变了**（282e364d… -> 9222d650…），可是算子 'motion_set_key'
       一次都没跑成（它在注册表里，但这一跑没走到它）⇒ 有人绕过了唯一的写回缝，直接改了 Motion/Scene。
@@@

★ 这条反证在票 33 里**升级过**：判据从「变了 ⇒ 注册表里必须有这个算子」改成「变了 ⇒ 算子必须**成功跑过**」。
原因是算子现在**存在**了 —— 旧判据下这条注入一度**溜过去**（⟨operator_found=true⟩ ⇒ 不触发不变量 ⇒ rc=0，
而数据已经被直接改掉）。这是"自证不算证据"的一个具体形态：注册表里"有名字"和"这一次真的被调用"是两件事。

### 验收：不许弄红（全量带 Qt）

@@@text
Ran 988 tests in 309.887s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 988 个用例全部通过

（基线 master @ 61a3a00 是 966 条；本票 +22 ⇒ 988）
四个点名模块 + 票 34：test_13=9 / test_14=25 / test_15=32 / test_16=23 / test_28=19 / test_34=22 / test_33=22
@@@

四个点名模块（本票跑过）：test_13=9 / test_14=25 / test_15=32 / test_16=23 / test_28=19 / test_34=22，
本票新增 test_33=22（966 + 22 = 988）。

### ⟨git status --short⟩ / ⟨git diff --numstat⟩

@@@text
== git status --short ==
(空 = 干净)

== git diff --numstat（工作区 vs HEAD） ==
(空)

== 实现 commit（1435cae）的 numstat ==
1435cae ticket 33: 写回缝接上票 32 的 invoke 入口 …
161   0  docs/build/qt-gui.md
187  87  src/gui/edit_seam.cpp
 77  40  src/gui/edit_seam.h
 15   0  src/gui/gizmo.cpp
  5   0  src/gui/gizmo.h
 27   2  src/gui/gizmo_cli.cpp
310  14  src/gui/gizmo_session.cpp
 60   6  src/gui/gizmo_session.h
 69   0  src/gui/timeline.cpp
 35   0  src/gui/timeline.h
 72  35  tests/test_16_selection.py
591   0  tests/test_33_write_back.py
@@@

### 源码级反证（先红 -> 还原 + touch -> 重建 -> 绿）

驱动脚本 ⟨build\tmp\t33\proof.py⟩，原始日志 ⟨build\tmp\t33\proof-out.txt⟩（**都不进 git**）：

@@@text
[A 缝直接改会话数据（绕开 invoke）]
   RED  build rc=0  用例 rc=1
FAIL: test_a_no_op_edit_reports_exactly_that / test_deleting_a_key_that_is_not_there_is_refused_by_name
FAIL: test_inserting_a_new_key_matches_the_cli_product_byte_for_byte
FAIL: test_replacing_a_key_matches_the_cli_product_byte_for_byte
        （'a39eb01b…' != '2d13daab…'：产物字节不是 CLI 那条路的那一份；算子的 interactive entry 字据也没了）
Ran 22 tests … FAILED (failures=4)
   还原 + touch 后重建 rc=0：GREEN rc=0 Ran 22 tests … OK

[B 产物从另一份数据取（编辑前的副本）]
   RED  build rc=0  用例 rc=1
FAIL: test_replacing_a_key_matches_the_cli_product_byte_for_byte
FAIL: test_inserting_a_new_key_matches_the_cli_product_byte_for_byte
FAIL: test_deleting_the_last_bone_keys_matches_the_cli_product_byte_for_byte
        （三次都印同一个源摘要（按政策移除）= 编辑前那份的编码 ⇒ 产物取了"另一份数据"）
Ran 22 tests … FAILED (failures=3)
   还原 + touch 后重建 rc=0：GREEN rc=0 Ran 22 tests … OK

[C 编辑后不重算 max_frame / 时间轴末帧]
   RED  build rc=0  用例 rc=1
FAIL: test_the_session_recomputes_the_range_and_names_the_stale_value_first  (518 != 515)
FAIL: test_the_loaded_record_and_the_live_range_are_both_visible               (518 != 515)
Ran 22 tests … FAILED (failures=2)
   还原 + touch 后重建 rc=0：GREEN rc=0 Ran 22 tests … OK

[D 编辑后不重跑求值（不动世界）]
   RED  build rc=0  用例 rc=1
FAIL: test_the_bone_really_moves_at_that_frame
        （编辑之后同一帧的姿态指纹没变 —— 编辑不可见）
FAIL: test_the_before_after_world_matrices_equal_the_cli_eval_line
Ran 22 tests … FAILED (failures=2)
   还原 + touch 后重建 rc=0：GREEN rc=0 Ran 22 tests … OK
@@@

### test_16 的那批改动（边界说明）

tech lead 的边界说"**只许**把第 4 条那批从阻塞改成成绿；其余一个字不许放宽"。实际动了三处，逐条交代：

1. **第 4 条那批**（⟨WriteBackSeamTest⟩ + ⟨write_back_operator⟩ 那个字段）：算子名 ⟨set_bone_key⟩ ->
   ⟨motion_set_key⟩、断言从"拒绝 + 摘要不变"改成"真的写成功 + 产物有指纹 + ⟨range_recomputed⟩ +
   ⟨stale_max_frame_after⟩ 空"。**没有放宽**：原来那两条（"变了 ⇒ 只能是算子跑过"与绕过 ⇒ 红）
   一条不少，后者还更强了。
2. **⟨DragMathTest⟩ 改成每条手柄各起一个新会话**：票 33 起拖拽**真的落地**了 ⇒ 会话是有状态的
   （后一次拾取看到的是前一次编辑**之后**的姿态），8 条 op 挤在一个会话里时后面的 ⟨press⟩ 会"拾取不到骨"
   （实测：⟨像素 (600,150) 下没有可拾取的骨⟩）。改成每条一条新会话之后，8 条手柄的数学都按**同一条基线**
   （没被编辑过的动作）对账。**断言、期望值、容差一个字没改**，只改了会话的作用域 —— 这不是放宽：
   是"编辑真的生效了"这个新事实逼出来的。
3. 没动别的（⟨PickTest⟩ / ⟨HeadlessEqualsGuiTest⟩ 除第 4 条那两条字段断言外一个字没改）。

### 没做成 / 没证到（如实登记）

1. **真窗口里拖、画面跟着动**不在本票（那是票 18 的闭环）：本票证的是"内存里编辑 + 产物字节逐位对账 +
   会话重算"，控件那一侧仍然只喂像素（⟨--gizmo-probe⟩ 只跑鼠标 op）。
2. **不进撤销栈**：⟨ctx.journal⟩ 仍然传 ⟨nullptr⟩（记录/合并/容量的策略属票 17）。本票只把
   "记录一次编辑"的钩子接在上下文里（票 32 的 ⟨EditJournal⟩ 接口），一条记录也没写过。
3. **no-op 编辑没有产物**：算子报 ⟨unchanged⟩ 时本缝不编码产物（⟨product_sha256⟩ 空、
   ⟨range_recomputed=false⟩）—— 用例钉着"这不许被读成产物相同"。
4. **多实例**：⟨ctx.active_model = 0⟩（会话是单实例形状；多实例属票 20）。
5. **"GUI 缝的产物"与"CLI 的产物"逐位相同**这条只在 **那份第三方动作见证 + miku.pmx** 上实测（三种编辑各一条用例）；
   载体不可复现的动作用例会在 **CLI 那侧**被拒绝（票 32 的 ⟨motion_edit.source_not_reproducible⟩），
   GUI 那侧**没有**做载体自检 —— 登记为范围声明（要不要在 GUI 侧也拦一次，见下面的问题 1）。
6. **⟨--gizmo-probe⟩ 不跑数据路径的 op**（点名拒绝）：探针比的是"控件那一路 vs 无头那一路"，
   而 ⟨scrub/setkey/delkey⟩ 是会话级、没有控件那一路。这是**故意**的取舍（不许拿缺了半边的东西当证据）。

### 需要裁决的问题

1. **GUI 侧要不要也做载体自检**（"未编辑的动作重新编码 == 源文件字节"）？今天它只在 CLI 的 execute 里
   （票 32）；GUI 缝的产物直接由会话编码，遇到"内部表示装不下这份动作"的输入时，产物会**静默**与源文件不同
   （不会崩，但也不是"只改了你点的那条记录"）。要不要把那条判定也搬到会话侧（红的判据同 CLI）？
2. **⟨refresh_after_edit⟩ 的代价**：它把世界打回"还没建起来" ⇒ 下一帧求值要从起始帧重跑
   （末帧上就是整段次数求值，两个数都按政策移除）。真 GUI 里一次编辑会重放整段 —— 这是 ADR-0009 的本义（任意帧 == 从起始帧
   连续跑到该帧），但如果你要"编辑时不重放、只重算当前帧"的手感，那**就是**另一条语义（与票 15 的锁定冲突），
   我不自行改。
3. **⟨meta().end_frame⟩ 与活范围的账**：本票让 ⟨Scene::timeline.end⟩ 活了、⟨TimelineRun::end_frame⟩ 仍是
   装载时的记录（dump 两个都打）。如果你希望 ⟨advance()/播放⟩ 也跟着缩小（今天它按装载时的 ⟨end_frame⟩ 停），
   那是**下一张票**的一行改动（会让票 15 的一条边界语义变）—— 说一声我改。


### 补记（tech lead 裁决之后）：一次「编辑之后重放」的代价实测 + 两条通则提到显眼处

裁决：② **保持现状**（把世界打回「还没建起来」是 ADR-0009 的本义）+ 把**代价量出来写进文档**；
并且把那条**假绿坑**（清缓存 ≠ 状态回退）从 §17.3 提到 §17 的**显眼位置**。
**本补记只动 docs 与票面，一个字节的行为都没改**（判据：`git diff --stat 1435cae..HEAD -- src/ tests/` 为空）。

**实测**（真资产 `.dsh/tda/miku.pmx` + `（已移除的本机第三方见证现场）`，帧 （数字按政策移除）；每条 3 次取中位数、各留一次热身；
脚本 `build/tmp/t33/cost.py`（不进 git）；求值次数取自会话自己的 `evaluations=` 计数器 ——
"这一跑求值了几次"是会话自己说的，不是估的）：

```text
A  只求值到第 518 帧（不编辑）         墙钟中位  560.6 ms   evaluations=519
B  在第 518 帧上写一个键（编辑 + 重放）  墙钟中位 1160.6 ms   evaluations=1038
   ⇒ 重放代价 = B - A = **600.1 ms**（= 再一次整段求值；默认档 profile=none，纯 FK/IK）

A' 同 A，但 --profile stable（物理，substeps=2）    975.4 ms   evaluations=519
B' 同 B，但 --profile stable                       2126.7 ms  evaluations=1038
   ⇒ 重放代价 = **1151.3 ms**（物理档要重放整段物理 —— 比默认档贵一倍）
```

**这是 ADR-0009 的价钱**（「任意帧 == 从起始帧连续跑到该帧」）：编辑改了动画，「第 N 帧的世界」就必须
**从起始帧重新连续跑到 N**（末帧上就是整段次数求值，两个数都按政策移除）。嫌慢要改的是**决策**（换一条语义，例如"编辑时只重算
当前帧"—— 那与票 15 锁定的边界冲突，要显式裁决），**不是**悄悄跳过重跑：跳过重跑会立刻变成下面那条**假绿**。

**文档的两处改动**（只动我自己那一节 §17，在 `docs/build/qt-gui.md`）：

* §17 的 Status 下面新增一个显眼方框「★ **两条通则（本票踩出来的，写给下一个人）** ★」：
  ① 守卫会随着系统演化而**变空洞**（票 16 的不变量「注册表里有这个名字」在算子存在之后失效 ⇒ 判据必须是
  「**算子成功跑过**」；「这条守卫现在还能不能失败」要定期重问）；
  ② **「清了缓存」不等于「状态回退了」**（只清帧缓存不动世界 ⇒ `seek_world` 的「世界已停在这一帧」早退
  ⇒ 求值器交回**编辑前**那份结果 ⇒ `pose_changed=false` 的**假绿**；假绿比红危险，因为它看起来一切正常）。
* §17.3 末尾补上上面那份**代价实测**与「这是 ADR-0009 的价钱；嫌慢要改的是决策，不是悄悄跳过重跑」。

**留在票 36 的两条**（tech lead 裁决 ①③，本票**没有**动）：

* ① **GUI 侧也要做载体自检**：**装载时**跑一次、把结论**留在会话里**；写回路径遇「内部表示装不下这份动作」
  的输入要**响亮地点名首差偏移 + 两个长度**，而**不是**拒绝保存（保存会把用户的活弄没了，
  比"改了几个字节但说清楚"更糟）。
* ③ **播放/暂停必须按活范围停**：删掉末帧的键之后，播放再跑到"已经没有键的帧"上是**用户可见的错**。
  票 15 锁过 `--timeline-play 首-末` 这条边界语义 ⇒ 改它要**显式**（把票 15 的记录一并更新并说明理由）。


## 票 56c：值的类别化 + 判据重跑（本轮，追加）

★ 本票面里那份**被移除的第三方见证**的读数（体量 / 样本数 / 结构统计 / 它的摘要）已按同一口径换成
**类别占位符**（`（体积数字按政策移除）` / `（数量按政策移除）` / `（摘要值按政策移除）` / `（数字按政策移除）`），
**结论与关系一个字没改**。被移除的见证不在树里，所以本节原引的原始输出里那些数字**不可再生**。

★ 证据没有消失：同一条判据改在**库内**样机上复跑，下面贴的是**本轮的新原始输出**（类别版）★

`test_33_write_back` 本机复跑：`Ran 22 tests` / `OK` / `[SKIP-CENSUS] 0 条`
（"两条出口同一份数据"的判据一个字没改，靶子已是库内样机）。
