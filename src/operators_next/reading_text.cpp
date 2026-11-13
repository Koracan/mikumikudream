#include "operators_next/reading_text.h"

#include "core/display_options.h"
#include "io/json_writer.h"
#include "io/text_spelling.h"
#include "session/app_state.h"
#include "session_next/session_state.h"

#include <cmath>

namespace mmdm {
namespace operators {

namespace {

std::string truth(bool value) { return value ? "true" : "false"; }

std::string field(const char *name, const std::string &written) { return json::quote(name) + ":" + written; }

std::string joined(const std::string &left, const std::string &right) {
    return left.empty() ? right : left + "," + right;
}

std::string vector_text(const double *values, std::size_t count) {
    std::string out = "[";
    for (std::size_t at = 0; at < count; at++)
        out += (at == 0 ? "" : ",") + json::number(values[at]);
    return out + "]";
}

std::string pose_cell(const PoseReading &pose) {
    const double translation[3] = {pose.tx, pose.ty, pose.tz};
    const double rotation[4] = {pose.rx, pose.ry, pose.rz, pose.rw};
    std::string body = field("ok", truth(pose.ok));
    body = joined(body, field("frame", json::integer(pose.frame)));
    body = joined(body, field("bone", json::integer(pose.bone)));
    body = joined(body, field("bone_name", json::quote(pose.bone_name)));
    body = joined(body, field("translation", vector_text(translation, 3)));
    body = joined(body, field("rotation", vector_text(rotation, 4)));
    body = joined(body, field("can_translate", truth(pose.can_translate)));
    body = joined(body, field("can_rotate", truth(pose.can_rotate)));
    body = joined(body, field("problem", json::quote(pose.problem)));
    return "{" + body + "}";
}

std::string morph_cell(const MorphWeightReading &morph) {
    std::string body = field("ok", truth(morph.ok));
    body = joined(body, field("selected", truth(morph.selected)));
    body = joined(body, field("index", json::integer(morph.index)));
    body = joined(body, field("morph", json::quote(morph.morph)));
    body = joined(body, field("frame", json::integer(morph.frame)));
    body = joined(body, field("weight", json::number(morph.weight)));
    body = joined(body, field("problem", json::quote(morph.problem)));
    return "{" + body + "}";
}

std::string framing_cell(const CameraFramingReading &camera) {
    const double look_at[3] = {camera.look_at.x, camera.look_at.y, camera.look_at.z};
    const double angle[3] = {camera.angle.x, camera.angle.y, camera.angle.z};
    std::string body = field("selected", truth(camera.selected));
    body = joined(body, field("frame", json::integer(camera.frame)));
    body = joined(body, field("source", json::quote(camera.source)));
    body = joined(body, field("look_at", vector_text(look_at, 3)));
    body = joined(body, field("angle", vector_text(angle, 3)));
    body = joined(body, field("distance", json::number(camera.distance)));
    body = joined(body, field("fov_degrees", json::number(camera.fov_degrees)));
    body = joined(body, field("perspective", truth(camera.perspective)));
    return "{" + body + "}";
}

std::string candidate_cell(const session::GizmoHitCandidate &candidate) {
    const double screen_a[2] = {candidate.screen_a.x, candidate.screen_a.y};
    const double screen_b[2] = {candidate.screen_b.x, candidate.screen_b.y};
    std::string body = field("handle", json::quote(candidate.name));
    body = joined(body, field("screen_a", vector_text(screen_a, 2)));
    body = joined(body, field("screen_b", vector_text(screen_b, 2)));
    body = joined(body, field("radius", json::number(candidate.radius)));
    body = joined(body, field("degenerate", truth(candidate.degenerate)));
    return "{" + body + "}";
}

std::string family_cell(const session::GizmoHandleGeometry &family) {
    std::string candidates;
    for (const session::GizmoHitCandidate &candidate : family.candidates)
        candidates = joined(candidates, candidate_cell(candidate));
    const double pivot_screen[2] = {family.pivot_screen.x, family.pivot_screen.y};
    std::string body = field("ok", truth(family.ok));
    body = joined(body, field("error", json::quote(family.error)));
    body = joined(body, field("mode", json::quote(session::gizmo_handle_mode_name(family.mode))));
    body = joined(body, field("width", json::integer(family.width)));
    body = joined(body, field("height", json::integer(family.height)));
    body = joined(body, field("pivot_screen", vector_text(pivot_screen, 2)));
    body = joined(body, field("degenerate_count", json::integer(family.degenerate_count)));
    body = joined(body, field("candidates", "[" + candidates + "]"));
    return "{" + body + "}";
}

//   One cell at a time, from the answer to the shape the one state serializer reads: the names of those cells and the
//   order they stand in are session_state_cells()' business, not this projection's.
std::string frames_json(const std::vector<FrameIndex> &frames) {
    std::string out = "[";
    for (std::size_t index = 0; index < frames.size(); ++index) {
        if (index != 0)
            out += ",";
        out += json::integer(frames[index]);
    }
    return out + "]";
}

std::string strings_json(const std::vector<std::string> &values) {
    std::string out = "[";
    for (std::size_t index = 0; index < values.size(); ++index) {
        if (index != 0)
            out += ",";
        out += json::quote(values[index]);
    }
    return out + "]";
}

//   The morph row's own cell: yes, no, or null for a row that is not a morph row.
std::string picture_json(session::MorphPicture picture) {
    switch (picture) {
    case session::MorphPicture::Changes:
        return "true";
    case session::MorphPicture::DoesNotChange:
        return "false";
    case session::MorphPicture::NotAMorph:
        break;
    }
    return "null";
}

std::string row_json(const session::Row &row) {
    std::string body = field("identity", json::quote(row.identity.text()));
    body = joined(body, field("kind", json::quote(session::row_kind_name(row.identity.kind))));
    body = joined(body, field("name", json::quote(row.name)));
    body = joined(body, field("kind_text", json::quote(row.kind_text)));
    body = joined(body, field("level", json::integer(row.level)));
    body = joined(body, field("parent", json::quote(row.parent)));
    body = joined(body, field("special", truth(row.special)));
    body = joined(body, field("changes_the_picture", picture_json(row.picture)));
    body = joined(body, field("key_frames", frames_json(row.key_frames)));
    return "{" + body + "}";
}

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

//   The end this document records is the end it stands on, so the answer carries that one cell and not a second
//   spelling of it. The session's own serializer still spells it, so the cell is cut out of the text here; the ticket
//   that takes that serializer's table over deletes this helper and the cell together.
//   The cut is checked and never assumed: a text that is not one object, or one the cell cannot be taken whole out of,
//   comes back as it came. The instrument's checks (one object, no such cell, and the save point there) are what go
//   red then; an assertion is not, because this build is Release with NDEBUG and it would vanish into the same
//   silence this helper exists to avoid.
std::string without_the_load_end_cell(std::string text) {
    if (text.size() < 2 || text.front() != '{' || text.back() != '}')
        return text;
    const std::string key = std::string(",") + json::quote("load_end") + ":";
    const std::size_t at = text.find(key);
    if (at == std::string::npos)
        return text;
    const std::size_t end = text.find_first_of(",}", at + key.size());
    if (end == std::string::npos)
        return text;
    std::string cut = text;
    cut.erase(at, end - at);
    return cut.find("load_end") == std::string::npos ? cut : text;
}

}

std::string the_state_text(const StateReading &state) {
    const session::SessionStateCells cells = the_cells_of(state.value);
    //   The surface names the caller and not this session: it is not one of the call's parameters, so it stays empty
    //   here and the seam that asked is the one that knows it.
    const session::SessionState answer{std::string(), cells};
    //   The save point is the one cell of the state answer the session's own serializer does not know about: it is this
    //   layer's cell, so the answer's text appends it here instead of a second copy of the cells living elsewhere.
    std::string text = without_the_load_end_cell(session::session_state_text(answer));
    if (text.size() < 2 || text.front() != '{' || text.back() != '}')
        return text;
    text.pop_back();
    return text + (text.size() > 1 ? "," : "") + json::quote("save_point") + ":" + json::quote(state.save_point.hex()) +
           "}";
}

std::string the_rows_text(const session::RowModel &rows) {
    std::string body = field("schema", json::quote(session::kRowModelSchema));
    body = joined(body, field("has_model", truth(rows.has_model)));
    body = joined(body, field("roots", strings_json(rows.roots)));
    std::string written;
    for (const session::Row &row : rows.rows)
        written = joined(written, row_json(row));
    body = joined(body, field("rows", "[" + written + "]"));
    body = joined(body, field("rows_total", json::integer(static_cast<long long>(rows.rows.size()))));
    body = joined(body, field("groups", json::integer(static_cast<long long>(rows.groups))));
    body = joined(body, field("bone_rows", json::integer(static_cast<long long>(rows.bone_rows))));
    body = joined(body, field("morph_rows", json::integer(static_cast<long long>(rows.morph_rows))));
    body = joined(body, field("camera_rows", json::integer(static_cast<long long>(rows.camera_rows))));
    body = joined(body, field("ik_rows", json::integer(static_cast<long long>(rows.ik_rows))));
    body = joined(body, field("controller_rows", json::integer(static_cast<long long>(rows.controller_rows))));
    body = joined(body, field("ungrouped_bones", json::integer(static_cast<long long>(rows.ungrouped_bones))));
    body =
        joined(body, field("duplicate_bone_items", json::integer(static_cast<long long>(rows.duplicate_bone_items))));
    body = joined(body, field("morph_items_under_display_frames",
                              json::integer(static_cast<long long>(rows.morph_items_under_display_frames))));
    return "{" + body + "}";
}

std::string the_evidence_text(const EvidenceReading &evidence) {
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

std::string the_digest_text(const DigestReading &digest) {
    std::string body = field("scope", json::quote(digest.scope));
    body = joined(body, field("value", json::quote(digest.value)));
    body = joined(body, field("frame", json::integer(digest.frame)));
    return "{" + body + "}";
}

std::string the_timeline_text(const TimelineReading &timeline) {
    std::string body = field("start_frame", json::integer(timeline.start_frame));
    body = joined(body, field("end_frame", json::integer(timeline.end_frame)));
    body = joined(body, field("fps", json::integer(timeline.fps)));
    body = joined(body, field("end_pinned", truth(timeline.end_pinned)));
    body = joined(body, field("pinned_end", json::integer(timeline.pinned_end)));
    body = joined(body, field("camera_keys", json::integer(static_cast<long long>(timeline.camera_keys))));
    body = joined(body, field("camera_end", json::integer(timeline.camera_end)));
    return "{" + body + "}";
}

std::string the_appearance_text(const AppearanceReading &appearance) {
    std::string body = field("frame", json::integer(appearance.frame));
    body = joined(body, field("edit_identity", json::quote(appearance.edit_identity)));
    body = joined(body, field("view_key", json::quote(appearance.view_key)));
    body = joined(body, field("pose_sha256", json::quote(appearance.pose_sha256)));
    body = joined(body, field("physics_advanced", truth(appearance.physics_advanced)));
    return "{" + body + "}";
}

std::string the_properties_text(const PropertiesReading &properties) {
    std::string body = field("pose", pose_cell(properties.pose));
    body = joined(body, field("computed_pose", pose_cell(properties.computed)));
    body = joined(body, field("morph", morph_cell(properties.morph)));
    body = joined(body, field("camera", framing_cell(properties.camera)));
    return "{" + body + "}";
}

namespace {

const float *the_colour_of_a_handle(session::GizmoHandle handle) {
    switch (handle) {
    case session::GizmoHandle::TranslateX:
    case session::GizmoHandle::RotateX:
        return cpu_render::kAxisXColour;
    case session::GizmoHandle::TranslateY:
    case session::GizmoHandle::RotateY:
        return cpu_render::kAxisYColour;
    case session::GizmoHandle::TranslateZ:
    case session::GizmoHandle::RotateZ:
        return cpu_render::kAxisZColour;
    case session::GizmoHandle::TranslateYZ:
    case session::GizmoHandle::TranslateZX:
    case session::GizmoHandle::TranslateXY:
    case session::GizmoHandle::RotateView:
        break;
    }
    return cpu_render::kHandleViewColour;
}

HandleWire a_wire_between(float from_x, float from_y, float to_x, float to_y, const float *colour) {
    HandleWire wire;
    wire.from = vec3(from_x, from_y, 0.0f);
    wire.to = vec3(to_x, to_y, 0.0f);
    wire.colour[0] = colour[0];
    wire.colour[1] = colour[1];
    wire.colour[2] = colour[2];
    return wire;
}

void append_the_family(const session::GizmoHandleGeometry &family, bool it_turns, std::vector<HandleWire> *wires) {
    if (!family.ok)
        return;
    for (const session::GizmoHitCandidate &candidate : family.candidates) {
        if (candidate.degenerate)
            continue;
        const float *colour = the_colour_of_a_handle(candidate.handle);
        if (candidate.radius > 0.0f) {
            constexpr int kRingSegments = 48;
            constexpr float kTurn = 2.0f * kPi;
            float previous_x = candidate.screen_a.x + candidate.radius;
            float previous_y = candidate.screen_a.y;
            for (int at = 1; at <= kRingSegments; at++) {
                const float angle = kTurn * static_cast<float>(at) / static_cast<float>(kRingSegments);
                const float x = candidate.screen_a.x + candidate.radius * std::cos(angle);
                const float y = candidate.screen_a.y + candidate.radius * std::sin(angle);
                wires->push_back(a_wire_between(previous_x, previous_y, x, y, colour));
                previous_x = x;
                previous_y = y;
            }
            continue;
        }
        wires->push_back(a_wire_between(candidate.screen_a.x, candidate.screen_a.y, candidate.screen_b.x,
                                        candidate.screen_b.y, colour));
        if (it_turns)
            continue;
        const float tip_x = candidate.screen_b.x;
        const float tip_y = candidate.screen_b.y;
        const float reach = cpu_render::kHandleTipPixels;
        wires->push_back(a_wire_between(tip_x - reach, tip_y - reach, tip_x + reach, tip_y - reach, colour));
        wires->push_back(a_wire_between(tip_x + reach, tip_y - reach, tip_x + reach, tip_y + reach, colour));
        wires->push_back(a_wire_between(tip_x + reach, tip_y + reach, tip_x - reach, tip_y + reach, colour));
        wires->push_back(a_wire_between(tip_x - reach, tip_y + reach, tip_x - reach, tip_y - reach, colour));
    }
}

}

std::vector<HandleWire> the_handle_wires(const HandlesReading &handles) {
    std::vector<HandleWire> wires;
    append_the_family(handles.translate, false, &wires);
    append_the_family(handles.rotate, true, &wires);
    return wires;
}

std::string the_handles_text(const HandlesReading &handles) {
    const session::GizmoHandleFamilyReading &reading = handles.reading;
    const ViewCameraReading &view = handles.view;
    const CameraGizmoReading &camera = handles.camera;
    const double pivot[3] = {view.pivot.x, view.pivot.y, view.pivot.z};
    const double pixel[2] = {camera.pixel.x, camera.pixel.y};
    std::string body = field("selected", json::integer(reading.selected));
    body = joined(body, field("can_translate", json::integer(reading.can_translate)));
    body = joined(body, field("can_rotate", json::integer(reading.can_rotate)));
    body = joined(body, field("families_drawn", json::integer(reading.families_drawn)));
    body = joined(body, field("translate_drawn", truth(reading.translate_drawn)));
    body = joined(body, field("rotate_drawn", truth(reading.rotate_drawn)));
    body = joined(body, field("translate", family_cell(handles.translate)));
    body = joined(body, field("rotate", family_cell(handles.rotate)));
    body = joined(body, field("editor_camera", truth(view.editor_camera)));
    body = joined(body, field("view_attached", truth(view.view_attached)));
    body = joined(body, field("view_frame", json::integer(view.frame)));
    body = joined(body, field("camera_source", json::quote(view.camera_source)));
    body = joined(body, field("scene_camera_source", json::quote(view.scene_camera_source)));
    body = joined(body, field("pivot", vector_text(pivot, 3)));
    body = joined(body, field("yaw", json::number(view.yaw)));
    body = joined(body, field("pitch", json::number(view.pitch)));
    body = joined(body, field("distance", json::number(view.distance)));
    body = joined(body, field("assembly_camera_sha256", json::quote(view.assembly_camera_sha256)));
    body = joined(body, field("picking_camera_sha256", json::quote(view.picking_camera_sha256)));
    body = joined(body, field("view_scene_camera_sha256", json::quote(view.scene_camera_sha256)));
    body = joined(body, field("cameras_matched", truth(view.cameras_matched)));
    body = joined(body, field("camera_gizmo_selected", truth(camera.selected)));
    body = joined(body, field("camera_gizmo_drawn", truth(camera.drawn)));
    body = joined(body, field("camera_gizmo_frame", json::integer(camera.frame)));
    body = joined(body, field("camera_gizmo_ok", truth(camera.ok)));
    body = joined(body, field("camera_gizmo_problem", json::quote(camera.problem)));
    body = joined(body, field("dragging", truth(handles.dragging)));
    body = joined(body, field("camera_gizmo_pixel", vector_text(pixel, 2)));
    body = joined(body, field("camera_gizmo_radius", json::number(camera.radius)));
    body = joined(body, field("edit_digest", json::quote(handles.edit_digest)));
    return "{" + body + "}";
}

std::string the_controller_value_text(const ControllerValueReading &value) {
    const double at[3] = {value.value.x, value.value.y, value.value.z};
    const double rotation[4] = {value.rotation.x, value.rotation.y, value.rotation.z, value.rotation.w};
    const double rest[3] = {value.rest.x, value.rest.y, value.rest.z};
    std::string body = field("has_model", truth(value.has_model));
    body = joined(body, field("model", json::integer(static_cast<long long>(value.model))));
    body = joined(body, field("model_identity", json::quote(value.model_identity)));
    body = joined(body, field("kind", json::quote(value.kind)));
    body = joined(body, field("name", json::quote(value.name)));
    body = joined(body, field("frame", json::integer(value.frame)));
    body = joined(body, field("key", truth(value.key)));
    body = joined(body, field("value", vector_text(at, 3)));
    body = joined(body, field("rotation", vector_text(rotation, 4)));
    body = joined(body, field("parent", json::quote(value.parent)));
    body = joined(body, field("rest", vector_text(rest, 3)));
    body = joined(body, field("shadowed", truth(value.shadowed)));
    body = joined(body, field("motion_empty", truth(value.motion_empty)));
    return "{" + body + "}";
}

std::string the_ik_graph_text(const IkGraphReading &graph) {
    std::string body = field("has_model", truth(graph.has_model));
    body = joined(body, field("model", json::integer(static_cast<long long>(graph.model))));
    body = joined(body, field("model_identity", json::quote(graph.model_identity)));
    body = joined(body, field("model_name", json::quote(graph.model_name)));
    body = joined(body, field("model_reference", json::quote(graph.model_reference)));
    body = joined(body, field("has_graph", truth(graph.has_graph)));
    body = joined(body, field("constraints", json::integer(static_cast<long long>(graph.constraints))));
    body = joined(body, field("derived", json::integer(static_cast<long long>(graph.derived))));
    body = joined(body, field("generated", json::integer(static_cast<long long>(graph.generated))));
    body = joined(body, field("driven_frames", json::integer(static_cast<long long>(graph.driven_frames))));
    body = joined(body, field("source", json::quote(graph.source)));
    body = joined(body, field("sha256", json::quote(graph.sha256)));
    body = joined(body, field("matches_model", truth(graph.matches_model)));
    body = joined(body, field("mismatch", json::quote(graph.mismatch)));
    return "{" + body + "}";
}

std::string the_model_usage_text(const ModelUsageReading &usage) {
    std::string body = field("model_usage_rows", json::quote(usage.rows));
    body = joined(body, field("columns", json::quote(usage.columns)));
    body = joined(body, field("runtime_builds", json::integer(usage.runtime_builds)));
    body = joined(body, field("sampler_builds", json::integer(usage.sampler_builds)));
    body = joined(body, field("skins", json::integer(usage.skins)));
    body = joined(body, field("world_matrix_updates", json::integer(usage.world_matrix_updates)));
    body = joined(body,
                  field("after_physics_world_matrix_updates", json::integer(usage.after_physics_world_matrix_updates)));
    return "{" + body + "}";
}

std::string the_bones_text(const BonesReading &bones) {
    std::string body = field("ok", truth(bones.ok));
    body = joined(body, field("frame", json::integer(bones.frame)));
    body = joined(body, field("bones", json::integer(static_cast<long long>(bones.bones))));
    body = joined(body, field("bytes", json::integer(static_cast<long long>(bones.bytes))));
    body = joined(body, field("sha256", json::quote(bones.sha256)));
    body = joined(body, field("path", json::quote(bones.path)));
    body = joined(body, field("problem", json::quote(bones.problem)));
    return "{" + body + "}";
}

std::string the_export_progress_text(const ExportProgress &progress) {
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

std::string the_export_progress_line(const ExportProgress &progress) {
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
        text += "; the product " + io::quote(progress.product_path) + " " + std::to_string(progress.product_bytes) +
                " bytes sha256=" + progress.product_sha256;
    } else {
        text += "; the product path " + io::quote(progress.product_path) + " holds no product of this run";
    }
    if (!progress.problem.empty())
        text += "; " + progress.problem;
    return text;
}

std::string the_render_device_text(const RenderDeviceChoice &device) {
    return "{" + field("device", json::quote(device.device)) + "}";
}

}
}
