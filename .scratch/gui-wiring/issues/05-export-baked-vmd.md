# 05: 导出烘焙 VMD 走算子（与 CLI 逐字节对账）

**What to build:** `File → 导出烘焙 VMD` 真的做事：把**这个会话**的动作经**烘焙算子**塌陷成纯 FK 并写成 VMD；写出来的字节与 CLI 跑**同一条算子**得到的产物**逐字节相同**。

**Blocked by:** 03

**Status:** done

## 为什么

用户拿到包后点「导出烘焙 VMD」什么都不会发生（上一轮的病根）；票 01/02 让它暂时点名拒绝。而"导出"是本项目对外的**唯一**交付面（ADR-0010：**未经修改的 PMX + 一份烘焙 VMD**），它必须与 CLI 的那条路是**同一条**路 —— 不是"界面上再实现一遍"。

## 交付物

| 文件 | 作用 |
|---|---|
| `src/gui/app_session.{h,cpp}`（改） | 新命令 `export_baked_vmd(path)`：经**算子入口**跑烘焙（与 CLI 同一入口、同一参数语义），写盘用**既有**的写手 |
| `src/gui/shell.{h,cpp}`（改） | `mmdm_action_export_baked_vmd` 的 `ticket` 5 → 0（**只有这一格变**）；状态栏报产物路径与字节数 |
| `src/gui/main.cpp`（改） | 新 op `export-baked-vmd:<path>`（路径留空 = 走文件对话框，与票 02 同一个包装器） |
| `tests/test_63_export_baked_vmd.py`（新） | 正控 + 失败路径 + 两条反证 + 与 CLI 的逐字节对账 |
| `docs/build/qt-gui.md`（追加一节） | 导出的判据、与 CLI 的对账命令、不给什么（不写源 VMD、不写 .pmm） |

## 验收清单

- [ ] 导出前后：**源 VMD / 源 PMX 一个字节都不动**（判据：导出前后对它们的 sha256 相同）；产物只有一个 VMD。
- [ ] **与 CLI 逐字节相同**：同一模型 + 同一动作 + 同一 profile / substeps / 起始帧下，GUI 导出的 VMD 的 sha256 == CLI 那条命令产物的 sha256（票面贴两条命令与同一个 sha256）。
- [ ] 从**工程文件**打开的会话（动作内嵌）也能导出，且与"模型 + 动作"那条路在同一次输入下相同。
- [ ] 失败路径（用例）：没有会话 / 没有动作 / 目标目录不存在 / 路径是目录 / 路径被占用 ⇒ 全部**点名 + rc 非零 + 不留半个产物**（写盘失败**不许**留下半个文件）；被拒绝时源文件与源动作**逐位不变**。
- [ ] 反证（真做：改源码 → 重建 → 红 → 还原 → 重建 → 绿），至少两条、共用同一个判据函数：
      A 让 GUI 走"未烘焙的 FK 直出"（跳过烘焙算子）⇒ 与 CLI 的字节对账红；
      B 让写盘失败被吞掉（返回 ok=1 但不写文件）⇒ 「产物必须存在且字节数非零」红。
- [ ] 契约：动作清单只有那一格从 5 变 0；`--smoke-test` 仍 `key widgets=13/13`；`--window-probe` 的"每条 trigger 恰好一行"继续；不许新增 skip。
- [ ] 真资产：miku（`.dsh/tda/miku.pmx`）+ lamb-long（`.dsh/lamb/lamb-long.vmd`）真的导出一次并与 CLI 产物对账（缺了**红**并给 bowlroll 取回命令，不 skip、不提交）。
- [ ] 全量 ⇒ `OK` + `[SKIP-CENSUS] 跳过 0 条`；票面贴原始行 + 计数账。

## 纪律

1. **ADR-0007**：GUI 的导出动作就是一个算子调用 —— 不许在 GUI 里另写一套烘焙。
2. **ADR-0010 / ADR-0004**：交付面只有"未经修改的 PMX + 一份烘焙 VMD"；烘焙 = 把模拟结果塌陷成**纯 FK**。GUI **从不**写源 VMD、**从不**写 .pmm。
3. **ADR-0006**：外部资产用相对路径引用。
4. 有源码改动就重新构建；日志仓库相对；时间轴/视口的账不许被本票改动（那是票 04 的）。

## 提示

- 算子的既有入口与烘焙语义：`src/bake/bake_operator.cpp`（票 06 的算子名冻结为 `bake`）、CLI 的 `mmdm bake …`；**唯一**的 VMD 编码器是 `eval/vmd_draft.h` 的 `reproduce_motion`（`TimelineSession::write_motion_bytes`）—— 先读清楚"烘焙算子写出来的那份"与它是什么关系，再决定写盘用哪一个，并在票面写清你用的是哪一个、为什么。
- 工程文件那条路：`src/gui/project_file.h` + `TimelineSession` 的 `save_project()` / `project_frame()`；用例参考 `tests/test_20_project_file.py`、`tests/test_60_file_actions.py`。
- 逐字节对账的既有做法：`tests/test_33_write_back.py`、`tests/test_10_whole_motion_fold.py`。
## Comments（实现轮；分支 `impl/gui05-export-baked-vmd`；worktree `.dsh/wt/t-gui05`）

