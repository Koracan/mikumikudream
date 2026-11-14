# 10c1 报告：命令行开一棵影子树（内嵌 Python 接新口、脚本按新形状适配、端口搬进宿主层）

分支 `stageii/10c1-the-command-line-shadow-tree`，基线 `68f48ce8`。**这一票不切换产品**：`mmdm.exe` / `mmdm_gui.exe` 仍是旧实现，`mmdm_next.exe` 与它们并存。

| 提交 | 内容 |
| --- | --- |
| `d34a6bd2` | 算子层：口加"一段脚本的作用域带着它落的会话"；四个出口码、一端的名字、原生值种类那条规则各有一个名字；家族清单收成一处 |
| `73434c95` | 宿主层：内嵌 Python 与控制端口搬进来，`src/control` 整个消失；端口不再认识会话与旧口，改问上一层"一条请求是什么意思" |
| `a5be1e5c` | `src/cli_next/` → `mmdm_next.exe`：只认识新三层，`--api-json` 72 条，脚本入口与端口入口都通，画布裁决落地 |
| `462de8a5` | 脚本：一份模型按读数写的身份点名（旧前端也接受这种写法，窗口侧菜单脚本仍能跑） |
| `e2963faa` | `--session stop` 只结束"镜像就是本程序"的那个 pid；`digest` 把自己的取值表说全 |
| `d515b477` | `--session stop` 印的那一行补上 `reason=` 那一格（与旧那枚同一句话） |

合计 59 个文件、+2306 / -172（其中 12 个文件是搬家的重命名，4 个文件是新层新增）。

## 一、交了什么

### 1 算子层那三格（`d34a6bd2`）

- **一段脚本的作用域带着它落的会话**：`OperatorDoor::ScriptScope(session::Session &)` 在构造里开作用域并记下"这一段脚本骑在哪份会话上"，析构里放回去（脚本套脚本时恢复上一层，不重复开作用域）；`call_in_the_script(name, params, out)` 是唯一从脚本里发起的调用口，没有脚本在跑时它是**一条被判定的拒绝**而不是猜一个会话。于是 Python 模块那一侧不持有会话、也拿不到第二个会话。
- **一端的名字**：`exit_code_of` / `kJudgedYes` / `kJudgedNo` / `kRefused` / `kNoSuchName` / `call_status_name`。此前三个前端各写一遍这四个数字（旧层一份、界面层影子树一份、命令行影子树一份），现在数字有一处来源，前端只写"每个号是什么意思"的那句话。
- **原生值种类那条规则**（`native_kind_problem`）：脚本递进来的值是 bool / int / float / list / str，参数的声明说它收哪种，两者不合就按名拒绝而不是 `str()` 进去。旧层有一份同名实现，随旧层一起死。
- **家族清单**：`register_every_family()`——这一层出哪些家族由这一层说一次；前端只加自己那几条（命令行一条都不加，界面层加 39 条）。

### 2 搬家：Python 宿主与端口进宿主层（`73434c95`）

12 个文件 `git mv` 进 `src/host_next/`：`python_script.{h,cpp}`（原 `cli/embedded_python.{h,cpp}`）、`python_host.cpp`、`python_script_internal.h`、`control_port*.{h,cpp}` 八份。`src/control` 整个目录消失，`mmdm_control` 这个 target 从构建图里没有了（`grep -c mmdm_control build/build.ninja` = 0）。

搬家的理由是"一处事实一处来源"：一个脚本骑在宿主上，一个端口是这一跑自己的。**这一步没有任何行为改动**：旧 `mmdm.exe` / `mmdm_gui.exe` 的 `--api-json` 逐字节相同（`cmp` 无输出），GUI 自检、旧命令行跑脚本都照旧。

跟着搬的两条**接口**（不是兼容口，是新形状本身）：

- `host/control_port.h`：`ControlPort::use_the_errands(PortErrands &)` 取代 `use_the_session_lender(SessionLender &)`。`PortErrands` 只有两个方法——`run_the_code(interpreter, code)`（一条请求 = 一个最外层作用域）与 `cancel_the_export()`（kill 欠的那一下）。**端口不认识会话、不认识口**：`cancel_export` 是名字，不是调用形状。
- `host/host_hooks.h`：`HostView` / `QueueDrainer` / `HostDrain` 从 `app_session_host.h` 里分出来，于是 `control_port.h` 不再为了一个三方法的接口把整台旧宿主拖进来。

