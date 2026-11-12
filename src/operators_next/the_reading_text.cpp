#include "operators_next/the_reading_text.h"

#include "io/json_writer.h"
#include "session/session_state.h"
#include "session/the_answer.h"

namespace mmdm {
namespace operators {

namespace {

std::string truth(bool value) { return value ? "true" : "false"; }

std::string field(const char *name, const std::string &written) { return json::quote(name) + ":" + written; }

std::string joined(const std::string &left, const std::string &right) {
    return left.empty() ? right : left + "," + right;
}

//   One cell at a time, from the answer to the shape the one state serializer reads: the names of those cells and the
//   order they stand in are session_state_cells()' business, not this projection's.
session::SessionStateCells the_cells_of(const session::AppState &state) {
    session::SessionStateCells cells;
    cells.has_model = state.has_model;
    cells.has_motion = state.has_motion;
    cells.model_path = state.model_path;
    cells.motion_path = state.motion_path;
    cells.model_name = state.model_name;
    cells.frame = state.frame;
    cells.cursor = state.cursor;
    cells.start_frame = state.start_frame;
    cells.end_frame = state.end_frame;
    cells.load_end = state.load_end_frame;
    cells.undo_depth = static_cast<long long>(state.undo_depth);
    cells.undo_cursor = static_cast<long long>(state.undo_cursor);
    cells.edit_identity = state.edit_identity;
    cells.history_cell_identity = state.history_cell_identity;
    cells.selected_bone = state.selected_bone;
    cells.selected_bone_name = state.selected_bone_name;
    cells.current_model = state.current_model;
    cells.model_identity = state.model_identity;
    cells.model_reference = state.model_reference;
    cells.instances = static_cast<long long>(state.instances);
    cells.model_order = state.model_order;
    cells.selected_bones = state.selected_bones;
    cells.selected_morphs = state.selected_morphs;
    cells.selected_morph = state.selected_morph;
    cells.selected_camera = state.selected_camera;
    cells.view_attached = state.view_attached;
    cells.bones = static_cast<long long>(state.bones);
    cells.from_project = state.from_project;
    cells.project_path = state.project_path;
    cells.profile = state.profile;
    cells.profile_origin = state.profile_origin;
    cells.substeps = state.substeps;
    cells.step_seconds = state.step_seconds;
    cells.gravity = state.gravity;
    cells.physics = state.physics;
    cells.preview = state.preview;
    cells.dirty = state.dirty;
    cells.render_device = state.render_device;
    cells.gesture_bones = state.gesture_bones;
    cells.candidate_poses = state.candidate_poses;
    cells.gesture_morphs = state.gesture_morphs;
    cells.candidate_morphs = state.candidate_morphs;
    return cells;
}

}

std::string the_state_text(const TheState &state) {
    const session::SessionStateCells cells = the_cells_of(state.value);
    //   The surface names the caller and not this session: it is not one of the call's parameters, so it stays empty
    //   here and the seam that asked is the one that knows it.
    const session::SessionState answer{std::string(), cells};
    //   The save point is the one cell of the state answer the session's own serializer does not know about: it is this
    //   layer's cell, so the answer's text appends it here instead of a second copy of the cells living elsewhere.
    std::string text = session::session_state_text(answer);
    text.pop_back();
    return text + (text.size() > 1 ? "," : "") + json::quote("save_point") + ":" + json::quote(state.save_point.hex()) +
           "}";
}

std::string the_evidence_text(const TheEvidence &evidence) {
    std::string body = field("model", json::integer(static_cast<long long>(evidence.model)));
    body = joined(body, field("model_identity", json::quote(evidence.model_identity)));
    body = joined(body, field("bones", json::integer(static_cast<long long>(evidence.bones))));
    body = joined(body, field("product_ok", truth(evidence.product_ok)));
    body = joined(body, field("product_bytes", json::integer(static_cast<long long>(evidence.product_bytes))));
    body = joined(body, field("product_sha256", json::quote(evidence.product_sha256)));
    body = joined(body, field("bone_keys", json::integer(static_cast<long long>(evidence.bone_keys))));
    body = joined(body, field("morph_keys", json::integer(static_cast<long long>(evidence.morph_keys))));
    body = joined(body, field("camera_keys", json::integer(static_cast<long long>(evidence.camera_keys))));
    body = joined(body, field("problem", json::quote(evidence.problem)));
    return "{" + body + "}";
}

std::string the_digest_text(const TheDigest &digest) {
    std::string body = field("scope", json::quote(digest.scope));
    body = joined(body, field("value", json::quote(digest.value)));
    body = joined(body, field("frame", json::integer(digest.frame)));
    return "{" + body + "}";
}

std::string the_timeline_text(const TheTimeline &timeline) {
    std::string body = field("start_frame", json::integer(timeline.start_frame));
    body = joined(body, field("end_frame", json::integer(timeline.end_frame)));
    body = joined(body, field("fps", json::integer(timeline.fps)));
    body = joined(body, field("end_pinned", truth(timeline.end_pinned)));
    body = joined(body, field("pinned_end", json::integer(timeline.pinned_end)));
    body = joined(body, field("camera_keys", json::integer(static_cast<long long>(timeline.camera_keys))));
    body = joined(body, field("camera_end", json::integer(timeline.camera_end)));
    return "{" + body + "}";
}

std::string the_appearance_text(const TheAppearance &appearance) {
    std::string body = field("frame", json::integer(appearance.frame));
    body = joined(body, field("edit_identity", json::quote(appearance.edit_identity)));
    body = joined(body, field("view_key", json::quote(appearance.view_key)));
    body = joined(body, field("pose_sha256", json::quote(appearance.pose_sha256)));
    body = joined(body, field("physics_advanced", truth(appearance.physics_advanced)));
    return "{" + body + "}";
}

std::string the_export_progress_text(const TheExportProgress &progress) {
    std::string body = field("running", truth(progress.running()));
    body = joined(body, field("started", truth(progress.started)));
    body = joined(body, field("finished", truth(progress.finished)));
    body = joined(body, field("ok", truth(progress.ok)));
    body = joined(body, field("cancelled", truth(progress.cancelled)));
    body = joined(body, field("frames", json::integer(progress.frames)));
    body = joined(body, field("frame_first", json::integer(progress.frame_first)));
    body = joined(body, field("frame_last", json::integer(progress.frame_last)));
    body = joined(body, field("frame_total", json::integer(progress.frame_total)));
    body = joined(body, field("per_frame", truth(progress.per_frame)));
    body = joined(body, field("monotone", truth(progress.monotone)));
    body = joined(body, field("stages", json::integer(progress.stages)));
    body = joined(body, field("stage", json::quote(progress.stage)));
    body = joined(body, field("stage_step", json::integer(progress.stage_step)));
    body = joined(body, field("stage_steps", json::integer(progress.stage_steps)));
    body = joined(body, field("cancel_frame", json::integer(progress.cancel_frame)));
    body = joined(body, field("product", json::quote(progress.product_path)));
    body = joined(body, field("bytes", json::integer(progress.product_bytes)));
    body = joined(body, field("sha256", json::quote(progress.product_sha256)));
    body = joined(body, field("scratch", json::quote(progress.scratch)));
    body = joined(body, field("problem", json::quote(progress.problem)));
    return "{" + body + "}";
}

std::string the_export_progress_line(const TheExportProgress &progress) {
    if (!progress.started)
        return "no export has been started in this run";
    std::string text =
        std::string("the export ") + (progress.finished ? "has finished" : "is still running") + ": frames " +
        std::to_string(progress.frames) + " (" + std::to_string(progress.frame_first) + ".." +
        std::to_string(progress.frame_last) + " / " + std::to_string(progress.frame_total) +
        " frames; +1 per frame=" + (progress.per_frame ? "yes" : "no") +
        ", monotonically non-decreasing=" + (progress.monotone ? "yes" : "no") + "); stage events " +
        std::to_string(progress.stages) + " (last: " + (progress.stage.empty() ? std::string("-") : progress.stage) +
        " " + std::to_string(progress.stage_step) + "/" + std::to_string(progress.stage_steps) + "); verdict " +
        (progress.ok ? "ok" : (progress.cancelled ? "cancelled" : (progress.finished ? "failed" : "open")));
    if (!progress.product_sha256.empty()) {
        text += "; the product " + session::quote(progress.product_path) + " " +
                std::to_string(progress.product_bytes) + " bytes sha256=" + progress.product_sha256;
    } else {
        text += "; the product path " + session::quote(progress.product_path) + " holds no product of this run";
    }
    if (!progress.problem.empty())
        text += "; " + progress.problem;
    return text;
}

std::string the_render_device_text(const TheRenderDevice &device) {
    return "{" + field("device", json::quote(device.device)) + "}";
}

}
}
