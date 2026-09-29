# 17: 撤销栈

**What to build:** 撤销只回退编辑数据，且无头可用。

**Blocked by:** 13

**Status:** ready-for-agent

- [ ] 撤销只记录**编辑数据**；物理状态与求值结果永不进栈
- [ ] 一次算子调用 = 一步撤销；连续拖拽合并成一步
- [ ] 不跨会话：进程结束即丢弃
- [ ] 无头可调用，并有断言：撤销后编辑数据逐位回到操作前，而求值结果由重算得到
- [ ] 反证：把求值结果塞进栈里，测试必须红（或断言栈内容里不含求值结果）


## 从票 15 折过来的一条硬要求（tech lead 记账，2026-09-29）★ 必须做 ★

票 15 有一条验收是「**擦洗不写入编辑数据，不进撤销栈**」。它交付时能证明的是：
擦洗前后**编辑数据摘要逐位不变 + 编辑记录数 0**，并且"往动作里写一个键"的注入**会被抓住**（三条拼起来）。
但「**不进撤销栈**」这半在票 15 里**不可直接证** —— 因为**撤销栈还不存在**（就是本票）。
票 15 已在票面如实登记这条局限。

**⇒ 本票必须补上那条直接判据**：撤销栈存在之后，测试里要有一条
「**擦洗（含往回擦）之后，撤销栈的深度与栈顶内容都不变**」的用例，并且它有会失败的路径
（例如让擦洗走一次 `push_undo` ⇒ 必须红）。
**不要**满足于"编辑数据摘要没变"这个间接证据：擦洗推了一条空记录、或者把游标动了，摘要照样不变。


## tech lead 裁决（2026-09-29，设计轮之后）★ 恢复路径与载荷形状 ★

设计轮实测（原始材料 `.dsh/wt/t17/build/t17exp/SUMMARY.md`）推翻了两个想当然：
* **E1**：撤销"删键"用**逆算子**（链式）**不是逐位**（`センター`@10：源扁平记录数按政策移除 vs 撤销后 3，首差 byte 位按政策移除；`操作中心`@0：扁平记录数与首差 byte 位按政策移除）⇒ 槽位/顺序给不出来；
* **E2**：撤销"插键"用 `motion_delete_key` **文件字节逐位回到源**，但**空轨留在** `bone_tracks` 里 ⇒ `edit_before` 摘要**回不来**（`47b0dbfd… ≠ 826ccd21…`）；**控制组**（轨已存在）同判据相等 ⇒ 判据有分辨力。

**裁决**：
1. **恢复路径 = 一个新算子动词**（只走 invoke），语义是「**把编辑数据原样恢复**」而**不是**"再推一次逆变换" —— 载荷要带够：整条 `BoneKeyframe`（含 `file_record`/`raw_name_field`/`raw_interpolation`/`ix,iy,iz,irotation`/`physics_simulation_enabled`）**以及"这条轨建没建"这一位**。
   **不许**为了撤销放宽「**变了 ⇒ 算子跑过**」这条守卫 —— 它在票 33 抓出过绕开缝的直接写，且票 40 已要求把它扩到图。
2. **载荷现在就做成可扩展**（tagged/变体 + 事务 = **异构 delta 列表**，ADR-0011 补记已要求"一次抓取 = 键 + 图一个事务"）⇒ **17 的实现不再被 40 阻塞**（图那一半等 40 的 delta 形状）。
3. **撤销必须走同一条 `refresh_after_edit()`**（含 `world_frame_=-1`）⇒ ADR-0009 的「任意帧 == 从起始帧连续跑到该帧」在撤销后仍成立（物理档重建，不还原旧物理历史）。**会失败的路**（只恢复键、不作废世界 ⇒ 交回撤销前姿态）要实测。
4. **擦洗判据**：四段（先让栈非空 → 断言 depth / cursor / 栈顶序列化字节 / `record_calls`），三条失败路（`push_undo` / 推 `changed=false` 记录 / 只动游标）都要跑。**栈一落地就补直接判据**（票 15 的欠账）。
5. **栈不进工程文件、不跨会话**；**save 不是可撤销动作**；**load = 新会话 ⇒ 空栈**（各自带反证）。
6. **ADR 由执行者起草文本、tech lead 提交**（ADR-0007 只说谁压栈、没说撤销怎么应用）。草稿必须**诚实交代无头那一半**：今天 `execute` 仍传 `journal=nullptr`、嵌入式 Python 的 `invoke_operator` 是 `NotImplementedError` ⇒ **无头撤销没有入口**。


