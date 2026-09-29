# 34: 会话相机 —— 动作带相机轨时，视口与拾取都必须用它（否则「所见即所拾」不成立）

**What to build:** 让会话拥有一台**当前相机**：动作里有相机轨就取那一帧的相机；没有才退回默认相机。
**视口用它画，拾取用它算射线** —— 两处**同一份**。

**Status:** ready-for-agent

**发现于**：票 16 的披露第 3 条（它诚实登记了）：拾取今天用 `viewport_default_camera()`，
**不消费动作里的相机轨** ⇒ 带相机动作时「拾取的位置」可能不是「你看见的位置」。

**为什么这是真问题（不是洁癖）**：票 18（关键帧编辑闭环）与票 19（GUI 里抓 IK）都要在视口里
**指着看**去操作。当"所见即所拾"不成立时，用户点的地方和他以为的地方不是一处 —— 这不是精度问题，是**误导**。

## 要做的事
- [ ] 会话持有一台当前相机：有相机轨 ⇒ 取该帧（**只许**用既有那唯一一份采样实现 `sample_camera`，票 04）；
      没有 ⇒ 默认相机（`viewport_default_camera()`）。**不许**两处各算一份。
- [ ] 视口与拾取**都用会话相机**。
- [ ] ★ **独立对照**：会话相机在帧 N 的矩阵，与既有 CLI 出口 `camera_dump --aspect` 在同一模型/动作/帧上
      **逐位相同**（这才是"同一份实现"的证据；**不许**拿实现自己印的数当证据）。
- [ ] 反证：让"动作带相机轨时拾取仍用默认相机" ⇒ 用例**必须红**；再让视口与拾取用**两台不同**的相机 ⇒ 也必须红。
- [ ] **不许弄红**：全量（带 Qt）`Ran ≥（当时基线）+ 你新增` / `OK` / `[SKIP-CENSUS] 0 条`；
      票 13/14/15/16/28 全绿。

## 边界
**拥有**：`src/gui/**`、`tests/test_34_*.py`（新）、`docs/build/qt-gui.md`（只许追加）、本票面。
**不许碰**：`src/eval/**`、`src/io/**`、`src/cli/**`、`src/operators/**`、`src/core/**`、`cmake/**`、`tools/**`、
`tests/run_all.py`、别人的用例与票面、**`assets/**`**、`docs/adr/**`、`docs/agents/**`、`AGENTS.md`。

## 串行约束
本票与票 **16/33/18/19** 都动 `src/gui/**` ⇒ **一次只能一个**（一个文件一个写者）。

## 与票 18/19 的关系
18/19 需要"指着看"操作；**本票未落地之前，18/19 必须把「拾取用默认相机」这条披露留在票面**，不许当成没这回事。

## Comments

**分支:** `impl/t34-session-camera`　**基线:** master `9c016fa`
**实现 commit:** `ad77b8ef0ba9d832ea81d209eac795c18f94132d`（`src/gui/**`、`tests/test_34_session_camera.py`、`tests/test_16_selection.py` 的相机来源那一条、`docs/build/qt-gui.md` §16）
**本票面 commit:** 这一条（只动票面）
**说明:** 所有命令都在工作树 `D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t34` 下跑；Qt 用
`D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64`（`$MMDM_QT_ROOT`）；
解释器用钉死的 CPython 3.14.6。原始输出留在 `build/acc/`、`build/t34-*.txt`（gitignore，不进 git）。

### 0. 一句话结构：**相机只有一处实现**

| | 内容 | 文件 |
|---|---|---|
| **唯一实现** | 有相机轨 ⇒ `sample_camera(轨道, 帧)`（票 04）；没有 ⇒ `viewport_default_camera(帧)`（票 14） | `src/gui/session_camera.h/.cpp`（新） |
| 会话那半 | `TimelineSession::camera_at(frame)`（`go_to()` 每一次请求都现算一份） | `src/gui/timeline.{h,cpp}` |
| 视口那半 | `build_viewport_scene()` 的相机块 | `src/gui/viewport_scene.{h,cpp}` |
| 拾取那半 | `GizmoSession::camera_view()`（`camera_/view_forward_` 两个成员**删掉了**） | `src/gui/gizmo_session.{h,cpp}` |