这两条接口暂时各有两份实现：旧宿主（借条 + 旧口）与新命令行（`SessionHost` + 新口）。旧那份随 `src/operators`/`src/session` 一起死。

### 3 `src/cli_next/` → `mmdm_next.exe`（`a5be1e5c`）

12 个文件、约 1750 行：

| 文件 | 事 |
| --- | --- |
| `main.cpp` | 手势表：`--version` `--help` `python <script.py> [-- args...]` `--python-info` `--api-json` `--data-dir` `--session host/start/stop` |
| `api_json.{h,cpp}` | 一份出口：schema `mmdm.api.next/2`、四个出口码、Python 模块表、72 条算子、控制端口的声明表（协议、两条请求、五个答案格、三条限额、客户端数、轮询间隔） |
| `python_module.{h,cpp}` | 这一枚的 `mmdm` 模块：`invoke_operator` 走 `call_in_the_script`，四个拒绝类，答案字典 `{operator, ok, log, data}` |
| `script_entry.{h,cpp}` | `python <file>`：自己那一份会话 + 一段脚本一个最外层作用域 |
| `session_gesture.{h,cpp}` | `--session host`（发端口 + 写端口文件 + 本进程的钟）/ `start`（起后台宿主、读它自己印的那一行）/ `stop`（读端口文件、只结束镜像就是本程序的那个 pid） |
| `birth_view.{h,cpp}` | 画布裁决：`1280×800` |

**画布裁决**：会话出生时 `view.gesture().site = {1280, 800}` 由 `the_birth_view()` 写进视图。它是图片身份的一部分（`picture_key` 读视图那一格），于是"没有窗口这一跑画多大"不是借条上的一对数字。读数：`render_frame` 在无窗口那一路画出 3,073,098 字节的 PNG。

### 4 脚本（`462de8a5`）

两份 gizmo 脚本加了两行（一份一行）：从 `state` 的 `model_order` 取出模型身份，`select_bone` 点名它。11 处 `invoke_operator` 字面量因此变成 13 处。理由见第三节。

## 二、五条读数

### 判定 1：`mmdm_next.exe --api-json` = 72 条，名字集合与 `mmdm.exe` 逐条相同

```
$ ./build/mmdm.exe --api-json > cli_base.json        # 基线那一枚
$ ./build/mmdm_next.exe --api-json > cli_next.json
schema mmdm.api.next/2 n 72
same names: True missing [] extra []
cli_next == gui_next 的 111 条减去界面层那 39 条: True
```

差异逐格（13 条算子、20 格）见第四节；分类全部落在 spec 的已知变更里，**没有一条是新的形状改动**。

### 判定 2（按改后的口径）：5 份脚本的分类与验收位置

| 脚本 | 产品侧的名字（72 条里） | 界面侧的名字（39 条里） | `mmdm_next.exe` 上 | 窗口上（`mmdm_gui.exe python --script`） |
| --- | --- | --- | --- | --- |
| `close_window` | `state` | `close_window` `ask_choice` `trigger_action` | 1 条应答（`state`，脏=1）→ `ask_choice` 不在这一枚的表里 | 2 步（`state` ok、`ask_choice` 拒绝：离屏没有对话框，这条脚本要人） |
| `gizmo_probe` | `state` `select_bone` | `pixel_of` `gizmo_mouse` | 2 条应答 → `pixel_of` 不在表里 | **7 步全 ok，rc=0** |
| `gizmo_window` | `state` `select_bone` | `pixel_of` `gizmo_mouse` `beat_viewport` | 2 条应答 → `pixel_of` 不在表里 | **10 步全 ok，rc=0** |
| `save_project` | `state` `save_project` | `ask_path` | 1 条应答 → `ask_path` 不在表里 | 2 步（`ask_path` 要人） |
| `timeline_probe` | `set_frame` `play_pause` | `play` `playback` | 5 条应答（`set_frame`×4、`play_pause`）→ `play` 不在表里 | **8 步全 ok，rc=0** |

