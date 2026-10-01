# 09: 物理真的跑起来（预览窗口 + 导出烘焙 VMD）

**What to build:** 让**窗口那个会话**默认就跑物理（与 CLI 的默认一致），并且导出的烘焙 VMD 是**跑过物理**的那一份；物理开/关必须是**看得见、判得着**的选择，不能是藏在代码里的常数。

**Blocked by:** —

**Status:** done（实现 + 票面都在 `impl/gui09-physics-in-the-window`；点名的东西与"没做到的"见下面 Comments）

## 为什么（tech lead 2026-10-01 的实测，边界已经划清）

用户报："预览窗口和导出烘焙 VMD 几乎无物理，只有发梢轻微晃动"。我按"引擎坏了还是没接上"量了三件事：

1. **引擎没坏**：同一模型 + 同一动作（`.dsh/tda/miku.pmx` + `.dsh/lamb/lamb-long.vmd`），`--physics off` 与 `--physics on --profile stable --substeps 2`
   烘出来**键集完全一样**（45309 条，102 根逐帧稠密骨），而**18586 个位置键、21828 个旋转键不同** ——
   最大的一处是 `しっぽ１３` 第 184 帧：**位置差 228.1 MMD 单位、旋转差 153.7 度**。物理真的在动，而且动得很大。
2. **用户那份导出是"物理关"那一支**：`build/dist/stage/miku_baked.vmd`（sha256 `13560604de…`）与我的 `--physics off` 产物在
   **所有共同的键**上位置**逐位相同**（0 个不同），而与 `--physics on` 的产物有 18586 个位置键不同 ⇒ 那份产物是**没跑物理**烘出来的。
3. **接线的病根在代码里**：`src/gui/app_session.cpp` 的 `kAppSessionProfile = "none"` ⇒ 窗口会话**没有物理步进器**（预览就是纯 FK/IK）；
   导出那一段又写着"会话 profile 是 `none` ⇒ `--physics off`" ⇒ 产物忠实再现了一个**没有物理的会话**。

所以这**不是引擎的问题，是接线的问题**（在范围内）：窗口从不跑物理，导出忠实地烘出"窗口里那一份"。

## 交付物

| 文件 | 作用 |
|---|---|
| `src/gui/app_session.{h,cpp}` | 会话默认 profile = 物理 profile（与 CLI 默认同一份：内置的 `profiles/stable.json` 等价物 + 它那条 `[WARN]`）；导出按**会话的** profile/substeps 传参（`physics=on` 那些支路） |
| `src/gui/shell.{h,cpp}` | 一个**看得见**的开关（View 菜单一项 + 状态栏/关于里显示当前物理状态）；不搞"静默默认" |
| `src/gui/main.cpp` | 窗口探针可点名 profile（`--profile`）+ 一个能看出"物理真的在跑"的出口（见判据） |
| `tests/test_65_physics_in_the_window.py`（新） | 正控 + 失败路径 + 反证 |
| `docs/build/qt-gui.md` / `CONTEXT.md` | 窗口的物理默认、开关、以及"导出烘的就是窗口里看见的那份"这条口径 |

## 验收清单

