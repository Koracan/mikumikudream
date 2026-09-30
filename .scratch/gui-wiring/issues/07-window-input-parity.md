# 07: 窗口的输入口径统一（拾取也用视口像素 + 清空会话时控件不复述旧状态）

**What to build:** 让**输入**与**显示**都用**同一份**像素来源：视口拾取（`GizmoSession` 的相机 / 像素射线）用控件的真几何，不再用票 01 那个常数；`新建工程` 之后时间轴控件不再复述上一次的帧与滑块。再补一张"给眼睛看"的真窗口图（装了模型、擦到某一帧）。

**Blocked by:** 05（它先动 `app_session` / `shell`；本票接着走，免得两票在同一批文件上打架）

**Status:** done（实现 commit `9b03647`；逐条验收的原始输出、三条反证的红/绿、计数账、`test_61` 新旧像素与差额、以及没做成的事都在下面 §Comments）

## 为什么（这两条都是票 04 §7 如实登记的缺口，不是新发现）

1. **拾取的像素仍是 1280x800**（票 04 只把**装配**换成真控件像素）：`GizmoSession` 的 request 宽高决定它的相机 aspect ⇒ 像素射线与视口**画出来的**那一套不是同一个 aspect —— 在真窗口里点一根骨，**点中的可能是另一根**。这是**用户看得见**的缺陷（"我明明点在手上，选中的是别处"），不是内部整洁问题。
   票 04 没改它，理由是"改它会挪动票 03 的 pick 像素输入（`test_61` 的 `PICK_PIXEL=(640,780)`）"—— 那条**不是**理由：那组数是**我们在旧 aspect 下量出来的**，改了来源就该**连数量一起更新**，并在票面把差额讲清楚（本仓的纪律：被钉住的数要两端一起改，且变化要有账）。
2. **`新建工程` 之后时间轴控件仍显示上一次的 frame / 滑块位置**（票 04 的探针原文 `[TIMELINE] matched=0 has_session=0`）：会话已经空了，控件还在复述旧状态 —— 这正是"控件与结论必须是同一份"的反面。
3. **一张给眼睛的图**：票 04 看到的三张图里，**没有一张**是"MainWindow + AppSession 这条路**装着模型**的真窗口"（`--screenshot` 那张视口是空的；`--gizmo-shot` 那张是票 18 的会话画的）。补一张（`--window-shot <png>`，只在 `--window-probe` 下、真窗口才有意义）—— ★它不是判据★，只是"看起来对"的核对。

## 交付物

| 文件 | 作用 |
|---|---|
| `src/gui/shell.{h,cpp}` | 像素来源**唯一一处**：`sync_viewport_size()` 把控件几何同时交给**装配**与**拾取**（`AppSession` 只认调用方给的这一对） |
| `src/gui/app_session.{h,cpp}` | `GizmoSession` 的 request 用同一对像素；`new_project` 之后把控件侧状态复位（时间轴游标 / 面板 / 选择） |
| `src/gui/timeline_panel.{h,cpp}` | `detach_session()` 之后**不复述**旧帧（显示"没有会话"而不是上一次的帧号） |
| `src/gui/main.cpp` | `--window-shot <png>`（真窗口 + 有会话时才有图）；探针把"拾取用的像素"与"装配用的像素"**并排打出来** |
| `tests/test_64_window_input_parity.py`（新） | 正控 + 反证 + 像素来源的一致性判据 |
| `docs/build/qt-gui.md`（追加一节） | 像素的来源与两处用途、`--window-shot` 不是判据、为什么 `test_61` 的像素被更新了 |
| `tests/test_61_outliner_and_properties.py`（改**数**） | `PICK_PIXEL` 按新 aspect **重算**（不是"改成另一个魔法数"：要在注释里写清它是怎么由像素算法得出的），票面解释差额 |

## 验收清单

- [x] **同一对像素**：装配与拾取用的是同一对宽高（探针并排打印，判据比它们**逐字相同**；只要有一处回落到常数 ⇒ 红）—— §2① 原始输出，反证 A/B 见 §3。
- [x] **真窗口**（`QT_QPA_PLATFORM=windows`）：在一根已知骨**投影到的像素**上拾取 ⇒ 命中**那一根**（判据用投影算出来的像素，不是手抄的魔法数）；把拾取尺寸改回 1280x800 ⇒ 必须**红**（而且要点名"命中的是另一根"）—— §2② 原始输出 + §3 反证 A/B（**A 的实测是"一根都不命中"**，"另一根"的形态由 B 打出来：`命中的却是 #2 '棒'`；两句都如实贴了）。
- [x] **`新建工程` 之后**：时间轴控件显示"没有会话"（不再显示旧帧/旧滑块），面板与大纲同样复位；判据 `[TIMELINE] matched=1 has_session=0`；把它改回旧行为 ⇒ 红 —— §2③ + §3 反证 C。
- [x] **给眼睛的图**：真窗口 + 装载模型 + 擦到第 5 帧的 PNG（票面里贴路径、宽高、字节数、颜色数）；**明确写清它不是判据**、不存基线、不进 `tools\test.bat` 的判定 —— §2④。
- [x] 失败路径：没有会话就拾取 / 没有会话就要图 / 尺寸为零 ⇒ 点名拒绝 —— §2⑤。
- [x] 契约：`key widgets=13/13` 不变（本票不该加控件）；动作清单 14 项一字不动；不许新增 skip —— §2⑥ + §4 计数账。
- [x] 全量 ⇒ `OK` + `[SKIP-CENSUS] 跳过 0 条`；票面写**计数账**与 `test_61` 那几处像素的**新旧值 + 为什么** —— §4 + §5。

