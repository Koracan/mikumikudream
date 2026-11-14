# 11b 报告：产品的链接行里不再出现旧库

分支 `stageii/11b-the-product-links-no-old-library`，基线 `a98aafa6`。

| 提交 | 内容 |
| --- | --- |
| `ceaa53fb` | 旧模块表走掉：`src/registration` 与根 `CMakeLists.txt` 里那两处 |
| `f0ee78ab` | `mmdm_fixtures` 只剩规格 DSL：旧注册表里的第二份 `generate_fixtures` 走掉 |
| `c6f3751c` | `version_text.cpp` 不再 include 旧注册表 |
| `e276684f` | 两枚产品的链接行不再点名旧库（连同断边时露出来的两条真依赖） |

## 一、四条入口各是怎么断的

### 1 fixtures：第二份 `generate_fixtures` 走掉

票面点名的三份（`fixtures_operator.{h,cpp}`、`operator_list.h`，合计 68 行）是那台旧算子的声明与
注册；删它们时**同一件事**里还有五份必须跟着走，否则要么编不过，要么把 11c 的纯删除变成一次改动：

| 文件 | 为什么它也在这一条边上 |
| --- | --- |
| `operator_list.cpp`（16 行） | `fixtures_operators()` 的唯一调用者是 `registration.cpp`（同一票删掉）；它 include 的 `fixtures/operator_list.h` 就是被点名的那一份 |
| `dsl/spec_write.{h,cpp}`（21 + 259 行） | 唯一调用者是 `fixtures_operator.cpp`；而且是 `src/fixtures` 里**最后一处** `#include "operators/registry.h"`（`spec_write.h:3`，为了 `OperatorResult`）。留着它，11c 删 `src/operators` 时 `src/fixtures` 就编不过——那正是"纯删除"被破坏的样子 |
| `fixture_specs.{h,cpp}`（28 + 59 行） | `sha256_hex` / `counts_of` / `expected_vmd` 的唯一读者是 `spec_write.cpp`；它的头注释自己写着"只剩 DSL 写侧借用的这几件纯函数"，写侧一走就没读者了 |

留下来的：`dsl/spec_{language,parse,sections,tables,tables_pmx,tables_pmx_structure,tables_vmd}` 与
`probe.{h,cpp}`——新层的 `operators_next/writing_family.cpp:295` 那台 `generate_fixtures` 读规格
走的就是它们（`parse_spec_file` / `SpecFile` / `diagnostic_line`），`src/io/selftest` 读 `probe.h`。

于是 `mmdm_fixtures` 的链接行从 `mmdm_io mmdm_operators` 变成 `mmdm_io` 一条；它也不再往
`MMDM_MODULE_LIBS` 里塞自己（新层用 `register_every_family()` 显式注册）。

### 2 registration：旧模块扫描与它的目标

`src/registration/`（`CMakeLists.txt`、`registration.cpp`、`registration.h`，合计 147 行）删掉。
它链的是 `mmdm_operators` 加 `MMDM_MODULE_LIBS` 那一整条表，但**没有任何目标链它**（`ninja` 里只有
它自己那一块），所以它进不来产品的链接行；它真正接进来的是**读**：`get_property(MMDM_MODULE_LIBS …)`
是那条全局属性唯一的读者。两者一起走：根 `CMakeLists.txt` 少了 `add_subdirectory(src/registration)`、
`get_property(...)` 与上面那段"组合根"注释（不删第一行，configure 就找不到目录）。

### 3 runtime：一处 include

`src/runtime/version_text.cpp:10` 的 `#include "operators/registry.h"` 删掉：那个头里它用到的只有
`log_line`，而第 2 行已经从 `core/log_line.h` 拿到了。于是 `mmdm_runtime` 对旧层零 include，
它的链接行从 `mmdm_core mmdm_operators bullet276` 变成 `mmdm_core bullet276`。

### 4 host_next / operators_next：两条边

`AppSessionHost` 与 `HostSessionLender` 在 11a 的 `347eeb60` 里已经删了，本票实测
`git grep -n 'AppSessionHost\|HostSessionLender' -- src` 为 0；留在原地的只是它们的**链接边**：
`mmdm_host_next` 不再点名 `mmdm_operators` / `mmdm_session`，`mmdm_operators_next` 不再点名
`mmdm_session`。这两条一断，旧的 `mmdm_session` 与 `mmdm_operators` 在产品这一侧就**一条边都不剩**
（`python build/who_links_old.py`：零输出）。

### 5 `session::app_picture`、`FileDialogAnswers`

**没删**，见第四节。

## 二、两条链接行原文

`build/build.ninja` 里两条（各自是**一行**，这里按原样贴）：

