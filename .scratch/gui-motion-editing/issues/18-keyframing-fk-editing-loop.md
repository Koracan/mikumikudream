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
      --motion （已移除的本机第三方见证现场） --frame （数字按政策移除） --gizmo-op "select:2" \
      --gizmo-op "grab:rotate:world:axis:0:723,489:723,589"
[OK] gizmo op 1 grab: bone #2 'センター' 抓住 rotate_x（距 0.157470703 像素）
     transform_sha256=f58ec167a95016a2347c700773ac583a9e2f91a58b12bab9a117504e2286cf68
     写回[算子 motion_set_key status=ok wrote_edit=1]
     上传 bb81cda64a33cbab907602933c4209f2120516880b853c6c067bdd3de3cd6f5c
       -> （摘要值按政策移除） 变了=true 可见=true

> build\mmdm.exe motion_set_key --model .dsh\tda\miku.pmx --motion （已移除的本机第三方见证现场） \
      --output build\tmp\rot518-cli.vmd --bone センター --frame 518 \
      --rotation -0.0281143226,0,0,0.999604702      # 这四个数就是 dump 里 edit_request.transform.rotate
[OK] motion_set_key: bone='センター' frame=518 kind=changed bone_keys=（数量按政策移除） morph_keys=（数量按政策移除） camera_keys=0 ik_frames=0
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
build\mmdm_gui.exe --gizmo-window --model .dsh\tda\miku.pmx --motion （已移除的本机第三方见证现场） \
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
      --motion （已移除的本机第三方见证现场） --frame （数字按政策移除） \
      --gizmo-op "scrub:517" --gizmo-op "setkey:センター:517:3.5,-1.25,2:0,0,0,1" \
      --gizmo-op "delkey:センター:517"
[OK] gizmo op 0 scrub: frame=517 pose_sha256=（摘要值按政策移除）
[OK] gizmo op 1 set_key: ... 姿态 -> （摘要值按政策移除）（变了=看得见）上传 （摘要值按政策移除） -> （摘要值按政策移除） 变了=true
[OK] gizmo op 2 delete_key: ... 姿态 -> （摘要值按政策移除）（**逐位回到 op 0**）；上传 -> （摘要值按政策移除）（逐位回到 op 1 之前）
     产物 （体积数字按政策移除）字节 sha256=（摘要值按政策移除）

# （体积数字按政策移除）那个 （摘要值按政策移除） == （已移除的本机第三方见证现场） 本文件的 （摘要值按政策移除）（测试自己用 hashlib 算源文件）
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
| c | `gizmo_session.cpp`：`delkey` 当成写键 | ④（逐位恢复） | 红 3 条：姿态没回到（摘要值按政策移除）、上传没回到（摘要值按政策移除）、产物 sha256 != 源文件 |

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
   ★ **2026-09-30 更新：这条缺口被拆成两半，都不再由本票承担** ★
   (a) **「写进去的是哪一层的数」**：票 19 的 ② 已修 —— `keypose` 与拖拽种子现在写**这根骨自己的动画值**
   （`anim_rotate`），判据在 `tests/test_19_ik_grab_key_space.py`（9 条；反证：换回 `pose.rotate` ⇒ 5/9 红）；
   (b) **「被模型自带 IK 解算出来的链节骨」这条路**：票 37 已把它变成**点名拒绝**（结构性判据，
   `tests/test_37_refuse_ik_solved_keys.py`）；**整段折叠**那半的证据在票 10 与票 19 的 ③ 上。
6. 票 16 的第 2 条缺口（**拾取用默认相机**）由票 34 处理：本票的会话装配用的是会话相机
   （`camera_view()`，票 34），拾取与 `hit:` 也走同一台相机 —— 但"消费动作里的相机轨"这件事的
   完整证据在票 34 的地盘上。

### 下一步（谁的地盘）

* 票 36（会话诚实性）会碰同一批文件：本票留下的三条口径（上传账本、`edit_request`、"要画的字节 != 
  最后一次上传的那批"的点名）都在 `src/gui/viewport.{h,cpp}` 与 `gizmo_session.{h,cpp}` 里，
  改动时请把它们继续钉住。
* 若采纳"把换算搬进拖拽"的裁决，动的是 `src/gui/gizmo_session.cpp` 的 `begin_drag`（一行）＋
  `tests/test_16_selection.py` 的用例序列（那不是本票可以动的批次）。

### 裁决后的那一轮：平移换算搬进拖拽（tech lead, 2026-09-30）