分类结果：**5 份全是混合侧，0 份纯产品侧**——`src/python_scripts/` 那 5 份就是菜单行那份，它们是**窗口的脚本**。所以：

- 一份脚本在 `mmdm_next.exe` 上的验收 = 它点到的产品侧名字逐条应答（读数与视图写照答）；
- 它点到的界面侧名字按判定 1 的契约本来就不在命令行的 72 条里，**那不是脚本断了，是这份脚本属于界面层**；
- 界面侧那几份跑通归 10c2（`mmdm_gui_next.exe` 拿到 Python 宿主之后）。这一票只做分类与记录。

**命令行这条路谁在看着**：`tests/` 里那批走 subprocess 的用例。证据是拿它们对 `mmdm_next.exe` 跑一遍：

```
$ mise run test --mmdm build/mmdm_next.exe --pattern 'test_2[0-9]*_*.py' -j 4
[RESULT] passed 69, failed 2, errored 6, skipped 0, unknown 0
#20261113T125052Z-pattern-j4 ... build\mmdm_next.exe (exe-sha256=0b4122b0…, stale=no)
```

69 条绿说明"脚本 + 一行 `invoke_operator`"这条路在新那一枚上通着；红的 8 条见第三节第三条（都是把旧形状或旧句子钉住的调用点，不是产品缺陷）。命令行的脚本路因此不是空格子：它就是这条通道，切换之后由同一批用例继续看着。

### 判定 3：同一枚可执行文件、同一份输入、跑两次

```
$ ./build/mmdm_next.exe python det/run.py     # open_session → add_model → set_frame 15 → render_frame → save_project
[STEP] open_session ok= True
[STEP] add_model ok= True
[STEP] set_frame ok= True
[STEP] render_frame ok= True  bytes=3073098
[STEP] save_project ok= True  bytes=963
（删掉产物，原样再跑一遍）
frame.png   3073098 字节  sha256=14a225bf5f18db72666741e396ee3914b78fc657a0369aaf6adb14d91e233005
project.mmdp   963 字节  sha256=a15897afde6f61f6deface71873cc16ecd63c57b9e29ac07d13d6ee6294668a9
两次逐字节相同；stdout 也逐字节相同
```

这是"字节一致"承诺本身（同一枚 exe、同一平台、同一份输入），不是与旧那一枚比正文。

### 判定 4：影子树零 include 旧层；自己的 target 只列新三层

```
$ git grep '#include "cli/\|"gui/\|"session/\|"operators/\|"control/' -- src/cli_next
（无输出，rc=1）
```

`mmdm_next` 自己的链接行：

```
target_link_libraries(mmdm_next PRIVATE mmdm_host_next mmdm_operators_next mmdm_session_next)
target_link_libraries(mmdm_next PRIVATE mmdm_python_host Python3::Python)
```

ninja 实际生成的 `LINK_LIBRARIES` 里除上面五个之外还有旧层的三个库——它们全部来自**已记录的临时边**，逐条第六节；`mmdm_control` 已经没有这一行。

### 判定 5：器械 / 档 / 旧两枚

```
$ ./build/shadow_tree_runs.exe
instrument done steps=483 failures=0
$ mise run test --tier fast --no-build -j 6      # @f4b5e930，dirty=no
#20261113T130605Z-fast-j6  [RUN] cases=134 pass=134 fail=0 error=0 skip=0 unknown=0
$ mise run lint        → exit 0
$ mise run test --tier full -j 6          # @d515b477，先 mise run portable-build
counts: cases=196 passed=196 failed=0 errored=0 skipped=0 unknown=0 => green
#20261113T130425Z-full-j6 full …@d515b477 build\mmdm.exe (exe-sha256=59763b85…, stale=no)
$ ./build/mmdm.exe --api-json   与基线逐字节相同；mmdm_gui.exe --self-test / --smoke-test 绿；两份旧 exe 都编得出来
$ clang-format --dry-run --Werror（新层与改过的文件）无输出；mise run lint exit 0
```

