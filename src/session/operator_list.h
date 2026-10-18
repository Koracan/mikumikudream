#pragma once

#include <functional>
#include <string>
#include <vector>

#include "operators/registry.h"
#include "session/session_decls.h"   // SessionDecl：一行会话动作（声明 + 它自己那两个实施格）

namespace mmdm {

//   session 这一模块的算子清单：**声明**，不注册、不落静态副作用 —— 注册只发生在组合根那一次安装。
std::vector<Operator> session_operators();

// ---- 一行会话动作变成一条算子那两半（只有一处实现）----
//
//   表里每一行的声明与它的两个实施格都交给这里：答案的结论那一格进算子答案的日志，**这次运行自己
//   产出的那份文档**进数据那一格。界面层自己那两条（src/gui/interface_layer_operators.cpp）不经过
//   这里 —— 它们不是会话上的事，声明与实现都在那一侧。

//   跑这一行：ctx 里那个会话 + 这一行自己指着的两格（先问"会不会被拒"，再由 run 跑）。
OperatorResult invoke_the_session_row(const mmdm::SessionDecl& row, const Params& params,
                                      InteractionContext& ctx);

//   上下文那条规则里属于这一行**自己**的那一半：问的是实现里**同一段前置判定**，所以拒绝在算子面
//   上也是"什么都没做"，而不是跑完了才发现判定否。（框架那一半见 OperatorPreflight。）
std::function<std::string(const Params&, const InteractionContext*)> the_session_row_context_rule(
    const mmdm::SessionDecl& row);

}  // namespace mmdm