**裁决**：坐标空间混用是一条**真 bug**（不是"约定不同"）—— 算子 `motion_set_key --translation` 的数在**键空间**（"按你给的数字写"），拖拽交出去的是**解算空间**的数。用户看见的是"我往右拖，模型同时往上飘"，而"**看见什么就得到什么**"是这个闭环存在的唯一理由。

**改了什么**（都在票面的边界内，没有碰 `src/eval/**`、`src/operators/**`）：

* `src/gui/gizmo_session.cpp` 新增 `rest_local_translation(skeleton, bone) = origin - 父骨 origin`（**与求值器同一份定义**：`skeleton_evaluator.cpp` 的 `initial_translate`），拖拽的起点（`begin_drag`）与 `keypose` **共用**它；`release()` 不再换算（缝交出去的永远是键空间的数）。
* 旋转**没有动**：PMX 的骨没有静置旋转 ⇒ `rotate`/`rotate_view` 交出去的旋转本来就是键空间的数（真窗口截图与逐位对账用的就是它）。
  ★ **这一句的理由在票 19 被推翻（2026-09-30）** ★：「PMX 的骨没有静置旋转」**不足以**推出「旋转是键空间的数」——
  解算空间的 `rotate` 还含 **IK 解算**与**付与**两层合成（`skeleton_evaluator.h:50` vs `:52`）。
  实测：`append-keys` 的 `回転付与子` 帧 20 上，旧实现交出去 `[0.144526616, 0.377972007, -0.0598648861, 0.91250509]`，
  而盘上的键是 `[0, 0.382683486, 0, 0.923879623]`（离 **1116392222 ulp**）。票 19 的 ② 已改成**共用定义**
  `key_space_rotation(pose) = pose.anim_rotate`（拖拽种子 `:702` 与 `keypose` `:1200` 两处）。
  ⇒ 本票那句的**结论**没被推翻（当票的锚都在非付与、非 IK 的骨上），被推翻的是它的**理由**。

**第一版修错了、被自己的锚抓住**：先用 `Bone::origin`（**绝对**位置）当静置 —— 对 `センター`（父骨 全ての親 在原点）恰好也对，所以当时的 keypose 用例是绿的；换成 `頭`（父骨 `首` 在 `(0, 16.339260, -0.109950)`）就露出来：头整整往下跌 **16.339** 个单位。**差的那一份是父骨的绝对位置。** 这也说明"期望值必须绑在真值上、骨头要挑一根会把口径错误放大的"是**必要的**（tech lead 的条件 2 救了一次）。

**新的锚**（`tests/test_18_keyframing_loop.py` 的 `KeySpaceAnchorTest`，4 条，骨头选 `頭`）：

| 用例 | 判据 | 期望值来源 |
|---|---|---|
| `test_a_translate_drag_moves_the_bone_along_its_axis_only` | 沿 x 拖 100 像素 ⇒ 世界**只**沿 +x 走；位移 == 100 像素对应的世界尺度；键里的数 == 那个位移；拖之前的世界位置 == 静置 | CLI `dump_bones`（无动作）＋ dump 的 camera 矩阵（世界/像素比） |
| `test_keypose_in_the_rest_pose_writes_zero` | 静止姿态上打键 ⇒ 键里的三个数必须是 0 | 第一性（"键 = 相对静置的位移"）；并用 CLI 确认那根骨的父骨离原点很远（不是空断言） |
| `test_keypose_on_the_head_at_an_interpolated_frame_changes_nothing` | 帧 517 的 `頭` 打键之后姿态 bit 级不变 | 会话自己的姿态指纹（前后逐位比） |
| `test_keypose_reproduces_the_authors_numbers` | 帧 （数字按政策移除） 的 `センター`：写回去的三个数 == 文件里作者的键 | 测试自己按 VMD 格式解出来的 `那份第三方动作见证` 字节 |

★ **2026-09-30 就地更正（票 19 的实测）：上表第 3 行那条「姿态 bit 级不变」只在小前提下成立** ★
前提 = 「`ik_rotate` / 静置旋转 / `append_rotate` 三个都是单位四元数」（本票的锚恰好都落在这类骨上：`頭` / `センター`）。
在**付与子**与**被模型自带 IK 驱动的骨**上它**不成立** —— 差 **2 ulp**，原因是**采样器那一次 float32 归一化**
（`src/eval/motion_sampler.cpp:170/176/197/198` → `src/eval/math.cpp:23-28` 的 `quat_normalize`）：
交出去的数是 `normalize(盘上的键)`，写回文件后再采样会再归一化一次。
⇒ 判据必须写成「float32 **逐步**模拟 `quat_normalize` 之后逐位相等」（`tests/test_19_ik_grab_key_space.py`），
**不许**放宽容差、也不许当「约等于」。同一处更正写在 `docs/build/qt-gui.md` §18.6 的末尾
（那里同时更正了本节「旋转不用换算」的**理由**：没有静置旋转只挡住静置那一半，`rotate` 里还有 IK 与付与两层合成）。