**基线**：`master` @ `3e6d25d`（worktree 从它开出来；**主检出的 HEAD 全程没动**）
**实现 commit**：`78e8df7`（全 sha `78e8df7b971fb84a075bf652bc1eebaac14640f9`；本文件之外的全部改动）
**票面 commit**：本文件的那一个提交（票面装不下它自己的 sha —— 回报里给出）

**做法（一句话）**：`AppSession::export_baked_vmd(path)` 把**这个会话的动作**经**算子入口**
`run_operator("bake", …)`（与 CLI 的 `mmdm bake` **同一条路、同一批参数语义**）塌陷成纯 FK：
① 会话里的动作先物化成临时 VMD（仓库**唯一**的编码器 `TimelineSession::write_motion_bytes` =
`eval/vmd_draft.h` 的 `reproduce_motion`）；② 算子把产物写进临时目录（`<模型主干>_baked.vmd`
+ 它自己的 manifest）；③ 把**算子写出来的那份产物字节原样**搬到人选的路径（先写 `<path>.part` 再改名
⇒ 写盘失败**不留半个产物**），临时目录（含 manifest）删掉。`File → 导出烘焙 VMD` 的 `ticket` 5 → 0；
新 op `export-baked-vmd:<path>`（留空 = 走票 02 的 `ask_file()` 薄壳，新 kind =
`export-baked-vmd`，**保存类**）。状态栏在会话状态那一行**后面**接一句产物账。`key_widgets()`
（13/13）一个字都没动。

### 1. 交付物（与票面那张表的出入逐条说清）

| 文件 | 状态 | 作用 |
|---|---|---|
| `src/gui/app_session.h` | 改 | `WindowOpKind::ExportBakedVmd` + op 语法；`AppOutcome` 加导出那一条的账（算子 / 参数 / 物化的会话动作 / 产物 / 临时目录 / 状态栏那一句）；命令 `export_baked_vmd(path)` + 三个私有件 |
| `src/gui/app_session.cpp` | 改 | 上面那份的实现（导出那一段，含三个决定的理由）；**动作清单那一格 ticket 5 → 0**；`trigger_action()` 加一条分派（菜单那一项真的接上了） |
| `src/gui/shell.{h,cpp}` | 改 | ★ **偏离**：票面把"ticket 5 → 0"记在 `shell.{h,cpp}` 上，而那张表（`app_actions()`）住在 `app_session.cpp`（票 02 的票面也是这么记的）—— `shell.cpp` 里一个 ticket 数字都没有。本票对它的改动是：新 op 的分派 + 成功的**文件产物**命令在状态栏那一行后面追加产物账（路径 + 字节数 + sha256；没有产物的命令文本一个字都没变） |
| `src/gui/file_dialogs.{h,cpp}` | 改 | 新 kind `ExportBakedVmd`（保存类：`*.vmd`、默认名 `<模型主干>_baked.vmd`；目录必须在、目标不能是目录）—— 与票 02 的 `SaveProject` **同一套**判据（`is_save_kind()`） |
| `src/gui/main.cpp` | 改 | `--help` 与探针注释里的 op 列表加 `export-baked-vmd:<path>` |
| `tests/test_63_export_baked_vmd.py` | 新 | 29 条：逐字节对账 / 源文件逐位不变 + 产物只有一个 / 工程文件那条路 / 失败路径八条 / 契约 / 真资产 / **两条反证共用的判据函数** |
| `tests/test_59_window_wiring.py` | 改（别人的用例，见 §7） | 动作台账那一格 5 → 0；"14 项全触发"的正控多喂一个答案（导出现在是真的，要一个目标路径）；那条"未实现项不是死项"的用例改成"这一轮用完了" |
| `tests/test_60_file_actions.py` | 改（别人的用例，见 §7） | 动作台账那一格 5 → 0；13 → 14 项的计数；那条"票 05 继续点名拒绝"的上限用例翻过来 |
| `tests/test_61_outliner_and_properties.py` | 改（别人的用例，见 §7） | 两处"票 05 还是点名拒绝"的台账 / 上限断言翻过来 |
| `tests/test_62_viewport_timeline_binding.py` | 改（别人的用例，见 §7） | 一处"Export 那一格还是 5"的断言翻过来 |
| `docs/build/qt-gui.md` | 改 | 追加「导出烘焙 VMD 走算子（票 05）」一节 + 用例数那一行加 `tests/test_63_export_baked_vmd.py 29（票 05）` |

**写盘用哪一个（票面提示里点名要写清的）**：**用算子自己写出来的那份产物字节**。先把两条路读清楚了：
`reproduce_motion`（`eval/vmd_draft.h`）编码的是**会话那份草稿**（`draft_from_motion` +
`io::write_vmd_bytes`），它写不出烘焙的结果 —— 逐帧稠密的物理 / IK 键、帧 0 的 IK 关闭键、付与的
逆变换都是**算子算出来的**；拿它当产物就退回"未烘焙的 FK 直出"（那正是反证 A）。所以：**动作进**算子的那
一份用 `reproduce_motion`（唯一编码器，物化成临时 VMD），**产物出**的那一份用算子自己的
`io::write_vmd`，GUI 只把它**逐字节搬**到人选的路径（不重编码 ⇒ 与 CLI 的产物逐字节相同是**构造上**的）。
### 2. 判据①：与 CLI **逐字节相同**（原始输出）

两条命令（第一条是 GUI 的探针、第二条是 CLI 的同一条算子）：