## 纪律

1. **一份 Scene**（票 03 归一的结果）与**一份像素**（本票）：两处都不许出现第二个来源。
2. 真窗口那条路要**真的跑一次**并把原文贴出来；截图只给眼睛，不当判据。
3. ADR-0009 的擦洗语义、装配的唯一实现（`build_viewport_scene_from_session`）、唯一一套蒙皮 —— 一个字都不许动。
4. 有源码改动就重新构建；需要 miku / lamb 的用例缺了就**红**（不 skip、不提交）。

## Comments

**实现 commit**：`9b03647`（分支 `impl/gui07-window-input-parity`，worktree `.dsh/wt/t-gui07`，基线 `master @ 4dcfabb`）。
**票面 commit**：本文件这一次提交（票面装不下它自己的 sha —— 回报里给出）。
主 checkout 的 HEAD 与别的 worktree **一个字没动**（本票只在 `.dsh/wt/t-gui07` 里提交）；票 06 的活没碰。

### 1. 做了什么（交付物 → 落在哪）

| 文件 | 作用 |
|---|---|
| `src/gui/shell.{h,cpp}` | `sync_viewport_size()`（每条命令之前 + 窗口缩放时）把控件自己的 `width()/height()` 交给 `AppSession` —— **唯一**一处像素来源；`$MMDM_WINDOW_ZERO_VIEWPORT=1` 是**测试注入**（默认关，生效时打一行 `[WARN]` 点名它），故意交一对 0x0 |
| `src/gui/app_session.{h,cpp}` | `gizmo_request_for(..., viewport_width, viewport_height)` 用调用方那一对（**没有**常数，`kGizmoSessionViewportWidth/Height` 两个常数**删掉**）；`set_viewport_size()` **同时**喂装配与 `gizmo_.set_viewport_size()`；`load()/load_project()` 在像素还是 0x0 时**点名拒绝** |
| `src/gui/gizmo_session.{h,cpp}` | `set_viewport_size()` / `viewport_width()` / `viewport_height()`；`pixel_ray()` 与 `hit_test()` 在 0x0 时**点名拒绝**（不拿常数顶上） |
| `src/gui/timeline_panel.cpp` | `detach_session()` 复位控件侧状态（游标 / 范围 / 装载记录 / 播放 / 上一帧指纹 / 滑块 `0..0`）；没有会话时活标签直说"没有会话" |
| `src/gui/properties_panel.cpp` | 没有骨可显示时七个数值框归零（仍禁用），不再复述上一根骨的数 |
| `src/gui/main.cpp` | 新 `[PIXELS]` 与 `[TIMELINE-LIVE]` 两行；`--window-shot <png>`（三条前置 + 点名拒绝）；`--help` 写清它**不是判据** |
| `tests/test_64_window_input_parity.py`（新，24 条） | 六组：同一对像素 / 新建工程复位 / 真窗口拾取 / 给眼睛的图 / 失败路径 / 契约；判据函数 `ProbeCase.assert_window_input_invariant` **一个**，正控与三条反证共用 |
| `tests/test_61_outliner_and_properties.py` | `PICK_PIXEL` / `DRAG_TO` / `DRAG_OP` 从**常数**改成**运行时由算法算出来**（见 §5）；条数 35 → 35 |
| `docs/build/qt-gui.md` | 追加"窗口的输入口径（票 07）"一节（来源与两处用途 / 真窗口拾取 / 新建工程复位 / `--window-shot` 不是判据 / 为什么 `test_61` 的像素被更新）+ 用例数表加一行 |

### 2. 逐条验收的原始输出

#### ① 同一对像素：`[PIXELS]` 并排打出来，判据**逐字相同**

