#include "session/session_borrow.h"

#include "session/app_session.h"            // 会话自己（现读的那些格子）
#include "session/timeline.h"               // 两扇门与只读的那两格都住在会话上
#include "operators/registry.h"         // 算子自己声明的 writes_edit_data（借哪一份问的就是它）

namespace mmdm {
namespace gui {

void borrow_session_for_operator(const std::string &operator_name, TimelineSession *session,
                                 InteractionContext *ctx) {
    if (ctx == nullptr || session == nullptr) return;
    //   有没有会话：只读那一格非空就是有（读的算子只有它）。图那一格照"这个会话有没有图"给，
    //   "没有图"与"有图"是两件事，不许拿一份空图顶替。
    ctx->scene_read = &session->scene();
    ctx->ik_graph_read = session->has_ik_graph() ? &session->ik_graph() : nullptr;
    const Operator *op = Registry::instance().find(operator_name);
    if (op == nullptr || !op->declaration.writes_edit_data) return;
    //   写的人：拿到可变引用本身就是"这份数据可能变" ⇒ 那两扇门各自记一笔（漏记一次就是拿旧数据的
    //   答案冒充这一份的答案）。
    ctx->scene = &session->scene_for_write_back();
    ctx->ik_graph = session->ik_graph_for_write_back();
}

SessionBorrow::SessionBorrow(AppSession *session, mmdm::HostMarker *host, std::string surface)
    : session_(session), host_(host), surface_(std::move(surface)), digests_(session) {}

mmdm::InteractionContext &SessionBorrow::borrow(const std::string &operator_name) {
    //   每调用一次都是一份**新的**便宜视图：上一格不许留下（留一格就是"这次调用看得见上一次的
    //   上下文"这种没人要的耦合）。
    ctx_ = mmdm::InteractionContext();
    if (session_ == nullptr) return ctx_;
    //   这个前端的会话与宿主：**怎么被拿到**只有这一处说（摆在哪两格、谁在问）。会话那一格是
    //   算子层那个不透明标记，实现是 AppSession 自己（它继承那个标记）。
    ctx_.session = session_;
    ctx_.host = host_;
    ctx_.surface = surface_;
    TimelineSession *timeline = session_->timeline_session();
    if (timeline != nullptr) {
        borrow_session_for_operator(operator_name, timeline, &ctx_);
        //   事务：改编辑数据的算子经它记一步（无头那条路是空的，所以"不记录"是默认）。
        ctx_.journal = &timeline->undo_stack();
    }
    //   会话此刻的那两格：改哪个模型实例、游标停在哪一帧（与那份状态里读的是同一个现读值）。
    const AppState state = session_->state();
    ctx_.active_model = 0;
    ctx_.frame = static_cast<FrameIndex>(state.frame);
    selection_.model = 0;
    selection_.bones.clear();
    if (state.selected_bone >= 0) {
        selection_.bones.push_back(static_cast<std::size_t>(state.selected_bone));
    }
    ctx_.selection = &selection_;
    //   摘要算子的宿主视图：这个前端喂得出那三个作用域的字节（没有会话时它答不出来，算子具名拒绝）。
    ctx_.digest_sources = &digests_;
    return ctx_;
}

}  // namespace gui
}  // namespace mmdm