```
mmdm.exe
src\host_next\mmdm_host_next.lib  src\operators_next\mmdm_operators_next.lib  src\session_next\mmdm_session_next.lib  src\host_next\mmdm_python_host.lib  C:\Users\korac\AppData\Local\mise\installs\python\3.14.7\libs\python314.lib  src\operators_next\mmdm_operators_next.lib  src\session_next\mmdm_session_next.lib  src\bake\mmdm_bake.lib  src\eval\mmdm_eval.lib  src\cpu_render\mmdm_cpu_render.lib  src\report\mmdm_report.lib  src\physics\mmdm_physics.lib  src\fixtures\mmdm_fixtures.lib  src\io\mmdm_io.lib  third_party\nanoem\vendor-nanoem\nanoem.lib  C:\Users\korac\AppData\Local\mise\installs\python\3.14.7\libs\python314.lib  src\runtime\mmdm_runtime.lib  src\core\mmdm_core.lib  third_party\bullet-2.76\bullet276.lib  ws2_32.lib  kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib
```

```
mmdm_gui.exe
D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64\lib\Qt6Widgets.lib  src\host_next\mmdm_host_next.lib  src\operators_next\mmdm_operators_next.lib  src\session_next\mmdm_session_next.lib  src\host_next\mmdm_python_host.lib  C:\Users\korac\AppData\Local\mise\installs\python\3.14.7\libs\python314.lib  src\operators_next\mmdm_operators_next.lib  src\session_next\mmdm_session_next.lib  src\bake\mmdm_bake.lib  src\eval\mmdm_eval.lib  src\cpu_render\mmdm_cpu_render.lib  src\report\mmdm_report.lib  src\physics\mmdm_physics.lib  src\fixtures\mmdm_fixtures.lib  src\io\mmdm_io.lib  third_party\nanoem\vendor-nanoem\nanoem.lib  C:\Users\korac\AppData\Local\mise\installs\python\3.14.7\libs\python314.lib  src\runtime\mmdm_runtime.lib  src\core\mmdm_core.lib  third_party\bullet-2.76\bullet276.lib  ws2_32.lib  D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64\lib\Qt6Gui.lib  d3d11.lib  dxgi.lib  dxguid.lib  d3d12.lib  D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64\lib\Qt6Core.lib  mpr.lib  userenv.lib  kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib
```

`mmdm_operators.lib`、`mmdm_session.lib`、`mmdm_render.lib`、`mmdm_registration.lib` 在上面两条里
一个都不出现（`mmdm_render` / `mmdm_registration` 本来就不在：前者只有它自己那一块，后者没有任何目标链它）。
器械那一枚也干净（`shadow_tree_runs.exe`），顺带 `mmdm_io_selftest.exe` 也随 `mmdm_fixtures` 干净了。

## 三、判据读数

| 判据 | 读数 |
| --- | --- |
| 1 两枚产品的链接行 | 四个库名 0 次（原文见第二节）；`python build/who_links_old.py` 在整张图里零输出 |
| 2 四个死名字 | `AppSessionHost` / `HostSessionLender` 为 0；`app_picture` / `FileDialogAnswers` 做不到，见第四节（技术负责裁决：移给 11c） |
| 3 CMakeLists 里的旧库名 | 只剩 `src/session/`、`src/operators/`、`src/render/` 自己那几行；另有一条 `src/cli/CMakeLists.txt:8` 的既有**注释**（不是链接行，本票没碰） |
| 4 `--api-json` | 72 / 111，与改前逐字节相同：`c4305f51eff7f9335943e271cd27fc4b43b1895c19eaa07ec8fb1ad7a86a58f6`（65724 字节）、`a99f81aff12fd057f6b65a340d1142a6246f0301dff5a44a588c823b857c4f92`（83290 字节） |
| 5 器械与三档 | 器械 `steps=483 failures=0`；fast 134/134（`20261113T203203Z-fast-j8`）；self-test 383/383（`20261113T203714Z-self-test-j8`）；full 196/196（`20261113T204618Z-full-j8`，`@e276684f`，exe-sha256 `28987589…`，stale=no）；`mise run pack` 绿：77 entries, 29467472 bytes, sha256 `d3c2bb891519c63399023ad628cc31e9f947fda30431efabde22ad83c79464e3` |
| 6 旧三个目录 | `git diff --stat a98aafa6..HEAD -- src/session src/operators src/render` **空**（第八节贴原文） |

"改前"那一份是同一棵树在 `a98aafa6` 上打的两个 exe 自己答的（`build/baseline-11b/`，exe sha256
`e1939c522678cea75e48525823d181e0243ef405dfe59ed938120a83c385ff64`，与 11a 报告记下的那一条相同）；
"改后"是 `e276684f` 这一版（`28987589c9386c5aac65a3cd133d889a15b8fefdeb3932b4d8d1767dad56e869`）。
两个 exe 不同，同一份输入答出来的字节相同——变量的只有链接行与死代码。

## 四、判据 2 做不到：那两个名字的家在旧三目录里

票面把 `app_picture` 与 `FileDialogAnswers` 记成"只被上面那些死代码用"。实测它们**有活读者，而且
读者就在旧三目录里**：

- `app_picture`：`src/host_next/app_picture.h` 自己不是死的，它家的三个类型
  （`AppViewport` / `AppPictureVersion` / `AppPictureInHand`）有五个活读者——
  `src/session/app_session.h`（第 13 行反向 include 它）、`app_session_view.cpp:52/64/77`、
  `src/session/digest_sources.cpp:43`、`src/operators/the_readings.cpp:257`、
  `src/render/render_frame_session_operator.cpp:48`。
