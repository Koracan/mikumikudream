#include "session/session_borrow.h"

#include "session/app_session.h"
#include "session/model_assets.h"
#include "session/timeline.h"
#include "operators/registry.h"

namespace mmdm {
namespace session {

//   The read half is laid out by the one that holds the session; the ticket carries no writable half of its own any
//   more (an edit lands through the session's single take-the-edit door), so a read-only operator and a writing one
//   are handed the same fields.
void borrow_session_for_operator(const std::string &operator_name, TimelineSession &session, WritingContext &ctx) {
    (void)operator_name;
    ReadingContext &read = ctx.read;
    read.edit = &session.edit();
    read.view = &session.view();
    read.assets = model_assets_of(session.edit(), session.assets());
    read.ik_graph_read = session.ik_graph_of(read.active_model);
}

SessionBorrow::SessionBorrow(AppSession &session, std::string surface, AppVerdict &the_verdict)
    : session_(session), surface_(std::move(surface)), digests_(&session), ticket_(session) {
    ticket_.read.surface = surface_;
    ticket_.read.digest_sources = &digests_;
    //  宿主那一格"上一句判词"也落在借条上：一条调用收尾时那一处要写它，会话不另开一个记账口。
    ticket_.read.verdict = &the_verdict;
}

mmdm::WritingContext &SessionBorrow::borrow(const std::string &operator_name, ViewportSite site,
                                            session::GizmoGesture &gesture) {
    operator_name_ = operator_name;
    mmdm::WritingContext &ticket = ticket_;
    ReadingContext &read = ticket.read;
    read.surface = surface_;
    //  这一次调用的现场落在借条上，同一张借条也是那份摘要读数的现场（viewport 那一份摘要要装配一批字节）。
    read.viewport = site;
    read.gesture = &gesture;
    digests_.the_site_is(site);
    //   这一条算子动的是当前模型那一份：空调用的借用条也照它落（没有当前模型时是 0，读者自己拒绝）。
    read.active_model = session_.gizmo().model_index();
    borrow_session_for_operator(operator_name, session_.timeline_session(), ticket);
    return ticket;
}

void SessionBorrow::the_project_is_now(TimelineSession &timeline) {
    if (!operator_name_.empty())
        borrow_session_for_operator(operator_name_, timeline, ticket_);
}

}
}
