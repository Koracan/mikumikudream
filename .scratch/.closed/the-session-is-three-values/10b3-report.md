# 10b3 报告：宿主面搬进新宿主层，界面层指过去

分支 `stageii/10b3-the-host-face-moves`，基线 `7c31006b`。两个提交 + 这份报告 + 票 11 清单加两条：

| 提交 | 内容 |
| --- | --- |
| `9718f5c3` | 宿主面搬进 `src/host_next/`（`AppSessionHost` 与 `HostSessionLender`），界面层、命令行、端口库改指新家 |
| `ac24b50d` | 一跑一台宿主成为宿主层的事实：静态工厂换成 `host::the_host_of_this_run(facts)`，窗口只造一次 |

## 一、搬了什么

| 文件 | 从 | 到 | 行数 |
| --- | --- | --- | --- |
| `host.h` → `app_session_host.h` | `src/control/` | `src/host_next/` | 141 → 148 |
| `host.cpp` → `app_session_host.cpp` | 同上 | 同上 | 113 → 121 |
| `host_session_lender.h` | 同上 | 同上 | 42 → 44 |
| `host_session_lender.cpp` | 同上 | 同上 | 9 → 11 |

宿主面 324 行，命名空间 `mmdm::host`。`src/control` 从 12 个文件 2,121 行变成 8 个文件 1,816 行：剩下的全是控制端口自己的那一半（`control_port*.{h,cpp}`、`control_port_declaration.{h,cpp}`）。

`AppSessionHost` 的成员表（搬前搬后同名同序，只多了一个 `friend`）：

| 成员 | 类型 | 是什么 |
| --- | --- | --- |
| `derived_` | `session::DerivedStore` | 派生存储，宿主唯一持有 |
| `the_picture_` | `session::AppPictureInHand` | 手里那一张画面 |
| `verdict_` | `session::AppVerdict` | 上一句判词 |
| `session_` | `session::AppSession` | 会话那一格（见第八节第一条临时边） |
| `answers_` | `session::FileDialogAnswers` | 问人的答案 |
| `session_lender_` | `unique_ptr<HostSessionLender>` | 借条源 |
| `checkpoint_` | `CheckpointOnScopeClose` | 检查点监听者（口上最先注册） |
| `port_` | `unique_ptr<ControlPort>` | 控制端口（见第八节第二条临时边） |
| `offscreen_` | `unique_ptr<session::OffscreenSession>` | 离屏设备 |

与它同住的三个钩子也一起搬：`HostView`（视口像素对那一问）、`QueueDrainer`、`HostDrain`（端口那一口钟）。`session::the_offscreen_session()` 与 `session::let_go_of_the_offscreen_session()` 的实现跟着搬到新家，声明仍在 `session/offscreen_session.h`（它挂在会话那一侧的名字上，读者是 `gpu_render/gpu_frame.cpp` 与两个前端）。

39 条算子的签名一个字没改：`git diff 7c31006b -- src/operators src/session` 为空，`--api-json` 的 72 与 111 条整条 JSON 逐字相同（第五节）。

## 二、一处票面没料到的撞车：搬来的这台叫 `AppSessionHost`

票面写“`src/control/host.*` 的 `SessionHost` 搬进 `src/host_next/`（命名空间仍是 `mmdm::host`）”。事实两处不同：

- 那台宿主今天在 `mmdm`，不在 `mmdm::host`；
- `src/host_next/session_host.h` 里已经有一台 `mmdm::host::SessionHost`（按值持 `session::Session`，器械二十多个探针站在它上面）。

两台同名同类放进同一个命名空间编不过，所以只能有一台让名。让名的是搬来的那一台：`mmdm::host::AppSessionHost`。理由：

1. 名字说出它里面装的是什么，也就说清了它的寿命——它随 `AppSession` 一起死（10b4 换口、11 删旧聚合）。
2. 常驻那台 `SessionHost` 是终局的形状（04 报告那张成员表就是它的成员表），不该为过渡的东西改名，更不该连带改二十多个探针文件。

这条已在开工前报给技负责并获批。读数（名字的大小写与挂载处一次说清）：

```
$ ls src/host_next
CMakeLists.txt  app_session_host.cpp  app_session_host.h  host_session_lender.cpp
host_session_lender.h  session_host.cpp  session_host.h
```

## 三、界面层改指新宿主

热点三个文件逐行理由：

`src/gui/shell.h`（4 行）

| 行 | 改成 | 为什么 |
| --- | --- | --- |
| 3 | `#include "control/host.h"` → `"host_next/app_session_host.h"` | 宿主这一格的头换了家；不留转发头，所以原来那一行必须换掉而不是并存 |
| 72 | `private mmdm::HostView` → `private mmdm::host::HostView` | `HostView` 是宿主那一侧的钩子，随宿主进 `mmdm::host`；窗口只认这一个 |
| 83 | `mmdm::SessionHost &host()` → `mmdm::host::AppSessionHost &` | 窗口交出去的就是它手里那一台，类型跟着换 |
| 323 | 成员 `mmdm::SessionHost &host_` → `mmdm::host::AppSessionHost &` | 同上；引用不动、不加第二份 |

