#include "session/gizmo_session.h"

#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "eval/motion_sampler.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "session/viewport_scene.h"
#include "io/json_writer.h"
#include "operators/registry.h"

#include <cmath>
#include <cstdlib>
#include <cstring>

#include "session/gizmo_session_internal.h"

namespace mmdm {
namespace gui {

using namespace mmdm::gui::gizmo_session_detail;

namespace {
//  一族画出来的那几根：退化掉的那几根没有屏幕几何，画不出来。
int drawn_handle_count(const GizmoHandleGeometry &geometry) {
    if (!geometry.ok)
        return 0;
    int drawn = 0;
    for (const GizmoHitCandidate &candidate : geometry.candidates)
        drawn += candidate.degenerate ? 0 : 1;
    return drawn;
}

void fill_probe_product_evidence(GizmoOpResult &result, const TimelineSession &session, std::size_t model) {
    if (result.edit.ok && result.edit.wrote_edit) {
        fill_product_evidence(result.edit, session, model);
    }
    if (result.undo_attempted && result.undo_ok) {
        EditOutcome restored;
        fill_product_evidence(restored, session, model);
        result.undo_product_bytes = restored.product_bytes;
        result.undo_product_sha256 = restored.product_sha256;
    }
}
}

GizmoRun run_gizmo_session(const GizmoSessionRequest &request, const SessionFiles &files) {
    GizmoRun run;
    run.frame = request.frame;
    run.start_frame = request.start_frame;
    run.width = request.width;
    run.height = request.height;
    run.aspect = (request.width > 0 && request.height > 0)
                     ? static_cast<float>(request.width) / static_cast<float>(request.height)
                     : 1.6f;
    run.profile = request.profile;

    TimelineSession timeline;
    GizmoSession session;
    std::string error;
    if (!open_own_gizmo_session(timeline, session, request, files, &error)) {
        run.error = error;
        run.log = session.log();
        return run;
    }
    //   这一跑读的是哪两个文件：两份来源都从装进来的那一份实例上读，命令行的参数不再是它。
    const Scene &loaded = timeline.scene();
    const std::size_t standing = session.model_index();
    if (standing < loaded.models.size()) {
        run.model_path = loaded.models[standing].source_path;
        run.motion_path = loaded.models[standing].motion_source;
        run.model_name = loaded.models[standing].name;
    }
    run.end_frame = session.meta().end_frame;
    run.profile = session.meta().profile;
    run.preview = session.meta().preview;
    run.world_start = session.meta().world_start;
    run.camera = session.camera();
    run.camera_source = session.camera_source();
    run.camera_from_track = session.camera_from_track();
    run.camera_matrices = camera_view_projection(run.camera, run.aspect);
    run.camera_matrix_sha256 = session_camera_matrix_sha256(run.camera, run.aspect);

    std::string named_digest_problem;
    bool named_before = named_edit_data_digest(timeline, &run.edit_before_sha256, &named_digest_problem);
    std::string naming_error;
    if (!named_before) {
        naming_error =
            "the edit-data digest this probe names before its first op cannot be computed: " + named_digest_problem;
    }
    run.upload_before = session.upload_evidence(request.frame, request.width, request.height);
    if (run.upload_before.attempted && !run.upload_before.ok && run.violation.empty()) {
        run.violation =
            "cannot assemble the bytes-to-upload (the closed loop is built on it):" + run.upload_before.error;
    }
    std::string first_error;
    const auto note_naming_failure = [&](const std::string &text) {
        if (run.violation.empty())
            run.violation = text;
        if (first_error.empty())
            first_error = text;
    };
    if (!naming_error.empty())
        note_naming_failure(naming_error);
    std::string named_value = run.edit_before_sha256;
    const auto name_the_digest_after = [&](GizmoOpResult &result) {
        std::string now;
        std::string why;
        if (!named_edit_data_digest(timeline, &now, &why)) {
            note_naming_failure("the edit-data digest this probe names after op " + std::to_string(result.index) +
                                " cannot be computed: " + why);
            return;
        }
        if (result.edit.attempted) {
            result.edit.before_sha256 = named_value;
            result.edit.after_sha256 = now;
        }
        if (result.undo_attempted) {
            result.undo_digest_before = named_value;
            result.undo_digest_after = now;
        }
        named_value = now;
    };
    for (std::size_t i = 0; i < request.ops.size(); i++) {
        GizmoOpResult result = session.run_op(request.ops[i], static_cast<int>(i));
        name_the_digest_after(result);
        fill_probe_product_evidence(result, timeline, session.model_index());
        if (!result.ok && first_error.empty())
            first_error = result.error;
        if (result.upload_after.attempted && !result.upload_after.ok && run.violation.empty()) {
            run.violation = "after the edit the bytes-to-upload cannot be assembled:" + result.upload_after.error;
        }
        if (result.upload_before.attempted && !result.upload_before.ok && run.violation.empty()) {
            run.violation = "before the edit the bytes-to-upload cannot be assembled:" + result.upload_before.error;
        }
        if (result.edit.bypassed && run.violation.empty())
            run.violation = result.edit.problem;
        if (result.takeover.bypassed && run.violation.empty())
            run.violation = result.takeover.problem;
        if (!result.handle_hit.violation.empty() && run.violation.empty()) {
            run.violation = result.handle_hit.violation;
        }
        if (!result.stale_max_frame_after.empty() && run.violation.empty()) {
            run.violation = "after the edit max_frame is still stale (the session did not recompute it correctly):" +
                            result.stale_max_frame_after;
        }
        if (!result.edit.product_error.empty() && run.violation.empty()) {
            run.violation = result.edit.product_error;
        }
        run.results.push_back(result);
        session.drain_timeline_log();
    }
    run.max_frame = session.motion_end();
    run.timeline_end = static_cast<int>(session.timeline_end());
    {
        const GizmoHandleDrawing drawing = session.drawn_handles();
        run.handles = drawing.reading;
        run.handles_translate = drawn_handle_count(drawing.translate);
        run.handles_rotate = drawn_handle_count(drawing.rotate);
    }
    const int last_frame = session.display_frame() >= 0 ? session.display_frame() : request.frame;
    run.upload_after = session.upload_evidence(last_frame, request.width, request.height);
    run.upload_changed = (run.upload_before.ok && run.upload_after.ok && !run.upload_before.digest.empty() &&
                          run.upload_before.digest != run.upload_after.digest);
    if (run.upload_after.attempted && !run.upload_after.ok && run.violation.empty()) {
        run.violation = "after the run the bytes-to-upload cannot be assembled:" + run.upload_after.error;
    }
    std::string after_digest_problem;
    const bool named_after = named_edit_data_digest(timeline, &run.edit_after_sha256, &after_digest_problem);
    if (!named_after) {
        note_naming_failure("the edit-data digest this probe names after its last op cannot be computed: " +
                            after_digest_problem);
    }
    run.edit_unchanged = (named_before && named_after && run.edit_before_sha256 == run.edit_after_sha256);
    run.edit_graph = session.meta().edit_graph;
    run.ik_graph_constraints = session.ik_graph_constraints();
    run.ik_graph_driven_frames = session.ik_graph_driven_frames();
    run.ik_graph_text_sha256 = session.ik_graph_sha256();
    run.ik_graph_text = session.ik_graph_text();
    run.ik_graph_text_bytes = run.ik_graph_text.size();
    run.undo_depth = session.undo_stack().depth();
    run.undo_cursor = session.undo_stack().cursor();
    run.undo_top = session.undo_stack().top_serialized();
    run.undo_record_calls = session.undo_stack().record_calls();
    run.undo_dangling_deltas = session.undo_stack().dangling_deltas();
    run.undo_dangling_problem = session.undo_stack().dangling_problem();
    run.undo_nested_problem = session.undo_stack().nested_problem();
    if (!run.undo_dangling_problem.empty() && run.violation.empty())
        run.violation = run.undo_dangling_problem;
    if (!run.undo_nested_problem.empty() && run.violation.empty())
        run.violation = run.undo_nested_problem;
    run.log = session.log();
    run.ok = true;
    if (!first_error.empty()) {
        run.error = first_error;
        run.ok = false;
    }
    return run;
}

GizmoUploadEvidence upload_evidence_of(const ViewportScene &scene) {
    GizmoUploadEvidence evidence;
    evidence.attempted = true;
    evidence.ok = scene.ok;
    evidence.error = scene.error;
    evidence.frame = scene.frame;
    evidence.instances = scene.instances.size();
    evidence.digest = viewport_scene_digest(scene);
    evidence.vertex_bytes = scene.vertex_bytes;
    evidence.index_bytes = scene.index_bytes;
    evidence.bone_matrix_sha256 = scene.bone_matrix_sha256;
    evidence.bone_matrix_rows = scene.bone_matrix_rows;
    evidence.morph_weight_bytes = scene.morph_weight_bytes;
    evidence.camera_matrix_sha256 = scene.camera_matrix_sha256;
    if (!scene.instances.empty()) {
        const ViewportInstanceData &first = scene.instances.front();
        evidence.instance0_vertex_sha256 = viewport_instance_vertex_sha256(first);
        evidence.instance0_index_sha256 = viewport_instance_index_sha256(first);
        evidence.instance0_vertex_count = first.vertex_count;
        evidence.instance0_index_count = first.still.indices.size();
        evidence.instance0_transform = instance_transform_text(first.transform);
    }
    return evidence;
}

std::string gizmo_run_json(const GizmoRun &run) {
    std::string out = "{";
    out += "\"schema\":\"" + std::string(kGizmoSchema) + "\"";
    out += ",\"model\":" + json::quote(run.model_path);
    out += ",\"motion\":" + json::quote(run.motion_path);
    out += ",\"model_name\":" + json::quote(run.model_name);
    out += ",\"frame\":" + json::integer(run.frame);
    out += ",\"start\":" + json::integer(run.start_frame);
    out += ",\"end\":" + json::integer(run.end_frame);
    out += ",\"profile\":" + json::quote(run.profile);
    out += ",\"preview\":" + json::quote(run.preview);
    out += ",\"world_start\":" + json::quote(run.world_start);
    out += ",\"viewport\":{\"width\":" + json::integer(run.width) + ",\"height\":" + json::integer(run.height) +
           ",\"aspect\":" + json::number(run.aspect) + "}";
    out += ",\"camera_source\":" + json::quote(run.camera_source);
    out += ",\"camera_from_track\":" + std::string(run.camera_from_track ? "true" : "false");
    out += ",\"camera_matrix_sha256\":" + json::quote(run.camera_matrix_sha256);
    out += ",\"camera\":{\"frame\":" + json::integer(run.camera.frame);
    out += ",\"look_at\":[" + json::number(run.camera.look_at.x) + "," + json::number(run.camera.look_at.y) + "," +
           json::number(run.camera.look_at.z) + "]";
    out += ",\"angle\":[" + json::number(run.camera.angle.x) + "," + json::number(run.camera.angle.y) + "," +
           json::number(run.camera.angle.z) + "]";
    out += ",\"distance\":" + json::number(run.camera.distance);
    out += ",\"fov_degrees\":" + json::number(run.camera.fov_degrees);
    out += ",\"perspective\":" + std::string(run.camera.perspective ? "true" : "false");
    out += ",\"eye\":[" + json::number(run.camera.eye.x) + "," + json::number(run.camera.eye.y) + "," +
           json::number(run.camera.eye.z) + "]";
    out += ",\"view\":[" + matrix_json(run.camera_matrices.view) + "]";
    out += ",\"projection\":[" + matrix_json(run.camera_matrices.projection) + "]}";
    out += ",\"write_back_operator\":" + json::quote(kEditOperatorName);
    out += ",\"edit_before_sha256\":" + json::quote(run.edit_before_sha256);
    out += ",\"edit_after_sha256\":" + json::quote(run.edit_after_sha256);
    out += ",\"edit_unchanged\":" + std::string(run.edit_unchanged ? "true" : "false");
    out += ",\"max_frame\":" + json::integer(run.max_frame);
    out += ",\"timeline_end\":" + json::integer(run.timeline_end);
    out += ",\"upload_before\":" + upload_evidence_json(run.upload_before);
    out += ",\"upload_after\":" + upload_evidence_json(run.upload_after);
    out += ",\"upload_changed\":" + std::string(run.upload_changed ? "true" : "false");
    out += ",\"handles\":{\"selected\":" + json::integer(run.handles.selected) +
           ",\"can_translate\":" + json::integer(run.handles.can_translate) +
           ",\"can_rotate\":" + json::integer(run.handles.can_rotate) +
           ",\"families_drawn\":" + json::integer(run.handles.families_drawn) +
           ",\"translate_drawn\":" + std::string(run.handles.translate_drawn ? "true" : "false") +
           ",\"rotate_drawn\":" + std::string(run.handles.rotate_drawn ? "true" : "false") +
           ",\"translate_count\":" + json::integer(run.handles_translate) +
           ",\"rotate_count\":" + json::integer(run.handles_rotate) + "}";
    out += ",\"results\":[";
    for (std::size_t i = 0; i < run.results.size(); i++) {
        const GizmoOpResult &result = run.results[i];
        if (i != 0)
            out += ",";
        out += "{\"index\":" + json::integer(result.index);
        out += ",\"kind\":" + json::quote(result.kind);
        out += ",\"frame\":" + json::integer(result.frame);
        out += ",\"ray\":{\"origin\":[" + json::number(result.ray.origin.x) + "," + json::number(result.ray.origin.y) +
               "," + json::number(result.ray.origin.z) + "],\"direction\":[" + json::number(result.ray.direction.x) +
               "," + json::number(result.ray.direction.y) + "," + json::number(result.ray.direction.z) + "]}";
        out += ",\"px\":" + json::number(result.px);
        out += ",\"py\":" + json::number(result.py);
        out += ",\"px2\":" + json::number(result.px2);
        out += ",\"py2\":" + json::number(result.py2);
        out += ",\"ok\":" + std::string(result.ok ? "true" : "false");
        out += ",\"picked\":" + std::string(result.picked ? "true" : "false");
        out += ",\"bone\":" + json::integer(result.bone);
        out += ",\"bone_name\":" + json::quote(result.bone_name);
        out += ",\"controller\":" + json::quote(result.controller);
        out += ",\"picked_controller\":" + std::string(result.picked_controller ? "true" : "false");
        out += ",\"selected_controller\":" + json::quote(result.selected_controller);
        out += ",\"controller_markers\":" + json::integer(static_cast<long long>(result.controller_markers));
        out += ",\"controllers_built\":" + json::integer(static_cast<long long>(result.controllers_built));
        out += ",\"controller_names\":[";
        for (std::size_t at = 0; at < result.controller_names.size(); at++) {
            if (at != 0)
                out += ",";
            out += json::quote(result.controller_names[at]);
        }
        out += "]";
        out += ",\"ik\":{\"ran\":" + std::string(result.ik_ran ? "true" : "false") +
               ",\"controller_sourced\":" + json::integer(static_cast<long long>(result.ik_controller_sourced)) +
               ",\"solved\":" + json::integer(static_cast<long long>(result.ik_solved)) +
               ",\"without_a_value\":" + json::integer(static_cast<long long>(result.ik_without_a_value)) +
               ",\"switched_off\":" + json::integer(static_cast<long long>(result.ik_switched_off)) +
               ",\"residual\":" + json::number(result.ik_residual) + ",\"worst\":" + json::quote(result.ik_worst) +
               ",\"driven_frames\":" + json::integer(static_cast<long long>(result.ik_driven_frames)) +
               ",\"pose_sha256\":" + json::quote(result.ik_pose_sha256) +
               ",\"graph_constraints\":" + json::integer(static_cast<long long>(result.ik_graph_constraints)) +
               ",\"text\":" + json::quote(result.ik_text) + ",\"chains\":[";
        for (std::size_t at = 0; at < result.ik_chains.size(); at++) {
            if (at != 0)
                out += ",";
            out += "{\"constraint\":" + json::quote(result.ik_chains[at].constraint) +
                   ",\"controller\":" + json::quote(result.ik_chains[at].controller) +
                   ",\"applied\":" + std::string(result.ik_chains[at].applied ? "true" : "false") +
                   ",\"outcome\":" + json::quote(result.ik_chains[at].outcome) +
                   ",\"residual\":" + json::number(result.ik_chains[at].residual) + ",\"end\":[" +
                   json::number(result.ik_chains[at].end.x) + "," + json::number(result.ik_chains[at].end.y) + "," +
                   json::number(result.ik_chains[at].end.z) + "]" + ",\"goal\":[" +
                   json::number(result.ik_chains[at].goal.x) + "," + json::number(result.ik_chains[at].goal.y) + "," +
                   json::number(result.ik_chains[at].goal.z) + "]" + "}";
        }
        out += "]}";
        out += ",\"source\":" + json::quote(result.source);
        out += ",\"t\":";
        out += (result.t >= 0.0f) ? json::number(result.t) : std::string("null");
        out += ",\"pixel_distance\":" + json::number(result.pixel_distance);
        out += ",\"marker_reach\":" + json::number(result.marker_reach);
        out += ",\"candidate_count\":" + json::integer(static_cast<long long>(result.candidates));
        out += ",\"hit_count\":" + json::integer(static_cast<long long>(result.hits));
        out += ",\"candidates\":" + pick_candidates_json(result.pick_detail);
        out += ",\"handle\":" + json::quote(result.handle);
        out += ",\"space\":" + json::quote(result.space);
        out += ",\"constraint\":" + json::quote(result.constraint);
        out += ",\"axis\":" + json::quote(result.axis_name);
        out += ",\"amount\":" + json::number(result.amount);
        out += ",\"snapped\":" + std::string(result.snapped ? "true" : "false");
        out += ",\"transform\":" + gizmo_transform_json(result.transform);
        out += ",\"drag\":{\"pivot\":[" + json::number(result.pivot.x) + "," + json::number(result.pivot.y) + "," +
               json::number(result.pivot.z) + "]";
        out += ",\"basis\":[" + json::number(result.basis.x) + "," + json::number(result.basis.y) + "," +
               json::number(result.basis.z) + "," + json::number(result.basis.w) + "]";
        out += ",\"view_forward\":[" + json::number(result.view_forward.x) + "," + json::number(result.view_forward.y) +
               "," + json::number(result.view_forward.z) + "]";
        out += ",\"start\":" + gizmo_transform_json(result.start_transform);
        out += ",\"snap\":" + json::number(result.snap);
        out += ",\"axis_vector\":[" + json::number(result.axis_vector.x) + "," + json::number(result.axis_vector.y) +
               "," + json::number(result.axis_vector.z) + "]}";
        out += ",\"transform_sha256\":" + json::quote(result.transform_sha256);
        out += ",\"moved_bones\":" + json::integer(static_cast<long long>(result.moved_bones));
        out += ",\"skipped\":[";
        for (std::size_t at = 0; at < result.skipped.size(); at++) {
            if (at != 0)
                out += ",";
            out += json::quote(result.skipped[at].name);
        }
        out += "]";
        out += ",\"group\":[";
        for (std::size_t i = 0; i < result.group.size(); i++) {
            if (i != 0)
                out += ",";
            out += "{\"bone\":" + json::integer(result.group[i].bone);
            out += ",\"bone_name\":" + json::quote(result.group[i].bone_name);
            out += ",\"transform\":" + gizmo_transform_json(result.group[i].transform) + "}";
        }
        out += "]";
        out += ",\"edit\":" + edit_outcome_json(result.edit);
        out += ",\"takeover_considered\":" + std::string(result.takeover_considered ? "true" : "false");
        out += ",\"takeover_attempted\":" + std::string(result.takeover_attempted ? "true" : "false");
        out += ",\"takeover_chain\":" + json::quote(result.takeover_chain);
        out += ",\"takeover_refused\":" + std::string(result.takeover_refused ? "true" : "false");
        out += ",\"takeover_ik_off\":" + std::string(result.takeover_ik_off ? "true" : "false");
        out += ",\"takeover_problem\":" + json::quote(result.takeover_problem);
        out += ",\"takeover\":";
        if (result.takeover_refused && !result.takeover.attempted) {
            out += "null";
        } else {
            out += edit_outcome_json(result.takeover);
        }
        out += ",\"graph_sha_before\":" + json::quote(result.graph_sha_before);
        out += ",\"graph_sha_after\":" + json::quote(result.graph_sha_after);
        out += ",\"graph_slot_before\":" + json::quote(result.graph_slot_before);
        out += ",\"graph_slot_after\":" + json::quote(result.graph_slot_after);
        out += ",\"graph_restored\":" + std::string(result.graph_restored ? "true" : "false");
        out += ",\"graph_problem\":" + json::quote(result.graph_problem);
        out += ",\"range_recomputed\":" + std::string(result.range_recomputed ? "true" : "false");
        out += ",\"max_frame_before\":" + json::integer(result.max_frame_before);
        out += ",\"max_frame_after\":" + json::integer(result.max_frame_after);
        out += ",\"timeline_end_before\":" + json::integer(result.timeline_end_before);
        out += ",\"timeline_end_after\":" + json::integer(result.timeline_end_after);
        out += ",\"cache_entries_dropped\":" + json::integer(static_cast<long long>(result.cache_entries_dropped));
        out += ",\"stale_max_frame_before\":" + json::quote(result.stale_max_frame_before);
        out += ",\"stale_max_frame_after\":" + json::quote(result.stale_max_frame_after);
        out += ",\"pose_before_sha256\":" + json::quote(result.pose_before_sha256);
        out += ",\"pose_after_sha256\":" + json::quote(result.pose_after_sha256);
        out += ",\"bone_world_before\":" + json::quote(result.bone_world_before);
        out += ",\"bone_world_after\":" + json::quote(result.bone_world_after);
        out += ",\"pose_changed\":" + std::string(result.pose_changed ? "true" : "false");
        out += ",\"handle_hit\":" + gizmo_hit_json(result.handle_hit);
        out += ",\"edit_request\":";
        if (result.edit_transform_given) {
            out += "{\"transform\":" + gizmo_transform_json(result.edit_transform) +
                   ",\"has_translation\":" + std::string(result.edit_has_translation ? "true" : "false") +
                   ",\"has_rotation\":" + std::string(result.edit_has_rotation ? "true" : "false") +
                   ",\"frame\":" + json::integer(result.frame) + ",\"bone\":" + json::integer(result.bone) +
                   ",\"bone_name\":" + json::quote(result.bone_name) + "}";
        } else {
            out += "null";
        }
        out += ",\"upload_before\":" + upload_evidence_json(result.upload_before);
        out += ",\"upload_after\":" + upload_evidence_json(result.upload_after);
        out += ",\"upload_changed\":" + std::string(result.upload_changed ? "true" : "false");
        out += ",\"undo_depth\":" + json::integer(static_cast<long long>(result.undo_depth));
        out += ",\"undo_cursor\":" + json::integer(static_cast<long long>(result.undo_cursor));
        out += ",\"undo_top\":" + json::quote(result.undo_top);
        out += ",\"undo_record_calls\":" + json::integer(result.undo_record_calls);
        out += ",\"undo_dangling_deltas\":" + json::integer(result.undo_dangling_deltas);
        out += ",\"undo_attempted\":" + std::string(result.undo_attempted ? "true" : "false");
        out += ",\"undo_ok\":" + std::string(result.undo_ok ? "true" : "false");
        out += ",\"undo_problem\":" + json::quote(result.undo_problem);
        out += ",\"undo_label\":" + json::quote(result.undo_label);
        out += ",\"undo_deltas\":" + json::integer(static_cast<long long>(result.undo_deltas));
        out += ",\"undo_depth_before\":" + json::integer(static_cast<long long>(result.undo_depth_before));
        out += ",\"undo_depth_after\":" + json::integer(static_cast<long long>(result.undo_depth_after));
        out += ",\"undo_cursor_before\":" + json::integer(static_cast<long long>(result.undo_cursor_before));
        out += ",\"undo_cursor_after\":" + json::integer(static_cast<long long>(result.undo_cursor_after));
        out += ",\"undo_top_before\":" + json::quote(result.undo_top_before);
        out += ",\"undo_top_after\":" + json::quote(result.undo_top_after);
        out += ",\"undo_digest_before\":" + json::quote(result.undo_digest_before);
        out += ",\"undo_digest_after\":" + json::quote(result.undo_digest_after);
        out += ",\"restore_problem\":" + json::quote(result.restore_problem);
        out += ",\"undo_product_bytes\":" + json::integer(static_cast<long long>(result.undo_product_bytes));
        out += ",\"undo_product_sha256\":" + json::quote(result.undo_product_sha256);
        out += ",\"error\":" + json::quote(result.error);
        out += "}";
    }
    out += "]";
    out += ",\"edit_graph\":" + json::quote(run.edit_graph);
    out += ",\"ik_graph_constraints\":" + json::integer(static_cast<long long>(run.ik_graph_constraints));
    out += ",\"ik_graph_driven_frames\":" + json::integer(static_cast<long long>(run.ik_graph_driven_frames));
    out += ",\"ik_graph_text_bytes\":" + json::integer(static_cast<long long>(run.ik_graph_text_bytes));
    out += ",\"ik_graph_text_sha256\":" + json::quote(run.ik_graph_text_sha256);
    out += ",\"undo_depth\":" + json::integer(static_cast<long long>(run.undo_depth));
    out += ",\"undo_cursor\":" + json::integer(static_cast<long long>(run.undo_cursor));
    out += ",\"undo_top\":" + json::quote(run.undo_top);
    out += ",\"undo_record_calls\":" + json::integer(run.undo_record_calls);
    out += ",\"undo_dangling_deltas\":" + json::integer(run.undo_dangling_deltas);
    out += ",\"undo_dangling_problem\":" + json::quote(run.undo_dangling_problem);
    out += ",\"undo_nested_problem\":" + json::quote(run.undo_nested_problem);
    out += ",\"error\":" + json::quote(run.error);
    out += ",\"violation\":" + json::quote(run.violation);
    out += "}";
    return out;
}

std::string gizmo_run_summary(const GizmoRun &run) {
    std::string out;
    for (const GizmoOpResult &result : run.results) {
        std::string line;
        if (!result.ok) {
            line = log_line(LogLevel::Fail,
                            "gizmo op " + std::to_string(result.index) + " " + result.kind + ": " + result.error);
        } else if (result.kind == "pick" || (result.kind == "drag" && !result.transform_sha256.empty())) {
            std::string pick_text;
            if (result.picked && !result.controller.empty()) {
                pick_text = "controller '" + result.controller +
                            "' (it is not a bone: the value lives in the"
                            " controller's own track) t=" +
                            float_text(result.t) + " (pixel distance " + float_text(result.pixel_distance) +
                            " of marker reach " + float_text(result.marker_reach) + ")";
            } else if (result.picked && !result.source.empty()) {
                pick_text = "bone #" + std::to_string(result.bone) + " '" + result.bone_name + "' via " +
                            result.source + " t=" + float_text(result.t) + " (pixel distance " +
                            float_text(result.pixel_distance) + " of marker reach " + float_text(result.marker_reach) +
                            ")";
            } else if (result.picked) {
                pick_text = "bone #" + std::to_string(result.bone) + " '" + result.bone_name + "'";
            } else if (!result.bone_name.empty()) {
                pick_text = "bone #" + std::to_string(result.bone) + " '" + result.bone_name + "'";
            } else {
                pick_text = "miss";
            }
            line =
                log_line(LogLevel::Ok,
                         "gizmo op " + std::to_string(result.index) + " " + result.kind + ": " + pick_text +
                             " (candidates " + std::to_string(result.candidates) + " candidates, " +
                             std::to_string(result.hits) + " degenerate retirements)" +
                             (result.transform_sha256.empty()
                                  ? std::string()
                                  : (" transform_sha256=" + result.transform_sha256 + " write-back[operator " +
                                     result.edit.operator_name + " found=" + (result.edit.operator_found ? "1" : "0") +
                                     " status=" + result.edit.status +
                                     " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") + "]")));
        } else if (result.kind == "keypose") {
            line = log_line(
                LogLevel::Ok,
                "gizmo op " + std::to_string(result.index) + " keypose: bone #" + std::to_string(result.bone) + " '" +
                    result.bone_name + "' frame=" + std::to_string(result.frame) + " key space numbers " +
                    gizmo_transform_json(result.transform) + " write-back[operator " + result.edit.operator_name +
                    " status=" + result.edit.status + " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") +
                    "] pose unchanged=" + (result.pose_before_sha256 == result.pose_after_sha256 ? "true" : "false") +
                    " upload " + result.upload_before.digest + " -> " + result.upload_after.digest +
                    " changed=" + (result.upload_changed ? "true" : "false"));
        } else if (result.kind == "hit") {
            const GizmoHandleHit &hit = result.handle_hit;
            line = log_line(LogLevel::Ok,
                            "gizmo op " + std::to_string(result.index) + " hit: mode=" + hit.mode_name + " pixel(" +
                                float_text(result.px) + ", " + float_text(result.py) + ") -> " +
                                (hit.hit ? ("grabbed " + hit.handle_name + " (distance " + float_text(hit.distance) +
                                            " pixels / tolerance " + float_text(hit.tolerance_pixels) + ")")
                                         : ("miss (nearest " +
                                            (hit.winner_index >= 0
                                                 ? (hit.candidates[static_cast<std::size_t>(hit.winner_index)].name +
                                                    " is at distance " + float_text(hit.distance))
                                                 : std::string("——")) +
                                            " pixels / tolerance " + float_text(hit.tolerance_pixels) + ")")) +
                                "; candidates " + std::to_string(hit.candidates.size()) + " bones");
        } else if (result.kind == "grab") {
            const GizmoHandleHit &hit = result.handle_hit;
            line = log_line(LogLevel::Ok,
                            "gizmo op " + std::to_string(result.index) + " grab: bone #" + std::to_string(result.bone) +
                                " '" + result.bone_name + "' grabbed " + hit.handle_name + " (distance " +
                                float_text(hit.distance) + " pixels) transform_sha256=" + result.transform_sha256 +
                                " write-back[operator " + result.edit.operator_name + " status=" + result.edit.status +
                                " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") + "]" + " upload " +
                                result.upload_before.digest + " -> " + result.upload_after.digest +
                                " changed=" + (result.upload_changed ? "true" : "false") +
                                " visible=" + (result.pose_changed ? "true" : "false"));
        } else if (result.kind == "undo" || result.kind == "redo") {
            line = log_line(
                LogLevel::Ok,
                "gizmo op " + std::to_string(result.index) + " " + result.kind + ": label='" + result.undo_label +
                    "' deltas=" + std::to_string(result.undo_deltas) + " digest " + result.undo_digest_before + " -> " +
                    result.undo_digest_after + " stack depth " + std::to_string(result.undo_depth_before) + "->" +
                    std::to_string(result.undo_depth_after) + " cursor " + std::to_string(result.undo_cursor_before) +
                    "->" + std::to_string(result.undo_cursor_after) + " range " +
                    std::to_string(result.max_frame_before) + "->" + std::to_string(result.max_frame_after) +
                    " visible=" + (result.pose_changed ? "true" : "false") + " product " +
                    std::to_string(result.undo_product_bytes) + " bytes sha256=" + result.undo_product_sha256 +
                    " upload " + result.upload_before.digest + " -> " + result.upload_after.digest +
                    " changed=" + (result.upload_changed ? "true" : "false"));
        } else if (result.kind == "scrub") {
            line = log_line(LogLevel::Ok, "gizmo op " + std::to_string(result.index) +
                                              " scrub: frame=" + std::to_string(result.frame) +
                                              " pose_sha256=" + result.pose_after_sha256 + " (motion end frame " +
                                              std::to_string(result.max_frame_after) + ", timeline end frame " +
                                              std::to_string(result.timeline_end_after) + ")");
        } else if (result.kind == "set_key" || result.kind == "delete_key") {
            line = log_line(LogLevel::Ok, "gizmo op " + std::to_string(result.index) + " " + result.kind + ": bone #" +
                                              std::to_string(result.bone) + " '" + result.bone_name +
                                              "' frame=" + std::to_string(result.frame) + " write-back[operator " +
                                              result.edit.operator_name + " status=" + result.edit.status +
                                              " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") + " product " +
                                              std::to_string(result.edit.product_bytes) +
                                              " bytes sha256=" + result.edit.product_sha256 + "]" + " range " +
                                              std::to_string(result.max_frame_before) + "->" +
                                              std::to_string(result.max_frame_after) +
                                              " visible=" + (result.pose_changed ? "true" : "false")) +
                   " upload " + result.upload_before.digest + " -> " + result.upload_after.digest +
                   " changed=" + (result.upload_changed ? "true" : "false");
        } else if (result.kind == "controllers") {
            line = log_line(LogLevel::Ok, "gizmo op " + std::to_string(result.index) + " controllers: built " +
                                              std::to_string(result.controllers_built) + " controller(s) " +
                                              (result.ok ? std::string() : ("- " + result.error)) +
                                              " (the graph now holds " + std::to_string(result.ik_graph_constraints) +
                                              " constraint(s))");
        } else {
            line = log_line(LogLevel::Info, "gizmo op " + std::to_string(result.index) + " " + result.kind + ": ok");
        }
        if (!out.empty())
            out += "\n";
        out += line;
    }
    for (const std::string &log : run.log) {
        if (!out.empty())
            out += "\n";
        out += log;
    }
    return out;
}

}
}
