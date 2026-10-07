#pragma once

#include <string>

namespace mmdm {

// ★ mmdm --api-json 的正文：注册表与会话命令的**机器可读出口**（唯一一份；帮助与包里那份
//   Python API 文档都是从它渲染的，所以它们不可能与代码漂成两份）。
//
// 形状（kApiJsonSchema 写死在这里；判据按它拒绝别的形状）：
//
//   {
//     "schema": "mmdm.api/1",
//     "version": "0.1.0",                     <- 构建期注入的 MMDM_VERSION（与 --version 同一份）
//     "exit_codes": [ {"code", "outcomes", "meaning"} x 4 ],
//     "python_module": { "name",
//                        "entries": [ {"name", "needs_context", "summary"} ],
//                        "refusals": [ {"exception", "base_class", "status", "exit_code"} ] },
//     "session": [ { "name",
//                    "params": [ {"name", "required", "takes_value", "help", "values"} ],
//                    "summary" } ],
//     "operators": [ { "name", "summary", "visible", "requires_context",
//                      "context_requirements": ["window"|"session"|"ik_constraint_graph"],
//                      "writes_edit_data",
//                      "params": [ {"name", "required", "takes_value", "help", "values"} ] } ]
//
//   ★ 两张表的 params **同一个形状**（api_json.cpp 里就是同一段渲染）：每个参数一个对象，带一句
//   help；values 是**合法取值**（空数组 = 这个参数不是闭集）。会话命令那张闭集的那一格是
//   edit_pose 的 component —— 那七个名字来自 eval/pose_components.h 那一份唯一声明，不是这里抄的。
//   }
//
// ★ 三条稳定性约定（判据按它们钉住，所以改这里之前先想清楚）★
//   1. **键的顺序写死**（不靠哈希序、不靠结构体内存布局）；
//   2. **算子按注册表的名字序**排（Registry::names() 已经是排序过的），参数按声明顺序；
//      会话命令按声明表的行序（那张表是一份写死的字面量，顺序确定）；
//   3. 字符串只经 json::quote（非法 UTF-8 会被换成 U+FFFD）⇒ 同一次构建跑两次逐字节相同。
//
// 只读：**它不执行任何算子，也不写任何文件**（与 --version / --python-info 同族）。
const char* api_json_schema();
std::string api_json_text();

}  // namespace mmdm