`src/gui/session_executor.h`（6 行）

| 行 | 改成 | 为什么 |
| --- | --- | --- |
| 15 | `class SessionHost;` → `namespace host { class AppSessionHost; }` | 前置声明进它自己的命名空间；只读类型的调用点不付 include 的账 |
| 24, 27, 37 | 三条签名与一处默认参数的宿主类型 | 这三个函数把宿主原样转手给绑定与调用，类型必须与窗口手里那台一致 |
| 53, 68 | `WindowSessionLender` 的构造与成员 | 绑定持的就是宿主引用；类型换、语义不动 |

`src/gui/session_executor.cpp`（20 行，其中 9 处是同一件事）

| 行 | 改成 | 为什么 |
| --- | --- | --- |
| 3 | 去掉 `#include "control/host.h"` | 见下一条 |
| 12 | 加 `#include "host_next/app_session_host.h"` | 按字母序落在自己那一格；这是这个 TU 唯一认识宿主的地方 |
| 78-80 | `ask_a_path` 那条 lambda：`SessionHost::the_one(HostFacts())` → `the_window_of_this_call()->host()` | 这一处原来是“用空 facts 再要一次单例”，只有一个好处是它总能拿到那一台；现在宿主只由窗口造一次，答案队列就问窗口手里那台（第四节） |
| 105, 171, 223, 266, 312, 386, 416, 437 | 参数类型 `mmdm::SessionHost &` → `mmdm::host::AppSessionHost &` | 8 处同一件事：这一串函数是“拿宿主跑一条”的那条路，宿主换了家，类型跟着换 |

其余文件（都是同一件事，没有第二处逻辑）：

- `src/gui/interface_reading_operators.{h,cpp}`：读一格那道接缝的宿主类型与前置声明（2 + 1 行）。
- `src/gui/control_port.{h,cpp}`：`.h` 里那条 include 原本只为一个没写出来的读者存在，删掉；`.cpp` 里 `HostDrain`/`QueueDrainer`/`SessionHost` 三处加 `host::` 限定，并把 `host_next/app_session_host.h` 显式 include 进来（2 + 5 行）。
- `src/gui/window_script.cpp`：三条读数的宿主参数类型（3 行）。
- `src/gui/python_command.cpp`：+1 行 `#include "operators/registry.h"`——它原来从 `gui/control_port.h → control/host.h` 那条链上白拿 `exit_code_refused()`，那条链没有了，就自己点名要。
- `src/cli/session_host.cpp`（4 行）、`src/cli/temporary_session.cpp`（4 行）：include 与 `CliHostDrain`/`HostSessionLender`/`CheckpointOnScopeClose` 的限定。命令行在 10c 之前仍用自己那一份实例（不同进程）。
- `src/control/control_port.{h,cpp}`、`control_port_internal.h`（5 行）：端口库借 `HostView` 的那两处加 `host::` 限定——这就是第八节第二条临时边的头文件那一半。

## 四、一跑一台宿主

`AppSessionHost::the_one` 那个静态工厂没有了，换成宿主层的一个自由函数：

```cpp
//   The host this run stands on: the first asking makes it with that asking's facts and every asking after gets
//   that same one, so a run has one host and asking for a host cannot leave a second one behind.
AppSessionHost &the_host_of_this_run(mmdm::session::HostFacts session_facts);
```

六个出现处，各自的角色：

```
src/host_next/app_session_host.h:113,136     声明与 friend（构造是私有的，只有它能造）
src/host_next/app_session_host.cpp:14        定义（函数内一份静态，构造时吃这一次的 facts）
src/host_next/app_session_host.cpp:113,117   离屏设备那两条自由函数：向这一跑的宿主点名要设备与还给它们
src/gui/shell.cpp:279                        窗口造它：一跑一次，facts 由界面层给
src/cli/session_host.cpp:600                 命令行造它：自己进程里的那一份
```

判据：

```
$ git grep -n 'SessionHost::the_one' -- src/gui        # 空（rc=1）
$ git grep -n 'SessionHost::the_one' -- src tests      # 空（rc=1）
$ git grep -n 'the_one' -- src/host_next               # 空（rc=1）
$ git grep -n 'control/host.h' -- src/gui              # 空（rc=1）
$ git grep -n 'control/host' -- src tests              # 空（rc=1）
```

没有第二台并存的宿主：界面层手里那台就是窗口构造时造的那一台，`MainWindow::host()` 是它唯一的出口；没有为迁移留别名、转发头或兼容 accessor。

