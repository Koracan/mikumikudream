# 18: 打关键帧（FK 编辑闭环）

**What to build:** 摆姿势、打键、导出，第 0 帧就是作者写下的姿态。

**Blocked by:** 16, 17

**Status:** ready-for-agent

- [ ] 在某一帧摆好姿势后打键/删键，插值沿用源动作的曲线
- [ ] 起始帧的输出逐位等于作者写下的姿态（与 03 呼应）
- [ ] 打键可撤销
- [ ] 端到端：打键 → 烘焙 → Blender 用 mmd_tools 重放，逐帧等于本工具所示
- [ ] 无头脚本能完成同样的闭环


## ★ Blocked by 票 32（tech lead 记账，2026-09-29）★

票 16 撞到一处结构缺口，我复核后确认并**新开了 `票 32`**：
`src/operators/registry.h` 里 `InteractionContext` **只有前向声明**、`invoke` 是"预留槽位"、**没有一个算子实现它**、
且 16 个算子**没有一个**接受骨骼姿态或会往 Motion 写编辑数据（详见票 32 的正文与证据）。
⇒ **内存内编辑算子面**（写键/删键 + `invoke` 与 `execute` 共用一份核心）必须先落地。

**本票因此改成：Blocked by 32。** 32 落地后，本票的"打键/删键"就**建立在那套算子面上**（不再自己定义写回语义）；
本票的重点回到**闭环本身**：在某一帧摆好姿势 → 打键 → 重求值看见 → 删键 → 看见恢复，
以及它与**擦洗不变性**（票 15）和**撤销**（票 17）的交互。**不要**在本票里重新发明写回路径。


## 从票 16 折过来的交接（tech lead 记账，2026-09-29）★ 本票的"闭环"必须含这两条 ★

票 16 交付了拾取与拖拽的**数学**、以及**唯一的写回缝**，并如实登记了它**没证到**的两件事。
它们属于本票（关键帧编辑闭环），因为它们要的正是"**看得见**的闭环"：

1. ★ **真窗口里拖、画面跟着动** ★ —— 票 16 只证到"**手柄 → 变换**"这一段：
   * 手柄是**由 UI/脚本点名**的，**没有屏幕空间的手柄命中测试**（"鼠标真的抓住了红箭头"这件事没证过）；
   * 真窗口的拖拽**没接**（`--gizmo-probe` 是无头控件路径）；
   * 拖完之后**画面不重求值**。
   ⇒ 本票要把它接成闭环：真窗口里按下 → 抓住手柄 → 拖动 → 写入 → **同一帧重求值** → **画面跟着动**，
   并且这条链要有会失败的路径。
   （**数据路径**的"写回 + 逐位对账"归**票 33**，见那张票；本票不要重复做它。）
2. **拾取用默认相机**（不消费动作里的相机轨）⇒ 带相机动作时"所见即所拾"不成立。
   已开 **票 34**（会话相机）。本票若在 34 之前落地，**必须**把这条披露留在票面，不许当成没这回事。

## Comments

### 落地（impl/t18-keyframing-loop）

票 16 登记的两条缺口里的第 1 条（**真窗口里拖、画面跟着动**）接成了闭环；票面第 4 条
「某帧摆姿势 -> 打键 -> 重求值看见 -> 删键 -> 看见恢复」成绿。**没有**碰写回语义（那是票 32/33），
**没有**碰撤销栈（票 17），**没有**碰 `src/**` 里 `src/gui/` 之外的一个字节。

新增/改动的文件（全部在票面的"边界"内）：

* `src/gui/gizmo.h` / `gizmo.cpp`：屏幕空间手柄命中（纯函数 `gizmo_hit_handle` + 判定核心
  `decide_handle_hit_core`，几何定义写在头文件上）、`$MMDM_GIZMO_HIT_NEAREST` 测试注入
  （注入让判定偏离正确判定 ⇒ op 红 + `run.violation`）；
* `src/gui/gizmo_session.h` / `.cpp`：op 新增 `hit:<mode>:<x>,<y>`、
  `grab:<mode>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1>`、`keypose:<骨名>:<帧>`；
  结果里新增"交给写回缝的那组数"（`edit_request`）与"编辑前后要上传的那批字节"
  （`upload_before/after`、`upload_changed`）；
