# 10a 报告：三份值搬进新会话层

分支 `stageii/10a-the-values-move`，基线 `e434aca5`。五个提交 + 这份报告：

| 提交 | 内容 |
| --- | --- |
| `696ecfa8` | 11 个文件 `git mv` 进 `src/session_next/`（纯搬家，内容 100% 相同） |
| `27a65baa` | 59 个文件：57 个改 include（其中 8 个是搬走的文件自己），另 2 个只改注释里的路径 |
| `9fd898ba` | 两条链接行：新层不再链旧层，旧层反过来链新层 |
| `b4e86e4e` | `GestureScope::TheBitsSayNo` → `BitsSayNo`（命名门禁，见第六节） |
| `8fa94c51` | 票 11 的清单加一条：这条临时边随旧层一起消失 |

## 一、搬了什么

11 个文件、2350 行，命名空间仍是 `mmdm::session`：

| 文件 | 行数 | 从 | 到 |
| --- | --- | --- | --- |
| `view.h` / `view.cpp` | 116 + 289 | `src/session/` | `src/session_next/` |
| `view_write.h` / `view_write.cpp` | 52 + 189 | 同上 | 同上 |
| `undo.h` / `undo.cpp` | 68 + 281 | 同上 | 同上 |
| `session_state.h` / `session_state.cpp` | 265 + 351 | 同上 | 同上 |
| `selection.h` / `selection.cpp` | 150 + 505 | 同上 | 同上 |
| `gizmo_gesture.h` | 84 | 同上 | 同上 |

搬家只有两种改动：文件里的 include 路径，以及第六节那一处枚举子改名。没有转发头、没有第二份值、没有给类型加 next 名字：`grep -rn 'session/view.h\|session/view_write.h\|session/undo.h\|session/session_state.h\|session/selection.h\|session/gizmo_gesture.h' src tests` 只剩一条命中，就是第二节最后一格那处拒绝文本里的路径；include 那一行全仓零命中。

`view.cpp` 与基线的那一份逐字比，只有第一行不同：

```
$ git show e434aca5:src/session/view.cpp > /tmp/view_base.cpp && diff /tmp/view_base.cpp src/session_next/view.cpp
1c1
< #include "session/view.h"
---
> #include "session_next/view.h"
```

两处与票面字面不同，都记在这里：

- 票面写 `gesture_override.h`。这个仓里没有这个文件；84 行的那一份是 `src/session/gizmo_gesture.h`（`View::gesture_` 那一格的手势现场）。`src/core/gesture_override.h`（候选姿态，158 行）本来就住内核，不是这一票的对象。
- `session_state_json.h` / `session_state_json.cpp`（29 + 127 行）留在旧层。它是旧层工程文件那一侧把状态格写成/读出文本的读者，不是值本身；这一票只改它 include 的那一行。

## 二、旧层怎么改的 include

- 六个头在全仓 57 个文件里各出现一次，一律 `#include "session/X.h"` → `#include "session_next/X.h"`。搬走的文件里那一行也跟着改（`view.h` 里的 `session/gizmo_gesture.h` 与 `session/session_state.h`、`session_next/session.h` 里的 `session/view.h` 等）。
- 旧层被碰的是这 26 个：`app_session*`、`timeline*`、`gizmo_session*`、`app_state.h`、`readings.h`、`gizmo.h`、`bone_overlay.h`、`session_state_json.cpp`。它们与旧层的其余部分一行逻辑都没动（`git diff e434aca5 -- src/session` 只有 include 行与注释路径行）。
- 消费者同理：`src/operators`、`src/operators_next`、`src/gui`、`tests/probes`。
- 4 处注释里的路径跟着改（`session/selection.h|.cpp` → `session_next/...`）：`src/gui/interface_reading_operators.cpp`、`src/session/app_session.h`、`src/session/bone_overlay.h`（两处）。
- 1 处**字符串字面量**里的路径没动：`src/session/app_session_view.cpp:353` 的拒绝文本里写着 `session/selection.h`。改它就是改产品输出文本，而这一票的判据是行为不变；那一段是旧层的东西，随旧层一起消失。

完整的一段（`git diff --stat e434aca5 -- src/`，62 个文件、85 行加、86 行删；搬走的 11 个文件被 git 认成 rename，所以只显示它们改的那几行）：