- `FileDialogAnswers`：**定义**在 `src/session/file_dialogs.{h,cpp}`（第 47 行那个类），读者是
  `src/session/app_session*.cpp` 的 6 处 include。

删任何一个都要改旧三目录，并且当场打断 `mmdm_operators` / `mmdm_render` 的编译——那是 11c 之后的活。
本票按"停下来告诉我"处理：**没删、也没留兼容口**。技术负责的裁决是把判据 2 移给 11c，票面已改。

## 五、断边时露出的两条真依赖（都修了）

断一条边会**暴露**被它掩盖的依赖，这两处就是这样露出来的：

1. `mmdm_operators_next` 的 `export_baked_vmd` 调 `bake_the_model`（`src/bake/engine.{h,cpp}`），
   而 `mmdm_bake` 以前是**从 `mmdm_session` 顺带传进来**的。现在这一层显式点名 `mmdm_bake`，
   并在那条边上写清它要的是哪一台。
2. `src/gpu_render/viewport_rhi.cpp` 问 `session::rhi_names()`（定义在
   `src/session/viewport_backends.cpp`）要那六个后端名，而**同一个文件的 `rhi_api_for_name` 已经把
   这六个名字各拼过一遍**——一处事实两处来源。现在这份清单按 `RhiBackend` 枚举加 `rhi_api_name`
   拼（六个名字与次序逐字相同，`--rhi` 那句拒绝里的 "accepted: d3d11 / d3d12 / metal / vulkan /
   opengl / null" 一个字节没变），旧函数因此丢掉它唯一的读者。

## 六、11c 还不能纯删除：`gpu_render` 仍 include 旧层两个头

`src/gpu_render` 编进 `mmdm_gui`，它还有两处对旧层的 **include**（链接行干净，编译依赖还在）：

```
src/gpu_render/offscreen_frame.h:7   #include "session/offscreen_session.h"    # OffscreenFrame 继承 session::OffscreenSession
src/gpu_render/render_core.h:9       #include "session/app_session.h"          # 用 session::UploadFacts（定义在 app_session.h:192）
```

所以 11c 的判据 11（`src` 下 `#include "session/` 零命中）现在还不成立。这两处不在冻结的那三个目录里，
但要修是"搬两个类型"，不是清链接——11a 搬 16 个头是同一个形状。技术负责已立 `11d`，11c 的 Blocked by
加了 `11d`；本票没动。

## 七、与票面不同的五处，连同为什么

1. **fixtures 多删了五份**（`operator_list.cpp`、`spec_write.{h,cpp}`、`fixture_specs.{h,cpp}`）。
   票面点名的三份删完，这五份是"只被它们用"的下一层：不删就编不过，或者留着 `src/fixtures` 里最后一处
   `operators/registry.h`，让 11c 的纯删除在编译期断掉。逐条在第一节的表里。
2. **根 `CMakeLists.txt` 的 `add_subdirectory(src/registration)` 必须一起走**：目录都没了，configure
   会直接红。票面自己写着"删目录与目标"，而 main 上 `aed9c691` 那张 11c 清单把它记成 11c 的活——那一条
   已划掉（技术负责裁的）。
3. **三处注释改成事实**：session 那段去掉"在下面取 MMDM_MODULE_LIBS 之前……两个程序因此都链得到它"
   （那条属性没有读者了，产品也不链它）；render 那段去掉"排在组合根之前"（组合根没了）；
   `operators_next` 的 `CMakeLists` 去掉"借旧会话库的类型"与"那一份写侧器具"两段（都不成立了）。
4. **`MMDM_MODULE_LIBS` 还有写入方、没有读者**。`cmake/mmdm_common.cmake:66` 的
   `mmdm_register_module` 仍被 `src/session`、`src/render` 等 11 份 `CMakeLists` 调用，而唯一的
   读者随 registration 走了。删这个函数要改那两个冻结目录的 `CMakeLists`，所以留给 11c 一起走。
5. **两条额外改动**（bake 那一条边、rhi 那六个名字）在第五节，理由都写在那里。

## 八、旧三个目录零改动

```sh
git diff --stat a98aafa6..HEAD -- src/session src/operators src/render
```

```
（没有输出；退出码 0）
```

同一句拿 main 当参照（main 上多两个 scratch 提交 `8590f93b`、`aed9c691`，都不碰 `src/`）也是空。
本票改过的 `src/` 只有：`src/fixtures`、`src/registration`（删）、`src/runtime/CMakeLists.txt`、
`src/runtime/version_text.cpp`、`src/host_next/CMakeLists.txt`、`src/operators_next/CMakeLists.txt`、
`src/gpu_render/viewport_rhi.cpp`。

## 九、卫生

- `mise run lint` exit 0（整棵 `src/` 与 `fixtures/specs/`）。
- 改动过的 TU 零 warning（既有的 `core/persistent_key_map.h:91` 那条照旧）。
- 新增的字符串字面量零条；最长的改动文件 `viewport_rhi.cpp` 430 行。
- 没有 `git stash`、没有 `cp`、没有把旧文件搬回来。