「不许存两份相机」的落法：**三个消费者都不持有相机**，每次按 `(场景相机轨, 帧号)` 现算一份值；
帧缓存条目（`TimelineSession::CacheEntry`）里**没有**相机字段。相机轨属**场景**
（`Scene::camera_keyframes`，`core/scene.h:585`）——`TimelineSession::open()` 把 `--motion` 的相机段搬进去；
另一条同名轨道 `Motion::camera_keyframes`（`core/scene.h:419`）是**模型动作**那一份，本票不碰它
（ADR-0004 的补记：相机动作与模型动作是两个文件）。

### 1. 交付物

| 文件 | 作用 |
|---|---|
| `src/gui/session_camera.h/.cpp`（新） | `SessionCamera` + `session_camera_at()` + `viewport_default_camera()`（**从 viewport_scene 搬过来**，名字与数值一个字没变）+ `session_camera_matrix_sha256()` |
| `src/gui/timeline.h/.cpp`（改） | 装载时填 `Scene::camera_keyframes`；`camera_at()`；`go_to()` 逐请求算相机；`camera_track_source/camera_keyframes/camera_aspect` 回显；JSON/日志打相机矩阵与指纹 |
| `src/gui/timeline_cli.cpp`（改） | `--camera-aspect <w/h>`（**新**，默认 1.6f = 1280/800）+ `[OK]/[INFO]` 行 |
| `src/gui/viewport_scene.h/.cpp`（改） | 相机块改调 `session_camera_at()`；`camera_from_track` / `camera_matrix_sha256` 进 JSON |
| `src/gui/gizmo_session.h/.cpp`（改） | 拾取用 `camera_view()`；`GizmoRun` 加 `camera_source/camera_from_track/camera_matrices/camera_matrix_sha256`；JSON 打出来 |
| `tests/test_34_session_camera.py`（新，22 条） | 五条验收 + 三条反证的判据 |
| `tests/test_16_selection.py`（**只改与相机来源直接相关的那一条**） | 「同一份默认相机」-> 「同一份**会话相机**」+ 3 条新断言（见 §7） |
| `docs/build/qt-gui.md`（**只追加** §16） | 语义、命令、读法坑（-0.0）、反证、记账 |

**没有**新增可执行目标、**没有**新增 `src/<dir>`（`file(GLOB CONFIGURE_DEPENDS)` 自动收新 .cpp），
`cmake/**` 与顶层 `CMakeLists.txt` 一个字没动。`assets/**` 一个字节没动。

### 2. 验收① 会话相机 == `camera_dump --aspect`（**独立生产者**，逐位）

```text
> build\mmdm.exe camera_dump --motion assets\fixtures\camera-only.vmd --start 0 --end 30 --aspect 1.6 --output build\acc\ref.jsonl
camera_dump rc=0 [OK] camera_dump (31 frames, 3 keys)
> build\mmdm_gui.exe --timeline-dump build\acc\tl.json --model assets\fixtures\single-joint-pendulum.pmx ^
      --motion assets\fixtures\camera-only.vmd --timeline-scrub 0,5,15,22,30 --camera-aspect 1.6
--timeline-dump rc=0 camera_track_source=motion(…\camera-only.vmd) camera_keyframes=3 camera_aspect=1.60000002
帧 0   会话 view      = [1.0, 0.0, 0.0, -0.0, 0.0, 0.995004177, 0.099833414, -7.96003342, 0.0, -0.099833414, 0.995004177, 25.7986679, 0.0, 0.0, 0.0, 1.0]
        camera_dump  = [1.0, 0.0, 0.0, -0.0, 0.0, 0.995004177, 0.099833414, -7.96003342, 0.0, -0.099833414, 0.995004177, 25.7986679, 0.0, 0.0, 0.0, 1.0]
        会话 proj    = [2.33253169, 0.0, 0.0, 0.0, 0.0, 3.7320509, 0.0, 0.0, 0.0, 0.0, 1.00250626, -1.25313282, 0.0, 0.0, 1.0, 0.0]
        camera_dump  = [2.33253169, 0.0, 0.0, 0.0, 0.0, 3.7320509, 0.0, 0.0, 0.0, 0.0, 1.00250626, -1.25313282, 0.0, 0.0, 1.0, 0.0]
        逐位相同: view=True projection=True；指纹 2bcdd32b78b6b121（python 独立重算 2bcdd32b78b6b121）
帧 5   …（同上，逐位相同；指纹 06f2a378e8db747a）
帧 15  …（同上，逐位相同；指纹 d7e1dade07990224）
帧 22  …（同上，逐位相同；指纹 c8b295992f4ac30e）
帧 30  …（同上，逐位相同；指纹 f939f9a77d2cc082）
全部帧逐位相同: True
```

