#include "session/session_state_json.h"

#include "operators/session_state.h"   // 那**一份**有类型的来源与它唯一的序列化点（形状住在那里）

namespace mmdm {
namespace gui {

std::string session_state_json(const AppSession& session, bool has_window, const std::string& surface,
                               const AppEvidence* evidence, const AppAppearance* appearance,
                               const AppDigest* digest)
{
    //   现读（AppSession::state() 每一次都重新读一遍），不是缓存的一份：脚本、探针与判据
    //   读的是这一个函数，所以三个地方看到的逐字相同。
    const AppState state = session.state();
    //   这一侧只做一件事：把会话现读出来的那些格子**填进**那份有类型的来源（operators/session_state.h）。
    //   文本由它唯一那个序列化点交出来 —— 格子数、键序与"哪几格什么时候缺席"住在那儿，不住在这里：
    //   前端再拼一遍就是同一个事实的第二处来源。
    mmdm::SessionStateCells cells;
    cells.has_model = state.has_model;
    cells.has_motion = state.has_motion;
    cells.model_path = state.model_path;
    cells.motion_path = state.motion_path;
    cells.model_name = state.model_name;
    cells.frame = state.frame;
    cells.world_frame = state.world_frame;
    cells.start_frame = state.start_frame;
    cells.end_frame = state.end_frame;
    cells.undo_depth = static_cast<long long>(state.undo_depth);
    cells.undo_cursor = static_cast<long long>(state.undo_cursor);
    cells.selected_bone = state.selected_bone;
    cells.selected_bone_name = state.selected_bone_name;
    cells.bones = static_cast<long long>(state.bones);
    cells.account_lines = static_cast<long long>(state.account_lines);
    cells.from_project = state.from_project;
    cells.project_path = state.project_path;
    cells.profile = state.profile;
    cells.substeps = state.substeps;
    cells.step_seconds = state.step_seconds;
    cells.physics = state.physics;
    cells.preview = state.preview;
    cells.dirty = state.dirty;
    mmdm::SessionState answer;
    answer.surface = surface;
    answer.has_window = has_window;
    answer.has_session = state.has_session;
    answer.cells = &cells;
    //   点名要的那三族：空指针 = 这一条请求没点名要它 ⇒ 那几格**缺席**（不是空串、不是上一次的旧值）。
    //   编辑数据那 64 位不在这里 —— 它是摘要那条请求的事。
    mmdm::SessionEvidence named_evidence;
    if (evidence != nullptr) {
        named_evidence.product_bytes = static_cast<long long>(evidence->product_bytes);
        named_evidence.product_sha256 = evidence->product_sha256;
        answer.evidence = &named_evidence;
    }
    mmdm::SessionAppearance named_appearance;
    if (appearance != nullptr) {
        named_appearance.identity = appearance->identity;
        named_appearance.batch_sha256 = appearance->batch_sha256;
        named_appearance.frame = appearance->frame;
        named_appearance.vertices = static_cast<long long>(appearance->vertices);
        named_appearance.indices = static_cast<long long>(appearance->indices);
        answer.appearance = &named_appearance;
    }
    mmdm::SessionDigest named_digest;
    if (digest != nullptr) {
        //   这个作用域与"某一帧"无关时 frame < 0 ⇒ digest_frame 那一格缺席（不是 -1）。
        named_digest.scope = digest->scope;
        named_digest.value = digest->value;
        named_digest.frame = digest->frame;
        answer.digest = &named_digest;
    }
    return mmdm::session_state_text(answer);
}

}  // namespace gui
}  // namespace mmdm