```bat
rem GUI：无头（offscreen）建起**默认窗口**，导入夹具，然后点/触发「导出烘焙 VMD」
build\mmdm_gui.exe --window-probe ^
    --window-op open-model:assets\fixtures\single-joint-pendulum.pmx ^
    --window-op open-motion:assets\fixtures\single-joint-pendulum.vmd ^
    --window-op export-baked-vmd:build\logs\t63-manual.vmd
rem CLI：**同一条算子**、同一批参数语义（会话 profile=none ⇒ --physics off）
build\mmdm.exe bake --model assets\fixtures\single-joint-pendulum.pmx ^
    --motion assets\fixtures\single-joint-pendulum.vmd --output-dir build\logs\t63-cli ^
    --start 0 --end 40 --physics off
```

GUI 那一条的原始结论（`[STEP]` 那一行；**除了长指纹用 … 省略之外逐字照抄** ——
省略处是 `upload=/viewport=` 那两个 sha256，它们与判据无关；`message=` 之后是它的账）：

```text
[STEP] window op 2 export-baked-vmd:build/logs/t63-manual.vmd ok=1 status=ok action=export_baked_vmd command=export_baked_vmd log_delta=1 log_lines=3 upload=459c46be… viewport=459c46be… upload_vertices=24 upload_indices=72 upload_frame=0 state=has_session=1 has_model=1 has_motion=1 frame=0 start=0 end=40 load_end=40 undo_depth=0 undo_cursor=0 selected_bone=-1 selected_name='' bones=4 commands=3 model='単関節振り子' from_project=0 project='' upload_error=- message=导出烘焙 VMD 'build/logs/t63-manual.vmd'：产物 9398 字节 sha256=26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306；经**算子入口** run_operator("bake") 跑的是**同一条**算子（参数：end='40' model='assets/fixtures/single-joint-pendulum.pmx' motion='C:\Users\korac\AppData\Local\Temp\mmdm-export-baked-vmd-522b4e542ce0320b\session-motion.vmd' output-dir='C:\Users\korac\AppData\Local\Temp\mmdm-export-baked-vmd-522b4e542ce0320b' physics='off' start='0'）；交给算子的动作是**这个会话的动作**（物化 539 字节 sha256=2aa06659421b8070f52c62bfb29c9ce06808ccc2032a8cfc7ed3195b638c1f25，唯一编码器 reproduce_motion；与源动作逐字节相同=1）；★ 源 PMX / 源 VMD 一个字节都没写，产物目录里只多了产物那一个文件（算子的 manifest 写在临时目录里、随它删掉了）★
[STATUS] window op 2 path=build/logs/t63-manual.vmd from_queue=0 statusbar=会话：has_session=1 has_model=1 has_motion=1 frame=0 start=0 end=40 load_end=40 undo_depth=0 undo_cursor=0 selected_bone=-1 selected_name='' bones=4 commands=3 model='単関節振り子' from_project=0 project=''；导出烘焙 VMD：产物 'build/logs/t63-manual.vmd' 9398 字节 sha256=26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306
```

两条命令的产物（同一个 sha256，逐字照抄）：

```text
$ sha256sum build/logs/t63-manual.vmd build/logs/t63-cli/single-joint-pendulum_baked.vmd
26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306 *build/logs/t63-manual.vmd
26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306 *build/logs/t63-cli/single-joint-pendulum_baked.vmd
```

★ **同一个 sha256 = `26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306`（9398 字节）** ★

算子自己的日志行原样跟着探针打出来（与 CLI 打的是同一批 —— "真的跑了同一个算子"的字据；它们**不进**命令日志）：

```text
[INFO] bake: model '単関節振り子' (4 bones, 2 rigid bodies, 1 joints), motion '…\session-motion.vmd' (2 bone keys, 0 morph keys)
[INFO] bake: evaluated frames 0..40 (41 frames) x 4 bones | physics OFF: no stepper was supplied, so physics driven bones stay at their animated pose (profile 'stable', 2 substep(s), 0 step(s), gravity 0/-98/0)
[INFO] bake: key layout: 2 of 4 bones need per-frame keys (physics driver 1, physics child 1, ik link 0, deform-after-physics 0, append 0; categories overlap) | 1 FK bones keep the source motion's own 2 sparse keys | 1 bones have no keys at all (rest pose)
[INFO] bake: self-consistency iteration 1/8: max |dpos| = 4.243e-01, max rotation error = 2.458e-07 rad over 84 in-range keys
[INFO] bake: self-consistency iteration 2/8: max |dpos| = 0.000e+00, max rotation error = 0.000e+00 rad over 84 in-range keys
[INFO] bake: wrote …\single-joint-pendulum_baked.vmd (9398 bytes, sha256 26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306): 84 bone keys (82 on 2 per-frame-dense bones, 2 on 1 FK bones), 0 morph keys, 0 IK-off key(s) covering 0 IK bone(s)
[OK] bake (model '単関節振り子', 4 bones, frames 0..40, profile 'stable' v1, 2 substep(s), physics off)
```

* **参数语义**（会话 profile=`none` ⇒ `--physics off`）：`start=0` / `end=40` 是会话的
  **活**范围；`model` 是会话用的那个 PMX；`motion` 是**物化出来的会话动作**（539 字节，与源 VMD
  **逐字节相同** —— 夹具上 `carrier.matches_source=1`，所以 CLI 直接拿源 VMD 就是同一批字节）。
  别的 profile 的会话走 `--profile <名> --substeps <n> --physics on`（同一份映射里的一支）。
