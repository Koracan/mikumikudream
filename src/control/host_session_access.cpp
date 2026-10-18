#include "control/host_session_access.h"

namespace mmdm {
namespace {

//   没有界面层那一侧的答复：与"这个前端根本没有那一层"同一句话（问的是算子层那**唯一**一份实现），
//   不是另写一句。它说的就是这个事实本身 —— 这一台没有那一层，所以那一层给脚本的那两条能力不在这里；
//   不是"在、但这一次拒绝了"，也不是"这一次缺上下文"。
mmdm::UiAskAnswer no_view_layer(const char* entry)
{
    mmdm::UiAskAnswer out;
    out.refused = true;
    out.refusal = mmdm::missing_interface_layer_reason(entry);
    return out;
}

}  // namespace

std::vector<std::string> HostSessionAccess::session_account() const
{
    return session_.session_account();
}

void HostSessionAccess::the_script_named(const std::string& operator_name)
{
    //   "这一段脚本点了名"那一位在本前端那一份前端记录上**只置位、不读走**（读走的是控制端口那条
    //   收尾、或者这个前端自己那一条动作当场付掉）：所以它转给视图，而不是在这里自己记一位。
    if (view_ != nullptr) view_->the_script_named(operator_name);
}

void HostSessionAccess::borrow_interaction_context(const std::string& operator_name,
                                                   mmdm::InteractionContext* context)
{
    //   借哪一份由算子自己的声明决定，而"摆在上下文里的每一格"只有一处代码（会话那一侧那条
    //   借条）。这一份访问不自己摆一份：它借的就是会话那条 —— 于是没有视图的宿主上那条 invoke
    //   路照样有上下文，接上视图的宿主上与从前逐字相同。
    session_.borrow_interaction_context(operator_name, context);
}

mmdm::CallStatus HostSessionAccess::run_the_operator(const std::string& operator_name,
                                                     const mmdm::Params& params,
                                                     mmdm::OperatorResult& out,
                                                     std::string* problem)
{
    if (view_ != nullptr) return view_->run_the_operator(operator_name, params, out, problem);
    return mmdm::SessionAccess::run_the_operator(operator_name, params, out, problem);
}

mmdm::UiAskAnswer HostSessionAccess::ask_choice(const std::string& question,
                                                const std::vector<std::string>& options)
{
    if (view_ == nullptr) return no_view_layer("mmdm_gui.ask_choice");
    mmdm::UiAskAnswer out;
    view_->ask_choice(question, options, &out);
    return out;
}

mmdm::UiAskAnswer HostSessionAccess::ask_path(const std::string& kind)
{
    if (view_ == nullptr) return no_view_layer("mmdm_gui.ask_path");
    mmdm::UiAskAnswer out;
    view_->ask_path(kind, &out);
    return out;
}

}  // namespace mmdm
