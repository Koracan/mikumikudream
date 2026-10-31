# 欠账：把"打开模型"从"新建会话"里分出去

票 15 只修了窗口那一行的落点（导入 PMX 追加一份）。这条欠账记的是更大的一件事：**`open_model` 这个算子本身该消失**——新建会话与打开模型是两件事，"开一份会话 + 装一份模型"应该是两次算子调用（一次开空会话，一次追加模型），而不是一个算子在内部两件一起做。

## 为什么票 15 不做

实测影响面（本仓库今天）：

- **产品侧 8 个文件 20 处**：`src/session/session_decls.cpp`（声明）、`session_rows.cpp`（`run_open_model` / `refusal_open_model` / 行表）、`session_action_door_internal.h`、`app_session.h` / `app_session.cpp`（`AppSession::open_model`，窗口的 File 对话框也走它）、`app_session_load.cpp`（`do_open_model` 的语义）、`src/gui/capability_table.cpp`、`src/gui/window_probe.cpp`。
- **判据侧 122 个模块、243 处**带引号的 `open_model`（`tests/*.py`），另有 12 个 `tools/` 与 `benchmarks/` 模块；再加上便携包那两条验收（`tools/check_portable_window.py`、`tools/check_portable_host.py`）与 `tests/test_15_packaged_acceptance_extended.py` 的驱动脚本——它们跑的是**发布出去的算子面**。
- **算子面本身被钉着**：`tools/api_doc.py` 从声明表生成 API 文档，`tests/test_84_api_json*` 判那份算子 API；删一个算子要重钉 api.json 与那份文档。

量级：约 134 个文件，其中 122 个是判据模块（每个都要重跑、重贴原始跑动），约是本票（15）的三到五倍。这不是"顺手加一句"，是**它自己的一批**。

## 它需要先定的语义（不是机械改名）

1. **会话级的"动作路径"这一格怎么退场**：动作数据本身是**每份模型自己持一份**（`ModelInstance::motion`），不存在"场景持有一份动作"这回事。剩下的问题是一格路径记账：`AppSession::motion_path_` 记着"这个会话是从哪一份动作路径起的"，`open_model` 换掉模型时把那一份重新套上去（答案里那句 "the motion that is already open ... is kept as it was"）。它不是第二份动作数据，但它让"打开模型"顺带**重读一次动作文件**，编辑过的动作因此会被丢掉。删 `open_model` 时要定的是：这一格随会话一起消失（打开模型 = 一次进去、动作另装），还是先把"换模型时保住动作"立成规矩。
2. **命令行的 `--model` 留不留**：它不是那个算子（`TimelineRequest::model_path` 那一格），是"从这一份模型起一个会话"的入口。删算子不必删它，但两者会各说各话——要么 `--model` 内部改成"开空会话 + 追加"，要么把它也拆成两个参数（`--new-session` + `--add-model`）。
3. **原生 API**：`AppSession::open_model`（C++ 公共面）留着还是也只留 `new_project + add_model`？窗口的 File→"导入 PMX"在票 15 里已经改走 `add_model`，剩下的调用点是命令行与脚本。
4. **"没有会话"这一档**：`add_model` 今天在"还没有会话"时按名拒绝（"first open a model or a project"）。0 份模型合法之后（票 04），"开空工程 + 追加"是唯一的路，那句拒绝就只剩"程序刚起来还没开工程"这一种场合。

## 做完的样子（一条可判的验收）

- 算子里没有 `open_model`（声明表、行表、api.json、文档四处一处不剩），`open_model` 这个名字在 `src/`、`tests/`、`tools/`、`benchmarks/` 里零命中。
- "开一份会话装一份模型"由两次调用组成：开空会话一次、追加模型一次；两次之后读数与今天 `open_model` 之后逐格相同（模型、身份、动作、preview、start frame 那几格），差别只有上面第 1 条定下来的那一处。
- 便携包那两条验收与打包验收脚本照旧绿（它们会一起被改成两次调用）。
- 反证：把 `open_model` 的声明加回去，第一条必红。

## 什么时候立

排在这批收尾之后、与"池的列表与拖拽排序"一类的界面欠账一起排：它动的是**已经发布出去的算子面**，适合单独一批、单独一次全量档。