```text
$ QT_QPA_PLATFORM=offscreen build\mmdm_gui.exe --window-probe ^
      --window-op open-model:assets/fixtures/pendulum-free.pmx ^
      --window-op open-motion:assets/fixtures/pendulum-free.vmd --window-op pick:359,581
[PIXELS] window op 0 widget=718x665 assembly=718x665 picking=718x665 matched=1 assembly_aspect=1.07969928 picking_aspect=1.07969925
[PIXELS] window op 1 widget=718x665 assembly=718x665 picking=718x665 matched=1 assembly_aspect=1.07969928 picking_aspect=1.07969925
[STEP]   window op 2 pick:359,581 ok=1 status=ok action=pick command=pick log_delta=1 ... selected_bone=1 selected_name='支点' ... message=选中骨 #1 '支点'（视口拾取与大纲点行落地的是**同一个** selected_bone、同一个结论）；像素 (359, 581)：候选 4 根 / 命中 1 根、判据 bone、t=45.8911743
[PIXELS] window op 2 widget=718x665 assembly=718x665 picking=718x665 matched=1 assembly_aspect=1.07969928 picking_aspect=1.07969925
```

* 判据：`widget == assembly == picking`（三个 `WxH` **整数**逐字相同）而且都不是 `0x0` ⇒ `matched=1`。两个 aspect 印出来只作**诊断**：装配按 float 算、探针回读成 double 打出来，末位会差 1 ulp（`1.07969928` vs `1.07969925`）—— 判据**不比** aspect 字符串。
* 为什么不能靠上传字节的指纹判：指纹只覆盖顶点 / 索引字节，**不含相机矩阵** —— "画的是另一台相机"在指纹上**看不见**（票 04 §7 的原话）。
* 测试里还钉了"这个像素**不是** 1280x800"（否则这条判据会空转）。

#### ② 真窗口（`QT_QPA_PLATFORM=windows`）：在骨**投影到的**像素上拾取

```text
$ QT_QPA_PLATFORM=windows build\mmdm_gui.exe --window-probe ^
      --window-op open-model:assets/fixtures/pendulum-free.pmx ^
      --window-op open-motion:assets/fixtures/pendulum-free.vmd --window-op pick:375,568
[INFO]   gui window probe: platform=windows window=1280x800 viewport=750x651 key widgets=13/13 menus=File,Edit,View,Help
[PIXELS] window op 0 widget=750x651 assembly=750x651 picking=750x651 matched=1 assembly_aspect=1.15207374 picking_aspect=1.15207373
[PIXELS] window op 1 widget=750x651 assembly=750x651 picking=750x651 matched=1 assembly_aspect=1.15207374 picking_aspect=1.15207373
[STEP]   window op 2 pick:375,568 ok=1 status=ok action=pick command=pick log_delta=1 log_lines=3 upload=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 viewport=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 upload_vertices=24 upload_indices=72 upload_frame=0 state=has_session=1 has_model=1 has_motion=1 frame=0 start=0 end=0 load_end=0 undo_depth=0 undo_cursor=0 selected_bone=1 selected_name='支点' bones=4 commands=3 model='振子90' from_project=0 project='' upload_error=- message=选中骨 #1 '支点'（视口拾取与大纲点行落地的是**同一个** selected_bone、同一个结论）；像素 (375, 568)：候选 4 根 / 命中 1 根、判据 bone、t=45.8878632
[PIXELS] window op 2 widget=750x651 assembly=750x651 picking=750x651 matched=1 assembly_aspect=1.15207374 picking_aspect=1.15207373
[OK]     gui window probe: actions=14 ops=3 log_lines=3 viewport=750x651 uploads=2 ledger=real（每条 trigger 恰好一行；会话状态、要上传的那批字节的 sha256 与真上传账本见上）
```

* 那个像素**不是手抄的魔法数**：`--gizmo-dump` 在**同一个** `--viewport-size 750x651` 下报出 `handle_hit.pivot_screen = [375, 568.456482]`（骨 #1 '支点' 头部世界位置在会话相机下的屏幕投影；投影的唯一实现在 `gui/gizmo.h`，与拾取的反解同一组矩阵项），取整成 `(375, 568)`；视口尺寸从 `--smoke-test` 的 `mmdm_viewport size=750x651` 现读（**另一条**独立来源），再喂给 dump。测试里两条断言都真的查：像素落在视口里、并且是**会话报的** `viewport_width()/height()` 那一对。
* 反证 A / B（同一判据函数）见 §3 —— A 把拾取改回 1280x800、B 改成另一个常数 718x665。

#### ③ `新建工程` 之后：控件不复述旧状态