```
 src/gui/interface_reading_operators.cpp         | 2 +-
 src/gui/session_executor.cpp                    | 2 +-
 src/operators/edit_actions.cpp                  | 4 ++--
 src/operators/gizmo_actions.cpp                 | 4 ++--
 src/operators/session_actions.cpp               | 2 +-
 src/operators/session_decls.cpp                 | 2 +-
 src/operators/the_readings.cpp                  | 2 +-
 src/operators_next/answer.h                     | 4 ++--
 src/operators_next/derived_store.h              | 2 +-
 src/operators_next/edit_writes_internal.h       | 2 +-
 src/operators_next/frame_family.cpp             | 4 ++--
 src/operators_next/gesture_writes.cpp           | 4 ++--
 src/operators_next/gizmo_gesture.cpp            | 6 +++---
 src/operators_next/gizmo_machine.h              | 8 ++++----
 src/operators_next/gizmo_machine_detail.h       | 6 +++---
 src/operators_next/history_family.cpp           | 4 ++--
 src/operators_next/key_writes.cpp               | 2 +-
 src/operators_next/picture.cpp                  | 4 ++--
 src/operators_next/reading_text.cpp             | 2 +-
 src/operators_next/rig_family.cpp               | 2 +-
 src/operators_next/state_family.cpp             | 2 +-
 src/operators_next/values.cpp                   | 2 +-
 src/operators_next/values.h                     | 4 ++--
 src/operators_next/view_writes.cpp              | 6 +++---
 src/operators_next/world.h                      | 2 +-
 src/session/CMakeLists.txt                      | 2 +-
 src/session/app_session.h                       | 6 +++---
 src/session/app_session_edit.cpp                | 2 +-
 src/session/app_session_keys.cpp                | 2 +-
 src/session/app_session_load.cpp                | 2 +-
 src/session/app_session_view.cpp                | 2 +-
 src/session/app_state.h                         | 2 +-
 src/session/bone_overlay.h                      | 4 ++--
 src/session/gizmo.h                             | 2 +-
 src/session/gizmo_session.cpp                   | 2 +-
 src/session/gizmo_session.h                     | 6 +++---
 src/session/gizmo_session_camera.cpp            | 2 +-
 src/session/gizmo_session_controllers.cpp       | 2 +-
 src/session/gizmo_session_ops.cpp               | 2 +-
 src/session/readings.h                          | 2 +-
 src/session/session_state_json.cpp              | 2 +-
 src/session/timeline.cpp                        | 2 +-
 src/session/timeline.h                          | 4 ++--
 src/session/timeline_digest.cpp                 | 2 +-
 src/session/timeline_edit.cpp                   | 2 +-
 src/session/timeline_frame_cache.cpp            | 2 +-
 src/session/timeline_gesture.cpp                | 2 +-
 src/session/timeline_world.cpp                  | 2 +-
 src/session/viewport_scene.cpp                  | 2 +-
 src/session_next/CMakeLists.txt                 | 3 +--
 src/{session => session_next}/gizmo_gesture.h   | 0
 src/{session => session_next}/selection.cpp     | 4 ++--
 src/{session => session_next}/selection.h       | 2 +-
 src/session_next/session.h                      | 4 ++--
 src/{session => session_next}/session_state.cpp | 2 +-
 src/{session => session_next}/session_state.h   | 0
 src/{session => session_next}/undo.cpp          | 2 +-
 src/{session => session_next}/undo.h            | 0
 src/{session => session_next}/view.cpp          | 2 +-
 src/{session => session_next}/view.h            | 4 ++--
 src/{session => session_next}/view_write.cpp    | 2 +-
 src/{session => session_next}/view_write.h      | 2 +-
 62 files changed, 85 insertions(+), 86 deletions(-)
```

## 三、临时边怎么消失的

两条链接行原文（`src/session_next/CMakeLists.txt` 与 `src/session/CMakeLists.txt`）：

```
target_link_libraries(mmdm_session_next PUBLIC mmdm_core mmdm_io mmdm_eval mmdm_report mmdm_cpu_render)

target_link_libraries(mmdm_session PUBLIC mmdm_session_next mmdm_core mmdm_io mmdm_eval mmdm_physics mmdm_report
  mmdm_bake mmdm_cpu_render)
```