`mmdm_next.exe --api-json` 的整份文档 sha256 = `23fb5c0070038f3e68b76059896b30aea6c9aa6a1a7a636c639de4c89f061eb0`（72 条、名字集合与 `mmdm.exe` 逐条相同）。

## 三、迁移清单

### 1 十一处 `invoke_operator`（现 13 处）逐行

| # | 脚本:行 | 旧怎么写 | 新怎么写 | 断了吗 / 为什么 |
| --- | --- | --- | --- | --- |
| 1 | `close_window.py:9` | `invoke_operator("state")["data"]["dirty"]` | 同左 | 不断：新 `state` 的读数里 `dirty` 仍在（实测 脏=1） |
| 2 | `close_window.py:11` | `invoke_operator("close_window")` | 同左 | 形状不变；那一枚是界面层的名字 |
| 3 | `close_window.py:13` | `invoke_operator("ask_choice", question=, options=)` | 同左 | 形状不变；界面层 |
| 4 | `close_window.py:20` | `invoke_operator("trigger_action", action=SAVE_ROW)` | 同左 | 形状不变；界面层 |
| 5 | `close_window.py:21` | `invoke_operator("close_window")` | 同左 | 同 2 |
| 6 | `gizmo_probe.py:8`（`call` 里那一处） | `invoke_operator(name, **params)` | 同左 | 不断 |
| 7 | `gizmo_probe.py:14`（旧） | `call('select_bone', index=BONE)` | `MODEL = invoke_operator('state')['data']['model_order'][0]` + `call('select_bone', index=BONE, model=MODEL)` | **断了，这是本票唯一的形状断点**：会话不再有"上一次加进来的那个模型就是当前模型"这一格；当前模型 = 选择站着的那个，没有选择就没有当前模型。新的写法是**按读数写的身份点名**（`#1`），一跳两句 |
| 8 | `gizmo_probe.py:15` 起 | `call('pixel_of', bone=BONE)['data']`、`gizmo_mouse` 三次 | 同左 | 形状不变（`gizmo_mouse` 仍收 `phase/x/y`，并把这一对像素写回视图那一格）；界面层 |
| 9 | `gizmo_window.py:8` | `invoke_operator(name, **params)` | 同左 | 不断 |
| 10 | `gizmo_window.py:14`（旧） | 同 7 | 同 7 | 同 7 |
| 11 | `gizmo_window.py:17/20/23` | `call('beat_viewport')` | 同左 | 形状不变；界面层 |
| 12 | `save_project.py:3` | `invoke_operator('state')['data']` 取 `project_path` | 同左 | 不断：`project_path` 仍是 `state` 的一格 |
| 13 | `save_project.py:6` | `invoke_operator('ask_path', kind='save-project')` | 同左 | 形状不变（`kind` 的取值表仍在）；界面层 |
| 14 | `save_project.py:10` | `invoke_operator('save_project', path=path)` | 同左 | 不断 |
| 15 | `timeline_probe.py:7` | `invoke_operator(name, **params)` | 同左 | 不断 |
| 16 | `timeline_probe.py:14` | `call('set_frame', frame=frame)` | 同左 | 不断（四帧都在 [0,30] 里） |
| 17 | `timeline_probe.py:15` | `call('play_pause')` | 同左 | 不断（`play_pause` 在 72 条里，写视图） |
| 18 | `timeline_probe.py:16` | `call('play', ticks=2)` | 同左 | 形状不变（`ticks` 仍是必填整数）；界面层 |
| 19 | `timeline_probe.py:17` | `call('playback')` | 同左 | 形状不变；界面层（可见性 internal） |

**判定 `["data"]` 这一格的新规矩**（脚本作者必须知道的一条）：读数文本是**一个 JSON 对象**时答案带 `data` 字典；散文式读数（写算子那一句判决）不带 `data`——那句话在 `log` 里。旧层过去每条答案都附一份状态快照，于是 `invoke_operator('add_model')['data']` 在旧那一枚上是"加完以后的状态"，新层里这是两句话：写算子不答状态，要状态就调 `state`。本票这 5 份脚本没有一处在写算子上取 `data`，所以没有脚本因此断。