```text
$ QT_QPA_PLATFORM=offscreen build\mmdm_gui.exe --window-probe ^
      --window-op open-model:assets/fixtures/single-joint-pendulum.pmx ^
      --window-op open-motion:assets/fixtures/single-joint-pendulum.vmd ^
      --window-op select:1 --window-op frame:5 --window-op trigger:mmdm_action_new_project
[TIMELINE]      window op 3 slider=5 frame=5 session_frame=5 matched=1 start=0 end=40 load_end=40 playing=0 has_session=1 cache=hit error=-
[TIMELINE-LIVE] window op 3 no_session=0 frame_label=帧 5 / [0..40] time_label=t = 0.16666666666666666 s（= 5 帧 / 30 fps） data_label=帧 5：cache=hit bone=280cf1ced8e6e919 vertex=28fad4524f8c31c3 fingerprint=b36b629f3e661631 slider=5 range=0..40
[STEP]   window op 4 trigger:mmdm_action_new_project ok=1 status=ok action=mmdm_action_new_project command=new_project log_delta=1 log_lines=5 ... state=has_session=0 has_model=0 has_motion=0 frame=-1 ... selected_bone=-1 selected_name='' bones=0 commands=5 ... message=新建工程：会话回到空（模型 / 动作 / 撤销栈 / 选择都清掉）
[PROPS]  window op 4 bone=-1 name='' frame=0 has_bone=0 fields=7 matched=1 live=[px:0,py:0,pz:0,rx:0,ry:0,rz:0,rw:0] conclusion=[px:0,py:0,pz:0,rx:0,ry:0,rz:0,rw:1] pose_line=还没有会话：File → 新建工程 / 导入 PMX · VMD
[OUTLINE] window op 4 rows=0 session_bones=0 rows_matched=0 selected_row=-1 row_bone=-1 conclusion_bone=-1 selected_name='' matched=1
[TIMELINE]      window op 4 slider=0 frame=0 session_frame=-1 matched=1 start=0 end=0 load_end=0 playing=0 has_session=0 cache=none error=-
[TIMELINE-LIVE] window op 4 no_session=1 frame_label=没有会话 time_label=没有会话 data_label=没有会话：File → 新建工程 / 导入 PMX · VMD（时间轴只读会话，没有会话就没有可擦洗的帧） slider=0 range=0..0
```

* 判据 `[TIMELINE] matched=1 has_session=0` **加上** `[TIMELINE-LIVE]` 里控件**活标签的原文**（`frame_label=没有会话`、滑块 `0`、范围 `0..0`）—— 判据读的是屏幕上那几个字的原文，不是探针自己算的 0/1。
* 面板那一半：`has_bone=0`、七个数值框 `px..rw` 全是 `0`（票 03 的旧行为是**复述上一根骨**的数）；大纲 0 行、`row_bone=-1`。
* 旧行为（反证 C 的原文，见 §3）：`[TIMELINE] window op 4 slider=5 frame=5 session_frame=-1 matched=0 start=0 end=40 load_end=40 playing=0 has_session=0 cache=none error=-` —— 会话空了，控件还在复述第 5 帧与滑块 5（票 04 的 `matched=0` 就是这个）。

#### ④ 给眼睛的图（★ 不是判据 ★）

```text
$ set QT_QPA_PLATFORM=windows
$ build\mmdm_gui.exe --window-probe ^
      --window-op open-model:assets/fixtures/single-joint-pendulum.pmx ^
      --window-op open-motion:assets/fixtures/single-joint-pendulum.vmd --window-op frame:5 ^
      --window-shot build/test-tmp/t64-window-input-parity/window-shot-frame5.png
[STEP]   window op 2 frame:5 ok=1 status=ok ... upload_frame=5 state=has_session=1 ... frame=5 start=0 end=40 ... bones=4 ... model='単関節振り子'
[TIMELINE] window op 2 slider=5 frame=5 session_frame=5 matched=1 start=0 end=40 load_end=40 playing=0 has_session=1 cache=hit error=-
[PIXELS] window op 2 widget=750x651 assembly=750x651 picking=750x651 matched=1 assembly_aspect=1.15207374 picking_aspect=1.15207373
[SHOT] --window-shot build/test-tmp/t64-window-input-parity/window-shot-frame5.png：下面那一行是**产物本身**（★不是判据★：不比对像素、不存基线、不进 tools\test.bat 的判定 —— 它只用来"看起来对"地核对）
[OK] gui screenshot: path=D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-gui07\build\test-tmp\t64-window-input-parity\window-shot-frame5.png size=1280x800 requested=1280x800 bytes=85712 sha256=0878371b532b710d93982a1c50240cb5d82d44e4d49d7280c55bd6e53e7e3c9b colors=284 nonblank=true scaled=1 platform=windows fontdir=none
[INFO] --window-shot 不是判据（验收 = --smoke-test + --window-probe）：这张 PNG 只用来"看起来对"地核对；换机器时像素本来就不一样 —— 不比对、也没有基线。
```

