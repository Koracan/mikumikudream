# 28: 上一句判词搬宿主，`finish()` 变成一个自由函数

**What to build:** 把 `AppSession::carried_` 那 12 格（"最后一句判词"）搬到宿主；`finish()` 因此只剩一次公开读数 + 一次纯格式化，变成一个落在会话之上的自由函数。八个编辑动作体随之能整体搬走——不用 `friend`、不开转发口。

**Blocked by:** 14（C 之后）

**Status:** done

这是票 14 的 D 的第一步。实测（票 14 在主干 `bb43913f` 上跑出来的）：

- `begin()`：只写 `outcome.command` / `outcome.action` 两格，不读会话任何一格 → **不是卡点**，可变成值头里的自由函数。
- `finish()`：三件事 —— (a) `outcome.state = state()`（`state()` 已公开）；(b) `outcome.log_line = "[OK|FAIL] command: message | " + describe_state(state)`（`describe_state` 是一支纯格式化）；(c) 往 `carried_` 写 12 格（generation/notes/product_summary/export_progress/file_path/file_source/file_from_queue/log_line/status/message/help_kind/help_payload/view_nav）。
- 八个编辑动作体的私面依赖（脚本量出来的）：`delete_key` / `camera_set_key` / `edit_camera` = 只有 `begin()+finish()`；`hold_morph_weight` / `collapse_controllers` / `set_controller_value` = 再加 `the_model_this_call_names`；`edit_pose` = 再加 `fill_edit` / `selected_bone_name`；`keypose` = 再加 `candidate_morph_names` / `finish_the_camera_key`。
- 结论：**八个里有四个的全部障碍就是 `finish()` 一个函数**。

- [x] `carried_` 12 格搬宿主（它的读者是谁、搬到哪里，逐格列）
- [x] `finish()` 变成自由函数；`begin()` 同理
- [x] 四格"只有 begin+finish"的动作体先搬（`delete_key` / `camera_set_key` / `edit_camera` + `edit_pose`）
- [x] 会话上 `carried_` 归零、`begin`/`finish` 归零（给 `grep` 原文）
- [x] radical：判据只许改读数点，不许改期望值；"上一句判词"那条读数仍由原判据守着（列名字）
- [x] 三样绿 + 整档 1629；件数净增减 ≤ 0

## Comments

来源：票 14 的 D 明写做不到，卡点是会话私有的 `begin()`/`finish()`；`friend` 与公开转发口都被明令禁止。这一票把 `finish()` 的第三个职责（写判词）搬出会话，卡点因此消失。

两条提交：

1. `session: the last verdict moves to the host; begin and finish are free functions`
2. `session: the four edit actions move above the session`

### `carried_` 是 13 格，不是 12 格

逐格数下来是 13（票面写 12）：generation / notes / product_summary / export_progress / file_path /
file_source / file_from_queue / log_line / status / message / help_kind / help_payload / view_nav。

### 逐格：读者与去向

它搬进宿主：`mmdm::session::AppVerdict` 由 `SessionHost`（`verdict_`，与 `derived_`、`the_picture_` 同一条边）
与命令行那一跑（`cli/temporary_session.cpp` 的局部 `verdict`）持有；会话借一个引用 `the_verdict_`，读法改名成
`the_last_verdict()`（与 `the_picture_in_hand()` 同形：宿主拥有、会话只借、只交出 const 引用）。写它的只有一处：
`the_answer.cpp` 的 `finish`。

| 格 | 读者（搬前） | 搬后 |
| --- | --- | --- |
| generation | `interface_input_operators.cpp` 两处（"这个键落到会话上了没有" / "内层调用落下了没有"）、`session_executor.cpp` 两处（脚本行、算子行） | 同一个读者、同一个号，经 `the_last_verdict()`；每次 `finish` 长一格的那一行搬到 `the_answer.cpp` |
| notes | `session_executor.cpp` 算子行（接到这一次调用的 notes 后面） | 同上 |
| product_summary | `session_executor.cpp` 算子行 | 同上 |
| export_progress | `session_executor.cpp` 算子行 | 同上 |
| file_path | `session_executor.cpp` 脚本行与算子行（后者只在没点名 path 时取） | 同上 |
| file_source | 同上 | 同上 |
| file_from_queue | 同上 | 同上 |
| log_line | `session_executor.cpp` 算子行 | 同上 |
| status | `session_executor.cpp` 算子行 + `status` 那条读数（`reading_operators.cpp`） | 同上 |
| message | 同上（状态行那一句正文） | 同上 |
| help_kind | `session_executor.cpp` 脚本行与算子行 | 同上 |
| help_payload | 同上 | 同上 |
| view_nav | `session_executor.cpp` 算子行 | 同上 |