* 比较是 `struct.pack("<f")` 的**字节**，不是"差不多"；`--camera-aspect 1.6` 与 `--aspect 1.6` 是同一个数
  （1280/800）。
* 真实 MMD 产物那一条（`.dsh\ground\collect2\cam-authored.vmd`，5 个键、文件里乱序 0,15,7,26,30）由
  `RealMmdProductSessionCameraTest` 钉着，帧 0/5/15/26/30 全部逐位相同（现场不在 ⇒ skip 带全部候选；
  现场在而这份文件缺 ⇒ **红**）。

### 3. 验收② 无相机轨 ⇒ 退回默认相机（`pendulum-tilt.vmd`）

```text
> build\mmdm_gui.exe --timeline-dump build\acc\notrack.json --model assets\fixtures\pendulum-tilt.pmx ^
      --motion assets\fixtures\pendulum-tilt.vmd --timeline-scrub 0,3 --end 3 --camera-aspect 1.6
rc=0  camera_track_source=''  camera_keyframes=0
帧 0   source=vmd-key-defaults from_track=False look_at=[0.0, 10.0, 0.0] angle=[0.0, 0.0, 0.0] distance=-45.0 fov=30.0 perspective=True eye=[0.0, 10.0, -45.0]
帧 3   source=vmd-key-defaults from_track=False look_at=[0.0, 10.0, 0.0] angle=[0.0, 0.0, 0.0] distance=-45.0 fov=30.0 perspective=True eye=[0.0, 10.0, -45.0]
独立写出的票 14 默认值（nanoem document.c:549-556）: look_at=[0,10,0] angle=[0,0,0] distance=-45 fov=30 perspective=True eye=[0,10,-45]
日志点名: 有（"一个相机键都没有 ⇒ 会话相机 = viewport_default_camera(帧)（source=vmd-key-defaults）"）
```

期望值是测试**独立写出**的常数（不是从实现里抄的）。另有一条：默认相机不跟着帧走
（`frame` 字段变了，`view/projection/指纹` (`%s`) 逐位不变）。

### 4. 验收③ 视口 == 拾取（同一帧 15、同一 motion、1280x800）

```text
> build\mmdm_gui.exe --viewport-dump build\acc\vp.json   --model … --motion assets\fixtures\camera-only.vmd --frame 15 --viewport-size 1280x800
> build\mmdm_gui.exe --gizmo-dump   build\acc\pick.json --model … --motion assets\fixtures\camera-only.vmd --frame 15 --viewport-size 1280x800 --gizmo-op pick:640,400
--viewport-dump rc=0 camera_source=motion(…\camera-only.vmd) from_track=True
--gizmo-dump    rc=0 camera_source=motion(…\camera-only.vmd) from_track=True
视口 view      = [0.730774403, 0.120003916, -0.671987891, -12.4431248, …, 45.3013611, 0.0, 0.0, 0.0, 1.0]
拾取 view      = [0.730774403, 0.120003916, -0.671987891, -12.4431248, …, 45.3013611, 0.0, 0.0, 0.0, 1.0]
视口 projection= [1.50888336, 0.0, 0.0, 0.0, 0.0, 2.41421342, …, 1.0, 0.0]
拾取 projection= [1.50888336, 0.0, 0.0, 0.0, 0.0, 2.41421342, …, 1.0, 0.0]
逐位相同: view=True projection=True
矩阵指纹: 视口=d7e1dade07990224 拾取=d7e1dade07990224 相同=True
两半 == camera_dump 第 15 帧: 视口=True 拾取=True
拾取 != 默认相机: eye [-21.7655506, 10.2409077, -40.3576965] vs [0,10,-45]；distance -40.0 vs -45
```