## 五、六条读数（基线 `7c31006b` / 这一票 `ac24b50d`）

**1. `mmdm_gui.exe --self-test`**（两边逐字相同）

```
[OK] gui self-test: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=320x200, label(visible=1)=302x182, top-level widgets=1
[OK] gui self-test: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=320x200, label(visible=1)=302x182, top-level widgets=1
```

**2. `mmdm_gui.exe --smoke-test`**（两边逐字相同）

```
[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=1338x800, key widgets=18/18 (size + visibility checked on 11 of them), menus=文件,编辑,视图,帮助, top-level widgets=6
[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=1338x800, key widgets=18/18 (size + visibility checked on 11 of them), menus=文件,编辑,视图,帮助, top-level widgets=6
```

**3. `mmdm_gui.exe python --script <同一条脚本> --model assets/fixtures/chain-hang.pmx --start 0 --end 30`**（离屏平台）

脚本三个最外层调用：`state`、`set_frame(frame=7)`、`beat_viewport`。两边都是 218 行、exit 0；逐行比只有一行不同，就是那个读墙钟的格子：

```
基线  [PROGRESS] window op 2 op_ms=10 started=0 finished=0 ok=0 cancelled=0 frames=0 frame_first=0 ...
这一票 [PROGRESS] window op 2 op_ms=8 started=0 finished=0 ok=0 cancelled=0 frames=0 frame_first=0 ...
```

把 `op_ms=` 那一格抹平之后 218 行逐字相同（`sed 's/op_ms=[0-9]*/op_ms=X/'` 之后 `diff` 为空）。这一格不是行为、是负载：**同一枚二进制跑六趟，只有第 136 行（那条 `[PROGRESS]` 的 `op_ms`）会动，其余 217 行六趟一模一样**。结论行的原文（两边同一条，取改后那一趟）：

```
[STEP] window op 2 beat_viewport ok=1 status=ok action=beat_viewport command=beat_viewport upload=frame:7/start:0/preview:export/pose:1/edit:44e067ba929a29b62ccdf66187533c7b90d5e5e98811498846e7960c87a4d702/instances:1/vertices:24/indices:72/poses:1=1 viewport=... upload_vertices=24 upload_indices=72 upload_frame=7 state=has_model=1 ... frame=7 ... model='鎖' ... dirty=1
[STATUS]  window op 2 path=- from_queue=0 statusbar=session:undo_depth=1 undo_cursor=1 physics=on preview=export candidate_poses=0
[VIEWPORT] window op 2 viewport=756x543 ... conclusion_batch_sha256=eca1139faeeb2bb73bec33f33b972fbe21ab64bd71b3d1c9be2ad5bbdbe6cc8e ...
```

**4. `--api-json`：111 = 72 + 39，且整条不变**

```
mmdm.exe      : 72 条  -> 72 条   | 按名字取对象、json.dumps(sort_keys=True) 逐条比：72/72 逐字相同
mmdm_gui.exe  : 111 条 -> 111 条  | 同上：111/111 逐字相同
gui 减 cli    : 39 条（集合差），名字一个不多一个不少
```

39 条：`ask_choice ask_path beat_viewport camera_gizmo capability_table close_window console display_switches divider gizmo_mouse help_about help_usage keymap panel_switches pixel_of play playback properties_field refresh_widgets screenshot set_language structure_display structure_key structure_menu structure_row structure_view time_cell time_display time_frame time_key time_view trigger_action view_mouse viewport_key viewport_ledger widgets window window_focus window_key`。

**5. 器械**（改前改后各一次，同一行）

```
instrument done steps=442 failures=0
instrument done steps=442 failures=0
```

**6. 两档**

```
fast: counts: cases=134 passed=134 failed=0 errored=0 skipped=0 unknown=0 => green
      20261113T042956Z-fast-j4.txt  dirty=no stale=no exe-sha256=8fd16995… @ac24b50d
full: counts: cases=196 passed=196 failed=0 errored=0 skipped=0 unknown=0 => green
      20261113T043509Z-full-j6.txt  dirty=no stale=no exe-sha256=8fd16995… @ac24b50d（先 mise run portable-build）
```

产品 `mmdm.exe --api-json` 仍 72 条（见第 4 条）。

## 六、链路的代价，三条证据

界面层指过去之后，两个产品的链接行多了 `mmdm_host_next.lib`，而它的两行 PUBLIC 边把两个影子层的导入库也带上了：

```
mmdm.exe     -> … mmdm_session.lib mmdm_host_next.lib mmdm_render.lib … mmdm_operators_next.lib … mmdm_session_next.lib …
mmdm_gui.exe -> … Qt6… mmdm_session.lib mmdm_host_next.lib mmdm_render.lib … mmdm_operators_next.lib … mmdm_session_next.lib …
```