## tech lead 追加（2026-09-29）：更正 + **`edit_digest()` 由本票来做**

设计轮补发了一条更正（它读完我 0df5a9d 那条记账之后）：既然摘要被定义成"**会话编辑状态**"的**唯一一句话**，那它就是**会话级**的 `edit_digest()`、同时读 (Scene, 图)。
⇒ 两处修订：
1. **判据的锚**：撤销的判据（"编辑数据逐位回到操作前"）**锚在这一个 `edit_digest()`** 上；图文本 sha 仍是**注入反证**的独立见证（且注入**必须先证明图真的变了**）。
2. **事务载荷必须含图 delta**（键 + 图同事务）—— 否则"撤销回到过去"在这条判据上**直接红**。

**归属裁决**：这次签名变更（① 纳入 `Scene::camera_keyframes`；② 纳入会话持有的图；③ **不许** `= nullptr` 默认参数，取会话的 `edit_digest()` 成员）**由票 17 的轮次来做** ——
理由：它落在 `src/gui/timeline.*`（本票反正要动它），而且**本票的判据正锚在它上面**；**票 40 消费它、不实现它**。
⇒ 本票的实现轮把它作为**第一个提交**先落地（签名 + 6 处调用点 + 相机轨那一格 + 图那一格），然后撤销的判据才成立。
**票 15 那一行字面值只重记一次**（照票 36 的先例：新旧两值 + 理由），并注明由本票取代。

（设计轮"摘要今天不覆盖图"的**现状描述**仍是对的 —— 它读的是 `187a124`；变的是下一步的形状。）


## 实施记录 + Comments（票 17 实现轮，2026-09-29）

**分支** `impl/t17-undo-stack`（worktree `.dsh/wt/t17i`，只有这个树被写；不是 master）。**没有** merge / push。

**三个提交（照清单 §0 的次序）**

| 提交 | sha | 面积 | 内容 |
|---|---|---|---|
| 1 | `b3483aa` | 7 文件 +197/−36 | `edit_digest()` 签名（会话级，读 (Scene, 图)）+ ① `Scene::camera_keyframes` 进摘要 + ② 图那一格**点名**的 `graph=absent` + ③ 没有 `= nullptr` 默认参数（6 处调用点） |
| 2 | `7f09a63` | 14 文件 +1328/−64 | undo.h/.cpp（EditStack + EditGesture + 事务两条不变量）、载荷可扩展（BoneKeyDelta + BoneKeyRestore）、恢复动词 `motion_restore_record`（只走 invoke）、第二个缝入口 `apply_restore_request`、会话 undo()/redo()（逆序恢复 + **一次** refresh_after_edit）、gizmo 的 `undo`/`redo` 两个 op |
| 3a | `537d7fc` | 3 文件 +1007/−11 | `tests/test_17_undo.py`（20 个用例、7 条判据 + 3 条附判据）+ 两处实测踩到的修正（见下） |
| 3b | 本提交 | docs §22 + ADR + 本段 | `docs/build/qt-gui.md` §22（形状/判据/反证/披露）、`docs/adr/0012-undo-restores-the-edit-data-as-recorded.md`（**照设计轮草稿逐字**，见下）、票面这一段 |