### 5. 验收④ 跟着帧走（擦到第 5 帧与第 9 帧）

```text
> build\mmdm_gui.exe --timeline-dump … --timeline-scrub 5,9 --camera-aspect 1.6
rc=0
帧 5   view=[0.993782878, 0.00618235581, -0.111163937, -2.4357326, …, 36.6109962, 0.0, 0.0, 0.0, 1.0]
        指纹 06f2a378e8db747a ；== camera_dump 第 5 帧: True
帧 9   view=[0.945907831, 0.0317906402, -0.322874218, -5.74452066, …, 42.0595589, 0.0, 0.0, 0.0, 1.0]
        指纹 d8a1efc599b53b5f ；== camera_dump 第 9 帧: True
两帧相机不同: True（view 逐位相同=False）
```

还有两条（同一用例类里）：`--timeline-play 0-9` 的**每一帧**相机与逐个 `--timeline-scrub` 逐位相同；
`--no-frame-cache` 与开缓存逐位相同（且序列里真的有一次 `cache=hit`）。

### 6. 验收⑤ 反证（源码级：先红 → 还原 + `touch` + 重建 → 绿）

三次都**真的改掉了被测的那个数**（照 `docs/agents/test-disciplines.md` 最后一条问过："这个改动真的会让
被测的那个数变吗"）：

**a. 拾取在动作带相机轨时仍用默认相机**（`GizmoSession::camera_view()` 改成 `session_camera_at({}, "", frame)`）

```text
[P-a 拾取不消费相机轨]
   RED rc=1  失败的用例 4 条
     FAIL: test_both_dumps_are_green / test_both_halves_agree_with_the_camera_dump_and_with_each_other
     FAIL: test_picking_with_a_camera_track_is_not_the_default_camera
     FAIL: test_viewport_and_picking_camera_matrices_are_bit_identical
     AssertionError: 'vmd-key-defaults' != 'motion(…camera-only.vmd)'
     AssertionError: [b'\x00\x00\x00\x00', b'\x00\x00 A', b'\x00\x00\x00\x00'] == … : 拾取用了默认相机的 eye ⇒ 它没消费动作里的相机轨
     AssertionError: b'\x08\x14;?' != b'\x00\x00\x80?' : view 的第 0 个分量**不是逐位相同**：0.730774403 vs 1.0（视口（--viewport-dump）vs 拾取（--gizmo-dump））
   还原（touch src/gui/gizmo_session.cpp）+ 重建后：
   GREEN rc=0 Ran 22 tests … OK
```

**b. 视口与拾取用两台不同的相机**（`build_viewport_scene()` 改成不消费相机轨）

```text
[P-b 视口不消费相机轨（= 两台相机）]
   RED rc=1  失败的用例 3 条
     FAIL: test_both_dumps_are_green / test_both_halves_agree_with_the_camera_dump_and_with_each_other
     FAIL: test_viewport_and_picking_camera_matrices_are_bit_identical
     AssertionError: b'\x00\x00\x80?' != b'\x08\x14;?' : view 的第 0 个分量**不是逐位相同**：1.0 vs 0.730774403（视口（--viewport-dump）vs 拾取（--gizmo-dump））
   同一次坏二进制上**票 14 既有的**那条也红（不是本条新加的守卫）：
     FAIL: test_camera_matrices_match_the_camera_dump_export_path (tests.test_14_viewport.…)
     AssertionError: Lists differ: [1, 0, 0, 0, 0, 1, 0, -10, …] != [1, 0, 0, 0, 0, 0.995004177, …]
   Ran 25 tests … FAILED (failures=1)
   还原（touch src/gui/viewport_scene.cpp）+ 重建后：
   GREEN rc=0 Ran 22 tests … OK ；test_14_viewport Ran 25 tests … OK
```