* **判据读的是盘上的字节**（Python 自己算 sha256），不是被测实现自报的数：`tests/test_63` 的
  `assert_exported_product()` 同时判 ①ok/status ②自报的账 ③盘上那份（存在 + 非零 + 字节数 + sha256）
  ④与**CLI 产物**的 sha256 逐字节相同 ⑤源文件逐位不变 ⑥产物目录里只多产物那一个。

### 3. 判据②：源 PMX / 源 VMD **一个字节都不动** + **产物只有一个文件**（原始输出）

```text
$ sha256sum assets/fixtures/single-joint-pendulum.pmx assets/fixtures/single-joint-pendulum.vmd   （导出**之前**）
（导出之后同一个命令，逐位相同；测试里两次都在同一跑里算：test_the_source_pmx_and_vmd_are_untouched / assert_exported_product 的 ⑤）
$ ls build/logs/t63-manual.vmd.part
ls: cannot access 'build/logs/t63-manual.vmd.part': No such file or directory      ← 没有 .part 残留
$ ls build/logs/ | grep -i vmd
t63-manual.vmd                                                                    ← 产物目录里只多了它一个（manifest 在临时目录里、随它删）
```

* 判据 ⑥（`test_only_the_product_landed_in_the_product_directory`）：产物专用子目录里
  `listing(导出后) − listing(导出前) == {产物那一个文件名}`；红了会点名多出来的东西（`.part` /
  manifest 落错地方）。
* `GUI 从不写源 VMD、从不写 .pmm`（ADR-0010）：这一条在导出这条路上是**结构**上的 —— 本命令只写
  ①临时目录里的 `session-motion.vmd`（它自己的临时件，随目录删）②人选路径上的产物。

### 4. 判据③：从**工程文件**打开的会话（动作内嵌）也能导出，且与"模型 + 动作"**逐字节相同**

```text
[STEP] window op 1 export-baked-vmd:build/logs/t63-from-project.vmd ok=1 status=ok … state=… from_project=1 project='build/logs/t63-proj.project.json' … message=导出烘焙 VMD 'build/logs/t63-from-project.vmd'：产物 9398 字节 sha256=26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306；经**算子入口** run_operator("bake") 跑的是**同一条**算子（参数：end='40' model='D:\…\build\logs\..\..\assets\fixtures\single-joint-pendulum.pmx' motion='…\session-motion.vmd' output-dir='…' physics='off' start='0'）；交给算子的动作是**这个会话的动作**（物化 539 字节 sha256=2aa06659…，唯一编码器 reproduce_motion；与源动作逐字节相同=1）；…
$ sha256sum build/logs/t63-from-project.vmd build/logs/t63-manual.vmd
26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306 *build/logs/t63-from-project.vmd
26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306 *build/logs/t63-manual.vmd
```

* 为什么两条路必然同一批字节：交给算子的是**这个会话的动作**（不是"源 VMD 文件"）—— 工程文件那条路**根本
  没有**源 VMD（动作内嵌在文件里），所以两条路都先走**同一条**编码器 `write_motion_bytes` 物化。
  测试里三条一起判：工程那条路 == 模型+动作那条路 == CLI 产物（`test_the_two_gui_paths_agree_byte_for_byte`）。
* 工程文件那条路的 `model` 是**解析之后**的路径（`build\logs\..\..\assets\…`）—— 与源文件是同一个
  文件（bake 自己规范化），产物逐字节相同这件事就是它的判据。

### 5. 失败路径（原始输出；每条：**点名 + rc 非零 + 不留半个产物**）

```text
$ … --window-op export-baked-vmd:build/logs/t63-manual/nosession.vmd            （没有会话）
[STEP] window op 0 export-baked-vmd:…/nosession.vmd ok=0 status=refused … message=导出烘焙 VMD：还没有会话（先新建工程 / 导入 PMX · VMD / 打开工程）—— 没有动作可塌陷成纯 FK，也没有半个产物可留下。

$ … --window-op open-model:<pmx> --window-op export-baked-vmd:…/nomotion.vmd    （只有模型、没有动作）
[STEP] … ok=0 status=refused … state=… has_model=1 … has_motion=0 … message=导出烘焙 VMD：这个会话里还没有动作（只有模型）—— 烘焙的是**这个会话的动作**，没有动作就没有东西可塌陷成纯 FK。先导入一个 .vmd，或者打开一个动作内嵌的工程文件。

$ … --window-op export-baked-vmd:build/logs/t63-manual/nodir/x.vmd             （目标目录不存在）
[STEP] … ok=0 status=refused … message=导出烘焙 VMD 'build/logs/t63-manual/nodir/x.vmd'：要写进去的**目录**不存在：'build/logs/t63-manual/nodir' —— 先建目录再导出；这一层**不**替你建目录，也**不留**下半个产物。
$ ls build/logs/t63-manual/nodir
ls: cannot access 'build/logs/t63-manual/nodir': No such file or directory       ← 目录没被建出来

$ … --window-op export-baked-vmd:build/logs/t63-manual/adir.vmd                （路径是一个目录）
[STEP] … ok=0 status=refused … message=导出烘焙 VMD 'build/logs/t63-manual/adir.vmd'：目标已经是一个**目录**，写不进去 —— 产物的路径要指向一个文件（这一层不猜你要写哪一个）。

$ … --window-op export-baked-vmd:build/logs/t63-manual/ro.vmd                  （路径被占用：目标是一个**只读**文件）
[FAIL] window op 2 export-baked-vmd:build/logs/t63-manual/ro.vmd：命令点名拒绝了（rc=1）：导出烘焙 VMD 'build/logs/t63-manual/ro.vmd'：把临时文件改名成产物失败：Access is denied.（临时文件已经删掉 —— **不留半个产物**；盘上原来那个文件一个字节都没动）
$ sha256sum build/logs/t63-manual/ro.vmd      （导出前 / 导出后各一次）
492997986dd5c1ae015ae1402d597fd1ecea467328fc1187cd2b585afc7855d7 *build/logs/t63-manual/ro.vmd
492997986dd5c1ae015ae1402d597fd1ecea467328fc1187cd2b585afc7855d7 *build/logs/t63-manual/ro.vmd   ← 逐位不变
$ ls build/logs/t63-manual/ | grep -i part    （空 —— 没有 .part 残留）
```

