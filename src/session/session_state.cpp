#include "session/session_state.h"

#include "cpu_render/renderer.h"   // 渲染器那两个名字的拼法（闭集那一份的唯一出处）
#include "io/json_writer.h"

namespace mmdm {
namespace {

std::string flag(bool value) { return value ? "true" : "false"; }

//   这一格在不在这一份答案里：**唯一**的分支点（四个时机就是声明表里那一列）。
bool cell_is_there(const SessionCellDecl& decl, const SessionState& state)
{
    switch (decl.when) {
        case SessionCellWhen::Always:
            return true;
        case SessionCellWhen::WithTheSession:
            return state.cells != nullptr;
        case SessionCellWhen::WhenEvidenceIsNamed:
            return state.evidence != nullptr;
        case SessionCellWhen::WhenAppearanceIsNamed:
            return state.appearance != nullptr;
        case SessionCellWhen::WhenDigestIsNamed:
            return state.digest != nullptr;
        case SessionCellWhen::WhenTheDigestIsAboutAFrame:
            return state.digest != nullptr && state.digest->frame >= 0;
    }
    return false;
}

//   一格那一份值（**已经**是 JSON 的写法：字符串带引号、布尔是 true/false、数按 json:: 那一套）。
//   调用方只对 cell_is_there() 说了"在"的那些格子调它 —— 缺席由那一处决定，这里只回答值。
std::string cell_value(const SessionCellDecl& decl, const SessionState& state, const SessionStateCells& cells)
{
    switch (decl.cell) {
        case SessionCell::Surface:            return json::quote(state.surface);
        case SessionCell::HasSession:         return flag(state.has_session);
        case SessionCell::HasModel:           return flag(cells.has_model);
        case SessionCell::HasMotion:          return flag(cells.has_motion);
        case SessionCell::ModelPath:          return json::quote(cells.model_path);
        case SessionCell::MotionPath:         return json::quote(cells.motion_path);
        case SessionCell::ModelName:          return json::quote(cells.model_name);
        case SessionCell::Frame:              return json::integer(cells.frame);
        case SessionCell::WorldFrame:         return json::integer(cells.world_frame);
        case SessionCell::StartFrame:         return json::integer(cells.start_frame);
        case SessionCell::EndFrame:           return json::integer(cells.end_frame);
        case SessionCell::UndoDepth:          return json::integer(cells.undo_depth);
        case SessionCell::UndoCursor:         return json::integer(cells.undo_cursor);
        case SessionCell::SelectedBone:       return json::integer(cells.selected_bone);
        case SessionCell::SelectedBoneName:   return json::quote(cells.selected_bone_name);
        case SessionCell::Bones:              return json::integer(cells.bones);
        case SessionCell::AccountLines:       return json::integer(cells.account_lines);
        case SessionCell::FromProject:        return flag(cells.from_project);
        case SessionCell::ProjectPath:        return json::quote(cells.project_path);
        case SessionCell::Profile:            return json::quote(cells.profile);
        case SessionCell::Substeps:           return json::integer(cells.substeps);
        case SessionCell::StepSeconds:        return json::number(cells.step_seconds);
        case SessionCell::Physics:            return flag(cells.physics);
        case SessionCell::Preview:            return json::quote(cells.preview);
        case SessionCell::Dirty:              return flag(cells.dirty);
        case SessionCell::RenderDevice:       return json::quote(cells.render_device);
        case SessionCell::ProductBytes:       return json::integer(state.evidence->product_bytes);
        case SessionCell::ProductSha256:      return json::quote(state.evidence->product_sha256);
        case SessionCell::UploadIdentity:     return json::quote(state.appearance->identity);
        case SessionCell::UploadBatchSha256:  return json::quote(state.appearance->batch_sha256);
        case SessionCell::UploadFrame:        return json::integer(state.appearance->frame);
        case SessionCell::UploadVertices:     return json::integer(state.appearance->vertices);
        case SessionCell::UploadIndices:      return json::integer(state.appearance->indices);
        case SessionCell::DigestScope:        return json::quote(state.digest->scope);
        case SessionCell::DigestValue:        return json::quote(state.digest->value);
        case SessionCell::DigestFrame:        return json::integer(state.digest->frame);
    }
    //   到不了：枚举与声明表一一对应。真漏了一格时，交出来的文本就与声明表对不上（判据按两向对账
    //   点得出是哪一格），而不是这里静默编一个值。
    return {};
}

}  // namespace

const std::vector<SessionCellDecl>& session_state_cells()
{
    //   顺序**就是**交出去的那个键序（判据按它逐格对账：声明了的格子在文本里必须正好也在，反之
    //   亦然）。四类前端读到的是同一串名字与同一串时机。
    static const std::vector<SessionCellDecl> table = {
        {SessionCell::Surface, "surface", SessionCellWhen::Always},
        {SessionCell::HasSession, "has_session", SessionCellWhen::Always},
        {SessionCell::HasModel, "has_model", SessionCellWhen::WithTheSession},
        {SessionCell::HasMotion, "has_motion", SessionCellWhen::WithTheSession},
        {SessionCell::ModelPath, "model_path", SessionCellWhen::WithTheSession},
        {SessionCell::MotionPath, "motion_path", SessionCellWhen::WithTheSession},
        {SessionCell::ModelName, "model_name", SessionCellWhen::WithTheSession},
        {SessionCell::Frame, "frame", SessionCellWhen::WithTheSession},
        {SessionCell::WorldFrame, "world_frame", SessionCellWhen::WithTheSession},
        {SessionCell::StartFrame, "start_frame", SessionCellWhen::WithTheSession},
        {SessionCell::EndFrame, "end_frame", SessionCellWhen::WithTheSession},
        {SessionCell::UndoDepth, "undo_depth", SessionCellWhen::WithTheSession},
        {SessionCell::UndoCursor, "undo_cursor", SessionCellWhen::WithTheSession},
        {SessionCell::SelectedBone, "selected_bone", SessionCellWhen::WithTheSession},
        {SessionCell::SelectedBoneName, "selected_bone_name", SessionCellWhen::WithTheSession},
        {SessionCell::Bones, "bones", SessionCellWhen::WithTheSession},
        {SessionCell::AccountLines, "account_lines", SessionCellWhen::WithTheSession},
        {SessionCell::FromProject, "from_project", SessionCellWhen::WithTheSession},
        {SessionCell::ProjectPath, "project_path", SessionCellWhen::WithTheSession},
        {SessionCell::Profile, "profile", SessionCellWhen::WithTheSession},
        {SessionCell::Substeps, "substeps", SessionCellWhen::WithTheSession},
        {SessionCell::StepSeconds, "step_seconds", SessionCellWhen::WithTheSession},
        {SessionCell::Physics, "physics", SessionCellWhen::WithTheSession},
        {SessionCell::Preview, "preview", SessionCellWhen::WithTheSession},
        {SessionCell::Dirty, "dirty", SessionCellWhen::WithTheSession},
        {SessionCell::RenderDevice, "render_device", SessionCellWhen::WithTheSession},
        {SessionCell::ProductBytes, "product_bytes", SessionCellWhen::WhenEvidenceIsNamed},
        {SessionCell::ProductSha256, "product_sha256", SessionCellWhen::WhenEvidenceIsNamed},
        {SessionCell::UploadIdentity, "upload_identity", SessionCellWhen::WhenAppearanceIsNamed},
        {SessionCell::UploadBatchSha256, "upload_batch_sha256", SessionCellWhen::WhenAppearanceIsNamed},
        {SessionCell::UploadFrame, "upload_frame", SessionCellWhen::WhenAppearanceIsNamed},
        {SessionCell::UploadVertices, "upload_vertices", SessionCellWhen::WhenAppearanceIsNamed},
        {SessionCell::UploadIndices, "upload_indices", SessionCellWhen::WhenAppearanceIsNamed},
        {SessionCell::DigestScope, "digest_scope", SessionCellWhen::WhenDigestIsNamed},
        {SessionCell::DigestValue, "digest_value", SessionCellWhen::WhenDigestIsNamed},
        {SessionCell::DigestFrame, "digest_frame", SessionCellWhen::WhenTheDigestIsAboutAFrame},
    };
    return table;
}

std::string render_device_names_text(const std::string& separator)
{
    return std::string(cpu_render::kCpuRendererName) + separator + cpu_render::kGpuRendererName;
}

std::string session_state_text(const SessionState& state)
{
    //   没有会话对象时那 24 格一个都不看：给 cell_value() 一份空的，好让它按同一条路走。
    static const SessionStateCells kNoSessionObject;
    const SessionStateCells& cells = state.cells != nullptr ? *state.cells : kNoSessionObject;
    std::string out = "{";
    for (const SessionCellDecl& decl : session_state_cells()) {
        if (!cell_is_there(decl, state)) continue;
        if (out.size() > 1) out += ",";
        out += json::quote(decl.name);
        out += ":";
        out += cell_value(decl, state, cells);
    }
    out += "}";
    return out;
}

}  // namespace mmdm
