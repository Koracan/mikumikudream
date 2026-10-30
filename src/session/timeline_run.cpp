#include "session/timeline.h"

#include "core/physics_stepper.h"
#include "eval/motion_edit.h"
#include "eval/vmd_draft.h"
#include "session/digest_sources.h"
#include "session/identity_table.h"
#include "session/model_usage_cells.h"
#include "session/phase_ledger.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_factory.h"
#include "report/manifest.h"
#include "report/digest.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "session/gizmo_session.h"
#include "session/timeline_internal.h"

using namespace mmdm::gui::timeline_detail;

namespace mmdm {
namespace gui {

namespace {

std::string digest_text(std::uint64_t value) {
    char buffer[24];
    std::snprintf(buffer, sizeof(buffer), "0x%016llx", static_cast<unsigned long long>(value));
    return std::string(buffer);
}

}

TimelineRun run_timeline(const TimelineRequest &request, const SessionFiles &files) {
    TimelineSession session;
    std::string error;
    //   开会话与装模型是两次调用：这一跑把那两份文件各自走自己的门，然后才读会话的那几格。
    if (!open_and_load(session, request, files, &error)) {
        TimelineRun run = session.meta();
        run.ok = false;
        run.error = error;
        return run;
    }
    session.set_named_frame_checks(true);
    TimelineRun run = session.meta();
    run.instances = session.scene().models.size();
    run.log.clear();
    std::string named_digest_problem;
    if (!named_edit_data_digest(session, &run.edit_before_sha256, &named_digest_problem)) {
        run.ok = false;
        run.error = "[FAIL] timeline: the edit-data digest this dump names before its requests cannot be"
                    " computed: " +
                    named_digest_problem;
        return run;
    }
    //   这一趟点名要的那几帧的内容摘要：走 content_digest 算子（唯一按请求算摘要的那一处），
    //   在会话正好站在那一帧上的时候问。空 = 这一趟一份都不算。
    //   点名的摘要每一趟站上那一帧都算一次：同一帧第二次交出来的那六格必须与第一次逐位相同，判据读的就是这两趟。
    const auto name_the_digest_of = [&](FrameIndex frame, TimelineFrameSample *sample) {
        if (std::find(request.digest_frames.begin(), request.digest_frames.end(), frame) == request.digest_frames.end())
            return;
        std::string hex;
        std::string problem;
        TimelineFrameDigests cells;
        if (!named_frame_digest(session, frame, &hex, &problem, &cells)) {
            if (run.error.empty())
                run.error = "[FAIL] timeline: the content digest of frame " + std::to_string(frame) +
                            " that this dump named cannot be computed: " + problem;
            return;
        }
        run.named_digests[static_cast<int>(frame)] = hex;
        if (sample != nullptr)
            sample->frames = cells;
    };
    //   The edit this run was asked for is written when the run first stands on the frame it names: the world is
    //   standing there, so the judgment "does this edit reach it" is answered on the state the edit is about.
    bool the_edit_is_written = !request.edit_key.present;
    const auto write_the_asked_edit = [&](FrameIndex frame) {
        if (the_edit_is_written || frame != request.edit_key.at)
            return;
        the_edit_is_written = true;
        std::string problem;
        if (!session.write_the_asked_edit(request.edit_key, &problem))
            run.error = "[FAIL] timeline: " + problem;
    };
    int index = 0;
    const auto push = [&](const TimelineFrameSample &sample, const std::string &kind) -> TimelineFrameSample & {
        run.samples.push_back(sample);
        TimelineFrameSample &copy = run.samples.back();
        copy.request_index = index++;
        copy.kind = kind;
        return copy;
    };
    for (const TimelineRequestStep &step : request.steps) {
        if (run.error.empty()) {
            if (step.kind == TimelineStepKind::Scrub) {
                for (FrameIndex frame = step.first; frame <= step.last; frame++) {
                    TimelineFrameSample &sample = push(session.go_to(frame), "scrub");
                    if (!session.last_error().empty())
                        run.error = session.last_error();
                    if (!run.error.empty())
                        break;
                    //   The edit is written before anything is read off this frame: the frame it lands on is what
                    //   the session hands out from now on, so the reading named for this frame is that one.
                    write_the_asked_edit(frame);
                    if (!run.error.empty())
                        break;
                    name_the_digest_of(frame, &sample);
                    if (!run.error.empty())
                        break;
                }
            } else {
                TimelineFrameSample &first_sample = push(session.go_to(step.first), "play");
                if (!session.last_error().empty())
                    run.error = session.last_error();
                if (run.error.empty())
                    write_the_asked_edit(step.first);
                if (run.error.empty())
                    name_the_digest_of(step.first, &first_sample);
                while (run.error.empty() && session.display_frame() < static_cast<int>(step.last)) {
                    TimelineFrameSample &sample = push(session.advance(), "play");
                    if (!session.last_error().empty())
                        run.error = session.last_error();
                    if (!run.error.empty())
                        break;
                    write_the_asked_edit(static_cast<FrameIndex>(session.display_frame()));
                    if (!run.error.empty())
                        break;
                    name_the_digest_of(static_cast<FrameIndex>(session.display_frame()), &sample);
                }
            }
        }
    }
    run.project = session.project_evidence(GizmoSelection{}.model);
    if (run.error.empty() && !request.project_save_path.empty()) {
        session.save_project(request.project_save_path, GizmoSelection{}.model, &run.project);
    }
    if (run.error.empty() && !request.project_motion_out.empty()) {
        std::vector<std::uint8_t> bytes;
        std::string encode_error;
        if (!session.write_motion_bytes(GizmoSelection{}.model, &bytes, &encode_error)) {
            run.project.write_error = encode_error;
            run.error = encode_error;
        } else {
            std::string write_error;
            if (!write_binary_file(request.project_motion_out, bytes.data(), bytes.size(), &write_error)) {
                run.project.write_error = write_error;
                run.error = write_error;
            } else {
                const std::string motion_sha256 = sha256_of_bytes(bytes);
                run.project.motion_out_path = request.project_motion_out;
                run.project.motion_out_bytes = bytes.size();
                run.project.motion_out_sha256 = motion_sha256;
                run.log.push_back(
                    "[INFO] timeline: the MOTION of the session was written as VMD: '" + request.project_motion_out +
                    "' " + std::to_string(bytes.size()) + " bytes sha256=" + run.project.motion_out_sha256 +
                    " (the single encoder reproduce_motion, the same implementation as the load self-check and the write-back seam)");
            }
        }
    }
    if (run.error.empty() && !request.project_graph_out.empty()) {
        if (!session.has_ik_graph(0)) {
            run.project.write_error =
                "this session has NO constraint graph: --project-write-graph has nothing to write (better write nothing than write an empty file"
                " passing itself off as the graph)";
            run.error = run.project.write_error;
        } else {
            const std::string text = session.ik_graph_text(0);
            std::string write_error;
            if (!write_binary_file(request.project_graph_out, text.data(), text.size(), &write_error)) {
                run.project.write_error = write_error;
                run.error = write_error;
            } else {
                const std::string graph_sha256 = sha256_of_text(text);
                run.project.graph_out_path = request.project_graph_out;
                run.project.graph_out_sha256 = graph_sha256;
                run.log.push_back("[INFO] timeline: the GRAPH of the session was written as .ikgraph: '" +
                                  request.project_graph_out + "' " + std::to_string(text.size()) +
                                  " bytes sha256=" + run.project.graph_out_sha256 +
                                  " (the single serialiser ik_constraint_graph_to_text)");
            }
        }
    }
    for (const std::string &line : session.log())
        run.log.push_back(line);
    if (run.error.empty() && !session.violation().empty())
        run.error = session.violation();
    run.digests_computed = session.content_digests_computed();
    for (const FrameIndex wanted : request.digest_frames) {
        if (run.named_digests.count(static_cast<int>(wanted)) != 0 || !run.error.empty())
            continue;
        run.error = "[FAIL] timeline: --digest " + std::to_string(wanted) +
                    " names a frame this run never stood on: a content digest is always the digest of the frame"
                    " the session is on, so a frame the scrub / play steps never reached has nothing to digest";
    }
    if (!the_edit_is_written && run.error.empty()) {
        run.error = "[FAIL] timeline: --edit-key names frame " + std::to_string(request.edit_key.at) +
                    " as the frame this run writes its key on, and this run never stood on it: an edit is written"
                    " while the session is on the frame it is about, so a frame the steps never reached writes"
                    " nothing";
    }
    run.model_usage = model_usage_rows(session.evaluator(), session.model_edit_versions(), &run.log);
    run.usage_totals = model_usage_totals(session.evaluator());
    {
        const TimelineSession::IkHalfTotals ik = session.ik_half_totals();
        run.ik_half_pose_copies = ik.pose_copies;
        run.ik_half_sampler_builds = ik.sampler_builds;
        run.ik_half_controller_samples = ik.controller_samples;
        run.internal_ik_hierarchy_builds = ik.hierarchy_builds;
        run.internal_ik_pose_copies = ik.internal_pose_copies;
    }
    run.asset_parses = model_parses();
    run.asset_parse_hits = session.asset_parse_hits();
    {
        const AssetByteAccount account = session.asset_bytes_now();
        run.asset_bytes_shared = account.shared;
        run.asset_bytes_exclusive = account.exclusive;
    }
    run.asset_slots = session.asset_slots();
    run.model_assets = session.model_asset_rows_now();
    run.evaluations = session.evaluations();
    run.world_steps = session.world_steps();
    //   The number of rigid bodies is answered from the assets and the report families from the stepper's own
    //   counters: neither builds a report, so a session whose report nobody asked for answers 0 builds.
    run.physics_bodies = physics_body_count(session.scene());
    run.world_builds = session.world_readings().world_builds;
    run.report_builds = session.physics_report_builds();
    run.world_edits_touched = session.world_edits_touched();
    run.world_edits_untouched = session.world_edits_untouched();
    run.edit_key = request.edit_key.present ? request.edit_key.bone + "@" + std::to_string(request.edit_key.frame) +
                                                  " at " + std::to_string(request.edit_key.at)
                                            : std::string();
    {
        const SeedPreroll seed = session.seed_preroll();
        run.seed_preroll_blend_steps = seed.blend_steps;
        run.seed_preroll_hold_steps = seed.hold_steps;
    }
    run.cache_hits = session.cache_hits();
    run.cache_misses = session.cache_misses();
    run.cache_hits_by_model = session.cache_hits_by_model(&run.log);
    run.cache_invalidations_by_model = session.cache_invalidations_by_model(&run.log);
    run.rewinds = session.rewinds();
    {
        const PhysicsWorldReadings world = session.world_readings();
        const PhysicsSnapshotReadings snapshots = session.snapshot_readings();
        run.world_inputs_digest = world.built_inputs_digest;
        run.world_substeps = world.substeps;
        run.box_snapshots = world.box_snapshots;
        run.joint_geometry_builds = world.joint_geometry_builds;
        run.joint_geometry_reuses = world.joint_geometry_reuses;
        run.world_snapshots = snapshots.count;
        run.world_snapshot_interval = snapshots.interval;
        run.world_restores = snapshots.restores;
        run.world_restored_frame = snapshots.last_restored_frame;
        run.world_replayed_frames = session.replayed_after_snapshot();
        run.world_snapshot_measured = snapshots.measured;
        run.world_snapshot_bytes = snapshots.bytes_last;
        run.world_snapshot_retained = snapshots.bytes_retained;
        run.world_snapshot_capture_ms = snapshots.capture_ms_last;
        run.world_snapshot_restore_ms = snapshots.restore_ms_last;
    }
    run.warn_codes = session.warn_codes();
    run.cache_size = session.cache_size();
    const IkConstraintGraph *graph = session.ik_graph_of(0);
    run.ik_graph_constraints = graph != nullptr ? graph->constraints.size() : 0;
    run.ik_graph_driven_frames = graph != nullptr && !session.scene().models.empty()
                                     ? ik_constraint_graph_driven_frames(*graph, session.scene().models[0].motion)
                                     : 0;
    run.ik_graph_text_sha256 = session.ik_graph_sha256(0);
    run.ik_graph_text_bytes = graph != nullptr ? session.ik_graph_text(0).size() : 0;
    std::string after_digest_problem;
    const bool named_the_after_digest = named_edit_data_digest(session, &run.edit_after_sha256, &after_digest_problem);
    run.edit_unchanged = named_the_after_digest && run.edit_before_sha256 == run.edit_after_sha256;
    if (!named_the_after_digest && run.error.empty()) {
        run.error = "[FAIL] timeline: the edit-data digest this dump names after its requests cannot be"
                    " computed: " +
                    after_digest_problem;
    }
    run.edit_records_before = 0;
    run.edit_records_after = session.edit_records_written();
    run.undo_depth = session.undo_depth();
    run.undo_cursor = session.undo_cursor();
    run.undo_record_calls = session.undo_record_calls();
    run.undo_dangling_deltas = session.undo_dangling_deltas();
    {
        const std::string top = session.undo_top_serialized();
        run.undo_top_bytes = top.size();
        if (!top.empty())
            run.undo_top_sha256 = sha256_of_text(top);
    }
    run.log.push_back(
        "[INFO] timeline: physics world rewinds=" + std::to_string(run.rewinds) +
        " evaluations=" + std::to_string(run.evaluations) + " cache hits=" + std::to_string(run.cache_hits) +
        " misses=" + std::to_string(run.cache_misses) + " size=" + std::to_string(run.cache_size) +
        " | world inputs=" + digest_text(run.world_inputs_digest) + " substeps=" + std::to_string(run.world_substeps) +
        " snapshots=" + std::to_string(run.world_snapshots) + " every=" + std::to_string(run.world_snapshot_interval) +
        " restores=" + std::to_string(run.world_restores) + " restored_frame=" +
        std::to_string(run.world_restored_frame) + " replayed=" + std::to_string(run.world_replayed_frames) +
        (run.world_snapshot_measured ? " one_snapshot_bytes=" + std::to_string(run.world_snapshot_bytes.total()) +
                                           " retained_bytes=" + std::to_string(run.world_snapshot_retained) +
                                           " capture_ms=" + json::number(run.world_snapshot_capture_ms) +
                                           " restore_ms=" + json::number(run.world_snapshot_restore_ms)
                                     : std::string()));
    run.log.push_back("[INFO] timeline: content digests this run=" + std::to_string(run.digests_computed) +
                      " (a frame's whole-model content digest - six sha256 and their combination, with the"
                      " skinning it needs - is computed only when a request names it: content_digest --scope"
                      " frame, or --digest on this dump; play and scrub compute none)");
    run.log.push_back("[INFO] timeline: edit data (digest named by this dump) after=" + run.edit_after_sha256 +
                      " unchanged=" + (run.edit_unchanged ? "true" : "false") + " edit records +" +
                      std::to_string(run.edit_records_after - run.edit_records_before));
    if (run.edit_unchanged) {
        run.log.push_back(
            "[OK] timeline: the scrub wrote NOT ONE byte of edit data (the digest this dump named before and after the requests covers the model / motion / rest skeleton / vertices / instance"
            " transforms and is bit-for-bit unchanged, this run has edit records +" +
            std::to_string(run.edit_records_after - run.edit_records_before) +
            " entries - under the injection those were written AT LOAD TIME ($MMDM_TIMELINE_SHRINK_LAST_"
            "FRAME), not by the scrub)");
    } else if (!run.edit_key.empty()) {
        run.log.push_back(
            "[INFO] timeline: the edit data moved because THIS RUN WAS ASKED FOR ONE KEY (--edit-key " + run.edit_key +
            ", through the write-back seam): the scrub itself wrote nothing, and the digest this dump named before"
            " and after the requests moved by exactly that key (edit records +" +
            std::to_string(run.edit_records_after - run.edit_records_before) + ")");
    } else {
        run.ok = false;
        run.error =
            "[FAIL] timeline: the scrub WROTE EDIT DATA (edit digest " + run.edit_before_sha256 + " -> " +
            run.edit_after_sha256 + ", edit records +" +
            std::to_string(run.edit_records_after - run.edit_records_before) +
            "): the ticket forbids this in item 5 (a scrub writes no edit data and does not go on the undo stack)";
        run.log.push_back(run.error);
    }
    if (run.ok)
        run.ok = run.error.empty();
    if (run.ok) {
        for (const TimelineFrameSample &sample : run.samples) {
            if (sample.frame_mismatch) {
                run.ok = false;
                run.error = "[FAIL] timeline: frame " + std::to_string(sample.frame) +
                            " came out with another pose watermark after the rewind than the first time it was"
                            " reached (see the naming above)";
                break;
            }
            if (sample.cache_mismatch) {
                run.ok = false;
                run.error = "[FAIL] timeline: the frame cache handed back the data of another frame (requested frame " +
                            std::to_string(sample.frame) + ", key " + std::to_string(sample.cache_key_frame) +
                            "): the cache is only an accelerator,"
                            " it must return bit for bit the result of running continuously to the requested frame";
                break;
            }
        }
    }
    run.carrier = session.carrier();
    run.live_end_frame = static_cast<int>(session.timeline_end());
    run.live_max_frame = static_cast<int>(session.motion_end(GizmoSelection{}.model));
    return run;
}

namespace {

std::string matrix_json(const Mat4 &matrix) {
    std::string out;
    for (int i = 0; i < 16; i++) {
        if (i != 0)
            out += ",";
        out += json::number(matrix.m[i]);
    }
    return out;
}

std::string vec3_json(const Vec3 &value) {
    return "[" + json::number(value.x) + "," + json::number(value.y) + "," + json::number(value.z) + "]";
}

std::string camera_json(const TimelineFrameSample &sample, float aspect) {
    const CameraParameters &camera = sample.camera.camera;
    const CameraViewProjection matrices = camera_view_projection(camera, aspect);
    std::string out = "{\"source\": " + json::quote(sample.camera.source);
    out += ", \"from_track\": " + std::string(sample.camera.from_track ? "true" : "false");
    out += ", \"frame\": " + json::integer(camera.frame);
    out += ", \"look_at\": " + vec3_json(camera.look_at);
    out += ", \"angle\": " + vec3_json(camera.angle);
    out += ", \"distance\": " + json::number(camera.distance);
    out += ", \"fov\": " + json::number(camera.fov_degrees);
    out += ", \"perspective\": " + std::string(camera.perspective ? "true" : "false");
    out += ", \"eye\": " + vec3_json(camera.eye);
    out += ", \"aspect\": " + json::number(aspect);
    out += ", \"view\": [" + matrix_json(matrices.view) + "]";
    out += ", \"projection\": [" + matrix_json(matrices.projection) + "]";
    out += ", \"matrix_sha256\": " + json::quote(session_camera_matrix_sha256(camera, aspect));
    out += "}";
    return out;
}

std::string time_json(const TimelineFrameSample &sample) {
    return "{\"frame\": " + json::integer(sample.frame) + ", \"fps\": " + json::integer(kTimelineFPS) +
           ", \"numerator\": " + json::integer(sample.time.numerator) +
           ", \"denominator\": " + json::integer(sample.time.denominator) +
           ", \"seconds\": " + json::quote(sample.seconds_text) + "}";
}

}

std::string timeline_run_json(const TimelineRun &run) {
    std::string out;
    out += "{\n";
    out += "  \"schema\": " + json::quote(kTimelineSchema) + ",\n";
    out += "  \"model\": " + json::quote(run.model_path) + ",\n";
    out += "  \"model_name\": " + json::quote(run.model_name) + ",\n";
    out += "  \"motion\": " + json::quote(run.motion_path) + ",\n";
    out += "  \"start_frame\": " + json::integer(run.start_frame) + ",\n";
    out += "  \"end_frame\": " + json::integer(run.end_frame) + ",\n";
    out += "  \"live_end_frame\": " + json::integer(run.live_end_frame) + ",\n";
    out += "  \"live_max_frame\": " + json::integer(run.live_max_frame) + ",\n";
    out += "  \"carrier\": {";
    out += "\"checked\": " + std::string(run.carrier.checked ? "true" : "false");
    out += ", \"ok\": " + std::string(run.carrier.ok ? "true" : "false");
    out += ", \"matches_source\": " + std::string(run.carrier.matches_source ? "true" : "false");
    out += ", \"not_reproducible\": " + std::string(run.carrier.not_reproducible() ? "true" : "false");
    out += ", \"reencoded_bytes\": " + json::integer(static_cast<long long>(run.carrier.reencoded_bytes));
    out += ", \"source_bytes\": " + json::integer(static_cast<long long>(run.carrier.source_bytes));
    out += ", \"first_difference\": " + json::integer(static_cast<long long>(run.carrier.first_difference));
    out += ", \"error\": " + json::quote(run.carrier.error);
    out += ", \"problem\": " +
           json::quote(run.carrier.not_reproducible() ? carrier_not_reproducible_text(run.carrier) : std::string());
    out += ", \"unchecked_reason\": " + json::quote(run.carrier.unchecked_reason) + "},\n";
    out += "  \"fps\": " + json::integer(run.fps) + ",\n";
    out += "  \"instances\": " + json::integer(static_cast<long long>(run.instances)) + ",\n";
    out += "  \"physics_bodies\": " + json::integer(static_cast<long long>(run.physics_bodies)) + ",\n";
    out += "  \"world_builds\": " + json::integer(run.world_builds) + ",\n";
    out += "  \"report_builds\": {\"bodies\": " + json::integer(run.report_builds.bodies) +
           ", \"joints\": " + json::integer(run.report_builds.joints) +
           ", \"bones\": " + json::integer(run.report_builds.bones) + "},\n";
    out += "  \"box_snapshots\": " + json::integer(run.box_snapshots) +
           ", \"joint_geometry_builds\": " + json::integer(run.joint_geometry_builds) +
           ", \"joint_geometry_reuses\": " + json::integer(run.joint_geometry_reuses) + ",\n";
    out += "  \"frame_cache\": " + std::string(run.frame_cache ? "true" : "false") + ",\n";
    out += "  \"cache_corrupt\": " + json::quote(run.cache_corrupt) + ",\n";
    out += "  \"preview\": " + json::quote(run.preview) + ",\n";
    out += "  \"world_start\": " + json::quote(run.world_start) + ",\n";
    out += "  \"warn_codes\": [";
    for (std::size_t i = 0; i < run.warn_codes.size(); i++) {
        if (i != 0)
            out += ", ";
        out += json::quote(run.warn_codes[i]);
    }
    out += "],\n";
    out += "  \"time_base\": " + json::quote(run.time_base) + ",\n";
    out += "  \"write_edit\": " + json::quote(run.write_edit) + ",\n";
    out += "  \"camera_track_source\": " + json::quote(run.camera_track_source) + ",\n";
    out += "  \"camera_keyframes\": " + json::integer(static_cast<long long>(run.camera_keyframes)) + ",\n";
    out += "  \"camera_aspect\": " + json::number(run.camera_aspect) + ",\n";
    out += "  \"profile\": " + json::quote(run.profile) + ",\n";
    out += "  \"profile_origin\": " + json::quote(run.profile_origin) + ",\n";
    out += "  \"substeps\": " + json::integer(run.substeps) + ",\n";
    out += "  \"step_seconds\": " + std::string(reading_text(run.step_seconds)) + ",\n";
    out += "  \"physics_advanced\": " + std::string(run.physics_advanced ? "true" : "false") + ",\n";
    out += "  \"world_steps\": " + json::integer(run.world_steps) + ",\n";
    out += "  \"seed_preroll_blend_steps\": " + json::integer(run.seed_preroll_blend_steps) + ",\n";
    out += "  \"seed_preroll_hold_steps\": " + json::integer(run.seed_preroll_hold_steps) + ",\n";
    out += "  \"evaluations\": " + json::integer(run.evaluations) + ",\n";
    out += "  \"digests_computed\": " + json::integer(run.digests_computed) + ",\n";
    out += "  \"cache_hits\": " + json::integer(run.cache_hits) + ",\n";
    out += "  \"cache_misses\": " + json::integer(run.cache_misses) + ",\n";
    out += "  \"cache_hits_by_model\": [";
    for (std::size_t i = 0; i < run.cache_hits_by_model.size(); i++) {
        if (i != 0)
            out += ", ";
        out += json::integer(run.cache_hits_by_model[i]);
    }
    out += "],\n";
    out += "  \"cache_invalidations_by_model\": [";
    for (std::size_t i = 0; i < run.cache_invalidations_by_model.size(); i++) {
        if (i != 0)
            out += ", ";
        out += json::integer(run.cache_invalidations_by_model[i]);
    }
    out += "],\n";
    out += "  \"cache_size\": " + json::integer(static_cast<long long>(run.cache_size)) + ",\n";
    out += "  \"rewinds\": " + json::integer(run.rewinds) + ",\n";
    out += "  \"world_edits_touched\": " + json::integer(run.world_edits_touched) + ",\n";
    out += "  \"world_edits_untouched\": " + json::integer(run.world_edits_untouched) + ",\n";
    out += "  \"edit_key\": " + json::quote(run.edit_key) + ",\n";
    out += "  \"world_inputs_digest\": " + json::quote(digest_text(run.world_inputs_digest)) + ",\n";
    out += "  \"world_substeps\": " + json::integer(run.world_substeps) + ",\n";
    out += "  \"world_snapshots\": " + json::integer(run.world_snapshots) + ",\n";
    out += "  \"world_snapshot_interval\": " + json::integer(run.world_snapshot_interval) + ",\n";
    out += "  \"world_restores\": " + json::integer(run.world_restores) + ",\n";
    out += "  \"world_restored_frame\": " + json::integer(run.world_restored_frame) + ",\n";
    out += "  \"world_replayed_frames\": " + json::integer(run.world_replayed_frames) + ",\n";
    if (run.world_snapshot_measured) {
        out += "  \"world_snapshot_bytes\": " + json::integer(run.world_snapshot_bytes.total()) + ",\n";
        out += "  \"world_snapshot_retained\": " + json::integer(run.world_snapshot_retained) + ",\n";
        out += "  \"world_snapshot_bytes_bodies\": " + json::integer(run.world_snapshot_bytes.bodies) + ",\n";
        out += "  \"world_snapshot_bytes_constraints\": " + json::integer(run.world_snapshot_bytes.constraints) + ",\n";
        out += "  \"world_snapshot_bytes_manifolds\": " + json::integer(run.world_snapshot_bytes.manifolds) + ",\n";
        out += "  \"world_snapshot_bytes_pairs\": " + json::integer(run.world_snapshot_bytes.pairs) + ",\n";
        out += "  \"world_snapshot_bytes_proxies\": " + json::integer(run.world_snapshot_bytes.proxies) + ",\n";
        out += "  \"world_snapshot_bytes_trees\": " + json::integer(run.world_snapshot_bytes.trees) + ",\n";
        out += "  \"world_snapshot_bytes_pose\": " + json::integer(run.world_snapshot_bytes.pose) + ",\n";
        out += "  \"world_snapshot_capture_ms\": " + json::number(run.world_snapshot_capture_ms) + ",\n";
        out += "  \"world_snapshot_restore_ms\": " + json::number(run.world_snapshot_restore_ms) + ",\n";
    }
    out += "  \"edit_before_sha256\": " + json::quote(run.edit_before_sha256) + ",\n";
    out += "  \"edit_after_sha256\": " + json::quote(run.edit_after_sha256) + ",\n";
    out += "  \"edit_unchanged\": " + std::string(run.edit_unchanged ? "true" : "false") + ",\n";
    out += "  \"edit_records_before\": " + json::integer(run.edit_records_before) + ",\n";
    out += "  \"edit_records_after\": " + json::integer(run.edit_records_after) + ",\n";
    out += "  \"edit_graph\": " + json::quote(run.edit_graph) + ",\n";
    out += "  \"ik_graph_constraints\": " + json::integer(static_cast<long long>(run.ik_graph_constraints)) + ",\n";
    out += "  \"ik_graph_driven_frames\": " + json::integer(static_cast<long long>(run.ik_graph_driven_frames)) + ",\n";
    out += "  \"ik_graph_text_bytes\": " + json::integer(static_cast<long long>(run.ik_graph_text_bytes)) + ",\n";
    out += "  \"ik_graph_text_sha256\": " + json::quote(run.ik_graph_text_sha256) + ",\n";
    out += "  \"undo_depth\": " + json::integer(static_cast<long long>(run.undo_depth)) + ",\n";
    out += "  \"undo_cursor\": " + json::integer(static_cast<long long>(run.undo_cursor)) + ",\n";
    out += "  \"undo_record_calls\": " + json::integer(run.undo_record_calls) + ",\n";
    out += "  \"undo_dangling_deltas\": " + json::integer(run.undo_dangling_deltas) + ",\n";
    out += "  \"undo_top_bytes\": " + json::integer(static_cast<long long>(run.undo_top_bytes)) + ",\n";
    out += "  \"undo_top_sha256\": " + json::quote(run.undo_top_sha256) + ",\n";
    out += "  \"project\": {";
    out += "\"loaded\": " + std::string(run.project.loaded ? "true" : "false");
    out += ", \"saved\": " + std::string(run.project.saved ? "true" : "false");
    out += ", \"load_path\": " + json::quote(run.project.load_path);
    out += ", \"save_path\": " + json::quote(run.project.save_path);
    out += ", \"load_format\": " + json::quote(run.project.load_format);
    out += ", \"model_references\": [";
    for (std::size_t i = 0; i < run.project.model_references.size(); i++) {
        if (i != 0)
            out += ", ";
        out += json::quote(run.project.model_references[i]);
    }
    out += "]";
    out += ", \"motion_reference\": " + json::quote(run.project.motion_reference);
    out += ", \"record_end\": " + json::integer(run.project.record_end);
    out += ", \"live_end\": " + json::integer(run.project.live_end);
    out += ", \"document_bytes\": " + json::integer(static_cast<long long>(run.project.document_bytes));
    out += ", \"document_sha256\": " + json::quote(run.project.document_sha256);
    out += ", \"stack_depth_before\": " + json::integer(static_cast<long long>(run.project.stack_depth_before));
    out += ", \"stack_depth_after\": " + json::integer(static_cast<long long>(run.project.stack_depth_after));
    out += ", \"stack_cursor_before\": " + json::integer(static_cast<long long>(run.project.stack_cursor_before));
    out += ", \"stack_cursor_after\": " + json::integer(static_cast<long long>(run.project.stack_cursor_after));
    out += ", \"stack_top_bytes_before\": " + json::integer(static_cast<long long>(run.project.stack_top_bytes_before));
    out += ", \"stack_top_bytes_after\": " + json::integer(static_cast<long long>(run.project.stack_top_bytes_after));
    out += ", \"stack_top_sha256_before\": " + json::quote(run.project.stack_top_sha256_before);
    out += ", \"stack_top_sha256_after\": " + json::quote(run.project.stack_top_sha256_after);
    out += ", \"preserved_unknown_members\": " +
           json::integer(static_cast<long long>(run.project.preserved_unknown_members));
    out += ", \"graph_bytes\": " + json::integer(static_cast<long long>(run.project.graph_bytes));
    out += ", \"graph_sha256\": " + json::quote(run.project.graph_sha256);
    out += ", \"graph_carrier\": " + json::quote(run.project.graph_carrier);
    out += ", \"graph_source\": " + json::quote(run.project.graph_source);
    out += ", \"bone_keys\": " + json::integer(static_cast<long long>(run.project.bone_keys));
    out += ", \"morph_keys\": " + json::integer(static_cast<long long>(run.project.morph_keys));
    out += ", \"ik_keys\": " + json::integer(static_cast<long long>(run.project.ik_keys));
    out += ", \"camera_keys\": " + json::integer(static_cast<long long>(run.project.camera_keys));
    out += ", \"raw_name_fields\": " + json::integer(static_cast<long long>(run.project.raw_name_fields));
    out += ", \"raw_interpolations\": " + json::integer(static_cast<long long>(run.project.raw_interpolations));
    out += ", \"motion_out_path\": " + json::quote(run.project.motion_out_path);
    out += ", \"motion_out_bytes\": " + json::integer(static_cast<long long>(run.project.motion_out_bytes));
    out += ", \"motion_out_sha256\": " + json::quote(run.project.motion_out_sha256);
    out += ", \"graph_out_path\": " + json::quote(run.project.graph_out_path);
    out += ", \"graph_out_sha256\": " + json::quote(run.project.graph_out_sha256);
    out += ", \"write_error\": " + json::quote(run.project.write_error);
    out += ", \"error\": " + json::quote(run.project.error);
    out += "},\n";
    out += "  \"model_usage\": " + model_usage_json(run.model_usage) + ",\n";
    out += "  \"model_usage_totals\": {\"runtime_builds\": " + json::integer(run.usage_totals.runtime_builds) +
           ", \"sampler_builds\": " + json::integer(run.usage_totals.sampler_builds) +
           ", \"skins\": " + json::integer(run.usage_totals.skins) +
           ", \"world_matrix_updates\": " + json::integer(run.usage_totals.world_matrix_updates) +
           ", \"after_physics_world_matrix_updates\": " +
           json::integer(run.usage_totals.after_physics_world_matrix_updates) + "},\n";
    out += "  \"ik_half_pose_copies\": " + json::integer(run.ik_half_pose_copies) + ",\n";
    out += "  \"ik_half_sampler_builds\": " + json::integer(run.ik_half_sampler_builds) + ",\n";
    out += "  \"ik_half_controller_samples\": " + json::integer(run.ik_half_controller_samples) + ",\n";
    out += "  \"internal_ik_hierarchy_builds\": " + json::integer(run.internal_ik_hierarchy_builds) + ",\n";
    out += "  \"internal_ik_pose_copies\": " + json::integer(run.internal_ik_pose_copies) + ",\n";
    out += "  \"asset_parses\": " + json::integer(run.asset_parses) + ",\n";
    out += "  \"asset_parse_hits\": " + json::integer(run.asset_parse_hits) + ",\n";
    out += "  \"asset_bytes_shared\": " + json::integer(static_cast<long long>(run.asset_bytes_shared)) + ",\n";
    out += "  \"asset_bytes_exclusive\": " + json::integer(static_cast<long long>(run.asset_bytes_exclusive)) + ",\n";
    out += "  \"asset_slots\": [";
    for (std::size_t i = 0; i < run.asset_slots.size(); i++) {
        const AssetSlotRow &slot = run.asset_slots[i];
        if (i != 0)
            out += ",";
        out += "\n    {\"asset_id\": " + json::integer(static_cast<long long>(slot.id));
        out += ", \"path\": " + json::quote(slot.path);
        out += ", \"key\": " + json::quote(slot.key);
        out += ", \"source_byte_count\": " + json::integer(static_cast<long long>(slot.source_bytes));
        out += ", \"bytes\": " + json::integer(static_cast<long long>(slot.bytes));
        out += ", \"instances\": " + json::integer(static_cast<long long>(slot.instances)) + "}";
    }
    out += "\n  ],\n";
    out += "  \"model_assets\": [";
    for (std::size_t i = 0; i < run.model_assets.size(); i++) {
        const ModelAssetRow &row = run.model_assets[i];
        if (i != 0)
            out += ",";
        out += "\n    {\"index\": " + json::integer(static_cast<long long>(row.index));
        out += ", \"identity\": " + json::integer(row.identity);
        out += ", \"asset_id\": " + json::integer(static_cast<long long>(row.asset_id));
        out += ", \"source_byte_count\": " + json::integer(static_cast<long long>(row.source_bytes)) + "}";
    }
    out += "\n  ],\n";
    out += "  \"identities\": " + identity_table_json() + ",\n";
    out += "  \"ok\": " + std::string(run.ok ? "true" : "false") + ",\n";
    out += "  \"error\": " + json::quote(run.error) + ",\n";
    out += "  \"requests\": [";
    for (std::size_t i = 0; i < run.samples.size(); i++) {
        const TimelineFrameSample &sample = run.samples[i];
        if (i != 0)
            out += ",";
        out += "\n    {\"index\": " + json::integer(sample.request_index);
        out += ", \"kind\": " + json::quote(sample.kind);
        out += ", \"frame\": " + json::integer(sample.frame);
        out += ", \"cache\": " + json::quote(sample.cache);
        out += ", \"cache_key_frame\": " + json::integer(sample.cache_key_frame);
        out += ", \"world_frame_before\": " + json::integer(sample.phys_world_frame);
        out += ", \"world_frame_after\": " + json::integer(sample.world_frame_after);
        //   世界站在哪一帧是一个格，这一条只是它的投影：命中之后画面可以是这一帧，而世界停在别处。
        out += ", \"world_stands_on_the_frame\": " +
               std::string(sample.world_frame_after == sample.frame ? "true" : "false");
        out += ", \"rewound\": " + std::string(sample.rewound() ? "true" : "false");
        out += ", \"world_rebuild_reason\": " + json::quote(sample.world_rebuild_reason);
        out += ", \"world_restored_frame\": " + json::integer(sample.world_restored_frame);
        out += ", \"world_replayed\": " + json::integer(sample.world_replayed);
        out += ", \"world_inputs_digest\": " + json::quote(digest_text(sample.world_inputs_digest));
        out += ", \"world_steps\": " + json::integer(sample.world_steps);
        out += ", \"world_steps_at_frame_begin\": " + json::integer(sample.world_steps_at_frame_begin);
        out += ", \"world_substeps\": " + json::integer(sample.world_substeps);
        out += ", \"evaluations\": " + json::integer(sample.evaluations);
        out += ", \"results\": " + json::integer(static_cast<long long>(sample.results));
        out += ", \"physics_advanced\": " + std::string(sample.physics_advanced ? "true" : "false");
        out += ", \"wrote_edit\": " + std::string(sample.wrote_edit ? "true" : "false");
        out += ", \"cache_mismatch\": " + std::string(sample.cache_mismatch ? "true" : "false");
        out += ", \"frame_mismatch\": " + std::string(sample.frame_mismatch ? "true" : "false");
        out += ", \"cached_frame\": " + json::integer(sample.cached_frame);
        out += ", \"cached_identity\": " + json::quote(sample.cached_identity);
        out += ", \"edit_identity\": " + json::quote(sample.edit_identity);
        out += ", \"frame_identity\": " + json::quote(sample.identity.text());
        out += ", \"pose_sha256\": " + json::quote(sample.frames.pose_sha256);
        //   只有这一趟点名要过这一帧的摘要时才有这一段：默认路径上一份内容摘要都不算。
        if (!sample.frames.digest.empty()) {
            out += ", \"frames\": {\"bone_sha256\": " + json::quote(sample.frames.bone_sha256);
            out += ", \"world_sha256\": " + json::quote(sample.frames.world_sha256);
            out += ", \"local_sha256\": " + json::quote(sample.frames.local_sha256);
            out += ", \"vertex_sha256\": " + json::quote(sample.frames.vertex_sha256);
            out += ", \"normal_sha256\": " + json::quote(sample.frames.normal_sha256);
            out += ", \"pose_sha256\": " + json::quote(sample.frames.pose_sha256);
            out += ", \"digest\": " + json::quote(sample.frames.digest);
            out += ", \"bones\": " + json::integer(static_cast<long long>(sample.frames.bone_count));
            out += ", \"vertices\": " + json::integer(static_cast<long long>(sample.frames.vertex_count)) + "}";
        }
        out += ", \"camera\": " + camera_json(sample, run.camera_aspect);
        out += ", \"time\": " + time_json(sample);
        out += "}";
    }
    out += "\n  ],\n";
    out += "  \"named_digests\": {";
    bool first = true;
    for (const auto &entry : run.named_digests) {
        if (!first)
            out += ",";
        first = false;
        out += "\n    \"" + std::to_string(entry.first) + "\": " + json::quote(entry.second);
    }
    out += "\n  },\n";
    out += "  \"log\": [";
    for (std::size_t i = 0; i < run.log.size(); i++) {
        if (i != 0)
            out += ",";
        out += "\n    " + json::quote(run.log[i]);
    }
    out += "\n  ]\n";
    out += "}\n";
    return out;
}

std::string timeline_run_summary(const TimelineRun &run) {
    std::string out;
    for (const std::string &line : run.log) {
        out += line;
        out += "\n";
    }
    for (const TimelineFrameSample &sample : run.samples) {
        const CameraViewProjection camera_matrices = camera_view_projection(sample.camera.camera, run.camera_aspect);
        const std::string camera_digest = session_camera_matrix_sha256(sample.camera.camera, run.camera_aspect);
        out += "[INFO] timeline: request " + std::to_string(sample.request_index) + " " + sample.kind +
               " frame=" + std::to_string(sample.frame) + " cache=" + sample.cache +
               " key=" + std::to_string(sample.cache_key_frame) + " world=" + std::to_string(sample.phys_world_frame) +
               "->" + std::to_string(sample.world_frame_after) + " rewound=" + (sample.rewound() ? "yes" : "no") +
               " physics_advanced=" + (sample.physics_advanced ? "yes" : "no") +
               " wrote_edit=" + (sample.wrote_edit ? "yes" : "no") + "\n";
        out += "         frame_identity=" + sample.identity.text() +
               "\n         pose_sha256=" + sample.frames.pose_sha256 +
               "\n         time=" + std::to_string(sample.time.numerator) + "/" +
               std::to_string(sample.time.denominator) + " seconds=" + sample.seconds_text +
               " edit_identity=" + sample.edit_identity + "\n         camera_source=" + sample.camera.source +
               " from_track=" + (sample.camera.from_track ? "true" : "false") +
               " camera_frame=" + std::to_string(sample.camera.camera.frame) +
               " look_at=" + std::to_string(sample.camera.camera.look_at.x) + "," +
               std::to_string(sample.camera.camera.look_at.y) + "," + std::to_string(sample.camera.camera.look_at.z) +
               " distance=" + std::to_string(sample.camera.camera.distance) +
               " fov=" + std::to_string(sample.camera.camera.fov_degrees) +
               " eye=" + std::to_string(sample.camera.camera.eye.x) + "," + std::to_string(sample.camera.camera.eye.y) +
               "," + std::to_string(sample.camera.camera.eye.z) + "\n         camera_matrix_sha256=" + camera_digest +
               "\n         view=[" + matrix_json(camera_matrices.view) + "]" + "\n         projection=[" +
               matrix_json(camera_matrices.projection) + "]\n";
    }
    return out;
}

}
}