**判据与实测**：逐条数字见 `docs/build/qt-gui.md` §22.2（本文件不重复）。一句话版：
撤销"删键"/"插键"/"替换"之后 `edit_digest()` 逐位回到编辑前**且**产品字节 == 源文件字节；
撤销"删掉末帧的键"之后 `max_frame` / `timeline.end` 长回 518；撤销之后帧 N 的姿态 == **另一个进程**
装载源文件跑到 N 的姿态（撤销前确实不同）；擦洗四段（含往回擦）depth/cursor/栈顶字节/`record_calls` 都不变；
一次 grab = 一次事务 = 一次缝调用（depth=1 / `record_calls=1`）。附②：新进程第一条 op 是 `undo` ⇒ 点名
"没有可撤销的一步（depth=0，cursor=0）"，而装载期的编辑**会**进栈（正控）。

**源码级反证（先红 → 还原 + touch → 重建 → 绿）**：A 摘要摘掉相机轨那一格 → 摘要 `66c095e4…`（不变）红；
B 恢复丢槽位（`file_record=-1`）→ 判据 1 红；B2 恢复不编产品字节 → 5 条判据的**字节那一半**红；
C 忽略 `drop_track_if_empty` → 判据 2 红（`5e9ddc95…`，与设计轮 E2 同一个值）；D 给恢复加回
"frame <= max_frame"的界 → 判据 1b 红 + 点名；E 删掉 `world_frame_ = -1` → 判据 5 红（"编辑之后那一帧
的姿态与源一样 ⇒ 这条判据是空的"，票 33 量过的假绿形态）；F/G/H 擦洗推真 delta / 推 `changed=false` /
只动游标 → 判据 6 红（depth 1/2/3/4、cursor 1/2/3/4、`record_calls` 1/2/3/4；只动游标那版：depth 恒 1
而 cursor 1→0、栈顶长 475→0）；I `move()` 里也写回 → 判据 7 红（`record_calls` 1→2、`dangling` 0→1、
会话点名"**事务外**收到一条 delta"）；J `undo()` 成功后自己压一条 → 判据 7 红（cursor 还是 1、栈顶
486→481 字节、末尾 redo 点名"没有可重做的一步"）。还原之后 `git status` 干净、20/20 绿。

**两处实测踩到的修正（不是"顺手改"，是被自己的判据逼出来的）**

1. `src/eval/motion_edit.cpp` 的 `stale_max_frame_warning`：动作里**一条键都没有**时（`any==false`），
   真实末帧按 0 算、`max_frame` 也是 0 ⇒ 两者相等，**不许**报陈旧。旧代码的 `any &&` 会把一次**正当**的
   撤销（撤销掉动作里最后一条键）报成会话违规（"keys now end at frame 0 but Motion::max_frame is still 0"）。
   去掉 `any &&` 之后：无键 ⇒ 闭嘴，"有键但 max_frame 偏大"照样点名。票 33 的判据一个字都没放宽
   （`test_33_write_back.py` 22/22 仍绿）。
2. `src/gui/gizmo_session.cpp` 的 `run_undo_op`：撤销**之前**那一帧可能已经不在**活**范围里（撤销
   "删掉末帧的键"之后 `end` 已经被重算小）—— 那正是这一步要修的事。旧写法在那里早退 ⇒ 撤销永远做不成
   判据 1b。现在：取不到就把"撤销前那一份"留空并点名，撤销**之后**必须取得到。

**与清单/票面的偏差（逐条点名）**

* **"一次手势 = 恰好一次缝调用"这句要分开读**（实测更正）：在 `move()` 里多写一次的注入之下，op 级的
  `edit.attempted` 仍然是 **1**（grab 的合并结果只带 release 那一次的结果），而 `undo_record_calls` 变成 2、
  `undo_dangling_deltas` 变成 1、会话点名"事务外收到一条 delta"。⇒ 抓住这类缺陷的是**栈的计数器**，
  不是 op 级那个数（清单 §3 判据 7 的"计数 2"因此落在 `record_calls` 上）。