### 2 分类（给 10c2）

- 纯产品侧：**无**。
- 混合侧：全部 5 份（`close_window` / `gizmo_probe` / `gizmo_window` / `save_project` / `timeline_probe`）。
- 界面侧那一段要等 10c2：`mmdm_gui_next.exe` 拿到 Python 宿主之后，5 份都要在它上面跑通（`close_window` / `save_project` 还要一个能回答对话框的驱动）。

### 3 `tests/` 里因新形状而断的调用点（3 类，8 条用例）

按改后的口径跑了那批走 subprocess 的用例：69 绿、2 红、6 错。红与错都是**调用点钉着旧形状或旧句子**：

| 调用点 | 旧怎么写 | 新怎么写 | 为什么断 |
| --- | --- | --- | --- |
| `tools/door.py:11`（`door()` 的开场顺序：`new_project` → `add_model` → `open_motion`） | 三句，`open_motion` 不点名模型 | 中间加一句点名模型（`select_bone(index=0, model='#1')` 或 `select_row(row='model:0')`），再 `open_motion` | `open_motion` 挂"场景此刻站的模型"，而新会话没有"刚加进来就是当前模型"这一格；6 条 `test_296` 因此走不通 |
| `test_232_…:305` `test_a_spec_dir_that_does_not_exist_names_the_default_one` | 断言拒绝句里出现**默认** spec 目录 | 新句只说"这次点名的那个目录不存在"（拒绝发生在跑之前，因此没有默认目录可说） | 句子换了一处口径：这条从现在起该判"点名的目录在句子里"，不是"默认目录在句子里" |
| `test_233_…:124` `test_the_command_ends_green_and_names_the_camera_motion` | 断言 `[OK] <name>.vmd: 0 bone keys, 0 morph keys, 3 camera keys` | `generate_fixtures` 答的是新层的读数行 | 读数行文本换了 |

这三条我**没有改**：`tools/door.py` 是那串开场顺序的唯一来源，桌面基准、便携包验收与判据都从它取；在它中间加一步会改掉那些东西量的是什么，这属于切换那一票（10c2）连同"把判据改指新那两枚"一起做。红线照旧：旧产品一个字节没动，所以这些用例对 `mmdm.exe` 仍是全绿。

## 四、已知变更（`mmdm.exe` 的 72 条 → 新层的 72 条，20 格 / 13 条算子）

| 算子 | 格 | 旧 | 新 | 分类（spec 的哪一条裁决） |
| --- | --- | --- | --- | --- |
| `delete_key` | writes | doc | doc+view | 删除一根骨上的键要动视图里那一格选择（spec 的视图写一节） |
| `undo` `redo` | writes | doc+view+history | doc+history | 撤销/重做只落编辑数据与史，视图不再跟着写（ADR 0060 的六种组合） |
| `switch_panel` | writes | 不写 | view | 面板开关是视图的一格 |
| `build_controllers` `build_ik_graph` | writes | doc | 不写 | 派生存储归算子层、不进形参，也不进会话：算完不改值 |
| `pick` | writes | view | 不写 | 拾取不再写选择（选择由 `select_row`/`select_bone` 写） |
| `pick` | 参数 `model` | 无 | 可选 text | 同一条：拾取按名取模型，不再默认当前模型 |
| `set_profile` | visible | false | true | 档位是产品面（隐藏只为旧的"两条路"而留） |
| `open_session` | 参数 | 有 `preview` `ik_graph` `frame_cache` `time_base` | 四个都没有 | 会话出生只定范围、细分、相机宽高比；那四格各有新家 |
| `controller_value` | `name` `frame` required | true / true | false / false | 放宽：老写法仍合法，新写法能问"这一个控制器这一帧" |
| `digest` | `frame` `start_frame` `preview` required | true | false | 同上（pin 是可选的：不点名就是"会话此刻的"） |

另外 30 条算子的参数 `help` 文本与 60 条算子的 `summary` 被新层重写（产品文本，不是形状）；`content_digest.scope` 的取值表由无到有（新层补齐，见第五节）。