另外两条（对话框那一层，与票 02 **同一个**薄壳）：

```text
$ MMDM_FILE_DIALOG_ANSWERS=build/logs/t63-manual/wrapper-no-such-dir/half.vmd … --window-op export-baked-vmd:
[DIALOG] kind=export-baked-vmd what='导出烘焙 VMD' filter='VMD 动作 (*.vmd);;全部文件 (*)' source=queue-rejected path=build/logs/t63-manual/wrapper-no-such-dir/half.vmd
[STEP] … ok=0 status=refused … message=文件对话框（导出烘焙 VMD）：要写进去的**目录**不存在：… —— 先建目录再存；这一层**不**替你建目录，也**不留**下半个文件。

$ MMDM_FILE_DIALOG_ANSWERS=';' … --window-op trigger:mmdm_action_export_baked_vmd   （队列空）
[STEP] … ok=0 status=refused … message=文件对话框（导出烘焙 VMD）：答案队列**空了** … 不许静默当成「用户取消了」…
$ （没注入 + offscreen）… --window-op trigger:mmdm_action_export_baked_vmd
[STEP] … ok=0 status=refused … message=文件对话框（导出烘焙 VMD）：要一个**真**文件对话框，可是现在是**无头**（platform=offscreen）… ① 无头判据设 $MMDM_FILE_DIALOG_ANSWERS=… ② 真窗口（set QT_QPA_PLATFORM=windows）下这一项会弹真 QFileDialog。
```

* 八条失败路径的用例：`test_without_a_session_is_refused_by_name` /
  `test_without_a_motion_is_refused_by_name` /
  `test_a_target_directory_that_does_not_exist_is_refused_by_name` /
  `test_a_target_that_is_a_directory_is_refused_by_name` /
  `test_a_target_that_cannot_be_written_is_refused_and_leaves_nothing` /
  `test_a_target_directory_that_does_not_exist_is_refused_by_the_dialog_wrapper_too` /
  `test_an_empty_answer_queue_is_a_named_refusal` /
  `test_a_headless_menu_click_without_an_injection_refuses_by_name`。
  每条都判"不留半个产物"（产物不在盘上 + 没有 `<path>.part`）+ 源文件逐位不变。
### 6. 反证（**真做**：改源码 → 重建 → 红 → 还原 → 重建 → 绿；两条共用**同一个**判据函数）

两条都打在 `tests/test_63_export_baked_vmd.py` 的**同一个** `assert_exported_product()` 上
（A 红在第 ④ 条"与 CLI 的字节对账"、B 红在第 ③ 条"产物必须存在且字节数非零"）。

**反证 A：让 GUI 走"未烘焙的 FK 直出"（跳过烘焙算子）** —— 改动两处：
`const RunStatus status = run_operator("bake", …)` → `RunStatus::Ok`（**不跑算子**），
`product` 那一块 → `std::vector<std::uint8_t> product = motion_bytes;`（产物 = **未烘焙的**会话动作）。
重建（`BUILD_RC=0`）后：

```text
FAIL: test_the_gui_product_is_byte_identical_to_the_cli_product (…ProductMatchesTheCliByteForByteTest…)
★ 头号判据 ★（两条反证共用这个函数：A 红在第 ④ 条、B 红在第 ③ 条）。
AssertionError: '2aa06659421b8070f52c62bfb29c9ce06808ccc2032a8cfc7ed3195b638c1f25' != '26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306'
 : GUI 的产物与 CLI 那条命令的产物**不是逐字节相同**：
  GUI 2aa06659421b8070f52c62bfb29c9ce06808ccc2032a8cfc7ed3195b638c1f25
  CLI 26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306
  GUI : mmdm_gui.exe --window-probe --window-op open-model:assets/fixtures/single-joint-pendulum.pmx --window-op open-motion:assets/fixtures/single-joint-pendulum.vmd \
  CLI : mmdm.exe bake --model assets/fixtures/single-joint-pendulum.pmx --motion assets/fixtures/single-joint-pendulum.vmd --output-dir build/test-tmp/t63-export-baked-vmd/cli-out --start 0 --end 40 --physics off
FAIL: test_the_menu_item_goes_through_the_same_command_with_an_injected_answer (…)      ← 菜单那一项的字节对账（同一条规则）
FAIL: test_the_operator_own_log_lines_are_printed_verbatim (…)                          ← 算子被跳过 ⇒ 它的 [INFO] 行当然没有
FAIL: test_the_status_bar_reports_the_product_path_and_its_byte_count (…)               ← 状态栏里自报的 sha 也变成了 2aa06659…
```