反证（先红 -> 还原 -> 绿，原始输出 `build/logs/t18-red-anchor-build.txt` / `t18-green-anchor.txt`）：
把 `rest_local_translation` 换成"返回绝对 `origin`" ⇒ **锚 3 条红**（`沿 x 拖 100 像素，y 却动了 -16.339260`、`静止姿态上打键，键里的 y 不是 0`、`打键改了姿态`）**＋ `test_16` 3 条红**；还原之后两边全绿。

### 动过的 `tests/test_16_selection.py`：只有**像素**，判据一个字没动

tech lead 批准动这批像素（条件 1：变的只能是期望值/像素本身，因为中间状态合法地变了）。逐条交代：

1. `HeadlessEqualsGuiTest.OPS` 的第 2、3 条：按压像素 `(600,150)` -> `(740,161)`（第 3 条的像素增量保持原来的 `(104,74)`）。
   **为什么**：第 1 条拖拽现在**只**按拖拽量移动骨头（沿 x 拖 100 像素 ⇒ 世界只动了 `+3.00301218` 的 x，不再多带一份静置偏移），那根骨（`#19 頭`）因此整体右移 100 像素 —— 老的第 2 条按 `(600,150)` 时，那个像素下面**已经没有骨了**（实测 `候选 166 根、命中 0 根`）。
   **新像素怎么来的**：`(740,161)` = 第 1 条拖拽之后**那根骨自己的世界位置投影回屏幕**的像素（用 dump 的 camera 矩阵算出来的）；实测在那个像素 `pick` 命中的就是同一根骨 `#19 頭`。
2. `WriteBackSeamTest`：`DRAGS[:2]` -> 新常量 `DRAGS_AFTER_A_TRANSLATE`（第 2 条也是 `(740,161)` -> `(740,261)`，增量保持 100 像素）。
   **为什么**：同上（两条拖拽接着跑，按压像素必须跟着第 1 条把骨挪到哪走）。`test_write_back_bypass_is_caught` 用的 `DRAGS[:1]` 没动。
3. `DRAGS` 本身（`DragMathTest` 里每条**各起一个新会话**跑的那 8 条）**一个字没改**。
4. ▶ 断言、容差、期望值、用例的**意义**：**一条都没动**（不是我放宽了什么，是那个像素下面真的换了东西）。

### 平面手柄：**没有暴露**（tech lead 的第二个问题）

逐条查过：

* `key_widgets()`（票 13 的控件树，13 个键位控件）里**没有**任何手柄控件；`shell.cpp` 里没有一行画手柄的代码；视口只画模型（真窗口截图里一根箭头都没有）。
* 鼠标那条路（`grab:` / 控件收到鼠标事件 -> `gizmo_hit_handle`）的候选集**只有**轴手柄（`translate_x/y/z`、`rotate_x/y/z`）与 rotate 模式的 `rotate_view` ⇒ 用户**指不到**平面手柄。
* 平面手柄只通过"**点名**"可达：`set_drag_spec()`（票 16 的 UI/脚本路径）<- `--gizmo-op "drag:translate_xy:..."`（脚本/无头路径，测试在跑）。

⇒ **不加**命中判据（不为"看起来完整"写一条没人能触发的判据）。**规则**写进了 `src/gui/gizmo.h` 的几何注释与 `docs/build/qt-gui.md` §18.2：**谁把平面手柄暴露到画面上（画出来 / 让用户点到），谁就要带上屏幕空间命中判据**。
### 裁决后那一轮的全量套件（带 Qt）

```
> set MMDM_QT_ROOT=<repo>\.dsh\qt\6.11.2\msvc2022_64 && set PATH=<Qt>\bin;%PATH%
> cmd //c "tools\test.bat"
Ran 1010 tests in 355.108s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1010 个用例全部通过
# 988（master 基线） + 22（本票：18 + 裁决要求的 4 条锚）= 1010；单文件计数见 build/logs/t18-perfile2.txt
```