票 04 记下的那条 `mmdm_session_next → mmdm_session` 不在了；新层的依赖表里没有任何一条指向旧层，`mmdm_session_next.lib` 的归档命令只收它自己的 obj。方向现在是**旧层借新层**（`mmdm_session → mmdm_session_next`），这是临时边：票 11 删旧层时一起消失，那一句已经写进 `.scratch/the-session-is-three-values/issues/11-the-old-layers-are-deleted.md` 的清单。

新层那张归档命令只收它自己的 6 个 obj，旧层的库一个都不在里面：

```
$ cd build && ninja -t commands mmdm_session_next.lib | tail -1 | tr ' ' '\n' | grep -E 'lib.exe|/out|\.obj'
...\lib.exe
/out:src\session_next\mmdm_session_next.lib
src\session_next\CMakeFiles\mmdm_session_next.dir\selection.cpp.obj
src\session_next\CMakeFiles\mmdm_session_next.dir\session.cpp.obj
src\session_next\CMakeFiles\mmdm_session_next.dir\session_state.cpp.obj
src\session_next\CMakeFiles\mmdm_session_next.dir\undo.cpp.obj
src\session_next\CMakeFiles\mmdm_session_next.dir\view.cpp.obj
src\session_next\CMakeFiles\mmdm_session_next.dir\view_write.cpp.obj
```

`ninja -t commands mmdm.exe` 的链接输入顺序（旧层在前、新层紧跟）：

```
... src\cpu_render\mmdm_cpu_render.lib src\session\mmdm_session.lib src\render\mmdm_render.lib ... src\session\mmdm_session.lib ... src\session_next\mmdm_session_next.lib src\eval\mmdm_eval.lib ...
```

## 四、判据换了一个代理（这一票最要紧的一段）

票面的硬判据是「两个旧产品 exe 的 sha256 逐字不变」。实测变了：

| 文件 | 基线 | 这一票之后 |
| --- | --- | --- |
| `build/mmdm.exe` | `bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859` | `2d4641c64c6c213633a9807b811aab74d0b0126935f170b9d07fd759f7edbcde` |
| `build/mmdm_gui.exe` | `d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9` | `eeeece6f516e45f43bacc3ef4db565b77eb1f5e2dcd7c467986b79062ebbd52a` |

两个文件大小逐字节相同（6,914,560），差异只在布局。为什么这不是行为变化，四条读数：

**1. 基线在同一棵树里可复现。** `git checkout e434aca5` 之后 `mise run build`（本 worktree 的路径、本 worktree 的 `profiles/`）得到的就是上表左边那两枚 sha。构建没有漂。

**2. 搬走的 5 个 obj 与基线同名 obj 的差异只有两类。**

```
build/src/session/CMakeFiles/mmdm_session.dir/<x>.cpp.obj      基线
build/src/session_next/CMakeFiles/mmdm_session_next.dir/<x>.cpp.obj  这一票
```

| obj | 字节数 | 差异字节 | 差异是什么 |
| --- | --- | --- | --- |
| `view_write` | 89077 / 89077 | 3 | COFF 头时间戳 |
| `view` | 38201 / 38201 | 19 | 时间戳 + 源路径 |
| `selection` | 178259 / 178259 | 107 | 时间戳 + 匿名命名空间符号名 |
| `undo` | 303589 / 303589 | 444 | 同上 |
| `session_state` | 61196 / 61185 | 10925 | 同上（短 11 字节是 anon 符号改名连带） |

第二类是 clang 把翻译单元名折进匿名命名空间的 mangled 名字（`?A0x5837F5B1@session@mmdm@@` → `?A0x57306FC@session@mmdm@@`），只改符号拼写，代码与数据一字节没变。静态库不过 `/Brepro`，COFF 头的时间戳本来每次编译都不同。

**3. 重链证明（更强的一条）。** 把基线 `mmdm_session.lib` 的 53 个成员按归档里的原顺序取出来，只把 5 个成员换成**新层编出来的那 5 个 obj**，重新归档，再用当前树的其余全部 obj 重链：

```
mmdm.exe     -> bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859
mmdm_gui.exe -> d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9
```

