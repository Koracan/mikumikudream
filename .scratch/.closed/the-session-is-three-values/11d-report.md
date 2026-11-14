# 11d 报告：设备那一侧不再从旧层拿两个类型

分支 `stageii/11d-the-device-takes-nothing`，基线 `1fb338e3`。

| 提交 | 内容 |
| --- | --- |
| `a2707cff` | `UploadFacts` 搬进 `operators_next`；`render_core.h` 不再 include `session/app_session.h` |
| `5aa7470a` | `OffscreenSession` 搬进 `gpu_render`；`offscreen_frame.h` 不再 include `session/offscreen_session.h` |

## 一、两个类型各自的新家与理由

### 1 `UploadFacts` → `src/operators_next/upload_facts.h`，`mmdm::values`

它是一份值：十二个计数格、一句跳过理由，没有句柄、没有设备、没有 Qt。旧会话头之所以是它的家，只是因为
旧宿主同时持有设备与上传的那份账；宿主那一族在 11a 走了之后，"这一拍上传了什么"就只剩一份纯值。

选 `operators_next` 的三条理由：

1. 这一拍的上传是算子层那一次调用里的工作，渲染核只是把它数出来。值住在记这件事的那一层，设备那一层只留
   它自己的账（`RenderCore::Upload` 仍是"这一次上传的账"）。
2. 新层从旧会话搬过来的值在 11a 之后都住 `mmdm::values`，而 `operators_next` 下已经有三份是这么放的
   （`frame_cells.h`、`model_usage_cells.h`、`screenshot_limits.h`）。搬过去不新造命名空间，也不新造
   文件族：一份头，零实现。
3. 不放进 `gpu_render`：那会让一个纯值跟着 Qt / RHI 走，只有链了界面层的版本够得到它；而 `--api-json`
   与读数那一侧的命令行版本不链 Qt。不放进 `session_next`：那里是这一跑的三份值与它们的机器，上传不是
   那三份值里的任何一份。

### 2 `OffscreenSession` → `src/gpu_render/offscreen_session.h`，`mmdm::gui`

选 `gpu_render` 而不是 `host_next`：

1. 它就是设备生命周期：接口只有虚析构与 `release()`，而 `release()` 的唯一职责是把设备、目标与管线还给
   系统，并说出还了什么（`offscreen session: released devices=… targets=… pipelines=…`）。
2. 它唯一的实现者是 `gui::OffscreenFrame`（`QRhi` 设备、目标、渲染核都在它手里），唯一的持有者是
   `MainWindow`（10e2），唯一的调用是关窗时的 `offscreen_->release()`。`host_next` 对设备一个字都不提，
   `mmdm.exe` 也不链这一半。
3. 选 `host_next` 会把依赖方向倒过来：`gpu_render` 就得以 `host_next/offscreen_session.h` 作自己的基类，
   而 `docs/build/qt-gui.md` 锁的方向只有一条——`gui` 可以 include `gpu_render`，反过来不行。设备生命周期
   住在设备那一层；宿主那一层不知道 QRhi 存在。

## 二、搬法：接口逐字不改，可复算

### 1 `UploadFacts`：旧头的 19 行逐字节相同

旧 `session/app_session.h` 第 190–208 行就是新 `src/operators_next/upload_facts.h` 第 9–27 行：注释两行、
结构体十七行，一个字节不差；变的只有外面的命名空间（`session` → `values`）与文件位置。

```sh
git show 1fb338e3:src/session/app_session.h | sed -n '190,208p' > build/tmp/11d/upload-old.txt
sed -n '9,27p' src/operators_next/upload_facts.h > build/tmp/11d/upload-new.txt
cmp build/tmp/11d/upload-old.txt build/tmp/11d/upload-new.txt && echo upload_block_identical=yes
```

```
upload_block_identical=yes
feff9a600a96004bdfa8de20e3f95bbfbae39fcf2ea6edc7e151714a0e2b62b7 *build/tmp/11d/upload-old.txt
feff9a600a96004bdfa8de20e3f95bbfbae39fcf2ea6edc7e151714a0e2b62b7 *build/tmp/11d/upload-new.txt
```

### 2 `OffscreenSession`：头那 18 行逐字节相同，只换命名空间

旧头第 1–18 行（include、类与它的两条注释）把 `namespace session {` 换成 `namespace gui {`、收尾换成
`} // namespace gui` 之后，与新头逐字节相同：

```sh
{ git show 1fb338e3:src/session/offscreen_session.h | sed -n '1,18p' | sed 's/namespace session {/namespace gui {/'; printf '\n} // namespace gui\n}\n'; } > build/tmp/11d/offscreen-expected.txt
cmp build/tmp/11d/offscreen-expected.txt src/gpu_render/offscreen_session.h && echo offscreen_block_identical=yes
```

```
offscreen_block_identical=yes
70576e4f11cc01efe0c7d009e0101a75c8e64893952f99ca27c80603078827e7 *build/tmp/11d/offscreen-expected.txt
70576e4f11cc01efe0c7d009e0101a75c8e64893952f99ca27c80603078827e7 *src/gpu_render/offscreen_session.h
```

没有搬的三句自由函数，逐条说清：

| 旧头里的 | 处置 |
| --- | --- |
| `make_the_offscreen_session()` | 11a 之后零调用者；唯一的定义在 `gpu_render/offscreen_frame.cpp`，随 include 一起去掉（本票第二个提交里那 4 行） |
| `the_offscreen_session()` | 只有声明，从来没有定义，也零调用者 |
| `let_go_of_the_offscreen_session()` | 同上 |

它们留在旧头里，等 11c 连目录一起删。本票不给它们在新层造第二个家：一个没有定义的声明搬到哪一层都还是
没有定义。