宿主那一侧的读者一个字节没动：它们读的是同一个对象，只是这个名字从会话的方法改成会话借宿主那一格的读数。

### `begin()` / `finish()` 的新形状

住在 `src/session/the_answer.{h,cpp}`（"答案"这一处：头、尾、写回那几格、答案文本），两个都是自由函数，
签名里没有会话：

    AppOutcome begin(const char *command, const std::string &action);
    AppOutcome finish(AppOutcome outcome, const AppState &state, AppVerdict *verdict);

`finish` 现在收三样：这一次的答案、这一次的读数（"一次公开读数"由调用者交进来 —— 会话里每一处落的还是
`the_state(*this)`，一处算式不动）、宿主那一格判词。判词那一格可以缺席：库里自己铺的借条（写回缝落一笔写
用的那些）上没有它，而那些借条从不收尾一条调用。

171 个 `finish(...)` 调用点全部改成显式三参，`begin(...)` 因为同名同参一个字节都不用改（成员一删，
无限定查找就落到命名空间里那一个）。

### 四个动作体（第二条件）

搬到 `src/operators/edit_actions.{h,cpp}`，收 `(AppSession &session, AppVerdict *verdict, ...)`：

- `delete_key`（105 行）、`camera_set_key`（50）、`edit_camera` + `preview_camera_component`（65 + 32，同一行的
  两个相位）、`edit_pose` + `preview_pose_component`（50 + 100，同理）。
- 它们是**行的整个体**：`edit_camera` / `edit_pose` 两行按 phase 分成两个相位，只搬一半会把 `the_framing_with`
  （取景加一格新数）与 `the_projection_clause`（投影那一句话）留成跨两层共用的私面。
- `fill_edit`（写回缝那一批读数落在答案哪几格）搬进 `the_answer`：它还有三个用者在会话里。
- `number_text` / `vec3_text` / `quote` 搬进 `the_answer`（原来在 `app_session_detail` 里，两份同样的字面格式化
  各有一份拷贝的情形顺手收成一处：`file_dialogs.cpp` 里那一份本地 `quote` 删掉）。
- `row_holds_a_key` 搬进 `row_model.{h,cpp}`：它是"这一行在这一帧有没有键"，本来就该在行模型那一层。
- 这一条带进来的接口改动只有一处：`ReadingContext` 多一格 `AppVerdict *verdict`（铺借条的那一方
  `SessionBorrow` 填上）。四个动作体从这一格拿到判词，会话那一侧没有开记账口。
- `src/session/app_session_camera_edit.cpp` 两个体全搬走，文件随之删掉。

