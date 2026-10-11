#include "gui/session_borrow.h"

#include "gui/timeline.h"               // 两扇门与只读的那两格都住在会话上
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
    const Operator *declaration = Registry::instance().find(operator_name);
    if (declaration == nullptr || !declaration->writes_edit_data) return;
    //   写的人：拿到可变引用本身就是"这份数据可能变" ⇒ 那两扇门各自记一笔（漏记一次就是拿旧数据的
    //   答案冒充这一份的答案）。
    ctx->scene = &session->scene_for_write_back();
    ctx->ik_graph = session->ik_graph_for_write_back();
}

}  // namespace gui
}  // namespace mmdm