## 三、旧三个目录一个字没动（与 11a 不同的地方）

```sh
git diff --stat 1fb338e3..HEAD -- src/session src/operators src/render
```

```
（没有输出；退出码 0）
```

11a 搬的 16 个头在旧层还有活读者，所以那一票必须把旧层的成员、参数、返回类型逐处改名；这一票的两个类型在
旧层零读者——`git grep` 在旧三目录里只剩它们自己的定义：

```
src/session/app_session.h:192:struct UploadFacts {
src/session/offscreen_session.h:13:class OffscreenSession {
src/session/offscreen_session.h:15:    virtual ~OffscreenSession() = default;
src/session/offscreen_session.h:21:std::unique_ptr<OffscreenSession> make_the_offscreen_session();
src/session/offscreen_session.h:25:OffscreenSession *the_offscreen_session();
```

于是票面那句"旧层只做改名"在这里退化成"旧层一个字不动"：没有一个名字需要指到新家，旧层那两份定义
等 11c 随目录一起删，删除时不需要再有一种改动。

## 四、判据读数

### 1 `gpu_render` 对旧层零 include

```sh
git grep -n '#include "session/\|#include "operators/\|#include "render/' -- src/gpu_render
```

```
（没有输出；退出码 1）
```

开工前 2 处（`offscreen_frame.h:7`、`render_core.h:9`）→ 现在 0 处。

### 2 `--api-json` 72 / 111 逐字节相同

"改前"是基线 `1fb338e3` 上打的两枚 exe（`build/baseline-11d/`），"改后"是这一版；同一份输入、同一棵树、
同一个 cwd。

| 出口 | 条数 | sha256 | 字节 | 改前 / 改后 |
| --- | --- | --- | --- | --- |
| `mmdm.exe --api-json` | 72 | `c4305f51eff7f9335943e271cd27fc4b43b1895c19eaa07ec8fb1ad7a86a58f6` | 65724 | `cmp` 相同 |
| `mmdm_gui.exe --api-json` | 111 | `a99f81aff12fd057f6b65a340d1142a6246f0301dff5a44a588c823b857c4f92` | 83290 | `cmp` 相同 |

两枚 exe 的 sha256：`mmdm.exe` 改前 `28987589…`、改后 `28987589…`（逐字节相同：本票只动 `src/gpu_render`，
它只进 `mmdm_gui`）；`mmdm_gui.exe` 改前 `33f9f4d3…`、改后 `b9f40a57…`。第二行因此是"两枚不同的可执行
文件答出同样的字节"——变量只有编译进 `mmdm_gui` 的那两个头的名字。

### 3 `--picture` 仍画得出 PNG，`--smoke-test` 的还设备那一行仍是真的

```sh
PATH=<qt>/bin:$PATH ./build/mmdm_gui.exe --picture build/tmp/11d/after.png \
  -- add_model path=assets/fixtures/material-facts.pmx \
  -- render_display grid=off axes=off \
  -- render_frame output=build/tmp/11d/after-gpu.png device=gpu
```

原文（那一行）：

```
[OK] gui picture: path="build/tmp/11d/after.png" bytes=1232225 sha256=6874d8a05c5a5640807f739792e0817eb66322b04a8437507eb87f1f438a91b7 width=756 height=543 frame=0 instances=1 draws=1 backend=D3D11 adapter="Intel(R) Arc(TM) 130T GPU (16GB) (vendor=0x8086 device=0x7d51 type=unknown)" devices=1 targets=1 pipelines=1 static_geometry_uploads=1
```

改前同一命令的 PNG 与这一张逐字节相同（两张都是 `sha256=6874d8a0…`、1232225 字节；`--picture` 那一张与
`render_frame device=gpu` 那一张也是同一个 sha256）。`backend=D3D11`、`devices=1 targets=1 pipelines=1`
都非零。

`--smoke-test`（退出码 0）的末行：

```
[OK] offscreen session: released devices=1 targets=1 pipelines=1 static_geometry_uploads=0
```

### 4 器械、四档与打包

| 判据 | 读数 |
| --- | --- |
| 器械 `./build/shadow_tree_runs.exe` | `instrument done steps=483 failures=0`，exit 0 |
| fast | 134 / 134，exit 0，`20261113T211029Z-fast-j8`，`@5aa7470a`，dirty=no，stale=no |
| self-test | 383 / 383，exit 0，`20261113T211303Z-self-test-j8` |
| full（先 `mise run portable-build` exit 0） | 196 / 196，exit 0，`20261113T212147Z-full-j8` |
| `mise run pack` | exit 0，77 entries，29467505 bytes，sha256 `401fd35c0813b0d6dd511e67bf577c949e145f6908e549b31caf5211fa3ebe68` |

### 5 旧三目录

见第三节：`git diff --stat 1fb338e3..HEAD -- src/session src/operators src/render` 空。

### 6 构建与卫生

- `mise run build` exit 0；这一次重建了 18 条边，改动的两个 TU（`offscreen_frame.cpp`、`render_core.cpp`）
  零 warning；日志里唯一的 warning 是既有的 `core/persistent_key_map.h:91` 那一条，出在另外五个 TUs。
- `mise run lint` exit 0。

## 五、卫生

- 新增文件两份：`src/operators_next/upload_facts.h`（30 行）、`src/gpu_render/offscreen_session.h`（21 行）。
- 新增字符串字面量零条；新文件里的 CJK 全在注释里，没有一处进字符串。
- 没有 TODO；没有 `git stash`；没有 `cp` / `git mv` 把旧文件搬回来（旧文件都还在原地等 11c）。
- 旧层与 `src/gpu_render` 里那三处被删掉的符号之外的任何一行都没动；代码改动是 5 个文件、+57 / −10
  （这一份报告另算）。