（★ 如实说：A 这一跑一共 4 条红 —— 都指向同一件事"没跑算子"；**头号**那条就是票面要的字节对账，
红在第 ④ 条。上面是原始输出原文照抄。）

还原（把两处改回去）→ 重建 → 再跑：

```text
$ python tests/test_63_export_baked_vmd.py ProductMatchesTheCliByteForByteTest
Ran 10 tests in 1.236s

OK
```

**反证 B：让写盘失败被吞掉（返回 ok=1 但不写文件）** —— 改动一处：
`std::filesystem::rename(u8path(part_path), fs_target, fs_error)` →
`std::filesystem::remove(u8path(part_path), fs_error)`（把临时文件删掉当"写完了"；`ok=1` 照报）。
重建（`BUILD_RC=0`）后：

```text
FAIL: test_only_the_product_landed_in_the_product_directory (…)
AssertionError: Lists differ: [] != ['gui-product.vmd']
FAIL: test_the_gui_product_is_byte_identical_to_the_cli_product (…)
★ 头号判据 ★（两条反证共用这个函数：A 红在第 ④ 条、B 红在第 ③ 条）。
  File "…\tests\test_63_export_baked_vmd.py", line 229, in assert_exported_product
    test.assertTrue(os.path.isfile(path),
AssertionError: False is not true : 产物**不在盘上**：build/test-tmp/t63-export-baked-vmd/one/gui-product.vmd（期望 sha256=26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306）
ERROR: test_the_menu_item_goes_through_the_same_command_with_an_injected_answer (…)      ← sha256_of 打不开那个不存在的产物
Ran 10 tests in 1.726s

FAILED (failures=2, errors=1)
```

还原 → 重建 → 再跑：

```text
$ python tests/test_63_export_baked_vmd.py ProductMatchesTheCliByteForByteTest
Ran 10 tests in 1.241s

OK
```

* 还原之后 `grep -c "反证 A\|反证 B" src/gui/app_session.cpp` ⇒ `0`（源码里没有留下任何临时开关；
  与票 13/59/60 同一条纪律：反证**不**藏临时开关 —— 开关会让正控失去意义）。

### 7. 我改了谁、为什么（别人的用例）

**改的都是"票 05 还没做"这条台账 / 上限**（票 01 立的规矩、票 02/03/04 各自把它往下传）。本票到了 ⇒ 那几处
必须跟着走，否则它们会**因为"票 05 真的做了"而红**（这正是它们的设计）。四处，逐条：

| 文件 | 改了什么 | 为什么 |
|---|---|---|
| `tests/test_59_window_wiring.py` | ① 动作台账那一格 `ticket 5 → 0`；② "14 项全触发"的正控的答案队列多喂一个（导出要一个目标路径）；③ `test_the_unimplemented_items_refuse_with_their_ticket_number` → `test_there_is_no_unimplemented_item_left` | ①/② 不喂答案的话那一项在无头下会（正当地）点名拒绝 ⇒ 那条正控红；③ 那条守卫在本轮之后**没有实例**了（14 项全实现）—— 但它仍然会失败：名单里再出现"这一票还没做"、或探针报出任何 `status=not-implemented` 就红（**不是**空转） |
| `tests/test_60_file_actions.py` | ① 动作台账那一格 5 → 0；② `13 → 14` 项的计数；③ `test_the_ticket_05_action_still_refuses_by_name` → `test_the_ticket_05_action_is_now_real_and_has_its_own_judgement` | 同上；③ 原来钉的是"票 05 继续点名拒绝"（票 03 留下的**上限**：别人的票不许顺手做）—— 现在翻过来，退回去就红 |
| `tests/test_61_outliner_and_properties.py` | ① `test_the_action_ledger_moved_exactly_the_one_cell` 里"Export 那一格还是 5" → 0；② `test_the_export_ticket_is_still_the_other_tickets_business` → `test_the_export_ticket_has_its_own_judgement_now` | 同上（两处都是"票 05 还没做"的台账） |
| `tests/test_62_viewport_timeline_binding.py` | `test_the_action_list_is_untouched` 里"Export 那一格还是 5 + status=not-implemented" → ticket 0 + 不再是 not-implemented | 同上；这条用例的**本意**（票 04 没动动作清单的规模）不变：14 项、assemble/ledger/play 不是菜单项，都照旧 |

**没有改任何一条别人的判据的"牙"**：上面每一处的替身都仍然会失败（退回去 / 漂了 ⇒ 红），没有把它们改成
"永远绿"。`test_59` 31 条、`test_60` 27 条、`test_61` 35 条、`test_62` 24 条 —— 条数
一条都没变（替换方法，不删不加）。

### 8. 契约 / 计数账

* **动作清单只有那一格变**：`mmdm_action_export_baked_vmd` 的 `ticket` 5 → 0（其余 13 项一字
  不改）。双向判据在 `tests/test_63` 的 `test_the_action_ledger_only_changed_the_one_ticket_number`
  （探针报出来的集合 == 测试自己那份名单；逐项比 menu / command / ticket；显示文本里不许有「（票 N）」化石）。
  票 05 之后 **14 项全都是 `ticket=0`**（票 01 立的"未实现项不是死项"这条规矩这一轮用完了）。
* `--smoke-test` 仍 `key widgets=13/13` + `menus=File,Edit,View,Help`（`key_widgets()`
  **一条都没加**；本票的判据在 `test_the_smoke_test_contract_is_untouched`）。