**没有一条是新的形状改动**：上面每一行都能指到 spec 里一条已裁的决定。

## 五、表的欠账（不是"变了"，是"没说完"）

这一票修了三处取值表，理由与旧表无关：**表里少一格，就是产品对自己接受什么少说了一句**。校验按 `type` 走，所以这些格不改变行为；但 `values` 是给人读的产品面——缺了它，用户只能靠试。

| 位置 | 修前 | 修后 | 来源 |
| --- | --- | --- | --- |
| `digest.preview` | `[]` | `export, real-time, None` | 会话自己的两个常量 + `reserved_none_text()`，一处来源 |
| `content_digest.preview` | `[]` | 同上一行 | 同上 |
| `content_digest.scope` | （新层已补） | `edit_data, viewport_batch, frame` | 已在新层 |

同族三处是别的票修的，归进同一个名字：`select_row.mode`（'replace|add|remove' 拼错分隔符）、`set_key_curve.channel`（丢掉的四个通道名）、`motion_set_camera_key.perspective`（`on, off`）。六格合起来是一条**表的欠账**：`values` 这一格不是装饰，它是"这个参数收哪几个值"的唯一人读来源。

## 六、临时边：链接行上的旧库逐条指到已记录的边与死期

`mmdm_next` 的 `LINK_LIBRARIES` 里有三个旧库，它们不是新 target 自己列的，是两条已记录的临时边带进来的：

| 旧库 | 从哪一条边来 | 记录在哪 | 死期 |
| --- | --- | --- | --- |
| `mmdm_operators` `mmdm_session` | `mmdm_host_next → mmdm_operators` / `→ mmdm_session`（PUBLIC）：宿主层里那台**旧**宿主（`AppSessionHost`）收的还是 `AppSession` 与旧口 | 10b3 报告第八节；票 11 的"宿主层那两条临时边" | 10c2（旧前端一去，`AppSessionHost` 与它的宿主面一起删） |
| `mmdm_session` `mmdm_fixtures` | `mmdm_operators_next → mmdm_session` / `→ mmdm_fixtures`：读数借来的型（`AppState`、会话状态那几格、解析过的资产、帧记事本的记名、物理档）与样本生成器 | `src/operators_next/CMakeLists.txt` 的注释；票 11 的清单 | 11（三份值的型搬完之后） |
| ~~`mmdm_control`~~ | 原来那条 `mmdm_host_next → mmdm_control` | —— | **已在本票消失**（端口进宿主层） |

`mmdm_python_host` 只链 `Python3::Python`、`mmdm_runtime`、`mmdm_io`、`mmdm_core`、`mmdm_operators_next`——它自己一条旧层边都没有。

## 七、注释申报

新层按这一层的既有写法给每个声明一句"为什么必须这样"，逐条的理由归成五类（不重复列举行号，报告只报"为什么非写不可"）：

1. **作用域与会话**：`door.h` 的 `ScriptScope` 与 `call_in_the_script`（为什么会话由作用域记、为什么嵌套时恢复上一层、为什么口外没有脚本时是拒绝）。
2. **端与码**：`answer.h` 的 `ExitCode`（为什么四个数字在这里而不在前端）与 `call_status_name`。
3. **原生值**：`operator.h` 的 `NativeValueKind` 与 `native_kind_problem`（为什么 `str` 总要、别的种类要看类型；为什么拒绝而不是 `str()`）。
4. **端口那一半**：`port_errands.h` 的两个方法（为什么端口不认识会话；为什么"一条请求 = 一个最外层作用域"）、`host_hooks.h` 的三个接口（为什么它们从宿主头里分出来）。
5. **命令行的两处裁决**：`birth_view.h`（为什么画布是视图的一格、为什么它进图片身份）、`session_gesture.cpp` 的 `stop`（为什么只结束镜像就是本程序的那个 pid）、`port_file` 那一段（为什么"一个数据根只有一个宿主"是主张不是先查后写）。

`src/cli/python_module.h` 与 `src/cli/python_module.cpp` 只加了一处结构头注释（"表是这个前端的，因为这个前端是模块调的那道口的持有者"）——名字从哪来由 include 说得清。