* 路径 `build\test-tmp\t64-window-input-parity\window-shot-frame5.png`、**1280x800**、**85712 字节**、sha256 `0878371b…`、**colors=284**、`nonblank=true`、`platform=windows`、`scaled=1`（窗口 1280x800，视口 750x651 —— 所以这张图是**缩放过的窗口**，不是视口）。
* **我用眼睛看过**（读图工具，不是猜）：菜单栏 文件 / 编辑 / 视图 / 帮助；左边"大纲"树里是 `単関節振り子`（PMX 模型）+ 4 行骨（全ての親 / 支点 / 棒 / 先端，类型"骨"）；右边"属性"是 `model '単関節振り子'`、`第 5 帧 / 末帧 40（装载记录 40）`、`撤销 0/0`、`未选中骨`、`4 根骨`，七个数值框都显示 `0.000000` 且是灰的（没有选中骨 ⇒ 票 07 起归零，票 03 的旧行为是复述上一根骨）；**中间视口几乎是黑的**，只有中间偏下一小块浅色（这个夹具只有 4 根骨 / 24 个顶点，相机又看 `(0, 8, 0)`，所以在 750x651 里就那么大一点）；底部时间轴是"播放"按钮 + 滑块停在 5 + `帧 5 / [0..40] t = 0.16666666666666666 s（= 5 帧 / 30 fps）` + `帧 5：cache=hit bone=280cf1ced8e6e919 vertex=28fad4524f8c31c3 fingerprint=b36b629f3e661631`；最底一行状态栏是会话状态（`has_session=1 … model='単関節振り子'`）。
* **它不是判据**：不比对像素、不存基线 PNG、不进 `tools\test.bat` 的判定（判据只有 `--smoke-test` 与 `--window-probe`）。它落在 `build/test-tmp/…`（临时目录）；测试里另有一条断言钉"这个文件**没有**被 git 跟踪"（被跟踪就成了基线）。它存在的唯一理由是票 04 §7 那句话：那三张图里**没有一张**是"装着模型的真窗口"。

#### ⑤ 失败路径：三条点名拒绝（都 rc≠0、都不留半个产物）

```text
$ QT_QPA_PLATFORM=offscreen build\mmdm_gui.exe --window-probe --window-op pick:10,10
[STEP] window op 0 pick:10,10 ok=0 status=refused action=pick command=pick log_delta=1 ... selected_bone=-1 ... message=视口拾取 (10, 10)：还没有会话（先新建工程 / 导入模型）—— 拾取要的是求值器算出来的骨骼世界位置

$ QT_QPA_PLATFORM=windows build\mmdm_gui.exe --window-probe --window-op trigger:mmdm_action_new_project --window-shot build\test-tmp\...\must-not-exist.png
[FAIL] --window-shot：**还没有会话**（先 File → 新建工程 / 导入 PMX · VMD，或者 --window-op open-model:<pmx> --window-op open-motion:<vmd>）—— 票 04 §7 登记的缺口正是"没有一张图是**装着模型**的真窗口"。

$ MMDM_WINDOW_ZERO_VIEWPORT=1 QT_QPA_PLATFORM=windows build\mmdm_gui.exe --window-probe ^
      --window-op open-model:assets/fixtures/single-joint-pendulum.pmx ^
      --window-op open-motion:assets/fixtures/single-joint-pendulum.vmd --window-op frame:5 ^
      --window-shot build\test-tmp\...\must-not-exist-zero.png
[WARN] $MMDM_WINDOW_ZERO_VIEWPORT=1 已注入：sync_viewport_size() 交出去的是 0x0（视口控件的真几何被故意丢掉）—— 这是**测试注入**，不是正常路径；装配 / 拾取 / --window-shot 都该**点名拒绝**。
[FAIL] --window-shot：视口的**真控件像素**是 0x0（尺寸为零）—— 控件还没布局出来 ⇒ 这张图没有意义。（票 07：装配与拾取用的是同一对；0x0 一律点名拒绝，不拿常数顶上。）
（三次都没有写出文件：目录里只有 window-shot-frame5.png 与两个 --gizmo-dump 的 json）
```

尺寸为零还有一条**装配 / 装载**那条路（注入 0x0）：

```text
$ MMDM_WINDOW_ZERO_VIEWPORT=1 QT_QPA_PLATFORM=offscreen build\mmdm_gui.exe --window-probe ^
      --window-op open-model:assets/fixtures/pendulum-free.pmx --window-op assemble
[FAIL] 打开模型 'assets/fixtures/pendulum-free.pmx' 失败：视口的**真控件像素**还没交给会话（现在 0x0）：拾取（像素 -> 射线）与装配（相机矩阵的 aspect）用的是**同一对**（票 07），没有它两处都算不出来 —— 调用方（MainWindow）在每条命令之前 set_viewport_size()。
[PIXELS] window op 0 widget=718x665 assembly=0x0 picking=0x0 matched=0 assembly_aspect=1.60000002 picking_aspect=-
[PIXELS] window op 1 widget=718x665 assembly=0x0 picking=0x0 matched=0 assembly_aspect=1.60000002 picking_aspect=-
```

* `matched=0` 在这里是**对的**（"没有像素"不许被当成绿）：测试钉的是"拾取那一对必须是 0x0、而且 matched 必须是 0"。`assembly_aspect=1.60000002` 是"没有场景可装配"时那个默认值，只作诊断 —— `[PIXELS]` 的判据只看三个整数。
* `--window-shot` 单独给（没有 `--window-probe`）⇒ rc=1 点名要 `--window-probe`；`--window-shot` 后面不给路径 ⇒ rc=2 点名 `--window-shot`（两条都在 `test_64` 里）。

