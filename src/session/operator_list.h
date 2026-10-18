#pragma once

#include <functional>
#include <string>
#include <vector>

#include "operators/registry.h"

namespace mmdm {

//   session 这一模块的算子清单：**声明**，不注册、不落静态副作用 —— 注册只发生在组合根那一次安装。
std::vector<Operator> session_operators();

// ---- 一条"转交给会话动作"的算子入口那两半（只有一处实现，两份清单各读一次）----
//
//   会话声明表那几行（本模块）与界面层自己那两条（src/gui/interface_layer_operators.cpp）是同一种
//   算子：名字与参数原样交给宿主（SessionActions 那**一份**实现），答案折成算子答案的那一格。
//   于是"怎么把一条会话动作的答案变成算子答案"只写在这里一处 —— 两份清单各抄一份就是会漂的两处。

//   跑这一趟：名字 + 参数原样交给 ctx 里那份动作宿主，把结论放进日志那一格、把**这次运行自己产出的
//   那份文档**放进数据那一格。
OperatorResult invoke_as_the_session_action(const std::string& name, const Params& params,
                                            InteractionContext& ctx);

//   上下文那条规则里属于这一条**自己**的那一半：问的是宿主实现里**同一段前置判定**，所以拒绝在算子面
//   上也是"什么都没做"，而不是跑完了才发现判定否。（框架那一半见 OperatorPreflight。）
std::function<std::string(const Params&, const InteractionContext*)> the_session_action_context_rule(
    const std::string& name);

}  // namespace mmdm