* `src/gui/viewport_scene.h` / `.cpp`：`build_viewport_scene_from_session()`（与 `--viewport-dump`
  **同一份**装配实现 —— 抽出 `fill_instance_data` / `fill_camera` 共用）；
* `src/gui/viewport.h` / `.cpp`：`set_scene` 标脏 -> `render()` 重建资源（真的重传）、上传账本
  `uploads()`（上传那一刻按那批字节算 sha256）、"要画的字节 != 最后上传的那批"的点名、
  拖拽的移动事件带按下的键（Qt 才会派发给控件）、`--gizmo-window` 的驱动；
* `src/gui/viewport_cli.h` / `.cpp`：`save_framebuffer_png()` 导出（`--viewport-shot` 的既有行为一字未改）；
* `src/gui/gizmo_cli.h` / `.cpp`：`--gizmo-window` / `--gizmo-shot` / `--gizmo-shot-before`；
* `src/gui/timeline.h`：`skin_for_render()`（给会话装配用；不是第二个可变出口）；
* `tests/test_18_keyframing_loop.py`（新，18 条）；
* `docs/build/qt-gui.md` §18（追加，只加不改）。

### 票面 7 条验收：命令与原始输出

工作树 = 本票的 worktree，`build/mmdm_gui.exe` 与 `build/mmdm.exe` 都是这一棵树的构建；
`PATH` 前置 `<Qt>/bin`（6.11.2），无头用 `QT_QPA_PLATFORM=offscreen`。

**① 闭环（编辑后上传的字节变了、且等于新求值出来的那一批）**

```
> build\mmdm_gui.exe --gizmo-dump build\tmp\rot518.json --model .dsh\tda\miku.pmx \
      --motion .dsh\ground\tok.vmd --frame 518 --gizmo-op "select:2" \
      --gizmo-op "grab:rotate:world:axis:0:723,489:723,589"
[OK] gizmo op 1 grab: bone #2 'センター' 抓住 rotate_x（距 0.157470703 像素）
     transform_sha256=f58ec167a95016a2347c700773ac583a9e2f91a58b12bab9a117504e2286cf68
     写回[算子 motion_set_key status=ok wrote_edit=1]
     上传 bb81cda64a33cbab907602933c4209f2120516880b853c6c067bdd3de3cd6f5c
       -> 8e0c61aad171beea8192e65f29e79402889693a58a371c296777767b42945261 变了=true 可见=true

> build\mmdm.exe motion_set_key --model .dsh\tda\miku.pmx --motion .dsh\ground\tok.vmd \
      --output build\tmp\rot518-cli.vmd --bone センター --frame 518 \
      --rotation -0.0281143226,0,0,0.999604702      # 这四个数就是 dump 里 edit_request.transform.rotate
[OK] motion_set_key: bone='センター' frame=518 kind=changed bone_keys=2028 morph_keys=124 camera_keys=0 ik_frames=0
> build\mmdm_gui.exe --viewport-dump build\tmp\vprot.json --model .dsh\tda\miku.pmx \
      --motion build\tmp\rot518-cli.vmd --frame 518
instances[0].vertex_bytes_sha256 = 1e1fbc59161574c499186580f3ee75f3f3465d7410f9e5bd266197fd777a2345

# 由 tests/test_18_keyframing_loop.py 自己比两个 sha256（不读实现的自述）：
#   upload_after.instance0_vertex_sha256 == instances[0].vertex_bytes_sha256   -> MATCH True
#   upload_before.instance0_vertex_sha256 == 源动作那一批                     -> True
#   相机矩阵 sha256 两路相同                                                  -> True
```

口径：会话装配是 **1 个实例**、`--viewport-dump` 是 **2 个实例**（票 14 的 `1:t=12,0,0`），
所以逐位比的是 `instances[0]`（登记在 §18.4）。
**② 屏幕空间手柄命中（纯函数、无头可调、期望值独立重算）**