## 八、偏差与这一票没做的事

1. **两份 schema 字符串**：`mmdm_next` 的出口是 `mmdm.api.next/2`（多出 `python_module` 与 `control_port` 两节），界面层影子树那份仍是 `mmdm.api.next/1`。切换之后不许有两份：两枚前端共用一个 schema、一个形状，那两节在两枚里都在（界面那一枚也跑 Python、也发端口）。**这是 10c2 的判据**。
2. **界面侧脚本没有在 `mmdm_gui_next.exe` 上跑通**：它这一版没有 Python 宿主，而 `src/gui_next` 这一轮被 10e 占着。分类与记录在本票，跑通在 10c2。
3. **端口文件是一份对外契约**：它不靠某处代码"就是那样"来维持，格式（字段、顺序、拼法、`pid` 两句话的区别）写进了 `spec.md` 的「端口文件是一份对外契约」一节——两种前端并存期间与外部工具（MCP 客户端、脚本）都按它认人。本票的实现在 `src/host_next/control_port_declaration.{h,cpp}` 与 `src/cli_next/session_gesture.cpp`。
5. **旧命令行那两个故障注入窗**（`MMDM_OPERATOR_ANSWER_FAULT` / `MMDM_DATA_DIR_ANSWER_FAULT`）没有带过来：它们是旧前端自己的判据缝，不是产品面；用它们的用例跑在 `mmdm.exe` 上。
6. **`--session host/start/stop` 是我按读数重写的**：`host` 发端口并写端口文件（`<data root>/config/control-port.json`：address / port / protocol / pid / authentication / limits），`start` 起子进程并从它的第一行读回端口，`stop` 读那个文件、只结束镜像就是本程序的那个 pid（pid 复用的那条路按 Win32 错误分开报："不可读"与"不在进程表里"是两句话）。端口文件是两种前端共用的一个事实，所以字段、顺序与拼法照旧：

   ```
   旧 mmdm.exe --session start 写的：{"address":"127.0.0.1","port":7724,"protocol":"mmdm.control/8","pid":"514280","authentication":"none","limits":{...}}
   新 mmdm_next.exe --session start：{"address":"127.0.0.1","port":7748,"protocol":"mmdm.control/8","pid":"512792","authentication":"none","limits":{...}}
   ```

   两行 `[SESSION] start ...` 与 `[SESSION] stop ... exit_code=0 reason="the process this data root published was ended by pid and is no longer in the process list"` 也照旧逐格相同（句子里没有本程序的名字，所以不需要跟着换名）。
7. **两处暂时同形的知识**：`native_kind_problem`（新层一份、旧 `src/operators/registry.cpp` 一份）与 `mmdm` 模块的那张表（旧 `src/cli/python_module.cpp`、新 `src/cli_next/python_module.cpp` 各一份）。它们随旧层一起死，不是兼容口。

## 九、10c2 的清单（这一票交出去的）

- 产品目标改指影子树：`mmdm.exe` / `mmdm_gui.exe` 由新实现产出；`src/cli`、`src/gui`、`src/control`（已不存在）、`src/session`、`src/operators` 删掉。
- **一个 schema、一个形状**：两枚前端的 `--api-json` schema 字段相同、`operators` 之外的节集合相同。
- 5 份 `src/python_scripts/*.py` 在 `mmdm_gui_next.exe` 上跑通（它拿到 Python 宿主之后）；`close_window` / `save_project` 还要一个能回答对话框的驱动。
- `tools/door.py` 的开场顺序补一句点名模型。**这是一次重新定基线，不是一次修 bug**：报告里要列出它改掉了哪些测量的含义（桌面基准、便携验收、判据），并给改动前后各一次读数。
- `test_232:305` / `test_233:124` 那两条断言的是**旧实现的措辞**（措辞是细节，不是规格）。二选一并在报告里写清理由：**删掉**（默认立场），或改成一条规格陈述（例如"拒绝时点名的那个目录必须出现在句子里"）。不许为了让它们绿去改产品的句子。
- 判据改指新那两枚之后，`mmdm_host_next`/`mmdm_operators_next` 那两条临时边随旧层一起消失。