（`test_16_selection.py` 仍然是 23 条全绿 —— 那一批只换了像素；`test_33_write_back.py` 22 条全绿。）


## tech lead 记账：本票一条锚的**期望被改**（2026-09-29，由票 38 引起，**产品变强**）

`tests/test_18_keyframing_loop.py` 的 `KeySpaceAnchorTest.test_keypose_reproduces_the_authors_numbers`：
* **旧**：把 `センター@518` 上**作者本人的三个数**写回去，断言**产物的 sha256**；
* **38 之后**：交出去的就是 `anim_translate`（**正是作者那条键本身**）⇒ 算子报 `motion_set_key.unchanged`（`wrote_edit=0`、**无产物**）⇒ 产物 sha 是空串 ⇒ 旧断言红。
⇒ **新行为严格更强**（"一个字节都不用改" 比 "重编码出相同字节" 更强）。
**tech lead 裁决 (a)**：该锚改成**两段式** —— (i) 交出的数 == 文件里作者那条键（按采样器那一次 float32 归一化后**逐位**）；
(ii) 写回是 **no-op**（`wrote_edit=0` **且无产物**），并**要求这条新判据自己也有牙**：换回旧值 ⇒ 第一段红；强制造一条键 ⇒ 第二段红。
**理由**：(b) 的兼容式会把"no-op"与"重编码相同字节"两个候选混在一起（判据区分不开）；(c) 是拿位级改善换旧断言不动。
★ 判据因为**产品变强**而改形状，必须**在它住的地方说清** —— 本条即是。

★ **2026-09-30（票 38，tech lead 裁决 (a)）锚的判据变强了，就地记账** ★

`KeySpaceAnchorTest.test_keypose_reproduces_the_authors_numbers` 的期望**从「产物 sha」改成两段式**：

1. 写回去的三个数 == 文件里**作者本人那条键**（**收敛到 float32 再比** = 逐位；dump 的 JSON 用 `%.9g` 往返
   float32，解析回来是最近的 double，差 ~1e-9 ⇒ 直接比 double 会假红；**这不是容差**）；
2. 写回是 **no-op**：`wrote_edit == false` **且** `product_sha256` 空。

**为什么改**：票 38 之后交出去的平移就是求值器的 `anim_translate`（= 作者那条键本身）⇒ 算子判 `unchanged`
⇒ **一个字节都不用改**。这是「逐位往返」的**最强形式**，比断言产物 sha 更强 —— 它把「no-op」与
「重编码出相同字节」两件事**区分开**了。产品变强了，判据跟着变强（**不许**为了让旧用例保持绿而放宽）。

**新判据的牙（两条都跑了；原始输出 `build/tmp/t19/t18-teeth2.txt`）**：
* 把 38 换回旧值 ⇒ **第 1 段红**（交出去的数 ≠ 作者的键）；
* 注入「明明相等却仍写了一条键」（`edit_seam.cpp:262` 强制 `wrote_edit=true`）⇒ **第 2 段红**：
  `AssertionError: True is not false : 把作者本人的数写回去**不该重写文件**（no-op）`。

★ **登记的缺口** ★：no-op 时**不记 post-edit 姿态指纹**（`pose_after_sha256` 是**空串**）⇒
「姿态没变」这件事在 no-op 情况下**没有证据**（本票只登记，不动产品）。

★ **另一处用户可见文本**：`src/gui/gizmo_session.cpp` 的 keypose 日志行原来把 `Bone::origin`（**绝对原点**）
印成「静置平移 … 这就是那一次减法」；票 38 起改印**真正的静置局部平移** ★


## 票 56c：值的类别化 + 判据重跑（本轮，追加）

★ 本票面里那份**被移除的第三方见证**的读数（体量 / 样本数 / 结构统计 / 它的摘要）已按同一口径换成
**类别占位符**（`（体积数字按政策移除）` / `（数量按政策移除）` / `（摘要值按政策移除）` / `（数字按政策移除）`），
**结论与关系一个字没改**。被移除的见证不在树里，所以本节原引的原始输出里那些数字**不可再生**。

★ 证据没有消失：同一条判据改在**库内**样机上复跑，下面贴的是**本轮的新原始输出**（类别版）★

`test_18_keyframing_loop` 本机复跑：`Ran 22 tests` / `OK` / `[SKIP-CENSUS] 0 条`
（那一段原始输出里的位移/姿态/上传摘要与骨键数是**被移除见证现场**上的读数 ⇒ 换成类别占位符；
同一批判据今天跑在库内样机上）。