```
> build\mmdm_gui.exe --gizmo-dump build\tmp\hit.json --model .dsh\tda\miku.pmx --frame 0 \
      --gizmo-op "select:2" --gizmo-op "hit:translate:640,300"
[OK] gizmo op 1 hit: mode=translate 像素(640, 300) -> 未命中（最近 translate_y 距 76.3475647 像素 / 容差 8）；候选 3 根

# 同一个 op 在 --gizmo-dump 的 JSON 里（期望值的第二个来源；测试是从这里+矩阵自己重算的）：
#   pivot=[0,8,0]  pivot_screen=[640,466.347565]  handle_pixels=90  tolerance_pixels=8
#   translate_x a=[640,466.347565] b=[730,466.347565] d=166.347565
#   translate_y a=[640,466.347565] b=[640,376.347565] d=76.3475647   <- 最近的一根
#   translate_z a=[640,466.347565] b=[640,462.575012] d=162.575012   <- 屏幕长度 3.77 像素（透视缩短）

# tests/test_18_keyframing_loop.py 的独立重算（只读 view/projection/枢轴，自己投影、自己算距离与判定）：
#   线段端点与实现报的 a/b 差 < 0.05 像素；距离、handle、hit 逐条相同（命中/未命中各两个像素 + 外圈）
#   translate_z 的屏幕长度 3.77 像素（不许归一化成 90 像素的箭头）
```

**③ 真窗口里按下 -> 拖动 -> 释放（手工验收，给眼睛一张截图）**

```bat
set PATH=<Qt>\bin;%PATH%
set QT_QPA_PLATFORM=windows
build\mmdm_gui.exe --gizmo-window --model .dsh\tda\miku.pmx --motion .dsh\ground\tok.vmd \
    --frame 518 --viewport-size 1280x800 --gizmo-op "select:2" \
    --gizmo-op "grab:rotate:world:axis:0:723,489:723,589" \
    --gizmo-shot-before build\logs\t18-window-before.png --gizmo-shot build\logs\t18-window-after.png
```

```
[OK] gui viewport: requested=d3d11 backend=D3D11 adapter="Intel(R) Arc(TM) 130T GPU (16GB)" ...
[INFO] gizmo window: platform=windows window=1563x949 viewport=1280x800 投递方式=QtEvent（QApplication::sendEvent）
[OK] gui viewport shot: ...t18-window-before.png size=2560x1600 bytes=526017
     sha256=d858e11b0c69e6ab75bbfcb348d1b1e2f74d18503e4187da7f52e9a9e1748dd2 colors=433 nonblank=true
[OK] gizmo window | op 1 grab: bone #2 'センター' ... handle_hit[mode=rotate hit=1 handle=rotate_x distance=0.157470703 像素/容差 8]
[INFO] gizmo window: op 1 之后重新装配 + 重传：上传 #1 指纹=bb81cda6... -> 上传 #2 指纹=8e0c61aa...（变了=true）
[OK] gui viewport shot: ...t18-window-after.png size=2560x1600 bytes=526644
     sha256=0357cbc23f2d0624a0cb59ea4c90dab074b90410823684d75928398987705528 colors=435 nonblank=true
[OK] gui gizmo window: platform=windows viewport=1280x800 上传 2 次（...->...；变了=true）ops=2 投递失败=0 frames=6 submitted=6
```

两张 PNG 是给眼睛的（**不是**验收，票 28 的纪律）：before 是完整的模型，after 里姿态真的转了 3.22 度。
判据仍然不许是像素级比对；像素级判据一条都没有加。offscreen 下这条路 rc=1 点名（`... 一个像素都没画`）
且**一个 PNG 都不留**（有用例）。

**④ 打键 / 删键：看得见与恢复（逐位）**

```
> build\mmdm_gui.exe --gizmo-dump build\tmp\keying.json --model .dsh\tda\miku.pmx \
      --motion .dsh\ground\tok.vmd --frame 517 \
      --gizmo-op "scrub:517" --gizmo-op "setkey:センター:517:3.5,-1.25,2:0,0,0,1" \
      --gizmo-op "delkey:センター:517"
[OK] gizmo op 0 scrub: frame=517 pose_sha256=33f7c28796259749f289fc9d46bc220de7dcb18a1ac874a0f9972ff72fa70915
[OK] gizmo op 1 set_key: ... 姿态 -> 7bd8075c...（变了=看得见）上传 7f134860... -> bf584460... 变了=true
[OK] gizmo op 2 delete_key: ... 姿态 -> 33f7c287...（**逐位回到 op 0**）；上传 -> 7f134860...（逐位回到 op 1 之前）
     产物 228034 字节 sha256=7f3ccf050cb376c1917261d32bb003b282fb3b73f3488e857e8e681ede28a184

# 228034 字节那个 sha256 == .dsh/ground/tok.vmd 本文件的 sha256（测试自己用 hashlib 算源文件）
# "摆好姿势打键"的本义（新 op keypose）也钉住了：打完键那一帧姿态**一个 bit 都不变**，
#   写进去的三个数 == 看见的世界位置 - 静置平移（静置来自 CLI dump_bones 的独立生产者）
```
单文件逐个跑的计数（票面第 6 条点名的那几个；每个文件都是**独立一次**进程）：