#### ⑥ 契约（一个字没动）

```text
$ QT_QPA_PLATFORM=offscreen build\mmdm_gui.exe --smoke-test
[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=1280x800, key widgets=13/13（尺寸+可见性检查 8 个）, menus=File,Edit,View,Help, top-level widgets=6
$ QT_QPA_PLATFORM=offscreen build\mmdm_gui.exe --window-probe --window-op trigger:mmdm_action_new_project | grep -c "^\[OK\]   window action"
14
```

* `key widgets=13/13`（**没有新控件**：本票的判据全在既有控件与探针的行上）；动作清单 **14** 项一字不动（`--window-shot` 是**模式参数**，不是菜单动作）；`[STEP]` / `[VIEWPORT]` / `[TIMELINE]` 三条老行的 schema 一个字没动（新的是 `[PIXELS]` 与 `[TIMELINE-LIVE]` 两行）。
* 新增注入只有 `$MMDM_WINDOW_ZERO_VIEWPORT`（默认关；生效时打 `[WARN]` 点名它是测试注入 —— 与票 15/18 的注入同一套规矩）。

### 3. 三条反证（**真做**：改源码 → 重建 → 红 → 还原 → 重建 → 绿；三条共用**同一个**判据函数 `assert_window_input_invariant`）

```text
反证 A（把**拾取**那一对改回票 01 的 1280x800；两处：gizmo_request_for 用常数 + set_viewport_size 不再喂拾取）
  BUILD_RC=0 / TEST_RC=1 / Ran 24 tests in 10.095s / FAILED (failures=8)
  FAIL: PixelsOneSourceTest.test_the_known_bone_is_picked_at_the_pixel_it_projects_to
      在骨 #1 '支点' **投影到的像素** (359, 581) 上拾取，命中的却是 #-1 '' —— 拾取用的像素不是装配用的那一对（画出来的画面与点下去的射线不是同一台相机；票 04 §7 的缺口）。
  FAIL: RealWindowPickTest.test_the_known_bone_is_picked_at_the_pixel_it_projects_to
      在骨 #1 '支点' **投影到的像素** (375, 568) 上拾取，命中的却是 #-1 '' —— …
  FAIL: PixelsOneSourceTest.test_every_op_keeps_the_assembly_and_the_picking_pixels_identical
      装配用的像素（718x665）与拾取用的像素（1280x800）不是同一对（widget=718x665）：票 01 那个常数又回来了？
  FAIL: PixelsOneSourceTest.test_the_pixels_are_not_the_old_constant
      ('1280', '800') == ('1280', '800') : [PIXELS] window op 0 widget=718x665 assembly=718x665 picking=1280x800 matched=0 assembly_aspect=1.07969928 picking_aspect=1.6
  （另有 FailurePathTest 两条、NewProjectResetTest 两条同样红 —— 8 条都是同一条"像素不是同一对"）
  还原（同一份源码改回去）→ BUILD_RC=0 / TEST_RC=0 / Ran 24 tests in 9.900s / OK / [SKIP-CENSUS] 跳过 0 条

反证 B（把拾取那一对改成一个**别的**常数：离线几何 718x665）
  BUILD_RC=0 / TEST_RC=1 / Ran 24 tests in 9.559s / FAILED (failures=3)
  FAIL: RealWindowPickTest.test_the_known_bone_is_picked_at_the_pixel_it_projects_to
      在骨 #1 '支点' **投影到的像素** (375, 568) 上拾取，命中的却是 #2 '棒' —— 拾取用的像素不是装配用的那一对（画出来的画面与点下去的射线不是同一台相机；票 04 §7 的缺口）。
  FAIL: FailurePathTest.test_picking_without_a_session_is_refused_by_name
      装配用的像素（718x665）与拾取用的像素（1280x800）不是同一对（widget=718x665）：票 01 那个常数又回来了？
      （没有会话时那一对是 GizmoSessionRequest 的默认 1280x800 —— 这正好说明"没有调用方交进来的像素"是什么样子）
  还原 → BUILD_RC=0 / TEST_RC=0 / Ran 24 tests in 9.525s / OK / [SKIP-CENSUS] 跳过 0 条

反证 C（把 detach_session() 与"没有会话"标签改回旧行为）
  BUILD_RC=0 / TEST_RC=1 / Ran 24 tests in 9.520s / FAILED (failures=1)
  FAIL: NewProjectResetTest.test_the_timeline_control_shows_no_session_after_new_project
      '0' != '1' : [TIMELINE] window op 4 slider=5 frame=5 session_frame=-1 matched=0 start=0 end=40 load_end=40 playing=0 has_session=0 cache=none error=-
  还原 → BUILD_RC=0 / TEST_RC=0 / Ran 90 tests in 53.450s / OK / [SKIP-CENSUS] 跳过 0 条（test_61 + test_61_recorded_bytes_eol + test_62 + test_64）
```

