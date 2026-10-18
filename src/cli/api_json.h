#pragma once

#include <string>

namespace mmdm {

// mmdm --api-json 的正文：注册表（会话上那些动作长出来的算子也在里面）与控制端口**声明**的机器可读出口（唯一一份；帮助与包里
//   那两份文档都是从它渲染的，所以它们不可能与代码漂成两份）。
//
// 形状（kApiJsonSchema 写死在这里；判据按它拒绝别的形状）：
//
//   {
//     "schema": "mmdm.api/7",
//     "version": "0.1.0",                     <- 构建期注入的 MMDM_VERSION（与 --version 同一份）
//     "exit_codes": [ {"code", "outcomes", "meaning"} x 4 ],
//     "python_module": { "name",
//                        "entries": [ {"name", "needs_context", "summary"} ],
//                        "refusals": [ {"exception", "base_class", "status", "exit_code"} ] },
//     "python_module_gui": { ... }             <- 界面层那一层的出口，**同一个形状**。它只在这个
//                                                 前端真的有那一层时出现：没有窗口的前端里这一块
//                                                 **整个缺席**（缺席就是"没有"，不是一张空表）。
//                                                 哪一层在、哪一层不在是**这个前端**的事实，所以
//                                                 同一个出口在两个 exe 上答的东西不同。
//     "operators": [ { "name", "summary", "visible",
//                      "ways": ["execute"|"invoke"],          <- 这条算子在哪个前端有入口（声明那一格；
//                                                                 顺序固定：execute 在前、invoke 在后。
//                                                                 会话那条路上的钉子报成 invoke）
//                      "requires_context",
//                      "context_requirements": ["window"|"session"|"ik_constraint_graph"],
//                      "writes_edit_data", "answer_carries_data",
//                      "params": [ {"name", "required",
//                                   "ways": ["execute"|"invoke"],   <- 这条参数在哪几条路上会被履行
//                                                                      （安装期保证含交互路的算子都写了）
//                                   "help", "values", "type"} ] } ],
//     "control_port": { "protocol",                             <- 算子层那一半：每个前端都有它
//                       "ops": [ {"op", "summary", "takes": [field names], "control", "why"} ],
//                       "blocks": [ {"name", "fields"} ],         <- 信封的块词汇：一份答案在固定那几
//                                                                     格之外还可能带哪几块读数，
//                                                                     以及每块的形状报在哪张表里
//                                                                     （这一份两份出口里逐条相同）
//                       "request_fields": [ {"name", "required", "meaning"} ],
//                       "response_fields": [ {"name", "required", "meaning"} ],
//                       "widget_fields": [ {"name", "required", "meaning"} ],   <- widgets 那一块的形状
//                       "phase_fields": [ {"name", "required", "meaning"} ],    <- phases 那一块的形状
//                       "window_fields": [ {"name", "required", "meaning"} ],   <- window 那一块的形状
//                       "status_fields": [ ... ],                  <- 每个响应都带
//                       "limit_fields": [ ... ],                   <- 每个响应都带
//                       "control_absent_fields": [ ... ],          <- 控制类回答**不带**的那几格
//                       "control_block_fields": [ ... ],            <- 控制类回答**多出来**的那一块
//                       "limits": {"max_request_bytes", "client_timeout_ms", "send_timeout_ms"},
//                       "max_clients", "poll_interval_ms" },
//     "control_port_interface": { "ops": [ {"op", "summary", "takes": [field names], "block"} ] }
//                                                  <- 界面层那一半：它多出来的那几条请求，
//                                                     每条带哪一块。它只在这个前端**真的有那一层**
//                                                     时才出现：没有界面层的前端里这一块**整个
//                                                     缺席**（缺席就是"没有"，不是一张空表），
//                                                     而那一层的几条请求在它的表里也一行都没有。
//   }
//
//   算子那张表的 params（api_json.cpp 里只有这一处渲染）：每个参数一个对象，带一句 help；
//   values 是**合法取值**（空数组 = 这个参数不是闭集）。闭集那一格例如 edit_pose 的 component
//   —— 那七个名字来自 eval/pose_components.h 那一份唯一声明，不是这里抄的。
//   type 是**这个参数收的那一类值**（param_type_name() 的写法：text / integer / number /
//   switch / integers / numbers）—— 四条前端按它收或拒，帮助报的也是同一个名字。
//   「收不收值」不是一格：每条参数都收一个值，收的是哪一类就是上面这一格。
//   ways 是**这个参数在哪几条路上会被履行**（安装期保证：含交互路的算子每条参数都写明了，没有交互路
//   的算子被填成它自己那几条路），所以它是"这条参数放在这条路上会不会被静默忽略"的机器可读答案 --
//   那句拒绝（param_way_problem）读的就是同一位集。
//
//   control_port 那一块是控制端口**自己的**词汇表，一个名字都不在这里写：它照搬
//   control/control_port_declaration.h（不链 Qt 的那一份，窗口那一侧读的也是它）。逐 op 表按声明
//   顺序列（算子层那一半那几条：status / run_operator / run_script / phases / kill / quit —— 其中
//   phases 是这一半里唯一**答一块读数**的那一条，而它那一块读的是会话那一侧的累计账，不需要界面层；
//   那一条请求答哪一块不另占一格，块的名字就是那条请求的名字，形状与它住在哪张表里见下面 blocks
//   那一格）；takes 是声明里
//   那一格（逗号分隔）渲染成的字段名数组（**空数组 = 这条 op 一个字段都不收**，与线上控制类请求的
//   takes 是同一句话）；why 只对控制类那几条有话说（非控制类留空串）。那几张块形状表与那几条数
//   （含同时在挂的连接上限与轮询间隔）报的正是端口文件、stdout 那一行与每个响应里在用的那一份。
//
//   blocks 那一格是**信封的块词汇**（control_port_blocks()）：一份答案在固定那几格之外还可能带哪几块
//   读数，每一块的形状报在哪张表里（那几张形状表的键名也从这一份来）—— 它在两份出口里逐条相同，
//   因为"这个协议的信封能带哪几块"是线那一侧的事实，而"哪几条请求带它们"才是这一台宿主的事
//   （共享那一半的一条在 ops 表里，界面层那两条报在下面那一块里，每条带哪一块都写着）。
//
//   control_port_interface 那一块是**界面层那一半**自己的声明（control_port_interface.h）：哪几条
//   请求是这一层加的、每条带哪一块。它与算子层那一半一样是**照搬**，而两半的**组合**发生在链接期
//   （哪一个前端链进哪一份定义）—— 所以"这台宿主服务哪些请求"在这份出口里读得到，而且与端口状态
//   报出的那一格是同一处来源（两处都是 control_port_ops()）。
//
// 三条稳定性约定（判据按它们钉住，所以改这里之前先想清楚）
//   1. **键的顺序写死**（不靠哈希序、不靠结构体内存布局；control_port 那一块的键序照上面那张形状，
//      逐 op 表的行序与每张表的行序照声明顺序）；
//   2. **算子按注册表的名字序**排（Registry::names() 已经是排序过的），参数按声明顺序；
//      会话上那些动作也是算子，所以它们的行序就是同一个名字序（注册时照声明表那一份进那张表）；
//   3. 字符串只经 json::quote（非法 UTF-8 会被换成 U+FFFD）⇒ 同一次构建跑两次逐字节相同。
//
// 只读：**它不执行任何算子，也不写任何文件**（与 --version / --python-info 同族）。
const char* api_json_schema();
std::string api_json_text();

}  // namespace mmdm