两枚都与基线逐字相同。这把差异**定位**到链接输入顺序，而不是「恰好一样」：值搬进独立静态库之后，链接行上 `mmdm_session_next.lib` 整份排在 `mmdm_session.lib` 之后，MSVC 按输入顺序铺节，后面所有地址整体挪位。基线的顺序是：那 5 个 obj 在 `mmdm_session.lib` 里按字母序夹在 `session_borrow` 与 `session_state_json`/`timeline*`/`viewport_scene` 之间；只要值住进独立库，就不可能再插回那些位置。

**4. 想保住 sha 只有两条路，两条都与这一票的约束冲突。** 旧库继续编这 5 个文件（=第二份值，票面禁止）；或者加一个 `/ORDER` 顺序文件（一条只为冻结字节而存在的开关，哲学禁止）。

于是用户裁决：**代理失效就换代理，换更强的三条**——对象同一性、重链复现、行为判据全开（这一票跑 full 档而不是 fast 档）。

**从此 exe 的 sha256 不再是判据。** 它从这一票起会一直变（10b 删 `status`、10c 搬前端都改行为）。往后「旧树零改动」的判据是 `git diff` 那一条，加上 full 档与器械。

## 五、可观察行为：逐条读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；只在基线本来就有 warning 的地方有 warning（9 条 `src/core/persistent_key_map.h:91`、1 条 `src/gui/structure_view.cpp:73`），新层与改动过的 TU 0 条 |
| 2 | `mise run lint` | exit 0（`scripts/lint/source_hygiene.py --all`，零命中） |
| 3 | `./build/mmdm.exe --api-json` 与基线同一棵树 | 73 条；两份输出 sha256 同为 `dfb0e7375f8344d6bb0fdb95b1f67fe73c355d666423193e6db6682992551908`（逐字节相同） |
| 4 | `./build/shadow_tree_runs.exe`（仓库根，基线/这一票各一次） | 两边都是 1190 行、`instrument done steps=388 failures=0`；逐行比只有 5 行不同，全是 `world_diagnostics` 的 `elapsed_ms`（负载，不是判定） |
| 5 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0，`dirty=no`、`stale=no`、`exe-sha256=2d4641c6…`；结果文件 `build/test-results/20261112T224852Z-fast-j4.txt` |
| 6 | `mise run test --tier full --no-build -j 6` | 三趟，每趟都是 `passed 196, failed 0, errored 0, skipped 0`、exit 0、`stale=no`、`exe-sha256=2d4641c6…`：`build/test-results/20261112T230033Z-full-j6.txt`（`@8fa94c51`）、`…T230417Z-full-j6.txt`（`@277e5ecf`）、`…T230805Z-full-j6.txt`（`@885b1ccd`）。三趟的 `dirty=yes` 原因只有一条：树里躺着这份报告的文本（它不进任何产物；同一枚 exe 的 fast 档那一趟是 `dirty=no`）。full 档要求盘上有便携版：先 `mise run portable-build`（`build/portable-build/mmdm.exe`），再用 `--no-build` 跑；第一次没建它时 runner 当场点名了七个模块并 exit 2 |

## 六、顺带的命名：一个枚举子

`src/session_next/selection.h` 的 `enum class GestureScope` 有一个 `TheBitsSayNo`。文件搬进新层之后，`scripts/lint/source_hygiene.py` 的 article 规则（新层里任何 `The[A-Z]` 标识符）当场报了两条命中。改名的只有这两个词，枚举值与代码零变化：改名前后两枚新 exe 的 sha 逐字相同（`2d4641c6…` / `eeeece6f…`），这是「纯改名」的读数。

## 七、注释

新增注释 0 条。删掉 1 条：`src/session_next/CMakeLists.txt` 里那句「编辑数据、视图与编辑史各只有一处家，那一处今天是会话层：新会话层借过来用」——那条边没了，借的理由也就不存在了。

## 八、下一票从这里接

- 10b 改指新层时，`src/session` 的 `app_session*`/`timeline*`/`gizmo_session*` 仍是产品的活代码，它们现在从 `session_next/` include 那几份值。
- 票 11 删旧层时，旧层那张临时边 `mmdm_session → mmdm_session_next` 一起消失（清单里已有一条）。
- 值里「身份不含手势」那条裁决没有被这一票碰到：`View::compute()` 与 `compute_picture_key()` 逐字未改（第一节那条 `git show e434aca5:src/session/view.cpp | diff` 的读数：整份 `view.cpp` 只有 include 那一行不同）。