**一句老实话**：票面第 2 条写的是"改回 1280x800 ⇒ 要点名'命中的是另一根'"。**实测不是**：在**这个**夹具 / 相机 / 视口尺寸下，1280x800 的射线是**一根都不命中**（`#-1 ''`）—— 因为 aspect 1.6 vs 1.0797 差得足够大，整根射线飞出了那 4 根骨。"点名另一根"的形态由**反证 B**（改成**别的**常数 718x665，比 1280x800 更接近真窗口的 750x651）打出来：`命中的却是 #2 '棒'` —— 那正是"你点在手上、选中的是别处"。两条都贴在上面，没有挑好看的。

### 4. 计数账

| 项 | 前 | 后 |
|---|---|---|
| 全量用例（带 Qt，`tools\test.bat`） | 1445 | **1469**（+24 = 新的 `tests/test_64_window_input_parity.py`；别的文件条数没动 —— 基线 = 1469 − 24） |
| `tests/test_61_outliner_and_properties.py` | 35 | 35（只改**数**：三个像素常量 → 运行时算出来；`grep -c "    def test_"` 两端都是 35） |
| `key widgets` | 13/13 | 13/13（**没有新控件**） |
| 动作清单 | 14 | 14 |
| skip | 0 | 0（`[SKIP-CENSUS] 跳过 0 条`） |
| 注入 | 11 条 | 12 条（+`$MMDM_WINDOW_ZERO_VIEWPORT`，默认关 + `[WARN]` 点名） |
| 探针证据行 | `[STEP]` `[VIEWPORT]` `[TIMELINE]` `[PROPS]` `[OUTLINE]` `[GIZMO]` `[PANEL]` `[STATE]` | +`[PIXELS]` +`[TIMELINE-LIVE]`（老行 schema 未动） |

全量原始输出（**最终树**，`tools\pack.bat --build-only` 之后 `tools\test.bat`）：

```text
$ MSYS_NO_PATHCONV=1 cmd /c "tools\pack.bat --build-only"
PACK_RC=0
[OK] …\build\portable-build\mmdm.exe
[OK] portable build only

$ MSYS_NO_PATHCONV=1 cmd /c "tools\test.bat"
TEST_RC=0
Ran 1469 tests in 979.435s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1469 个用例全部通过
```

### 5. `test_61` 那几处像素：**新旧值 + 差额 + 为什么**

| | 旧（票 03 的常数，1280x800 口径） | 新（票 07：运行时由算法算出来，本机 offscreen 718x665） |
|---|---|---|
| `PICK_PIXEL`（press） | `(640, 780)` | `(359, 645)` |
| `DRAG_TO`（release） | `(640, 700)` | `(359, 565)` |
| Δ | — | `(−281, −135)` / `(−281, −135)` |

* 新值怎么来的（算法写在 `tests/test_61_outliner_and_properties.py` 文件头）：① `--smoke-test` 读 `mmdm_viewport size=718x665`；② `--gizmo-dump` 在**同一个** `--viewport-size` 下报出 `pivot_screen = [359, 668.816895]` 与 `translate_y` 手柄的屏幕线段 `[359, 668.816895] → [359, 581.066345]`；③ 沿那根手柄的屏幕方向走 **24 像素**（press，落在骨 #1 的胶囊上、也在手柄容差 8 像素内）与 **104 像素**（release，与旧的 `780 → 700` 同一段位移长度）。
* 差额的原因**只有一个**：aspect 从 `1.6` 变成 `1.07969928`（同一根骨投影到不同的像素）。旧值在新口径下 `pick:640,780` **一根骨都不命中**。
* 为什么不再写成常数：控件几何随字体 / DPI 变，写死就是跨机假红；而"另一个常数"正是本票要消灭的第二份像素来源（反证 A/B 打的就是它）。所以这里改的是**来源**，不是"换一个魔法数"。

### 6. 我改了谁 / 为什么（票 04 §7 登记的两条缺口）

1. **拾取**（`GizmoSession` 的像素 → 射线）原本用票 01 的 `1280x800` 常数，而**装配**（相机矩阵 aspect）票 04 起用控件真几何 ⇒ 两台相机。本票把像素来源收成**一处**：`MainWindow::sync_viewport_size()` → `AppSession::set_viewport_size()` → **同一对**喂装配与 `GizmoSession::set_viewport_size()`。常数在窗口这条路上**一个读点都没有了**（`--gizmo-dump` / `--gizmo-window` 仍由 `--viewport-size` 给，语义未动）。
2. **`新建工程`** 之后 `AppSession::new_project()` 会把会话清空（`gizmo_.release_session()`），而控件侧的 `frame_` / 滑块 / 面板数值留在原处 ⇒ 控件与结论漂了。会话层不认识 Qt，所以复位只能落在**外壳层**：`TimelinePanel::detach_session()` + `PropertiesPanel` 的"没有骨就归零"。

