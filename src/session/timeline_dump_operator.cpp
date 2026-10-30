#include "core/switch.h"
#include "io/json_writer.h"
#include "operators/registry.h"
#include "report/digest.h"
#include "session/timeline.h"
#include "session/timeline_internal.h"
#include "session/identity_table.h"
#include "session/model_usage_cells.h"
#include "core/env.h"

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <system_error>
#include <vector>

namespace mmdm {
namespace {

using gui::kTimeBaseFloat;
using gui::kTimeBaseInteger;
using gui::run_timeline;
using gui::SessionFiles;
using gui::TimelineRequest;
using gui::TimelineRequestStep;
using gui::TimelineRun;
using gui::TimelineStepKind;
using gui::timeline_run_json;
using gui::world_start_point_for;

std::string cache_row_text(const std::vector<long long> &rows) {
    std::string text;
    for (std::size_t at = 0; at < rows.size(); at++)
        text += (at == 0 ? "" : ",") + std::to_string(rows[at]);
    return text.empty() ? std::string("-") : text;
}

std::string hex_word(std::uint64_t value) {
    char text[19];
    std::snprintf(text, sizeof(text), "0x%016llx", static_cast<unsigned long long>(value));
    return std::string(text);
}

bool parse_int(const std::string &text, long long &out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0')
        return false;
    out = value;
    return true;
}

bool parse_float(const std::string &text, float &out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const float value = std::strtof(text.c_str(), &end);
    if (end == nullptr || *end != '\0')
        return false;
    out = value;
    return true;
}

std::string value_of(const Params &params, const char *name) {
    const auto it = params.find(name);
    return it == params.end() ? std::string() : it->second;
}

bool names(const Params &params, const char *name) { return params.find(name) != params.end(); }

std::string start_help() {
    char buffer[160];
    std::snprintf(buffer, sizeof(buffer), "the first frame of the range this run evaluates (default %d)",
                  TimelineRequest().start_frame);
    return std::string(buffer);
}

std::string aspect_help() {
    char buffer[220];
    std::snprintf(buffer, sizeof(buffer), "the picture aspect the session camera matrix uses (default %g = 1280/800)",
                  static_cast<double>(TimelineRequest().camera_aspect));
    return std::string(buffer);
}

std::string preview_help() {
    return std::string("which preview this session is in: '") + kPreviewExport +
           "' runs the world continuously from the start frame to the frame asked for (bit-for-bit reproducible;"
           " what delivery and criteria read), '" +
           kPreviewRealTime +
           "' continues from the state it has and no scrub resets it, backwards included (the one you look at)."
           " Not given: the export preview (this run opens its own session: there is no host's live cell to read)";
}

std::string request_from_params(const Params &params, TimelineRequest &request, SessionFiles &files) {
    if (names(params, "model"))
        files.model = value_of(params, "model");
    if (names(params, "motion"))
        files.motion = value_of(params, "motion");
    if (names(params, "project-load"))
        request.project_load_path = value_of(params, "project-load");
    if (names(params, "project-save"))
        request.project_save_path = value_of(params, "project-save");
    if (names(params, "project-write-motion"))
        request.project_motion_out = value_of(params, "project-write-motion");
    if (names(params, "project-write-graph"))
        request.project_graph_out = value_of(params, "project-write-graph");
    if (names(params, "profile"))
        request.profile = value_of(params, "profile");
    if (names(params, "ik-graph"))
        request.ik_graph_path = value_of(params, "ik-graph");
    if (names(params, "no-frame-cache")) {
        Switch cache_switch = Switch::On;
        if (!parse_switch_or_default(value_of(params, "no-frame-cache"), Switch::On, &cache_switch)) {
            return "timeline_dump needs --no-frame-cache as a switch (" + switch_expectation() + "); nothing was done";
        }
        request.frame_cache = cache_switch != Switch::On;
    }
    if (names(params, "world-snapshots")) {
        Switch snapshot_switch = Switch::On;
        if (!parse_switch_or_default(value_of(params, "world-snapshots"), Switch::On, &snapshot_switch)) {
            return "timeline_dump needs --world-snapshots as a switch (" + switch_expectation() + "); nothing was done";
        }
        request.world_snapshots = snapshot_switch == Switch::On;
    }
    if (names(params, "preview")) {
        const std::string text = value_of(params, "preview");
        gui::WorldStartPoint point = gui::WorldStartPoint::StartFrame;
        if (!world_start_point_for(text, &point)) {
            return "timeline_dump needs --preview " + std::string(kPreviewExport) + " or " + kPreviewRealTime +
                   " (the two starting points of the world), got '" + text + "'; nothing was done";
        }
        request.preview = text;
    }

    if (names(params, "start") || names(params, "end") || names(params, "substeps")) {
        for (const char *const name : {"start", "end", "substeps"}) {
            if (!names(params, name))
                continue;
            const std::string text = value_of(params, name);
            const std::string flag = std::string("--") + name;
            long long number = 0;
            if (!parse_int(text, number)) {
                return "timeline_dump needs a decimal integer after " + flag + ", got '" + text + "'; nothing was done";
            }
            if (flag == "--substeps") {
                if (number < 1 || number > 1024) {
                    return "timeline_dump needs --substeps in [1, 1024], got '" + text + "'; nothing was done";
                }
                request.substeps = static_cast<int>(number);
                continue;
            }
            if (number < 0) {
                return "timeline_dump does not take a negative " + flag + " (the timeline counts whole frames), got '" +
                       text + "'; nothing was done";
            }
            if (flag == "--start") {
                request.start_frame = static_cast<int>(number);
            } else {
                request.end_frame = static_cast<int>(number);
                //   点了名的末尾是这一次运行的一格事实：装动作不许把它推走。
                request.end_pinned = true;
            }
        }
    }
    if (names(params, "camera-aspect")) {
        const std::string text = value_of(params, "camera-aspect");
        float aspect = 0.0f;
        if (!parse_float(text, aspect) || !(aspect > 0.0f)) {
            return "timeline_dump needs --camera-aspect as a number > 0 (width over height, for example 1.6),"
                   " got '" +
                   text + "': a bad aspect is never clamped silently; nothing was done";
        }
        request.camera_aspect = aspect;
    }
    if (names(params, "scrub")) {
        const std::string text = value_of(params, "scrub");
        std::size_t begin = 0;
        while (begin <= text.size()) {
            const std::size_t comma = text.find(',', begin);
            const std::string piece =
                text.substr(begin, comma == std::string::npos ? std::string::npos : comma - begin);
            long long frame = 0;
            if (!parse_int(piece, frame) || frame < 0) {
                return "timeline_dump needs --scrub as non-negative decimal frames, comma separated (for example"
                       " 0,1,2,30); got '" +
                       piece + "'; nothing was done";
            }
            TimelineRequestStep step;
            step.kind = TimelineStepKind::Scrub;
            step.first = static_cast<FrameIndex>(frame);
            step.last = step.first;
            request.steps.push_back(step);
            if (comma == std::string::npos)
                break;
            begin = comma + 1;
        }
    }
    if (names(params, "play")) {
        const std::string text = value_of(params, "play");
        const std::size_t dash = text.find('-', 1);
        long long first = 0;
        long long last = 0;
        const std::string head = dash == std::string::npos ? text : text.substr(0, dash);
        const std::string tail = dash == std::string::npos ? std::string() : text.substr(dash + 1);
        if (!parse_int(head, first) || !parse_int(tail, last) || first < 0 || last < first) {
            return "timeline_dump needs --play as <first>-<last> (two non-negative integers, last >= first); got"
                   " '" +
                   text + "'; nothing was done";
        }
        TimelineRequestStep step;
        step.kind = TimelineStepKind::Play;
        step.first = static_cast<FrameIndex>(first);
        step.last = static_cast<FrameIndex>(last);
        request.steps.push_back(step);
    }
    if (names(params, "edit-key")) {
        const std::string text = value_of(params, "edit-key");
        const std::string expectation =
            "timeline_dump needs --edit-key as <the frame this run stands on>:<the frame the key names>:<the bone>:"
            "<x,y,z>, for example 3:3:bone.arm:0,1,0, got '" +
            text + "'; nothing was done";
        const std::size_t first = text.find(':');
        const std::size_t second = first == std::string::npos ? std::string::npos : text.find(':', first + 1);
        const std::size_t third = second == std::string::npos ? std::string::npos : text.find(':', second + 1);
        if (third == std::string::npos)
            return expectation;
        long long at = 0;
        long long key_frame = 0;
        if (!parse_int(text.substr(0, first), at) || at < 0)
            return expectation;
        if (!parse_int(text.substr(first + 1, second - first - 1), key_frame) || key_frame < 0)
            return expectation;
        const std::string bone = text.substr(second + 1, third - second - 1);
        if (bone.empty())
            return expectation;
        Vec3 translation;
        const std::string value = text.substr(third + 1);
        std::size_t begin = 0;
        float read[3] = {0.0f, 0.0f, 0.0f};
        for (int axis = 0; axis < 3; axis++) {
            const std::size_t comma = value.find(',', begin);
            const bool last = axis == 2;
            if (last != (comma == std::string::npos))
                return expectation;
            const std::string piece =
                value.substr(begin, comma == std::string::npos ? std::string::npos : comma - begin);
            if (!parse_float(piece, read[axis]))
                return expectation;
            if (comma == std::string::npos)
                break;
            begin = comma + 1;
        }
        translation = Vec3{read[0], read[1], read[2]};
        request.edit_key.present = true;
        request.edit_key.at = static_cast<FrameIndex>(at);
        request.edit_key.frame = static_cast<FrameIndex>(key_frame);
        request.edit_key.bone = bone;
        request.edit_key.translation = translation;
    }
    if (names(params, "digest")) {
        const std::string text = value_of(params, "digest");
        std::size_t begin = 0;
        while (begin <= text.size()) {
            const std::size_t comma = text.find(',', begin);
            const std::string piece =
                text.substr(begin, comma == std::string::npos ? std::string::npos : comma - begin);
            long long frame = 0;
            if (!parse_int(piece, frame) || frame < 0) {
                return "timeline_dump needs --digest as non-negative decimal frames, comma separated (for example"
                       " 5 or 5,7), the frames whose whole-model content digest this run has to hand over; got '" +
                       piece + "'; nothing was done";
            }
            request.digest_frames.push_back(static_cast<FrameIndex>(frame));
            if (comma == std::string::npos)
                break;
            begin = comma + 1;
        }
    }
    if (request.steps.empty()) {
        TimelineRequestStep step;
        step.kind = TimelineStepKind::Scrub;
        step.first = static_cast<FrameIndex>(request.start_frame);
        step.last = step.first;
        request.steps.push_back(step);
    }

    if (const char *corrupt = mmdm::environment("MMDM_TIMELINE_CACHE_CORRUPT");
        corrupt != nullptr && *corrupt != '\0') {
        request.cache_corrupt = corrupt;
        if (request.cache_corrupt != "off-by-one" && request.cache_corrupt != "stale-pose" &&
            request.cache_corrupt != "stale-entry") {
            return "timeline_dump cannot read $MMDM_TIMELINE_CACHE_CORRUPT='" + request.cache_corrupt +
                   "': only 'off-by-one' / 'stale-pose' / 'stale-entry' are known; nothing was done";
        }
    }
    if (const char *base = mmdm::environment("MMDM_TIMELINE_TIME_BASE"); base != nullptr && *base != '\0') {
        request.time_base = base;
        if (request.time_base != kTimeBaseInteger && request.time_base != kTimeBaseFloat) {
            return "timeline_dump cannot read $MMDM_TIMELINE_TIME_BASE='" + request.time_base + "': only '" +
                   kTimeBaseInteger + "' and '" + kTimeBaseFloat + "' are known; nothing was done";
        }
    }
    if (const char *write = mmdm::environment("MMDM_TIMELINE_WRITE_EDIT"); write != nullptr && *write != '\0') {
        long long frame = 0;
        if (!parse_int(write, frame) || frame < 0) {
            return "timeline_dump cannot read $MMDM_TIMELINE_WRITE_EDIT='" + std::string(write) +
                   "': it is the frame at which one key gets written, a non-negative integer; nothing was done";
        }
        request.write_edit_frame = static_cast<int>(frame);
    }

    if (!request.project_load_path.empty()) {
        const char *conflict = nullptr;
        if (!files.model.empty())
            conflict = "model";
        else if (!files.motion.empty())
            conflict = "motion";
        else if (!request.ik_graph_path.empty())
            conflict = "ik-graph";
        else if (names(params, "start"))
            conflict = "start";
        else if (names(params, "end"))
            conflict = "end";
        else if (names(params, "profile"))
            conflict = "profile";
        else if (names(params, "substeps"))
            conflict = "substeps";
        else if (names(params, "camera-aspect"))
            conflict = "camera-aspect";
        else if (names(params, "no-frame-cache"))
            conflict = "no-frame-cache";
        if (conflict != nullptr) {
            return "timeline_dump cannot take --" + std::string(conflict) +
                   " together with --project-load: every session-source parameter (model / motion / profile /"
                   " substeps / start / end / ik-graph / frame cache / camera aspect) is inside that project"
                   " file, and two sources would drift; change the project file instead, or open a session from"
                   " --model; nothing was done";
        }
    }
    if (request.substeps > 0 && request.profile == "none") {
        return "timeline_dump cannot take --substeps with --profile none: without a stepper not one substep"
               " runs, so the result is bit for bit the same as leaving --substeps out; give --profile"
               " <name|path> or drop --substeps; nothing was done";
    }
    if (files.model.empty() && request.project_load_path.empty()) {
        return "timeline_dump needs --model <file.pmx> or --project-load <file.json>: every frame this run"
               " reports is one the evaluator computed, and with no model there is no data; nothing was done";
    }
    return {};
}

bool write_report(const std::string &path, const std::string &text, std::string *problem) {
    std::string error;
    if (!gui::timeline_detail::write_binary_file(path, text.data(), text.size(), &error)) {
        *problem = "timeline_dump: " + error;
        return false;
    }
    std::error_code fs_error;
    const auto on_disk = std::filesystem::file_size(std::filesystem::u8path(path), fs_error);
    if (fs_error || on_disk != text.size()) {
        *problem =
            "timeline_dump wrote '" + path + "' but the product on disk is " +
            (fs_error ? std::string("unreadable (" + fs_error.message() + ")") : std::to_string(on_disk) + " bytes") +
            " while the report it wrote is " + std::to_string(text.size()) + " bytes";
        return false;
    }
    return true;
}

}

Operator make_timeline_dump_operator() {
    Operator op{"timeline_dump", {kWayExecute, false, false, OperatorVisibility::Internal, true}};
    op.summary =
        "run the timeline headlessly on its own session and write the data it would display as one JSON"
        " report: every request's frame identity and pose watermark, cache hit or miss, where the"
        " physics world stopped and whether it was rebuilt; the frames this run was told to name with --digest"
        " also carry their whole-model content digest, which is computed for those frames only; the answer names"
        " the file it wrote (path, bytes, sha256) instead of carrying the report";
    op.params = {
        {"output", true, "where that JSON report is written", "", ParamType::Text},
        {"model", false,
         "the model (.pmx) the geometry comes from; the evaluator's own skinning produces every vertex, normal"
         " and bone position a named content digest covers",
         "", ParamType::Text},
        {"motion", false, "the motion (.vmd) to play; a camera track inside it is the session's camera source too", "",
         ParamType::Text},
        {"start", false, start_help(), "", ParamType::Integer},
        {"profile", false, "the physics profile by name or path, or none for pure FK/IK with no stepping at all", "",
         ParamType::Text},
        {"substeps", false,
         "physics substeps per frame; not given means the profile's own default, and a profile of none steps"
         " nothing at all",
         "", ParamType::Integer},
        {"end", false, "the last frame of the range (default: the motion's last frame)", "", ParamType::Integer},
        {"ik-graph", false,
         "the constraint graph (.ikgraph) this session holds; without it a grab cannot tell which chain it is about",
         "", ParamType::Text},
        {"project-load", false,
         "open the session from this project file instead; every other session-source parameter is inside that"
         " file, so it is refused together with them",
         "", ParamType::Text},
        {"preview", false, preview_help(), "", ParamType::Text},
        {"no-frame-cache", false,
         "turn the frame cache off (giving it is 'on'; write --no-frame-cache=off to leave it on); it is only an"
         " accelerator and every byte of the result stays the same",
         "", ParamType::Switch},
        {"world-snapshots", false,
         "whether the physics world keeps snapshots of itself (giving it is 'on'; --world-snapshots=off turns them"
         " off). On, a scrub that goes back puts the world back on the newest snapshot before the frame and only"
         " replays the tail; off, the world is rebuilt from the start frame and runs every frame again. The bytes"
         " of a frame are the same either way - the account says how many frames were replayed",
         "", ParamType::Switch},
        {"camera-aspect", false, aspect_help(), "", ParamType::Number},
        {"digest", false,
         "the frames whose whole-model content digest this run names, comma separated (for example 5 or 5,7)."
         " A content digest is computed only when a request names it: without this parameter the run computes"
         " none, and a named frame the run never stands on is refused by name",
         "", ParamType::Text},
        {"edit-key", false,
         "the one key this run writes, as <the frame it stands on>:<the frame the key names>:<the bone>:<x,y,z>"
         " (for example 3:3:bone.arm:0,1,0): it goes through the same write-back seam the window writes through, on"
         " the first model whose skeleton has that bone, and the frames after it are computed from that edit. The"
         " edit data of a run that was asked for a key moves by exactly that key, which the report names; without"
         " this parameter the run writes nothing at all",
         "", ParamType::Text},
        {"scrub", false, "frames to scrub to, in the order given, comma separated (for example 0,1,2,30)", "",
         ParamType::Text},
        {"play", false, "first-last frames to play through, one frame at a time (for example 0-40)", "",
         ParamType::Text},
        {"project-save", false,
         "after the run, write the session's current state to this project file (saving is not undoable)", "",
         ParamType::Text},
        {"project-write-motion", false, "write the session's motion as VMD bytes to this path", "", ParamType::Text},
        {"project-write-graph", false,
         "write the session's constraint graph to this path (refused by name when the session holds no graph)", "",
         ParamType::Text},
    };
    op.execute = [](const Params &params) -> OperatorResult {
        OperatorResult result;
        const auto output = params.find("output");
        if (output == params.end() || output->second.empty()) {
            result.refuse("timeline_dump requires --output <file>");
            return result;
        }
        TimelineRequest request;
        SessionFiles files;
        if (const std::string problem = request_from_params(params, request, files); !problem.empty()) {
            result.refuse(problem);
            return result;
        }

        const TimelineRun run = run_timeline(request, files);
        const std::string json = timeline_run_json(run);
        std::string write_problem;
        std::string sha256;
        long long bytes = 0;
        const bool written = (run.ok || !run.samples.empty()) && write_report(output->second, json, &write_problem);
        if (written) {
            bytes = static_cast<long long>(json.size());
            sha256 = sha256_of_text(json);
        }
        for (const std::string &line : run.log)
            result.log.push_back(line);
        if (!write_problem.empty())
            result.log.push_back(log_line(LogLevel::Fail, write_problem));
        if (written) {
            OperatorOutput product;
            product.role = "timeline_dump";
            product.path = output->second;
            product.bytes = bytes;
            product.sha256 = sha256;
            result.outputs.push_back(product);
        }
        if (!run.ok) {
            result.ok = false;
            if (!run.error.empty())
                result.log.push_back(log_line(LogLevel::Fail, run.error));
            return result;
        }
        if (!written) {
            result.ok = false;
            return result;
        }

        std::string summary =
            "timeline dump: wrote '" + output->second + "' (" + std::to_string(bytes) + " bytes, sha256 " + sha256 +
            ") | model=" + (run.model_path.empty() ? std::string("<none>") : run.model_path) +
            " motion=" + (run.motion_path.empty() ? std::string("<none>") : run.motion_path) + " frames " +
            std::to_string(run.start_frame) + ".." + std::to_string(run.end_frame) + " fps=" + std::to_string(run.fps) +
            " requests=" + std::to_string(run.samples.size()) + " evaluations=" + std::to_string(run.evaluations) +
            " cache_hits=" + std::to_string(run.cache_hits) + " cache_misses=" + std::to_string(run.cache_misses) +
            " rewinds=" + std::to_string(run.rewinds) + " frame_cache=" + (run.frame_cache ? "on" : "off") +
            " edit_unchanged=" + (run.edit_unchanged ? "true" : "false") +
            " edit_records=" + std::to_string(run.edit_records_after) + " " +
            gui::model_usage_columns(run.model_usage, run.usage_totals) +
            " ik_half_pose_copies=" + std::to_string(run.ik_half_pose_copies) +
            " ik_half_sampler_builds=" + std::to_string(run.ik_half_sampler_builds) +
            " ik_half_controller_samples=" + std::to_string(run.ik_half_controller_samples) +
            " internal_ik_hierarchy_builds=" + std::to_string(run.internal_ik_hierarchy_builds) +
            " internal_ik_pose_copies=" + std::to_string(run.internal_ik_pose_copies) +
            " asset_parses=" + std::to_string(run.asset_parses) +
            " asset_parse_hits=" + std::to_string(run.asset_parse_hits) +
            " asset_bytes_shared=" + std::to_string(run.asset_bytes_shared) +
            " asset_bytes_exclusive=" + std::to_string(run.asset_bytes_exclusive) +
            " identities=" + std::to_string(mmdm::identity_table().size()) + " world_inputs=0x" +
            hex_word(run.world_inputs_digest) + " world_substeps=" + std::to_string(run.world_substeps) +
            " world_snapshots=" + std::to_string(run.world_snapshots) +
            " world_snapshot_interval=" + std::to_string(run.world_snapshot_interval) +
            " world_restores=" + std::to_string(run.world_restores) +
            " world_restored_frame=" + std::to_string(run.world_restored_frame) +
            " world_replayed=" + std::to_string(run.world_replayed_frames) +
            " world_edits_touched=" + std::to_string(run.world_edits_touched) +
            " world_edits_untouched=" + std::to_string(run.world_edits_untouched) +
            " edit_key=" + (run.edit_key.empty() ? std::string("-") : run.edit_key) +
            " world_builds=" + std::to_string(run.world_builds) +
            " report_builds_bodies=" + std::to_string(run.report_builds.bodies) +
            " report_builds_joints=" + std::to_string(run.report_builds.joints) +
            " report_builds_bones=" + std::to_string(run.report_builds.bones) +
            " box_snapshots=" + std::to_string(run.box_snapshots) +
            " joint_geometry_builds=" + std::to_string(run.joint_geometry_builds) +
            " joint_geometry_reuses=" + std::to_string(run.joint_geometry_reuses) +
            (run.world_snapshot_measured ? " world_snapshot_bytes=" + std::to_string(run.world_snapshot_bytes.total()) +
                                               " world_snapshot_retained=" + std::to_string(run.world_snapshot_retained)
                                         : std::string()) +
            " cache_hits_by_model=" + cache_row_text(run.cache_hits_by_model) +
            " cache_invalidations_by_model=" + cache_row_text(run.cache_invalidations_by_model);
        result.log.push_back(log_line(LogLevel::Ok, summary));
        result.ok = true;
        return result;
    };
    return op;
}

}
