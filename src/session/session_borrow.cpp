#include "session/session_borrow.h"

#include "session/app_session.h"
#include "session/timeline.h"
#include "operators/registry.h"

namespace mmdm {
namespace session {

//  借条上"只读的那一份"永远摆出来；多出来的那一层（可写场景、可写约束图、撤销栈）只摆给会改会话的调用。
//  一条只读算子的实现连这一层的名字都够不到（它收的是 ReadingContext），所以这里是照声明摆、而不是判词。
void borrow_session_for_operator(const std::string &operator_name, TimelineSession &session, InteractionContext &ctx) {
    ctx.scene_read = &session.scene();
    ctx.ik_graph_read = session.ik_graph_of(ctx.active_model);
    const Operator *op = Registry::instance().find(operator_name);
    if (op == nullptr || op->readonly())
        return;
    ctx.scene = &session.scene_for_write_back();
    ctx.ik_graph = session.ik_graph_for_write_back(ctx.active_model);
    ctx.journal = &session.undo_stack();
}

SessionBorrow::SessionBorrow(AppSession &session, std::string surface)
    : session_(session), surface_(std::move(surface)), digests_(&session) {}

mmdm::InteractionContext &SessionBorrow::borrow(const std::string &operator_name, ViewportSite site,
                                                mmdm::WindowSide *window) {
    operator_name_ = operator_name;
    ticket_.emplace(session_);
    mmdm::InteractionContext &ctx_ = *ticket_;
    ctx_.surface = surface_;
    //  这一次调用的现场落在借条上，同一张借条也是那份摘要读数的现场（viewport 那一份摘要要装配一批字节）。
    ctx_.viewport = site;
    ctx_.window = window;
    digests_.the_site_is(site);
    //   借图画在哪一份模型上先落地：借条里那一格是"这一条算子动的是哪一份"，读与写两侧都读它。
    const AppState state = session_.state();
    //   这一条算子动的是当前模型那一份：空调用的借用条也照它落（没有当前模型时是 0，读者自己拒绝）。
    ctx_.active_model = state.current_model.index;
    borrow_session_for_operator(operator_name, session_.timeline_session(), ctx_);
    ctx_.frame = static_cast<FrameIndex>(state.frame);
    selection_.model = state.current_model.index;
    selection_.bones.clear();
    for (const int bone : state.selected_bone_indices) {
        if (bone >= 0)
            selection_.bones.push_back(static_cast<std::size_t>(bone));
    }
    ctx_.selection = &selection_;
    ctx_.digest_sources = &digests_;
    return ctx_;
}

void SessionBorrow::the_project_is_now(TimelineSession &timeline) {
    if (ticket_ && !operator_name_.empty())
        borrow_session_for_operator(operator_name_, timeline, *ticket_);
}

}
}