**c. 会话相机忽略帧号（永远用第 0 帧）**（`TimelineSession::camera_at()` 改成 `…, 0)`）

```text
[P-c 会话相机永远用第 0 帧]
   RED rc=1  失败的用例 8 条
     FAIL: test_scrubbing_moves_the_session_camera
     FAIL: test_every_frame_matches_the_camera_dump_export_path（时间轴那半 + 真实产物那半）
     FAIL: test_the_camera_actually_moves_between_those_frames / test_the_aspect_reaches_the_projection_and_the_reference_path
     FAIL: test_without_a_track_the_camera_does_not_move_with_the_frame / test_the_camera_does_not_come_from_the_cache
     AssertionError: … : 第 5 帧与第 9 帧的相机一模一样 ⇒ 会话相机没有跟着帧走
     AssertionError: 0.0 != 5.0 : 第 5 帧（真实 MMD 产物 cam-authored.vmd） 的 frame 不同（frame）
   还原（touch src/gui/timeline.cpp）+ 重建后：
   GREEN rc=0 Ran 22 tests … OK ；test_15_timeline Ran 32 tests … OK
```

（工具坑照票 13/14/15 的记账：Windows 的复制会保留 mtime ⇒ 还原之后**必须 `touch` 源文件再重建**；
上面三次都做了，并且重建日志里能看到那个 `.obj` 真的被重编了（`grep -c …obj` = 1）。）

### 7. 全量（**带 Qt**）

```text
> set MMDM_QT_ROOT=D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64
> cmd //c "tools\test.bat"
…
Ran 932 tests in 290.005s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 932 个用例全部通过
[OK] tests
```

932 = 基线 **910** + 本票 **22**（`grep -c 'test_34_session_camera[.]' build/log-full.txt` = 22）；
`[SKIP-CENSUS] 0 条` 不变（本票**没有**新增任何 skip —— 真实产物那条走的是 `tests/ground_truth.py` 的
`require()`：现场在、文件在 ⇒ 真跑；现场整体不在 ⇒ skip 带全部候选）。
日志里 `^(FAIL|ERROR):` **0 行**。

六个必须全绿的模块（也在上面那次全量里；下面这几行是**单独**再跑一遍取干净输出）：

```text
=== test_13_gui_shell.py      Ran 9 tests  … OK   （冒烟 13/13）
=== test_14_viewport.py       Ran 25 tests … OK
=== test_15_timeline.py       Ran 32 tests … OK
=== test_16_selection.py      Ran 23 tests … OK   （用例数没变：改的是同一个用例里的断言）
=== test_28_gui_screenshot.py Ran 19 tests … OK
=== test_04c_camera.py        Ran 19 tests … OK
=== test_34_session_camera.py Ran 22 tests … OK   （本票新增）
```

### 8. `tests/test_16_selection.py` 改了什么、为什么

**只改了一条、只加不加减**（票 16 自己的披露第 3 条就是本票的由来）：

* `test_ray_matches_an_independent_unprojection` 里那两行断言没动（它们仍然是 `assertEqual`），
  改的是**它们说明的那件事**与**加在上面的三条**：
  `camera_source == "vmd-key-defaults"`、`dump.camera_source == vp.camera_source`、
  `not camera_from_track`、以及 `dump.camera_matrix_sha256 == vp.camera_matrix_sha256`。
* 理由：本用例两路都**没有** `--motion` ⇒ 会话相机退回**同一份**默认相机，所以那两行比的是
  「两半用的是**同一台相机**」，而**不是**「默认相机的数值」（数值判据在 `test_14`，那里用的是带相机轨的
  `chain-hang.vmd`）。票 34 之前这里比的**确实**是"默认相机"—— 因为拾取那半不消费相机轨
  （票 16 的披露第 3 条），那时也只能比默认相机。