```
: >> build/logs/t18-perfile.txt
test_13_gui_shell:        Ran 9 tests  in 7.440s   OK
test_14_viewport:         Ran 25 tests in 22.594s  OK
test_15_timeline:         Ran 32 tests in 9.152s   OK
test_16_selection:        Ran 23 tests in 17.342s  OK
test_18_keyframing_loop:  Ran 18 tests in 31.456s  OK   <- 本票新增
test_28_gui_screenshot:   Ran 19 tests in 13.640s  OK
test_33_write_back:       Ran 22 tests in 16.565s  OK
test_34_session_camera:   Ran 22 tests in 2.887s   OK
```
**⑤ 反证（先红 -> 还原 -> 绿；源码级的三处都真的跑过）**

| # | 注入 | 期望红在哪 | 实测（原始输出在 `build/logs/t18-red-*.txt`） |
|---|---|---|---|
| a | `timeline.cpp`：编辑之后不作废帧缓存与世界 | ①（上传的字节没变） | 红 2 条：`编辑之后上传的字节没变（闭环断了）`、`打键之后那一帧的姿态没变 —— 编辑不可见` |
| a2 | `viewport.cpp`：`set_scene` 不标脏 | 真窗口那条路 | 红：`op 1 之后控件**没有**把新的一批字节传上去（上传次数停在 1）—— 「画面跟着动」断了（rc=1）` ＋ 控件自己点名 `有人换了场景却没让资源重传 ... 这一次画出来的是**旧几何**` |
| b | `gizmo.cpp`：`decide_handle_hit_core(..., false) -> true`（恒返回最近） | ②（未命中被判成命中） | 红 3 条：`miss_diag/translate：实现的命中判定与独立重算不符（像素 (685, 421)）`、注入用例、`grab` 没抓住却没红 |
| b2 | `$MMDM_GIZMO_HIT_NEAREST=1`（测试注入） | rc=1 + 点名 | `[FAIL] gizmo hit: 注入让判定偏离了正确判定（$MMDM_GIZMO_HIT_NEAREST）：正确判定 = 未命中，注入后的判定 = translate_x d=44.84 像素（容差 8 像素）` |
| c | `gizmo_session.cpp`：`delkey` 当成写键 | ④（逐位恢复） | 红 3 条：姿态没回到 `33f7c287...`、上传没回到 `7f134860...`、产物 sha256 != 源文件 |

每条都：注入 -> `cmd //c "tools\build.bat"` -> 跑用例（红）-> 还原 -> 重新构建 -> 再跑（绿）。
交付树里没有注入残留（`git diff` 里看不到）。

**⑥ 全量套件（带 Qt）**

```
> set MMDM_QT_ROOT=<repo>\.dsh\qt\6.11.2\msvc2022_64
> set PATH=<Qt>\bin;%PATH%
> cmd //c "tools\test.bat"
Ran 1006 tests in 345.891s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1006 个用例全部通过
[OK] tests

```

**⑦ 工作树干净 + 改动行数**

```
> git status --short
 M docs/build/qt-gui.md
 M src/gui/gizmo.cpp
 M src/gui/gizmo.h
 M src/gui/gizmo_cli.cpp
 M src/gui/gizmo_cli.h
 M src/gui/gizmo_session.cpp
 M src/gui/gizmo_session.h
 M src/gui/timeline.h
 M src/gui/viewport.cpp
 M src/gui/viewport.h
 M src/gui/viewport_cli.cpp
 M src/gui/viewport_cli.h
 M src/gui/viewport_scene.cpp
 M src/gui/viewport_scene.h
?? tests/test_18_keyframing_loop.py         （新文件，580 行）

> git diff --numstat
233	0	docs/build/qt-gui.md
321	0	src/gui/gizmo.cpp
124	0	src/gui/gizmo.h
319	12	src/gui/gizmo_cli.cpp
7	2	src/gui/gizmo_cli.h
629	24	src/gui/gizmo_session.cpp
99	2	src/gui/gizmo_session.h
10	0	src/gui/timeline.h
126	11	src/gui/viewport.cpp
42	1	src/gui/viewport.h
62	64	src/gui/viewport_cli.cpp
14	0	src/gui/viewport_cli.h
132	37	src/gui/viewport_scene.cpp
27	0	src/gui/viewport_scene.h

```