### 7. 没做成的事 / 没手工看到的东西

* **真窗口只在本机跑过**（`platform=windows`、D3D11、Intel Arc 130T）；没有第二台机器、没有别的后端（`--rhi` 那些）的实测。
* **反证 A 在本夹具下是"一根都不命中"**，不是票面设想的"命中另一根"（见 §3 末尾）—— 如实登记，没有为了让票面好看去换夹具。
* **`test_61` 的新像素是本机这一次的值**（718x665 ⇒ `(359, 645)`）；换字体 / DPI 会变 —— 这正是它不再写死的原因。票面那两个数是**实测**，不是保证。
* **那张 PNG 只有我看过**：没有第二个人眼、也没有与 MMD 官方渲染比对（它不是判据，本来也不该比）；`scaled=1` 说明它是**整个窗口**（1280x800）缩放后的样子，不是视口（750x651）的原样。
* **拾取的"哪一根"语义没动**：仍是票 03/34 那一套（最近距离 ≤ 0.4 单位 + 手柄优先级），本票只换了像素来源。
* **票 04 §7 的第三条没动**：会话清空后 `[VIEWPORT] aspect` 会回落到 `1.60000002`（没有场景可装配时的默认值）。`[PIXELS]` 的判据不看它（只看三个整数），文档里也写明了。
* **`docs/build/qt-gui.md` 里"全量"那一行的旧数字（1018 / 1138）没跟着改**（不是本票的账；实测现在是 1469）。
* **miku / lamb 只在我的探索里用过**（票 03/04 的真实资产用例照旧绿），本票**没有**新增提交任何真实资产；也**没有**为了绿去放宽任何容差。
* **没做票 06 的活**（可移植验收走窗口那条），也**没有**动别的 worktree / 主 checkout 的 HEAD。

### 12. 收（tech lead 的独立验收，在主检出 master 上）

**合并**：`2bc9c1b`（no-ff；基线 `4dcfabb`）。全量在**主检出**上自己跑了一遍
（`tools\build.bat` → `tools\pack.bat --build-only` → `tools\test.bat`，日志 `build/logs/gui07-accept.log`）：

```text
BUILD_RC=0
PACK_RC=0
Ran 1469 tests in 1074.873s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1469 个用例全部通过
TEST_RC=0
```

**计数账**：1445（票 05 收口后的实测）+ 24（本票新模块）= **1469 实测** ⇒ 与票面一致；`test_61` 是 35 → 35
（只把写死的像素换成运行时算出来的，用例数不变）。

**我自己复现到的（`pendulum-free` 夹具，我自己挑的像素）**：

```text
offscreen    [PIXELS] widget=718x665 assembly=718x665 picking=718x665 matched=1
             pick:359,581  ⇒ selected_bone=1 selected_name='支点'
real window  [PIXELS] widget=750x651 assembly=750x651 picking=750x651 matched=1
             pick:375,568  ⇒ selected_bone=1 selected_name='支点'
real window  pick:640,780（票 01 那个常数口径下量出来的像素）⇒ selected_bone=-1（候选 4 根 / 命中 0 根）
新建工程之后 [TIMELINE] matched=1 has_session=0；[TIMELINE-LIVE] no_session=1 frame_label=没有会话；属性七个数归零；大纲 rows=0
```

⇒ 三件事我都亲眼在原始输出里看到了：① 装配与拾取是**同一对**像素（`matched=1`，真窗口 750x651 / 离屏 718x665）；
② 在**骨投影到的那个像素**上点，命中的就是那根骨（真窗口里也成立）；③ **旧像素在新口径下一根都不命中** ——
这独立印证了那组钉**必须**跟着来源改，而它当时确实是旧口径下的"正确"像素。

**我接受票面的披露**（§7）：真窗口只在本机这一个后端上跑过；反证 A 的形态是"一根都不命中"而不是"命中另一根"
（他说得明白，且用反证 B 把"另一根"那种形态补上了 —— 没有挑好看的）；`test_61` 的新像素因此改成**运行时算出来的**
（换字体/DPI 不会假红，也不会出现第二份像素来源）；那张 PNG 只给眼睛、不是判据；拾取语义（最近距离 + 手柄优先级）
没动；清空会话后 `[VIEWPORT] aspect` 回落默认值这一条本票不判（我把它记在票 04 的 §12 里，性质是"没有会话就没有场景可装配"）。

**一条转手的账**：`docs/build/qt-gui.md` 里那个陈旧的"全量用例数"（写的是 1018/1138，实测现在 1469）本票没改，
登记在 §7 —— 我把它写进**票 06** 的派单里，让最后那一票连同它的账一起改掉（一处的账不该由两张票各改一半）。