- [x] **引擎真的在动（判据）**：真资产（miku + lamb-long）下，窗口会话物理开与关，**同一帧同一批骨**的求值结果必须有**可测的差别**；
      阈值从**你自己的实测**里取（我 0..300 帧量到的是尾部骨 228 MMD 单位这一量级；写清你用的是哪根骨、哪一帧、多少倍余量）。
      ⇒ 第 120 帧 **224.392275 MMD 单位 @ しっぽ１０(#163)**（旋转差 166.724610 度；> 1 单位的骨 **37** 根），
      阈值 1.0 单位 ⇒ **余量 224.4 倍**；夹具（单摆）第 20 帧 **1.112921 @ 先端(#3)** ⇒ 余量 5.6 倍（实测与原始输出见 Comments）。
- [x] **导出 = 跑过物理的那一份**：物理开的会话导出的 VMD 与 CLI `bake --physics on --profile stable --substeps 2` 在**同一批输入**上**逐字节相同**；
      并且与物理关的那一份**逐字节不同**（判据要能区分"跑没跑物理"，不是只看产物存在）。
      ⇒ 夹具 `sha256=2c9d822e…`（GUI == CLI，physics on）vs `26bce40f…`（physics off，票 05 那份）。
- [x] **开关可见**：View 菜单（或等价处）能开/关物理预览，且状态在界面上看得见（状态栏 / 关于）；无头探针能点名地触发它并断言会话真的换了 profile。
      ⇒ `View → 物理预览`（`mmdm_action_view_physics`，可勾）：触发一次 `profile stable -> none`、再触发一次切回（`[PHYSICS]` 的
      `stepper 1 -> 0 -> 1`、`state=` 与状态栏 / 关于里现读）。
- [x] **忠实性**："窗口里看见的那一帧" 与 "导出的那一帧" 对得上一处判据（同一帧、同一批骨的字节/指纹）。
      ⇒ 与 `bake --ground-truth` **逐字节相同**（第 20 帧 4 根骨）；把**产物**当纯 FK 再求值时最大分量差 2.390e-07（VMD 键是 float32）。
- [x] 失败路径：没有会话就切物理 / 未知 profile 名 / 物理开但 profile 不存在 ⇒ 点名拒绝、rc 非零、不留半个产物。
      ⇒ 7 条（见 Comments ⑤）；"物理开但 profile 不存在"分两层：`--profile` 指不存在的路径在**解析期**点名拒绝（rc=2，一个会话都不建），
      **装载期**那一条由"工程文件里记的 profile 在盘上没有了"真的驱动。
- [x] 反证（真做：改源码 → 重建 → 红 → 还原 → 重建 → 绿），至少两条、共用同一个判据函数：
      A 把会话默认改回 "none" ⇒ 预览与导出那两条判据**同时**红；
      B 让导出忽略会话 profile（永远 `--physics off`）⇒ 导出的逐字节对账红。
      ⇒ 真做了 **A / B / C** 三条（C = 内置默认的 `split_impulse` 回到引擎默认），原始输出见 Comments；还原之后 25 条全绿。
- [x] 契约：`key widgets` 若变就全仓更新钉子并记账；动作清单只增不减（新开关是要**新加**的一项，别改别人的）；不许新增 skip。
      ⇒ `key widgets=13/13` 一个字没动；动作清单 **14 -> 15**（只加「物理预览」）；全仓 14 这个数字的三处陈旧值（
      `docs/build/qt-gui.md` 两处、`docs/build/portable.md` 一处）与 `tests/test_64_window_input_parity.py` 那一条规模断言跟着改（**在 Comments 里点了名**）；**没有**任何新 skip。
- [x] 全量 ⇒ `OK` + `[SKIP-CENSUS] 跳过 0 条`；票面写计数账与实测数字（哪根骨、哪一帧、多少 MMD 单位、多少倍余量）。
      ⇒ 见 Comments 的"计数账"；全量原始输出抄在那里。

## 纪律

1. **不许在 GUI 里另写物理**：会话的 profile 就是那个唯一的选择开关，物理步进器只有一份（`src/physics`）。
2. ADR-0009（起始帧语义）、ADR-0004（烘焙 = 塌陷成纯 FK）**一个字都不许动**；改的是"会话默认跑不跑物理"。
3. 峰值性能会影响体验（物理开的擦洗/烘焙会明显变慢）—— 与票 12（导出进度）配套，别在这里顺手做 UI 线程那件事。
4. 真窗口手工跑一次并把看到/没看到的写进票面；需要 miku / lamb 的用例缺了就**红**（不 skip、不提交）。

## Comments

### 2026-10-02 实现（分支 `impl/gui09-physics-in-the-window`，基线 `master @ 7b76856`）

**实现提交：** `48b721b779f1e71b69a93829c768fd62814cd818`
**票面提交：** 本分支上紧接着实现提交的那一个（`git log --format=%H -1 -- .scratch/gui-wiring/issues/09-physics-in-the-window.md`）
**工作树：** `.dsh/wt/t-gui09`（主检出的 HEAD 一直是 `7b76856`，没动过；搬运前误留在主检出 `src/gui` 上的那几处改动已经用 `git checkout -- src/gui` 收掉，主检出的 `git status` 干净）。

#### 1. 交付物（逐件）

| 文件 | 做了什么 |
|---|---|
| `src/gui/app_session.{h,cpp}` | ① `kAppSessionProfileDefault = "stable"`（会话默认 = 物理 profile）；② `AppPhysics physics()`（会话此刻的物理状态：profile / origin / substeps / step_seconds / **有没有步进器** / 那一帧的 world/bone/pose/vertex 指纹）；③ `toggle_physics()`（切**会话的** profile = 用新 profile **重建会话**）；④ `dump_bones(path)`（骨骼出口：这个会话此刻那一帧的每骨世界矩阵，字段与 `dump_bones --format json` 同源）；⑤ 导出仍然是"按**会话的** profile/substeps 传参"那一段（票 05 的路一个字没改，只是默认值变了）；⑥ `carry_session_log()`（把会话自己的 `[WARN]/[FAIL]` 交给结论的 notes —— 内置兜底那条警告不再只是个内部日志） |
| `src/gui/shell.cpp` | 「物理预览」那一项 `setCheckable(true)`、每条命令之后按 `session_.physics()` 刷勾；新 op `DumpBones` 接到 `AppSession::dump_bones()` |
| `src/gui/main.cpp` | `--profile <name&#124;path>`（在**解析期**就用唯一那份 `resolve_physics_profile()` 判：打错的名字 / 不存在的路径**点名拒绝** rc=2，一个会话都不建）；新 op `dump-bones:<path>`；每条 op 之后一行 `[PHYSICS]`；`--help` 与未知 op 的语法报文里都点名这两个新东西 |
| `src/gui/timeline.{h,cpp}` | `TimelineRequest::profile_override`（工程文件那条路的一个**点名**覆盖口子；空 = 不覆盖 ⇒ CLI 那条路 `--project-load` 与 `--profile` 的互斥规则一个字没变） |
| `tests/test_65_physics_in_the_window.py`（新，25 条） | ①/②/③/④/⑤/⑥ 六组判据 + 三条反证**共用**的两个判据函数（`assert_preview_physics_runs()` / `assert_export_is_the_physics_one()`） |
| `tests/test_59/60/61/62/63_*.py` 这五个（别人的文件，我改的地方都带 ★ 票 09 ★ 注释） | 动作清单加「物理预览」那一项（14 -> 15）；`run_probe(profile=)` 默认 `none` —— 那些用例判的**不是**"跑不跑物理"，默认给 `none` 让它们的现场与代价一个字不变 |
| **★** `tests/test_64_window_input_parity.py` | **我改了别人的一条**：动作清单规模 `14 -> 15`（票 07 自己的判据 —— `--window-shot` 那条 —— 一个字没动）。理由写在那个用例的 docstring 里："清单只增"的那一格跟着票 09 新增的那一项走 |
| **★** `src/gui/properties_panel.{h,cpp}` | 顺手补的一个**同形状的接线洞**（不是新判据）：`refresh()` 把七个数值框 `setEnabled(false)` 时，Qt 也会发 `editingFinished`（控件**被禁用** = 失去焦点）⇒ "选中骨 → 清空选择"这条路会凭空发一条 `edit_pose` 命令（命令日志长**两行**、结论被覆盖），票 01 的"每条 trigger 恰好一行"当场红。加 `refreshing_` 守卫：刷新期间 `fire()` 一条命令都不发；探针走 `commit_field()`（在刷新之外）⇒"探针真的能发一条编辑"那条判据不受影响 |
| **★** `src/physics/physics_profile.cpp` | 内置默认的**定义处**补一行 `p.solver.split_impulse = false`（理由见下面第 6 条：票面的"内置的 stable 等价物"原来不成立） |
| **★** `tools/portable_common.py` | `WALKTHROUGH_NOTES` 补「物理预览」那一句人话（清单里多一项而没有一句人话 ⇒ **打包红**） |
| `docs/build/qt-gui.md`（新一节「物理真的跑起来（票 09）」+ 导出那一节的默认值更新）/ `CONTEXT.md`（新词条**会话 Profile**）/ `docs/adr/0017-….md`（补记：会话默认跑物理、开关看得见、"导出烘的就是窗口里看见的那份"）/ `docs/build/portable.md`（陈旧数字一处） | 口径与计数账 |
| **不是**这个票动的 | 票 12（导出进度 / UI 线程）那件事**一个字没碰**；ADR-0004/0009 的语义没动；`src/physics` 只动了上面那一行 |

#### 2. 判据 ① 预览里物理真的在动（真资产）

复现（窗口探针；不给 `--profile` = 产品默认）：

```bat
build\mmdm_gui.exe --window-probe ^
    --window-op open-model:..\..\tda\miku.pmx --window-op open-motion:..\..\lamb\lamb-long.vmd ^
    --window-op frame:120 --window-op dump-bones:build\logs\real-on.jsonl
build\mmdm_gui.exe --window-probe --profile none ^
    --window-op open-model:..\..\tda\miku.pmx --window-op open-motion:..\..\lamb\lamb-long.vmd ^
    --window-op frame:120 --window-op dump-bones:build\logs\real-off.jsonl
```

量的定义：**同一帧、同一批骨**里，每根骨世界矩阵的平移那一格（`m[3]/m[7]/m[11]`）的欧氏距离（MMD 单位），取最大那一根；
同时给出对应骨的旋转差（度）与"超过阈值的骨数"。

```text
[T65] 预览（第 120 帧，206 根骨）：最大平移差 224.392275 MMD 单位 @ しっぽ１０(#163)，对应旋转差 166.724610 度；平移差 > 1.000 单位的骨 37 根；阈值 1.000 ⇒ 余量 224.4 倍
[T65] 预览（第 20 帧，4 根骨）：最大平移差 1.112921 MMD 单位 @ 先端(#3)，对应旋转差 81.693364 度；平移差 > 0.200 单位的骨 2 根；阈值 0.200 ⇒ 余量 5.6 倍
```

* 阈值是**自己量出来的**：真资产取 1.0 MMD 单位（MMD 的 1 单位 ≈ 8 cm，肉眼可见那一档）⇒ 余量 **224.4 倍**；
  夹具取 0.2 单位 ⇒ 余量 **5.6 倍**。"有多少根骨在动"的下限也钉了（真资产 >= 10 根，实测 37 ⇒ 3.7 倍；夹具 >= 1 根，实测 2）。
* 同一批骨的**指纹**（`[PHYSICS]` 的 `world_sha256 / bone_sha256 / pose_sha256 / vertex_sha256`）也要不同 —— 骨级数值与
  "要上传的那批字节"两种形状的判据一起判（不是只看一个数）。
* 真资产缺了 ⇒ `require_miku()/require_lamb()` 抛 `RequiredAssetMissing` ⇒ **红**（不 skip，红里带 bowlroll 取回命令与全部候选；那条规矩的判据在 `tests/test_50_lamb_witness.py`）。

#### 3. 判据 ② 导出 = 跑过物理的那一份

```text
[T65] 导出：GUI 2c9d822eedd9250e == CLI(physics on, profile stable, substeps 2) 2c9d822eedd9250e；CLI(physics off) 26bce40f68bee1bb
```

* 对账两次：**默认会话**导出的产物 == CLI `bake --physics on --profile stable --substeps 2`（逐字节，`2c9d822e…`）；
  同一份输入 `"--profile none"` 的会话导出 == CLI `--physics off`（逐字节，`26bce40f…`，票 05 留下的那个值）—— **两侧都判**，
  于是"映射反了"或者"永远走同一支"都红。
* 判据函数 `assert_export_is_the_physics_one()` 同时判：交给算子的 `params`（`physics='on' profile='stable' substeps='2'` 逐字）、
  产物的 sha256、以及"与另一支逐字节不同"。菜单那条路（`trigger:mmdm_action_export_baked_vmd`）走**同一个**判据函数。

#### 4. 判据 ③ 开关看得见（View 菜单 + 状态栏 + 关于）

* 触发一次（稳定名 `mmdm_action_view_physics` / 命令 `toggle_physics`）：`[PHYSICS]` 三行 `profile=stable → none → stable`，
  `stepper=1 → 0 → 1`；`[STEP]` 那一行里 `state=` 的 `profile= / profile_origin= / physics= / substeps=` 四格跟着变；
  状态栏（活控件那一行）与 `Help → 关于` 里现读同样的四格。
* 工程文件那条路也能切（走 `TimelineRequest::profile_override` 那**同一条**装载路径；`from_project=1` 不许丢）。
* 代价如实写在结论的消息里：切一次 = **重建会话**（撤销栈与选择清空、游标回到起始帧）—— 这是"预览与导出永远是同一份"的代价。

#### 5. 判据 ④ 忠实性（同一帧同一批骨）

```text
[T65] 忠实性(a)：第 20 帧 4 根骨，窗口（物理 on）与 bake --ground-truth **逐字节相同**
[T65] 忠实性(b)：第 20 帧的最大分量差 2.390e-07（骨 #2）—— VMD 的键是 float32（四元数 + 平移），从键重建出来的世界矩阵与直接求值差一两个 ulp
```

两条独立出口：(a) 这个会话的求值器在那一帧的每骨世界矩阵 vs `bake --ground-truth` 求值的那一帧 —— **逐字节**相同（同一批字段、同一个数值格式）；
(b) 把**产物**当纯 FK 再求值，同一帧同一批骨落在**编码容差**（1e-5）里 —— 实测 2.390e-07，差值来自 VMD 的 float32 键往返，不是接线。

#### 6. 判据 ⑤ 失败路径 + ⑥ 内置兜底（票面"与 CLI 默认同一份"）

* ⑤ 七条：没有会话就切物理 / 未知 profile 名（打错字不许静默退回内置）/ `--profile` 指不存在的路径（解析期 rc=2，无会话）/
  工程文件里记的 profile 在盘上没有了（**装载期**点名 `不能用了`、`has_session=0`，不留半个会话）/ 没有会话就 `dump-bones`
  （不留产物、不留 `.part`）/ `dump-bones:` 缺路径（解析期点名）/ 未知 op 的语法报文与 `--help` 里点名 `dump-bones:<path>` 与 `--profile "<name|path>"`。
* ⑥ 内置兜底：**原来"内置默认 = profiles/stable.json 的等价物"这句话不成立** —— 结构默认值 `solver.split_impulse` 是 Bullet 的引擎默认
  `true`，而文件里显式写 `false`；bake 的缺省路径在**调用方**就地对齐过（`bake_operator.cpp` 有三行 + 一条注释），
  窗口那条兜底没有 ⇒ "bake 不给 `--profile`"（对齐过）与"窗口 profile 定位失败"（没对齐）会得出**两份不同的结果**。
  修在"内置默认"的**定义处**（唯一一处），bake 那三行留着成了无害的重复。判据：把一个**没有 `../profiles/`** 的 exe 副本 +
  空的 `$MMDM_PROFILES_DIR` 当"文件找不到"的环境，跑同一条 op 序列，与"找得到文件"的那一次比**同一帧同一批骨**的指纹：

```text
[T65] 内置兜底：origin=builtin-default 与 origin=exe-relative-profiles 在第 20 帧的 world/bone/vertex/pose 指纹逐位相同（world=7d7972f003bfeb6d…）
```

  同时判"**不静默**"：退到内置默认有一条 `[WARN]` 点名（`unknown physics profile 'stable': … using the built-in default, NOT a named profile`），
  状态栏里 `profile_origin=builtin-default` 看得见（`AppSession::carry_session_log()` 把这条警告交给命令结论的 notes，探针原样打印）。

#### 7. 三条反证（真做：改源码 → 重建 → 红 → 还原 → 重建 → 绿）

```text
A 把 `kAppSessionProfileDefault` 改回 `"none"`（票 01 那个常数）
   Ran 22 tests in 14.850s / FAILED (failures=11)
   FAIL: test_the_default_session_really_runs_physics（① ）… AssertionError: 'none' != 'stable'
   FAIL: test_the_default_export_is_byte_identical_to_the_cli_physics_on_product（② ）… AssertionError: "physics='on'" not found in "… physics='off' …"
   其余 9 条：夹具预览 / 忠实性(a)(b) / 状态栏与关于 / 开关切 profile / 工程文件那条路 / "默认就是物理那一份"的不变量
   还原 ⇒ 重建 ⇒ Ran 22 tests / OK

B 让导出永远 `--physics off`（忽略会话 profile）
   Ran 22 tests in 14.877s / FAILED (failures=3)
   FAIL: test_the_default_export_is_byte_identical_to_the_cli_physics_on_product
   FAIL: test_a_menu_click_goes_through_the_same_command
   FAIL: test_the_exported_product_reproduces_that_frame_within_the_encoding_tolerance … AssertionError: 1.08645463 not less than 1e-05
   预览那几条**照样绿**（红只落在导出那一侧 —— 这条反证判的就是"导出有没有按会话传参"）
   还原 ⇒ 重建 ⇒ Ran 22 tests / OK

C 把内置默认的 `solver.split_impulse` 改回引擎默认 `true`
   Ran 3 tests in 1.334s / FAILED (failures=1)
   FAIL: test_both_ways_are_the_same_profile_bone_for_bone
   AssertionError: '7d7972f003bfeb6dcd2ee831f96f8e385f4487ac4eafb874f02bfeacef592caf' != 'ec33aacd7e7bf8cb7fa338e7f2523be7cb123161959526d31a231c361ec0fb88'
   还原 ⇒ 重建 ⇒ Ran 25 tests in 16.5s / OK
```

A/B 共用 `assert_preview_physics_runs()` 与 `assert_export_is_the_physics_one()`（同一个判据函数，不是各写一份）；
C 用的是 ⑥ 那一组的判据函数。

#### 8. 真窗口手工跑了一次（`QT_QPA_PLATFORM=windows`，真 D3D11）

* 真窗口一共跑了 **6 次**（每次 `--window-shot` 都写出了 PNG —— 那条路要求真窗口 + 非零像素，见票 07）：
  `build/test-tmp/t65-manual/window-on.png`（第 120 帧，物理开）/ `window-off.png`（第 120 帧，`--profile none`）/
  `window-on-f60.png` / `window-off-f60.png`（第 60 帧）/ `window-menu-off-f120.png`（菜单切一下之后拍的：会话被重建 ⇒
  游标回到起始帧，所以那张是第 0 帧、物理关）/ `window-menuoff-120.png`（先点菜单切到关、再装动作与擦洗到第 120 帧）。
  前四次都打了 `[INFO] gui window probe: 真窗口（platform=windows）` 与上传账本 `ledger=real`（`uploads=4`~`5`）；六次都是 `rc=0`。
* **看见什么**：物理**开**的那一张里，那条长长的发链（`しっぽ…`）被甩出去、在画面里张成几根细长的条；
  物理**关**的那一张里同一根骨链缩成贴着身体的一小束（第 60 帧与第 120 帧几乎一个样 —— 它只是跟着身体走）。
  同一条 op 序列下 `[PHYSICS]` 的 `world_sha256` 在第 0 帧**两份相同**（`694be314…` / `669fede1…`，ADR-0009 的起始帧语义），
  到第 120 帧才分叉（`3c4c6bba…` vs `f7ba6308…`）—— 分叉出现在它该出现的地方。
* **菜单那一下**：真窗口里跑 `open-model → trigger:mmdm_action_view_physics → open-motion → frame:120 → --window-shot`，
  那张 PNG 与"`--profile none` 跑同一条路"的那张**逐字节相同**（`sha256=fd0aca58…`，190390 字节）——"点一下菜单关掉物理"
  与"命令行点名 `none`"在这条路上是**同一件事**。
* **没看见什么 / 没做什么**（如实登记）：没有用鼠标去点菜单（`trigger()` 走的是那个真 `QAction`，不是直接调命令），
  也没有观察**播放**（`play`）时的连续动画 —— 上面那些是"同一进程外、同一帧"的对比图；内置兜底那条路只在**合成环境**
  （exe 副本 + 空 `MMDM_PROFILES_DIR`、无头）里跑过，真窗口手工那一次走的是"找得到 `profiles/stable.json`"那条路。
  真资产那两次导出（0..7191 帧）**没有**在真窗口手工点过：那是 `tests/test_63` 的活（无头、逐字节对账，见它的票面）。

#### 9. 计数账

| 项 | 条数 | 原始输出 |
|---|---|---|
| 本票之前（票 06 收口时的全量） | 1474 | 票 06 的 Comments：`Ran 1474 tests in 995.444s` |
| 新 `tests/test_65_physics_in_the_window.py` | **+25** | `Ran 25 tests in 16.5s / OK / 跳过 0 条` |
| `tests/test_59_window_wiring.py`（改：清单 +1 项 / `run_probe` 默认 `none`） | 31（±0） | `Ran 31 tests / OK` |
| `tests/test_60_file_actions.py`（改：同上） | 27（±0） | `Ran 27 tests / OK` |
| `tests/test_61_outliner_and_properties.py`（改：同上） | 35（±0） | `Ran 35 tests / OK` |
| `tests/test_62_viewport_timeline_binding.py`（改：规模 15） | 24（±0） | `Ran 24 tests / OK` |
| `tests/test_63_export_baked_vmd.py`（改：清单 +1 项 / 显式 `--profile none` 保持票 05 那条映射） | 29（±0） | `Ran 29 tests in 311.5s / OK` |
| `tests/test_64_window_input_parity.py`（★改：规模 14 -> 15★） | 24（±0） | `Ran 24 tests in 12.0s / OK` |
| **本票之后的全量** | **1499**（= 1474 + 25，实测） | `Ran 1499 tests in 1058.620s / OK / [SKIP-CENSUS] 跳过 0 条` |

```text
$ MSYS_NO_PATHCONV=1 cmd /c "tools\pack.bat" --build-only     # PACK_RC=0（[OK] portable build only）
$ MSYS_NO_PATHCONV=1 cmd /c "tools\test.bat"                   # TEST_RC=0
[OK] tests
Ran 1499 tests in 1058.620s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
```

#### 10. 没做完 / 没做的（如实登记）

* **票 12（导出进度 / UI 线程）没碰**：物理开的擦洗与烘焙确实更慢（真资产 0..7191 帧的导出在 `tests/test_63` 里是分钟级），
  但这件事按票面第 3 条留给票 12（这里只把"导出烘的就是窗口里看见的那份"接对）。
* 真窗口手工那一次**没有**用鼠标点菜单、也没有观察播放时的连续动画（见上面第 8 条的"没看见什么"）。
* 内置兜底那条路只在合成环境里判过（无头 + exe 副本），没在真窗口里手点过；真资产也没跑"工程文件里记着一个不存在的 profile"那条路
  （那条路只在夹具上判过）。
* ⑥ 是我**多改的一个文件**（`src/physics/physics_profile.cpp`，票面交付物表之外）—— 理由是"内置的 stable 等价物"这句话原来不成立，
  而票面明写"与 CLI 默认同一份"。如果这条越界了，撤销它就是删掉那一行 + 重建（红的那条判据会立刻说出原因）。

### 12. 收（tech lead 的独立验收，在主检出 master 上）

**合并**：b055a51（no-ff；基线 7b76856）。全量在**主检出**上自己跑了一遍（tools\build.bat → tools\pack.bat --build-only → tools\test.bat，日志 build/logs/gui09-accept.log）：

```text
BUILD_RC=0
PACK_RC=0
Ran 1499 tests in 1085.503s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1499 个用例全部通过
TEST_RC=0
```

**计数账**：1474（票 06 收口后的实测）+ 25（本票新模块）= **1499 实测** ⇒ 与票面一致；其余模块条数不变。

**我自己重做了两条头号判据**（不听票面）：

```text
预览（真资产 miku + lamb-long，第 120 帧）：
  --profile 缺省（stable） 要上传的那批字节 sha256 = 3c4c6bbad5ea…
  --profile none           要上传的那批字节 sha256 = f7ba6308a23d…   ⇒ 物理真的改变了窗口里的字节

导出（fixture，0..40）：
  GUI 缺省会话导出            = 2c9d822eedd9250e…
  CLI bake --physics on --profile stable --substeps 2 = 2c9d822eedd9250e…  ⇒ **逐字节相同**
  CLI bake --physics off      = 26bce40f68bee1bb…  ⇒ 与上面**不同**
```

最后那一行值得单独记一笔：**26bce40f… 正是票 05 当年量到的那个产物** —— 也就是说"修之前，窗口导出的就是 physics off 的那一份"这件事，在两次独立测量的哈希上对得上。

**我单独查了那处超出 GUI 的改动（physics_profile.cpp）的爆炸半径**：
profiles/stable.json 写的是 `split_impulse: false`，profiles/README.md 明说"这是 Bullet 2.76 的引擎默认值，只是我们显式写出来"；而结构默认写的是 `true`（头文件那句注释自己都写着"引擎默认 false"）。
全仓只有两处调用 `builtin_physics_profile()`：bake_operator.cpp:487（**在调用方就地把它对齐**成 false）与 profile 解析兜底那一处（**没对齐**）。
⇒ 这就是为什么既有那条 `test_builtin_default_matches_the_named_stable_profile` **之前是绿的**：它是从 **bake 那条已经对齐过的路**量的。
★ 这条我记成一条判据层的教训：判据落在"某一处调用方已经对齐过"的路径上时，它抓不到**另一条路径**上的真差异 —— 修好之后那两条路才是真的同一份（票 09 的 ⑥ 与票 06 的钉子双向盯着）。

**我接受它登记的"改了谁"**：test_59~64 的台账（动作清单规模 14 → 15，因为多了一项"物理预览"）与 run_probe(profile=) 的缺省 none（那些用例判的不是"跑不跑物理"）、properties_panel 的 refreshing_ 守卫（程序化 setEnabled(false) 会凭空发一条 edit_pose ⇒ 会破坏票 01 的"每条 trigger 恰好一行"，这是它自己的接线判据抓到的）、tools/portable_common.py 的走查那句人话（少一句打包就红）。每一处都带 ★ 票 09 ★ 注释。

**我接受的披露**（§没做成）：真窗口里是 QAction::trigger() 而不是鼠标点；没有观察 play 的连续动画；内置兜底那条路只在合成环境（exe 副本 + 空 MMDM_PROFILES_DIR）判过；"工程文件里记着一个不存在的 profile"只在夹具上判过；票 12（导出进度 / UI 线程）一个字没碰 —— 那正是我要的边界。