（`build/**` 是构建产物、已被 gitignore；本票的临时脚本与日志都在 `build/tmp/`、`build/logs/` 下。）

### 待裁决（tech lead）

★ **拖拽的平移多带一份静置平移**（详见 `docs/build/qt-gui.md` §18.6 与 §18.8 第 2 条）★

`BonePose::translate` 是**解算空间**（= 静置 + 键的位移），而写回缝交出去的 `GizmoTransform` 被算子
（票 32）当成**键空间**的数（"按你给的数字写"）。于是 `grab` 一个**平移**手柄时，写出来的键多带一份
静置平移：实测在 `センター` 上沿 x 拖 100 像素，世界从 `(1.0026, 7.65, -5.5129)` 变成
`(3.6477, 15.65, -5.5129)` —— x 对了、**y 同时跳了 +8**（正是 `センター` 的静置 y）。

* 本票**没有改**：改它会改掉"拖拽写出来的那七个数"的语义，而 `tests/test_16_selection.py` 的用例序列
  是按现状钉的（实测：把换算搬进拖拽之后 `test_16` 有 3 条红，其中一条是"第二次拖拽的像素下没有
  可拾取的骨"）。票面的边界写着票 16/33 里只有"真窗口拖拽 / 画面跟着动"那批可以动 ⇒ 不在本票的范围。
* 本票把这次减法在 `keypose` 里**做对并证过**（打完键那一帧姿态 bit 级不变），也把"交给写回缝的那组数"
  打进了结果 JSON（`edit_request`）—— 需要的是把同一个换算搬到拖拽，或者把"键的位移"这件事统一到
  算子/求值器的口径上（那会动到票 32/33 的地盘，本票不碰）。
* 本票的真窗口截图与逐位对账用的是 **rotate 手柄**（旋转没有静置偏移 ⇒ 这条链是干净的），
  所以"画面跟着动"这条验收没有踩在这个缺陷上。

### 登记的缺口（本票没做）

1. **平面手柄没有屏幕空间命中判据**（`translate_xy/yz/zx`）：`hit:` 只报轴手柄与旋转外圈；拖这几个手柄
   仍然要脚本点名。
2. **合成鼠标事件不是操作系统输入**（`QApplication::sendEvent`）—— 它证的是"控件 -> 会话"通了，
   **不**证 Windows 的输入队列（票 14/16 的既有口径）。
3. **拖拽/打键之后撤销栈没动**（票 17 的地盘）；**Blender/mmd_tools 端到端重放**没做（票 10/26）。
4. 逐位对账的口径是 `instances[0]`（会话 1 个实例 vs `--viewport-dump` 2 个实例）。
5. **IK 驱动的骨**：`keypose` 对"被 IK 解算出来的骨"意味着把解算结果固化在那一帧；ADR-0011 的懒接管
   是**定理**，本票没有证它在这条路上成立。
6. 票 16 的第 2 条缺口（**拾取用默认相机**）由票 34 处理：本票的会话装配用的是会话相机
   （`camera_view()`，票 34），拾取与 `hit:` 也走同一台相机 —— 但"消费动作里的相机轨"这件事的
   完整证据在票 34 的地盘上。

### 下一步（谁的地盘）

* 票 36（会话诚实性）会碰同一批文件：本票留下的三条口径（上传账本、`edit_request`、"要画的字节 != 
  最后一次上传的那批"的点名）都在 `src/gui/viewport.{h,cpp}` 与 `gizmo_session.{h,cpp}` 里，
  改动时请把它们继续钉住。
* 若采纳"把换算搬进拖拽"的裁决，动的是 `src/gui/gizmo_session.cpp` 的 `begin_drag`（一行）＋
  `tests/test_16_selection.py` 的用例序列（那不是本票可以动的批次）。