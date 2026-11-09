#include "session/session_borrow.h"

#include "session/app_session.h"
#include "session/model_assets.h"
#include "session/timeline.h"
#include "operators/registry.h"

namespace mmdm {
namespace session {

//   The read half is always laid out; the ticket carries no writable half of its own any more (an edit lands through
//   the session's single take-the-edit door), so a read-only operator and a writing one are handed the same fields.
void borrow_session_for_operator(const std::string &operator_name, TimelineSession &session, InteractionContext &ctx) {
    (void)operator_name;
    ctx.edit = &session.edit();
    ctx.assets = model_assets_of(session.edit(), session.assets());
    ctx.poses = &session.poses();
    ctx.ik_graph_read = session.ik_graph_of(ctx.active_model);
}

SessionBorrow::SessionBorrow(AppSession &session, std::string surface)
    : session_(session), surface_(std::move(surface)), digests_(&session) {}

mmdm::InteractionContext &SessionBorrow::borrow(const std::string &operator_name, ViewportSite site,
                                                session::GizmoGesture &gesture) {
    operator_name_ = operator_name;
    ticket_.emplace(session_);
    mmdm::InteractionContext &ctx_ = *ticket_;
    ctx_.surface = surface_;
    //  这一次调用的现场落在借条上，同一张借条也是那份摘要读数的现场（viewport 那一份摘要要装配一批字节）。
    ctx_.viewport = site;
    ctx_.gesture = &gesture;
    digests_.the_site_is(site);
    //   这一条算子动的是当前模型那一份：空调用的借用条也照它落（没有当前模型时是 0，读者自己拒绝）。
    ctx_.active_model = session_.gizmo().model_index();
    borrow_session_for_operator(operator_name, session_.timeline_session(), ctx_);
    ctx_.digest_sources = &digests_;
    return ctx_;
}

void SessionBorrow::the_project_is_now(TimelineSession &timeline) {
    if (ticket_ && !operator_name_.empty())
        borrow_session_for_operator(operator_name_, timeline, *ticket_);
}

}
}
