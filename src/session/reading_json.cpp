#include "session/reading_json.h"

#include "io/json_writer.h"
#include "session/app_session.h"
#include "session/gizmo.h"

#include <string>
#include <utility>

namespace mmdm {
namespace session {
namespace {

std::string truth(bool value) { return value ? "true" : "false"; }

std::string field(const char *name, const std::string &written) { return json::quote(name) + ":" + written; }

std::string joined(const std::string &left, const std::string &right) {
    return left.empty() ? right : left + "," + right;
}

std::string pose_json(const AppPose &pose) {
    std::string components;
    for (const std::pair<std::string, double> &one : pose.components()) {
        std::string cell = json::quote("name") + ":" + json::quote(one.first);
        cell = joined(cell, field("value", json::number(one.second)));
        components = joined(components, "{" + cell + "}");
    }
    std::string body = field("ok", truth(pose.ok));
    body = joined(body, field("frame", json::integer(pose.frame)));
    body = joined(body, field("bone", json::integer(pose.bone)));
    body = joined(body, field("bone_name", json::quote(pose.bone_name)));
    body = joined(body, field("translation", "[" + json::number(pose.tx) + "," + json::number(pose.ty) + "," +
                                                 json::number(pose.tz) + "]"));
    body = joined(body, field("rotation", "[" + json::number(pose.rx) + "," + json::number(pose.ry) + "," +
                                              json::number(pose.rz) + "," + json::number(pose.rw) + "]"));
    body = joined(body, field("can_translate", truth(pose.can_translate)));
    body = joined(body, field("can_rotate", truth(pose.can_rotate)));
    body = joined(body, field("components", "[" + components + "]"));
    body = joined(body, field("problem", json::quote(pose.problem)));
    return "{" + body + "}";
}

std::string morph_json(const AppMorphWeight &morph) {
    std::string body = field("ok", truth(morph.ok));
    body = joined(body, field("selected", truth(morph.selected)));
    body = joined(body, field("index", json::integer(morph.index)));
    body = joined(body, field("morph", json::quote(morph.morph)));
    body = joined(body, field("frame", json::integer(morph.frame)));
    body = joined(body, field("weight", json::number(morph.weight)));
    body = joined(body, field("problem", json::quote(morph.problem)));
    return "{" + body + "}";
}

std::string camera_json(const AppCameraFraming &camera) {
    std::string body = field("selected", truth(camera.selected));
    body = joined(body, field("frame", json::integer(camera.frame)));
    body = joined(body, field("source", json::quote(camera.source)));
    body = joined(body, field("look_at", "[" + json::number(camera.look_at.x) + "," + json::number(camera.look_at.y) +
                                             "," + json::number(camera.look_at.z) + "]"));
    body = joined(body, field("angle", "[" + json::number(camera.angle.x) + "," + json::number(camera.angle.y) + "," +
                                           json::number(camera.angle.z) + "]"));
    body = joined(body, field("distance", json::number(camera.distance)));
    body = joined(body, field("fov_degrees", json::number(camera.fov_degrees)));
    body = joined(body, field("perspective", truth(camera.perspective)));
    return "{" + body + "}";
}

std::string candidate_json(const GizmoHitCandidate &candidate) {
    std::string body = field("handle", json::quote(candidate.name));
    body = joined(body, field("screen_a", "[" + json::number(candidate.screen_a.x) + "," +
                                              json::number(candidate.screen_a.y) + "]"));
    body = joined(body, field("screen_b", "[" + json::number(candidate.screen_b.x) + "," +
                                              json::number(candidate.screen_b.y) + "]"));
    body = joined(body, field("radius", json::number(candidate.radius)));
    body = joined(body, field("degenerate", truth(candidate.degenerate)));
    return "{" + body + "}";
}

std::string family_json(const GizmoHandleGeometry &family) {
    std::string candidates;
    for (const GizmoHitCandidate &candidate : family.candidates)
        candidates = joined(candidates, candidate_json(candidate));
    std::string body = field("ok", truth(family.ok));
    body = joined(body, field("error", json::quote(family.error)));
    body = joined(body, field("mode", json::quote(gizmo_handle_mode_name(family.mode))));
    body = joined(body, field("width", json::integer(family.width)));
    body = joined(body, field("height", json::integer(family.height)));
    body = joined(body, field("pivot_screen", "[" + json::number(family.pivot_screen.x) + "," +
                                                  json::number(family.pivot_screen.y) + "]"));
    body = joined(body, field("degenerate_count", json::integer(family.degenerate_count)));
    body = joined(body, field("candidates", "[" + candidates + "]"));
    return "{" + body + "}";
}

}

std::string timeline_json(const std::string &surface, const AppTimeline &timeline) {
    std::string body = field("surface", json::quote(surface));
    body = joined(body, field("generation", json::integer(timeline.generation)));
    body = joined(body, field("end_frame", json::integer(timeline.end_frame)));
    return "{" + body + "}";
}

std::string properties_json(const std::string &surface, const AppProperties &properties) {
    std::string body = field("surface", json::quote(surface));
    body = joined(body, field("pose", pose_json(properties.pose)));
    body = joined(body, field("computed_pose", pose_json(properties.computed)));
    body = joined(body, field("morph", morph_json(properties.morph)));
    body = joined(body, field("camera", camera_json(properties.camera)));
    return "{" + body + "}";
}

std::string status_json(const std::string &surface, const AppStatus &status) {
    std::string body = field("surface", json::quote(surface));
    body = joined(body, field("status", json::quote(status.status)));
    body = joined(body, field("message", json::quote(status.message)));
    return "{" + body + "}";
}

std::string handles_json(const std::string &surface, const AppGizmoReading &answer) {
    const GizmoHandleDrawing &handles = answer.handles;
    const GizmoHandleFamilyReading &reading = handles.reading;
    const AppViewCamera &view = answer.view;
    const AppCameraGizmo &camera = answer.camera;
    std::string body = field("surface", json::quote(surface));
    body = joined(body, field("selected", json::integer(reading.selected)));
    body = joined(body, field("can_translate", json::integer(reading.can_translate)));
    body = joined(body, field("can_rotate", json::integer(reading.can_rotate)));
    body = joined(body, field("families_drawn", json::integer(reading.families_drawn)));
    body = joined(body, field("translate_drawn", truth(reading.translate_drawn)));
    body = joined(body, field("rotate_drawn", truth(reading.rotate_drawn)));
    body = joined(body, field("translate", family_json(handles.translate)));
    body = joined(body, field("rotate", family_json(handles.rotate)));
    body = joined(body, field("editor_camera", truth(view.editor_camera)));
    body = joined(body, field("view_attached", truth(view.view_attached)));
    body = joined(body, field("view_frame", json::integer(view.frame)));
    body = joined(body, field("camera_source", json::quote(view.camera_source)));
    body = joined(body, field("scene_camera_source", json::quote(view.scene_camera_source)));
    body = joined(body, field("pivot", "[" + json::number(view.pivot.x) + "," + json::number(view.pivot.y) + "," +
                                           json::number(view.pivot.z) + "]"));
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
    body = joined(body, field("dragging", truth(answer.dragging)));
    body = joined(body, field("camera_gizmo_pixel",
                              "[" + json::number(camera.pixel.x) + "," + json::number(camera.pixel.y) + "]"));
    body = joined(body, field("camera_gizmo_radius", json::number(camera.radius)));
    body = joined(body, field("edit_digest", json::quote(answer.edit_digest)));
    return "{" + body + "}";
}

std::string export_progress_json(const std::string &surface, const AppExportProgressReport &progress) {
    std::string body = field("surface", json::quote(surface));
    body = joined(body, field("running", truth(progress.running())));
    body = joined(body, field("started", truth(progress.started)));
    body = joined(body, field("finished", truth(progress.finished)));
    body = joined(body, field("ok", truth(progress.ok)));
    body = joined(body, field("cancelled", truth(progress.cancelled)));
    body = joined(body, field("frames", json::integer(progress.frame_events)));
    body = joined(body, field("frame_first", json::integer(progress.frame_first)));
    body = joined(body, field("frame_last", json::integer(progress.frame_done)));
    body = joined(body, field("frame_total", json::integer(progress.frame_total)));
    body = joined(body, field("per_frame", truth(progress.frame_per_frame)));
    body = joined(body, field("monotone", truth(progress.frame_monotone)));
    body = joined(body, field("stages", json::integer(progress.stage_events)));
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

}
}