* 该文件仍然 `Ran 23 tests … OK`（**用例数没变**：加的是同一个用例里的断言，不是新用例）。
* `key_widgets()` 一个字没动；`tests/test_13_gui_shell.py` 仍 9/9 绿（`tests/test_34_session_camera.py`
  的 `ShellContractTest` 也再钉了一次冒烟契约）。

### 9. 「不许存两份相机」的判据（票面口径）

* **结构上**：`TimelineSession`/`GizmoSession`/`ViewportScene` 都不持有"第二个相机"；
  帧缓存条目里没有相机字段；`GizmoSession` 把票 16 的 `camera_`/`view_forward_` 两个成员**删掉了**。
* **可验**：`--no-frame-cache` 与开缓存逐位相同（且序列里真有一次命中 ⇒ 不是空转）；
  `$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one`（票 15 的反证③：帧**数据**变成前一帧）时，进程**照样红**
  （票 15 的守卫还在），而**会话相机仍然属于被请求的那一帧** ⇒ 相机不是从缓存里来的。
* **不缓存**：`sample_camera()` 是一次区间查找、相机轨只有几个键 —— 没有可坏的东西，
  所以"缓存只能是加速器"这条不变量对相机**在结构上**成立。

### 10. 没做成 / 没证到（照实说）

1. **§15.8 第 2 条那句「拾取用票 14 的默认相机」已经就地更正**（`docs/build/qt-gui.md`）。
   **经 tech lead 明确批准**（2026-09-29，裁决①）："只许追加"是为了不让人**悄悄**改别人的文档，
   不是为了把一句**已知为假**的话留在原文里。做法：旧句用 `~~…~~` 保留可见、紧跟一段
   「【票 34 取代】」的注明（交叉引用本票与本文件 §16/§16.6），`§15.8` 的**其它条目一个字没动**，
   `§15` 的其它小节也没动。**这是一次经批准的就地更正，不是静默修改。**
2. **视野角的字段名：不改名，改成把单位写清楚**（tech lead 裁决②）。`camera_dump` 的 `fov` 是
   **既有 CLI 出口的 schema**（票 04 的，被 `tests/test_04c_camera.py` 消费），为了名称好看去动它是
   "用消费者的稳定性换审美"；而 `fov_degrees` **本来就是更好的名字**。
   ⇒ 已写进 `docs/build/qt-gui.md` §16.3：**`camera_dump` 的 `fov` 与 GUI 出口的 `fov_degrees`
   是同一个量（单位：度，不是弧度）**。⇒ `camera_dump` 的字段名与 `test_16` 的读取**一个字没动**。
3. **时间轴会话只有一个动作槽（`--motion`）—— 范围声明，票 34 不做**（tech lead 裁决③）：
   **不能把「模型动作」与「另一个文件的相机」合起来用**。为什么今天不痛：VMD 本来就把相机段与动作放在
   **同一个文件**里（`--motion` 已经带上相机段）。多槽装载属于**票 20（工程文件）**的范畴
   （工程文件要能表达算子所需的全部状态，ADR-0007）—— 本票**不加参数**。
   登记在 `docs/build/qt-gui.md` §16.6；真要补时注意三条出口的 `camera_source` 是**同一个字段**。
4. **GUI 里擦洗不会跟着换相机**：`Viewport` 渲染的是装配好的 `ViewportScene::matrices`（上传一次），
   时间轴擦洗不重建场景（那是票 18/19 的闭环）。本票证到的是"会话相机**能**跟着帧走"
   （`--timeline-dump` 逐帧 + 与 camera_dump 对账），**不是**"GUI 画面跟着换相机"。
   **已由 tech lead 收下，并把"画面跟着动"钉在票 18 上。**
5. **★ 有名字的缺口：`scene_edit_digest()` 不覆盖 `Scene::camera_keyframes`**（它覆盖的是
   `ModelInstance::motion` 那一份，`timeline.cpp` 的 `digest_motion`）。本票把**场景**那一份填上了，
   但**没有**动摘要的覆盖面 —— 动它会让票 15 记录里的摘要数值全部过期。
   **今天没有任何东西通过会话写相机轨，所以没有验收依赖它；第一个加相机编辑的人必须把它补上**
   （补法：把 `Scene::camera_keyframes` 也纳入 `scene_edit_digest()`，并重记票 15 那几个数值）。
   这是**被点名的缺口**，不是"已被证明安全"。