（读法：`build/build.ninja` 里这两个目标的 `LINK_LIBRARIES`。）

**这三条一起才说明“影子层没有跑进产品”：**

1. 链接行原文如上——两条导入库确实在。
2. 名字集合与整条 JSON 逐字相同（第五节第 4 条）——**这一条单独不算证据**：新层的表是另一个单例（`mmdm::operators::Registry`），就算它的代码被拉进来也不会出现在产品的表里。
3. 字节证明：挑一条只写在 `src/operators_next/history_family.cpp` 里的字面量，两个产品映像里零命中；同一条检查对一个只写在旧层的字面量命中一次（正控）：

```
$ grep -c -a -F 'append the edit data this session now holds to its history' build/mmdm.exe      -> 0
$ grep -c -a -F 'append the edit data this session now holds to its history' build/mmdm_gui.exe  -> 0
$ grep -c -a -F 'the live state of this session, read now (not a cached copy)' build/mmdm.exe    -> 1
```

也就是说：链接行上有那两个库，产品映像里一个新层的 obj 都没有。结构上的第二道保险是新层的注册不是静态初始化，而是器械 `main` 里显式叫的十二个 `register_the_*_family()`（`tests/the_shadow_tree_runs.cpp:64-72`），产品一次都不叫。

## 七、控制端口还跑得起来

`--port` 那一路（`[PORT] listening=1 … protocol=mmdm.control/8`），一条真的请求与它的答案：

```
the request: {"type": "run_script", "code": "import mmdm\nanswer = mmdm.invoke_operator(\"state\")\nprint(answer[\"ok\"])"}
the answer : {"status":"ok","result":{},"stdout":"True\n","stderr":"","message":""}
```

同一支 GUI 的 `python --script` 那一路见第五节第 3 条。

## 八、两条临时边，各由谁删

| 临时边 | 今天长什么样 | 谁删 |
| --- | --- | --- |
| `mmdm_host_next → mmdm_session`（还有 `→ mmdm_operators`） | `AppSessionHost::session_` 是 `session::AppSession`，`HostSessionLender` 持 `AppSession &`，`call()` 走旧的 `mmdm::OperatorDoor` 与 `LandTheEdit` | 10b4（39 条换三份值、口换新口）|
| `mmdm_host_next → mmdm_control` | `CMakeLists.txt` 里那条链接；`control/control_port.h`、`control/control_port_declaration.h` 两条 include；`host::HostView` 借给端口库 | 10c（端口搬进 `src/host_next/`）|

两条都写进了票 11 的清单（这一票加的两条），连同“产品链接行里 `mmdm_session`/`mmdm_operators`/`mmdm_control` 消失”那条判据。

## 九、卫生

- `mise run lint`：exit 0（`scripts/lint/source_hygiene.py --all`，零命中——搬进新层的四个文件里没有 `The*` 名字、注释里没有票号与文档指针）。
- `clang-format --dry-run --Werror` 对改动过的 21 个文件：0 处。
- 构建：整份日志只有 5 条 `src/core/persistent_key_map.h:91` 的老 warning（基线就有），新改的行 0 条。
- 文件长度：最大的 `app_session_host.h` 148 行；`src/gui` 里最大的 `shell.cpp` 没动过（1,431 行）。
- 新增注释 1 条（`the_host_of_this_run` 上面那两句英文）：必须写的理由是它说清一条编译器说不出的契约——第一次来的人给的 facts 决定这一跑，后来的人给的 facts 会被丢掉；没有这两句，“传空 facts 也无所谓”是个真会踩的坑。删注释 0 条。
- 没有兼容口：`SessionHost::the_one` 这个符号不存在了（不是改名到别处再转发），`control/host.h` 这个路径不存在了，没有别名、没有转发头、没有第二套宿主、没有旧签名并存。
- 旧层没有长大：`git diff --stat 7c31006b -- src/session src/operators src/session_next src/operators_next src/render src/core` 为空。

## 十、与票面字面的出入

1. 搬来的这台叫 `AppSessionHost` 而不是 `SessionHost`（第二节，已获批）。
2. 票面说“命名空间仍是 `mmdm::host`”——搬之前是 `mmdm`，这一票搬进 `mmdm::host`，所以是“改成”而不是“仍是”。
3. 票面第六节那条“`src/control/host.{h,cpp}` 与 `host_session_lender.*` 只剩控制端口自己用的那一半”：这两个文件整份搬走了，`src/control` 剩下的就是端口自己（第一节的行数）。
4. 票面“三条输出逐字相同”这一条，第 3 条（`python --script`）实际是“218 行里只有 `op_ms` 那一格不同，抹平后逐字相同”，并且已证明那一格在同一枚二进制的两趟之间也动（第五节）。