* `--window-probe` 的"每条 trigger 恰好一行"继续：`test_the_export_action_is_wired_and_logs_exactly_one_line`
  （导出那一项 `log_delta=1`）与 `test_59` 的"14 项全触发"正控都绿。
* 新 op 写进语法与 `--help`（`test_the_new_op_is_named_in_the_grammar_and_in_the_help`）。
* **不许顺手做票 07**：拾取像素（`kGizmoSessionViewportWidth/Height` = 1280x800）、时间轴复位、
  `--window-shot` 一个字都没动（`src/gui/` 里没有它们的改动；`git diff --stat` 见 §10）。

### 9. 真资产（miku + lamb-long）**真的导出一次**并与 CLI 对账

```text
$ mmdm_gui.exe --window-probe --window-op open-model:../../tda/miku.pmx --window-op open-motion:../../lamb/lamb-long.vmd --window-op export-baked-vmd:build/logs/t63-real.vmd
[STEP] window op 2 export-baked-vmd:build/logs/t63-real.vmd ok=1 status=ok … state=has_session=1 has_model=1 has_motion=1 frame=0 start=0 end=7191 load_end=7191 … bones=206 model='Tda式ミク・アペンド' … message=导出烘焙 VMD 'build/logs/t63-real.vmd'：产物 83098461 字节 sha256=13560604de586c398dbe581b56a91c2c208cc07df10bdabda003a9dc9e040a62；…（物化 1718148 字节 sha256=45254aa350fc3b908b11a0bf611d9554fed411a64a898c7d7254abc6ed5e6ec7，唯一编码器 reproduce_motion；与源动作逐字节相同=0）；…
（real 2m28.325s）

$ mmdm_gui.exe --timeline-dump … --model ../../tda/miku.pmx --motion ../../lamb/lamb-long.vmd --profile none --timeline-scrub 0 --project-write-motion build/logs/t63-mat.vmd
45254aa350fc3b908b11a0bf611d9554fed411a64a898c7d7254abc6ed5e6ec7 *build/logs/t63-mat.vmd   ← 与 GUI 交给算子的那份**同一批字节**
$ mmdm.exe bake --model ../../tda/miku.pmx --motion build/logs/t63-mat.vmd --output-dir build/logs/t63-real-cli --start 0 --end 7191 --physics off
（real 2m22.333s）
$ sha256sum build/logs/t63-real.vmd build/logs/t63-real-cli/miku_baked.vmd
13560604de586c398dbe581b56a91c2c208cc07df10bdabda003a9dc9e040a62 *build/logs/t63-real.vmd
13560604de586c398dbe581b56a91c2c208cc07df10bdabda003a9dc9e040a62 *build/logs/t63-real-cli/miku_baked.vmd
```

* 测试里（`RealAssetsTest`，`Ran 3 tests in 290.739s / OK`）：
  `[T63] 真资产：GUI 83098461 字节 sha256=13560604de586c398dbe581b56a91c2c208cc07df10bdabda003a9dc9e040a62 == CLI 83098461 字节 sha256=13560604de586c398dbe581b56a91c2c208cc07df10bdabda003a9dc9e040a62`
* ★ **如实登记一条**：`.dsh/lamb/lamb-long.vmd` 的会话动作**不能**逐字节复现
  （`carrier.matches_source=0`，物化出来 1718148 字节 vs 源 1718148 字节但内容不同）⇒ CLI 那一侧
  对账必须喂**同一批**物化出来的字节（`--timeline-dump --project-write-motion` 走的是**同一条**编码器
  `write_motion_bytes`）。这不是"放宽判据"：它判的正是"同一个会话的动作 + 同一条算子 ⇒ 同一份字节"。
* 两个资产都**没有**提交（`.dsh/` 已 gitignore）；缺了 ⇒ `require_miku()` / `require_lamb()`
  **红**（带 bowlroll 取回命令与密码来源），**不** skip。
### 10. 全量（原始输出行）+ 计数账

```text
$ MSYS_NO_PATHCONV=1 cmd /c "tools\pack.bat" --build-only
PACK_RC=0
[OK] portable build only
$ MSYS_NO_PATHCONV=1 cmd /c "tools\test.bat"
Ran 1445 tests in 961.522s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1445 个用例全部通过
TEST_RC=0
```

* 账：`1416`（票 04 收口后的实测：`Ran 1416 tests in 663.532s / OK`）+ **29**（本票的新模块
  `tests/test_63_export_baked_vmd.py`）= **1445** ⇒ 与全量一致。
* **改过别人的用例但一条都没删/没加**：`test_59` 31 · `test_60` 27 · `test_61` 35 ·
  `test_62` 24 —— 与票 04 之后**一模一样**（§7 那四处是"替换方法"）。
* 逐模块复核（本票改了 `src/gui`，挑相邻的再跑一遍，全部 `OK / 跳过 0 条`）：
  `test_59` 31 · `test_60` 27 · `test_63` 29。
* 真资产那两条（`require_miku()` / `require_lamb()`）本轮**真的跑了**（`.dsh/tda/miku.pmx`
  与 `.dsh/lamb/lamb-long.vmd` 都在）；缺了就是红、不是 skip，也没有提交这两个文件。
* `[SKIP-CENSUS] 跳过 0 条`（没有新增 skip；本票一条 `skipTest` 都没写）。
* `git diff --stat`（实现 commit 之前）：`src/gui/` 六个文件 + 四个别人的用例 + 文档 + 本票面
  + 新模块；`src/gui` 里**没有**票 07 的三件事（拾取像素 / 时间轴复位 / `--window-shot`）。