6. **相机采样本身的限制一个字节都没改**：欧拉合成次序（`Rx*Ry*Rz`，没有 MMD 渲染判据）与插值曲线取
   右端点这两条照票 04 记账 —— 本票是**被调用**方，没有第二份采样。**已由 tech lead 收下。**
7. **真窗口那张截图没有做**：本票没有新的"给眼睛"的产物（票面没要求，而且相机本来就在视口里看得到 ——
   票 14 的 `--viewport-render`/`--viewport-shot` 那两条是真窗口路）。

### 11. 裁决（**2026-09-29 tech lead 已逐条答复**，四条都在下一条 commit 里落进 docs + 本票面）

| # | 问题 | 裁决 | 落地 |
|---|---|---|---|
| ① | §15.8 第 2 条过期要不要回改 | **就地改正，批准**（"只许追加"是防**静默**改别人的文档，不是把已知为假的话留着） | `docs/build/qt-gui.md` §15.8：旧句划掉 + 「票 34 取代」注明；票面 §10.1 记成**经批准的就地更正** |
| ② | `fov_degrees` 与 `fov` 要不要统一 | **不改名，改成把单位写清楚**（动既有 CLI schema = 用消费者稳定性换审美；`fov_degrees` 本来就更好） | §16.3：写明「`camera_dump` 的 `fov` 与 GUI 出口的 `fov_degrees` 是**同一个量（度）**」；`camera_dump` 与 test_16 一个字没动 |
| ③ | 时间轴要不要补 `--camera <vmd>` | **本票不做，登记成范围声明**（多槽装载属**票 20 工程文件**） | §16.6 + 票面 §10.3：写明"只有一个动作槽 ⇒ 不能把「模型动作」与「另一个文件的相机」合起来用" |
| ④ | `--camera-aspect` 这个开关名 | **批准**（与 `camera_dump --aspect` 同形；`--viewport-size` 在时间轴模式是被点名拒绝的，复用会与 test_15 的既有判据冲突） | 已交付（`src/gui/timeline_cli.cpp`） |

tech lead **收下**的两条披露：§10.4（GUI 里擦洗不换相机；"画面跟着动"已钉在**票 18**）与
§10.6（相机采样本身的限制一个字节没改）。§10.5 按裁决改写成**有名字的缺口**。

**本次跟进 commit 的边界**：只动 `docs/build/qt-gui.md` 与**本票面**，**不改行为** ——
`git diff --stat ad77b8e..HEAD -- src/ tests/` **为空**（可复核）。


## tech lead 记账（2026-09-29）：本票挂的那条缺口**已由票 40 关闭**

本票 §10.5 挂的有名缺口：`scene_edit_digest()` **不覆盖** `Scene::camera_keyframes`（动它会让票 15 记录的摘要数值全部过期）。
票 40 的**设计轮**查明：**同一个缺陷形状**还有一格 —— 会话持有的**约束图**（`--motion` 的模型自带 IK 接管标记）也不在该 digest 的覆盖面里。
⇒ tech lead 裁决：**一次签名变更同时纳入（相机轨 + 图）**，理由（对两格逐字成立）：一个叫"场景编辑状态"的摘要**静默漏掉**编辑状态，**名字承诺得比它判的多**；
而且分两次做会让**中间那一轮票 15 上记录的数对不上任何构建**（记录本身在说谎）。
**形状**：不许用 `= nullptr` 默认参数（那会让同一个洞按同样的形状长回来）⇒ 取"会话给一个 `edit_digest()` 成员，同时读 (Scene, 图)"，调用方**没法只传一半**。
**记账**：票 15 那一行字面值（`issues/15-timeline-and-scrubbing.md:71`）**只重记一次**（新旧两值 + 理由，照票 36 的先例）。
本票的缺口条目**至此关闭**。