### 会话上归零（grep 原文）

    $ grep -n 'carried_' src/session/app_session.h
    （零行，exit 1）
    $ git grep -n 'AppCarriedEvidence' -- src tests
    （零行，exit 1）
    $ git grep -n 'carried_evidence' -- src tests
    （零行，exit 1）
    $ grep -n 'AppOutcome begin(|AppOutcome finish(|AppOutcome delete_key(|AppOutcome edit_camera(|AppOutcome edit_pose(|AppOutcome camera_set_key(|void fill_edit(' src/session/app_session.h
    （零行，exit 1）
    $ git grep -n 'AppSession::begin|AppSession::finish' -- src
    src/session/app_session_edit.cpp:695:AppOutcome AppSession::finish_the_camera_key(AppOutcome outcome, const GizmoOpResult &result, int frame) {
    （只有这一条，是另一个函数：它不叫 finish）
    $ git grep -n 'AppSession::delete_key|AppSession::edit_camera|AppSession::edit_pose|AppSession::camera_set_key' -- src tests
    （零行，exit 1）

### 判据改动逐条（只改读数点）

- `tests/test_148_the_session_actions_are_the_library_private.py`：`ALLOWED_FACE` 的 construction 段加一行
  `mmdm::session::AppVerdict verdict;`、构造那一行多传一个 `verdict`；readings 段的 `session_.carried_evidence();`
  改成 `session_.the_last_verdict();`。主张（清单里每个名字都能在库外编过 / 每个动作的地址在库外拿不到）一字未动。
- `tests/test_405_the_generation_says_the_call_changed.cpp` 与 `tests/test_430_the_cancel_never_enters_the_door_on_the_wire.cpp`：
  两个器械各自是宿主，多持一格 `AppVerdict verdict;` 并把它传给 `AppSession` 的构造；期望值一个没动。
- `tests/test_330_one_command_one_state.py`：docstring 里那一处旧名字（`AppSession::finish`）改成 `the_answer.cpp` 的 `finish`；
  断言与期望值一字未动。
- 删掉的判据：零条。新增：零条。用例数前后都是快档 1490 / 自检 398。

### "上一句判词"那条读数仍由原判据守着（列名字）

- `test_210_the_status_line_and_the_star`：状态行那一句正文与它的逐格（`status` / `message` 的去处）。
- `test_112_the_mode_is_a_session_cell` 的 `test_the_state_line_and_the_status_bar_read_the_same_cell`：状态行与状态那一份读的是同一格。
- `test_195_the_keymap_and_the_window_key`、`test_197_the_properties_follow_the_number`：`generation` 那两处
  "内层调用落下了没有"的判据（键落到会话上、面板那一格落到会话上）。
- `test_125_the_readings_are_their_own_operators`：`status` 仍是一条按名可问的读数（`--api-json` 逐字节不变）。
- `test_148`：`the_last_verdict()` 仍在库外可读（只读），`finish` 不在。

`--api-json` 与主干同一枚 sha256（`ce0f24b1eb5b60f4d352b6c6dbe6c6a25702cbdc73b9a9c15aa74f0685ffae39`，69558 字节），
所以算子名、参数、写面、可见性、摘要文本一个都没动。

### 三样绿（原文）

    $ mise run build
    [OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-v28\build\mmdm.exe

    $ mise run test --tier fast --no-build -j 5
    counts: cases=1490 passed=1490 failed=0 errored=0 skipped=0 unknown=0 => green

    $ mise run test --tier self-test --no-build
    counts: cases=398 passed=398 failed=0 errored=0 skipped=0 unknown=0 => green

    $ mise run test --tier full -j 5
    counts: cases=1629 passed=1629 failed=0 errored=0 skipped=0 unknown=0 => green
    （读数文件 build/test-results/20261111T045134Z-full-j5.txt，@75e35c09，stale=no）

### 件数

快档 1490（主干 1490，净 0）、自检 398（主干 398，净 0）、整档 1629（主干 1629，净 0）。

### 最可能被推翻的一个决定

`finish` 收的是**已经算好的读数**（`const AppState &`），不是会话。好处是它的签名里没有会话类型、写判词的地方
只有一处、而 `the_state` 那一条算式一动不动；代价是每个调用点要自己写一次 `the_state(*this)`（171 处，机械）。
另一种做法收 `const AppSession &`，调用点更短，但那句话变成"收尾自己去问一次读数"，与"收尾只剩一次公开读数"里的
"一次"要靠在 171 个地方各写一遍才看得见。票 07 把那三份读数搬成值参数时，这里要跟着换成那份输入结构。

### 做不到的明写

- 八个动作体只搬了四个。另外四个各自的私面（`the_model_this_call_names` / `candidate_morph_names` /
  `finish_the_camera_key` / `collapse_controllers` 那一整条）这一票一个没动：它们要的是把"这一格点名的是哪一份"
  与"相机键收尾"也搬成会话之上的一处，那是下一件事。
- `edit_seam` 那六个缝与 13 个调用点还在 `src/session`（`edit_seam.h` 仍被会话文件 include）：搬走的那四个体
  用的就是这六个缝，缝没搬，是因为它们的调用者里还有四个没搬的体。票 14 的验收（`edit_seam.h` 不再被
  `src/session` include）这一票没有达成。
- `ReadingContext` 多了一格 `AppVerdict *`（可以为空）：这是"宿主事实经借条带到一次调用里"的第一处。票 07 删
  上下文时，这一格要跟着换成"调用口把判词传给宿主那一侧"的形状。
- 这一票不是收尾票，没有做与基线读数的那份 `readings compare` 对照表；整档只跑了一遍（上面那一行）。
- `status` 那条读数的两处散文（算子摘要与它自己那一行日志）还写着 "the last verdict this session carries"：
  判词现在住宿主，这句话的"this session"只是读数入口的那一侧。改它会让 `--api-json` 的字节与主干分叉，
  所以这一票一个字没动，把它写在这里。