* **"save 不动栈"那一半今天没有靶**：GUI 会话没有存盘动作（工程文件是票 20），CLI 的 `execute` 是
  "文件进/文件出"、进程里根本没有栈 ⇒ 附① 测的是它的**近邻**（每个 op 都编产品字节的那条路：
  `record_calls` 恰好等于编辑次数、`dangling` 恒 0）。**"保存前/后栈逐位不变"这句话今天无法测**，
  登记在这里，不假装做了。
* `make_motion_restore_record_operator()` 的**声明**写在 `src/eval/motion_edit.h`，**没有**写进
  `src/operators/registry.h`（后者在本票的"不许动"清单里）。注册点在
  `src/eval/motion_edit_operator.cpp`（`k_motion_restore_record_registered`）不变。
* `tests/test_32_invoke_identity.cpp` 的 `CountingJournal` 跟着载荷换了签名（授权范围内），判据**没有放宽**：
  仍然是"一次改动恰好一条 delta、no-op 零条"，只是读的是 `EditDelta` 的骨那一格。
* **ADR 照草稿逐字提交**（含草稿横幅与"建议落点"那一行）⇒ 逐字节对账：`sha256 = 61f409c3…`、`git hash-object`
  与草稿**同一个 blob**（`4bb7f935…`）。结论一个字没改；要删横幅请技术 lead 自己动手。

**没做 / 没证到（照清单 §4，另加本轮实测到的）**

* 多实例（`active_model` 恒 0，票 20）、形态/IK/相机轨的编辑（两个编辑算子碰不到）、真窗口那条路。
* 物理档（`--profile stable`）上撤销的代价、"撤销之后世界重建"的耗时曲线：本票**没重新量**
  （票 33 量过帧 518 一次编辑 +600 ms / 物理档 +1151 ms，撤销沿用同一条账）。
* 无头 = `--gizmo-dump`（无窗口）：**不含 Qt 的库级栈**；`execute` 仍然传 `journal=nullptr` ⇒ 无头
  **没有**撤销入口（这是 ADR 草稿里点名的那一半）。
* 载荷带 `raw_*` 那一半有前提：只有"原字节装不进规范重建"的记录（本机两个计数按政策移除）载荷里才有那 64 字节；
  用例先断言自己挑的记录满足这个前提（Python 独立判），再拿栈顶 sha256 与盘上字节对账。
* 载体不可复现（`cam-authored.vmd`）时"逐位回到过去"**只在会话内**成立（附③ 点名，产品 379 字节
  `0187a6d5…` ≠ 源 416 字节 `63d71f84…`，首差 byte 367）—— 不在本票判。
* 全量（带 Qt）：见本段末尾的原始输出。

* **全量（带 Qt）原始输出**（`build/t17/full_suite.log`，`MMDM_QT_ROOT=D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64 cmd //c "tools\test.bat"`）：
  `Ran 1081 tests in 431.987s` / `OK` / `[SKIP-CENSUS] 跳过 0 条` / `[OK] 1081 个用例全部通过` / `SUITE_RC=0`。
  基线是 1061（本票新增 20 条：`tests/test_17_undo.py`），**没有**碰 `tests/run_all.py`（不加新 exe ⇒ 不动 `SOURCE_DIR_OWNERS`）。
* 子集回归（提交 2/3 之后各跑过一遍）：`test_33_write_back.py` 22/22、`test_18_keyframing_loop.py` 22/22、
  `test_19_ik_grab_key_space.py` 9/9、`test_38` 4/4、`test_39` 7/7、`test_13_gui_shell.py` 9/9、
  `test_32_invoke_identity.py` 2/2、`test_34` 22/22、`test_36_session_honesty.py` 8/8、`test_15` 32/32、
  `test_16` 23/23。