### 11. 没做成的事 / 没手工看到的东西 / 偏离登记

1. **真窗口里没有人点过这一项**：本轮的原始输出全是 `offscreen`（无头）+ 注入队列。真 `QFileDialog`
   那条路只做了行为实验（票 02 已披露同一件事：不注入时它真的开框并阻塞到被 `timeout` 杀掉），本票
   **没有**新的手工证据 —— "人点对话框"这条留给票 06 的便携包验收。
2. **GUI 不落地 manifest.json**（算子顺手写的那份在临时目录里、随它删）—— 这是**有意的**（ADR-0010 的交付面
   就是"未修改的 PMX + 一份烘焙 VMD"），但如实说：CLI 那条命令的输出目录里会多一个 `manifest.json`，
   所以"产物目录里只多产物那一个文件"这条判据只在 **GUI** 那一侧判（CLI 那一侧不做这个断言）。
3. **临时目录在"进程被杀掉"时会留下一层**：`%TEMP%\mmdm-export-baked-vmd-<目标路径 sha256 前 16 位>`
   每次导出前先清掉同名的那一层（同一个目标不会越积越多），但没有做"退出时清理"（那是另一件事）。
4. **profile 映射只走两条路**：会话 `profile=none` ⇒ `--physics off`；别的 profile ⇒
   `--profile <名> --substeps <n> --physics on`。★ GUI 会话**今天**只有 `none`
   （`kAppSessionProfile`）⇒ **"别的 profile"那一支没有用例**（登记为没被判据看着的一支）。
5. **"写盘失败"这条用只读目标文件**（`rename` 被拒）来造；没有模拟"盘满"（那要造一个填满的卷）。
   `write_binary_bytes` 自己的失败分支（打不开 / 写不进）没有单独的用例 —— 它由同一个 `.part`
   路径兜住（登记）。
6. **没有做"用户选范围"**：`end` 传的是会话的**活**末帧（= 物化出来的动作的最后一键）；票面没有这个要求。
7. `--gizmo-*` / `--timeline-*` / `--viewport-*` / `--window-probe` 的旧 schema 一个字没动：
   新东西是一个 op（`export-baked-vmd:<path>`）、一条 `[DIALOG]` 行的新 kind、以及导出的那些
   `[INFO] bake:` notes（notes **不进**命令日志）。
8. **主检出的 HEAD 没动**（它自己从 `3e6d25d` 起）；`.dsh/wt/t-gui0{1,2,3,4}` 一个字没动；
   提交前 `git status --short` 只有本票的文件。
9. **没新增 skip**：全量 `[SKIP-CENSUS] 跳过 0 条`（见 §10）。





### 12. 收（tech lead 的独立验收，在主检出 master 上）

**合并**：`4dcfabb`（no-ff；基线 `3e6d25d`）。全量在**主检出**上自己跑了一遍
（`tools\build.bat` → `tools\pack.bat --build-only` → `tools\test.bat`，日志 `build/logs/gui05-accept.log`）：

```text
BUILD_RC=0
PACK_RC=0
Ran 1445 tests in 1027.512s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1445 个用例全部通过
TEST_RC=0
```

**计数账**：1416（票 04 收口后的实测）+ 29（本票新模块）= **1445 实测** ⇒ 与票面一致。四个被改的用例文件
**用例数一条没变**（我逐个数的：`test_59` 31 / `test_60` 27 / `test_61` 35 / `test_62` 24），改的是"票 05 还没做"
那几格台账与上限。

**我自己把"逐字节相同"这件事重做了一遍**（不听票面）：

```text
GUI  build\mmdm_gui.exe --window-probe --window-op open-model:…pmx --window-op open-motion:…vmd \
                        --window-op export-baked-vmd:build/logs/accept05-gui.vmd          rc=0
CLI  build\mmdm.exe bake --model …pmx --motion …vmd --output-dir build/logs/accept05-cli \
                        --start 0 --end 40 --physics off                                   rc=0
GUI 产物 9398 字节  sha256=26bce40f68bee1bb…
CLI 产物 9398 字节  sha256=26bce40f68bee1bb…   ⇒ **BYTE IDENTICAL: True**
源 PMX / 源 VMD 导出前后**逐位不变**：True
产物目录里 GUI 只多那一个 `.vmd`（`.part` 改名之后没留下半点）；CLI 那份按它自己的形状另有一个 manifest.json
```

**我读实现看到的**（与本票的纪律对齐）：导出走的是 `run_operator("bake", …)` —— 与 CLI **同一个入口**（ADR-0007），
参数语义同源；落盘是写 `<path>.part` 再改名（中途失败就删 `.part` ⇒ 不留半个产物），算子自己的 `manifest.json`
落在**临时目录**里、随临时目录一起删（ADR-0010 的交付面就是"未修改的 PMX + 一份烘焙 VMD"）。

**我接受的披露**（§11）：真窗口里没有人手点过文件对话框（那要等票 06 的包交到人手里点）；
GUI **有意**不落地 manifest.json（判据只在 GUI 侧判，与 CLI 的形状差异是设计而非疏漏）；进程被杀时可能留一层临时目录；
非 `none` profile 那一支没有用例（窗口会话今天只有 `profile=none`）；"盘满"没模拟（写盘失败用只读目标造）。
