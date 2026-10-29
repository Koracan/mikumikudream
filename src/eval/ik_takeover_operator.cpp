#include "eval/ik_cli_text.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "eval/vmd_draft.h"
#include "io/nanoem_support.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "io/text_encoding.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <set>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace {

OperatorResult fail(const std::string &message) {
    OperatorResult result;
    result.ok = false;
    const std::string line = log_line(LogLevel::Fail, message);
    result.log.push_back(line);
    std::cerr << line << std::endl;
    return result;
}

OperatorResult fail_quiet(const std::string &message) {
    OperatorResult result;
    result.ok = false;
    result.log.push_back(log_line(LogLevel::Fail, message));
    return result;
}

bool read_text_file(const std::string &path, std::string &text, std::string &error) {
    std::ifstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary);
    if (!file) {
        error = "cannot open for reading: " + path;
        return false;
    }
    std::ostringstream buffer;
    buffer << file.rdbuf();
    text = buffer.str();
    return true;
}

const std::string *present(const Params &params, const char *key) {
    const auto it = params.find(key);
    if (it == params.end() || it->second.empty())
        return nullptr;
    return &it->second;
}

std::string ik_takeover_flag_scope_error(const Params &params, const Way way) {
    if (way == Way::Invoke) {
        for (const char *key : {"model", "motion", "bindings", "output"}) {
            if (present(params, key) != nullptr) {
                return std::string("ik_takeover: --") + key +
                       " is not accepted by the interactive entry: the model, "
                       "the motion and the constraint graph come from the SESSION (the graph is the session's own "
                       "object -- the session holds it, not the Scene and not the seam), "
                       "and the product is the host's to save. The file you named would be silently ignored, so this "
                       "refuses instead";
            }
        }
        if (present(params, "frames") != nullptr) {
            return "ik_takeover: --frames is not accepted by the interactive entry: one grab is ONE frame (the "
                   "gesture's granularity is the frame the user is on). Range/whole-motion keying goes through the "
                   "headless entry, which owns the file";
        }
        if (present(params, "goal") != nullptr) {
            return "ik_takeover: --goal is not accepted by the interactive entry, and that is the point of the "
                   "channel: the goal point IS the controller's own key (MMD's own semantics: the target is the "
                   "world position of that bone), so a second copy in the request would be a second source of truth. "
                   "The grab keys the controller itself; this entry only makes sure that key exists";
        }
        return {};
    }
    if (present(params, "chain") != nullptr) {
        return "ik_takeover: --chain belongs to the INTERACTIVE entry (one grabbed controller on one frame). The "
               "headless entry keys every controller of the graph (which is what makes 'carry every intersecting "
               "constraint' a construction property); naming one chain here would be silently ignored, so this "
               "refuses instead";
    }
    return {};
}

//   这一条借了会话写回一条控制器键：它自己不落账，由会话记下这一次调用做了什么。
void note_the_call(InteractionContext &ctx, const std::string &command, const OperatorResult &answer) {
    if (ctx.session != nullptr)
        ctx.session->note_what_this_call_did(command, answer);
}

bool has_key_at(const Motion &motion, const std::string &bone, FrameIndex frame) {
    for (const BoneTrack &track : motion.bone_tracks) {
        if (track.bone_name != bone)
            continue;
        for (const BoneKeyframe &key : track.keyframes) {
            if (key.frame == frame)
                return true;
        }
    }
    return false;
}

OperatorResult key_one_controller(InteractionContext &ctx, const Scene &scene, std::size_t model_index,
                                  const IkConstraint &constraint, FrameIndex frame) {
    const std::string controller = ik_constraint_controller_name(constraint);
    if (controller.empty()) {
        return fail_quiet("ik_takeover: the constraint '" + constraint.name +
                          "' has an explicit goal point, so there is no controller to key on frame " +
                          std::to_string(frame) + " -- nothing was written");
    }
    if (scene.models[model_index].skeleton().find(controller) < 0) {
        return fail_quiet("ik_takeover: the constraint '" + constraint.name + "' hangs off the controller '" +
                          controller +
                          "', which is not a bone of this model and this build has no controller store "
                          "yet: the value has no home, so nothing was written");
    }
    if (has_key_at(scene.models[model_index].motion, controller, frame)) {
        OperatorResult result;
        result.ok = true;
        result.changed_edit_data = false;
        result.log.push_back(
            log_line(LogLevel::Info, "ik_takeover.key: frame=" + std::to_string(frame) + " controller='" + controller +
                                         "' already carries a key there (this frame is driven by that key)"));
        return result;
    }
    BoneKeyEdit edit;
    edit.model = model_index;
    edit.bone = controller;
    edit.frame = frame;
    const EditOutcome outcome = apply_bone_key_edit(ctx, BoneKeyEditKind::Set, edit);
    OperatorResult result;
    result.ok = outcome.ok;
    result.changed_edit_data = outcome.changed;
    if (!outcome.ok) {
        result.log.push_back(log_line(LogLevel::Fail, "ik_takeover: " + outcome.message));
        return result;
    }
    result.log.push_back(log_line(LogLevel::Info, "ik_takeover.key: frame=" + std::to_string(frame) + " controller='" +
                                                      controller + "' -> key written (the controller's own value)"));
    return result;
}

void merge(OperatorResult &target, const OperatorResult &source) {
    target.ok = target.ok && source.ok;
    target.changed_edit_data = target.changed_edit_data || source.changed_edit_data;
    for (const std::string &line : source.log)
        target.log.push_back(line);
}

OperatorResult run_ik_takeover_invoke_here(const Params &params, InteractionContext &ctx) {
    OperatorResult result;
    const auto info = [&result](const std::string &text) { result.log.push_back(log_line(LogLevel::Info, text)); };

    const std::string *chain = present(params, "chain");
    if (chain == nullptr) {
        return fail_quiet(
            "ik_takeover: the interactive entry needs --chain <the controller you grabbed>: name the IK bone "
            "itself (or the constraint's name / index). Without it there is no way to tell which chain this "
            "gesture is about");
    }
    const std::string *frame_text = present(params, "frame");
    if (frame_text == nullptr) {
        return fail_quiet("ik_takeover: the interactive entry needs --frame <N> (the frame the user is on)");
    }
    long long frame_value = 0;
    if (!ik_parse_int(*frame_text, frame_value) || frame_value < 0 || frame_value > 0x7fffffffLL) {
        return fail_quiet("ik_takeover: --frame must be an integer in [0, 2147483647], got '" + *frame_text + "'");
    }
    const FrameIndex frame = static_cast<FrameIndex>(frame_value);

    if (ctx.scene == nullptr) {
        return fail_quiet(
            "ik_takeover: the interactive context carries no scene (ctx.scene == nullptr), so there is nothing "
            "to take over -- refusing instead of exiting 0 on a takeover that never happened");
    }
    if (ctx.active_model >= ctx.scene->models.size()) {
        return fail_quiet("ik_takeover: model index " + std::to_string(ctx.active_model) +
                          " is out of range: the scene has " + std::to_string(ctx.scene->models.size()) +
                          " model instance(s)");
    }
    if (ctx.ik_graph == nullptr) {
        return fail_quiet(
            "ik_takeover: this session carries NO constraint graph (InteractionContext::ik_graph == nullptr): "
            "the graph is the SESSION's object (held next to the Scene, persisted as the "
            "existing .ikgraph text, never inside the Scene and never inside the edit request). Derive one "
            "with ik_graph_from_model / fk_to_ik and hand it to the session; refusing instead of pretending "
            "the frame was taken over");
    }
    ModelInstance &model = ctx.scene->models[ctx.active_model];
    if (frame > model.motion.max_frame) {
        return fail_quiet("ik_takeover: frame " + std::to_string(frame) + " is outside [0, " +
                          std::to_string(model.motion.max_frame) +
                          "] (the session motion's max frame): extending a motion's "
                          "span is a separate operation -- nothing was written");
    }

    std::size_t constraint = 0;
    BoneIndex ik_bone = -1;
    std::string error;
    if (!ik_takeover_resolve_subject(*ctx.ik_graph, model.skeleton(), *chain, constraint, ik_bone, error)) {
        return fail_quiet("ik_takeover: " + error + " (nothing was written)");
    }

    MotionSampler sampler(model);
    SampledMotion sampled;
    sampled.resize(model);
    sampler.sample(frame, sampled);
    if (!ik_switch_on(sampled, ik_bone)) {
        return fail_quiet(ik_takeover_ik_off_message(model.skeleton(), *ctx.ik_graph, constraint, ik_bone, frame));
    }

    OperatorResult keyed =
        key_one_controller(ctx, *ctx.scene, ctx.active_model, ctx.ik_graph->constraints[constraint], frame);
    merge(result, keyed);
    if (!keyed.ok)
        return result;

    char buffer[2048];
    std::snprintf(buffer, sizeof(buffer),
                  "ik_takeover.invoke: active_model=%zu chain_requested='%s' constraint=%zu name=%s controller=%d(%s) "
                  "frame=%d wrote_key=%s",
                  ctx.active_model, chain->c_str(), constraint, ctx.ik_graph->constraints[constraint].name.c_str(),
                  ik_bone, ik_bone_label(model.skeleton(), ik_bone).c_str(), frame,
                  keyed.changed_edit_data ? "true" : "false");
    info(buffer);
    std::snprintf(buffer, sizeof(buffer),
                  "ik_takeover: frame %d is driven by the controller %s on model '%s'; that controller's own key is "
                  "the whole record -- the constraint graph was not touched, and neither was any file on disk",
                  frame, ik_bone_label(model.skeleton(), ik_bone).c_str(), model.name.c_str());
    result.log.push_back(log_line(LogLevel::Ok, buffer));
    return result;
}

OperatorResult run_ik_takeover_invoke(const Params &params, InteractionContext &ctx) {
    const OperatorResult answer = run_ik_takeover_invoke_here(params, ctx);
    note_the_call(ctx, "ik_takeover", answer);
    return answer;
}

OperatorResult run_ik_takeover_execute(const Params &params) {
    OperatorResult result;
    const auto info = [&result](const std::string &text) { result.log.push_back(log_line(LogLevel::Info, text)); };
    const auto param = [&params](const char *name) -> std::string {
        const auto it = params.find(name);
        return it == params.end() ? std::string() : it->second;
    };

    if (!param("goal").empty()) {
        return fail("ik_takeover: --goal is gone: the goal point is the controller's own key, not a number on the "
                    "command line. Write the key you mean with motion_set_key (--bone <the controller> "
                    "--translation x,y,z) and run this entry on that motion -- it only makes sure the key exists at "
                    "the frames you name, so a second copy of the goal here would be a second source of truth and "
                    "is refused instead -- nothing was written");
    }

    const std::string model_path = param("model");
    const std::string bindings_path = param("bindings");
    const std::string motion_path = param("motion");
    if (model_path.empty() || bindings_path.empty()) {
        std::string missing;
        if (model_path.empty())
            missing += " --model <pmx>";
        if (bindings_path.empty())
            missing += " --bindings <path> (written by fk_to_ik / ik_graph_from_model)";
        return fail("ik_takeover: the headless entry needs" + missing +
                    ". (They are optional in the shared parameter table because the INTERACTIVE entry takes the "
                    "model and the constraint graph from the session and refuses these flags; nothing was written.)");
    }
    if (motion_path.empty()) {
        return fail("ik_takeover: the headless entry needs --motion <vmd>: what this entry does is make sure the "
                    "graph's controllers carry a key on the frames you name, and a frame is driven by a controller "
                    "when THIS motion has that controller's key -- without the motion there is nothing to read and "
                    "nothing to write");
    }

    const std::string frame_text = ik_trim(param("frame"));
    const std::string frames_text = ik_trim(param("frames"));
    if (frame_text.empty() == frames_text.empty()) {
        return fail("give exactly one of --frame <N> and --frames <spec> (" +
                    std::string(frame_text.empty() && frames_text.empty() ? "neither was given" : "both were given") +
                    ")");
    }
    std::vector<FrameIndex> frames;
    std::string parse_error;
    if (!frame_text.empty()) {
        if (!ik_parse_frame_spec(frame_text, frames, parse_error))
            return fail("--frame: " + parse_error);
        if (frames.size() != 1)
            return fail("--frame expects exactly one frame number, got '" + frame_text + "'");
    } else if (frames_text != "all" && !ik_parse_frame_spec(frames_text, frames, parse_error)) {
        return fail("--frames: " + parse_error);
    }
    if (frames.empty() && frames_text != "all")
        return fail("--frames: no frame was given");

    ModelInstance model;
    std::string error;
    LoadStats load_stats;
    if (!load_model_file(model_path, model, error, &load_stats)) {
        return fail("cannot read model '" + model_path + "': " + error);
    }
    std::string text;
    if (!read_text_file(bindings_path, text, error))
        return fail(error);
    IkConstraintGraph graph;
    if (!ik_constraint_graph_from_text(text, graph, error)) {
        return fail("cannot read the constraint graph '" + bindings_path + "': " + error);
    }
    if (graph.constraints.empty()) {
        return fail("the constraint graph '" + bindings_path +
                    "' has no constraint at all: there is no controller to key (run fk_to_ik / ik_graph_from_model "
                    "first)");
    }
    if (!ik_constraint_graph_matches_model(graph, model, error)) {
        return fail("the constraint graph '" + bindings_path + "' does not match '" + model_path + "': " + error);
    }

    std::vector<std::uint8_t> source_bytes;
    if (!nanoem_support::read_binary_file(motion_path, source_bytes, error))
        return fail("cannot read the motion '" + motion_path + "': " + error);
    Motion camera_motion;
    MotionLoadStats motion_stats;
    if (!load_motion_file(motion_path, model, camera_motion, error, &motion_stats))
        return fail("cannot read the motion '" + motion_path + "': " + error);
    for (const SceneWarning &warning : model.warnings)
        result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));

    if (frames_text == "all") {
        const FrameIndex last_frame = model.motion.max_frame;
        if (last_frame < 0)
            return fail("--frames all: the motion '" + motion_path +
                        "' carries no keyframe at all, so there is no "
                        "frame to key");
        frames.clear();
        for (FrameIndex frame = 0; frame <= last_frame; frame++)
            frames.push_back(frame);
        char buffer[1024];
        std::snprintf(buffer, sizeof(buffer),
                      "ik_takeover.all: motion='%s' max_frame=%d -> frames=[0..%d] (%zu frame(s)) -- every one of them "
                      "is driven by the graph's controllers once this entry is done",
                      motion_path.c_str(), last_frame, last_frame, frames.size());
        info(buffer);
    }

    Scene scene;
    scene.timeline.start = 0;
    scene.timeline.end = model.motion.max_frame;
    scene.timeline.fps = kTimelineFPS;
    scene.models.push_back(std::move(model));
    InteractionContext ctx;
    ctx.scene = &scene;
    ctx.active_model = 0;
    ctx.journal = nullptr;

    //   先问一遍要不要写（只读），再判载体：判"只改了这几个键"必须在动手之前，否则那条判据看的是自己的改动。
    std::vector<std::pair<FrameIndex, const IkConstraint *>> todo;
    std::size_t already = 0;
    for (FrameIndex frame : frames) {
        if (frame > scene.models[0].motion.max_frame) {
            return fail("frame " + std::to_string(frame) + " is outside [0, " +
                        std::to_string(scene.models[0].motion.max_frame) +
                        "] (the motion's max frame): extending a motion's span is a separate operation -- "
                        "nothing was written");
        }
        for (const IkConstraint &constraint : graph.constraints) {
            const std::string controller = ik_constraint_controller_name(constraint);
            if (controller.empty())
                return fail("ik_takeover: the constraint '" + constraint.name +
                            "' has an explicit goal point, so there is no controller to key -- nothing was written");
            if (scene.models[0].skeleton().find(controller) < 0)
                return fail("ik_takeover: the constraint '" + constraint.name + "' hangs off the controller '" +
                            controller +
                            "', which is not a bone of this model and this build has no controller store "
                            "yet: the value has no home, so nothing was written");
            if (has_key_at(scene.models[0].motion, controller, frame))
                already++;
            else
                todo.push_back(std::make_pair(frame, &constraint));
        }
    }
    std::size_t written = todo.size();

    if (written == 0) {
        char buffer[512];
        std::snprintf(buffer, sizeof(buffer),
                      "ik_takeover: nothing to write -- %zu controller(s) on %zu frame(s) already carry their key "
                      "('%s' is untouched and no output was written)",
                      already, frames.size(), motion_path.c_str());
        result.ok = true;
        result.changed_edit_data = false;
        result.log.push_back(log_line(LogLevel::Ok, buffer));
        return result;
    }

    const std::string output_path = param("output");
    if (output_path.empty()) {
        return fail("ik_takeover: " + std::to_string(written) +
                    " controller key(s) have to be written, so this entry needs --output <vmd> (the source motion is "
                    "never rewritten in place -- nothing was written)");
    }

    const MotionReproduction carrier =
        reproduce_motion(scene.models[0], camera_motion, source_bytes, UnkeyedPlacement::Anchored);
    if (!carrier.ok)
        return fail("ik_takeover: cannot re-encode the source motion: " + carrier.error);
    for (const std::string &warning : carrier.warnings)
        result.log.push_back(log_line(LogLevel::Warn, "vmd: " + warning));
    if (!carrier.matches_source) {
        char buffer[1024];
        std::snprintf(buffer, sizeof(buffer),
                      "ik_takeover: motion_edit.source_not_reproducible: re-encoding the source motion WITHOUT any "
                      "edit gives %zu bytes against the source file's %zu, and the first difference is at byte %zu. "
                      "This entry promises that ONLY the controller keys you named change, so it refuses instead of "
                      "reordering keys or rewriting sections behind your back",
                      carrier.bytes.size(), source_bytes.size(), carrier.first_difference);
        return fail(buffer);
    }

    for (const std::pair<FrameIndex, const IkConstraint *> &work : todo) {
        const OperatorResult keyed = key_one_controller(ctx, scene, 0, *work.second, work.first);
        merge(result, keyed);
        if (!keyed.ok)
            return result;
    }

    const VmdDraft draft = draft_from_motion(scene.models[0], camera_motion, UnkeyedPlacement::Anchored);
    std::string write_error;
    std::vector<std::string> write_warnings;
    if (!io::write_vmd(output_path, draft.to_vmd_file(), &write_error, &write_warnings))
        return fail("ik_takeover: cannot write '" + output_path + "': " + write_error);
    for (const std::string &warning : write_warnings)
        result.log.push_back(log_line(LogLevel::Warn, "vmd: " + warning));

    char buffer[512];
    std::snprintf(buffer, sizeof(buffer),
                  "ik_takeover: %zu controller key(s) written over %zu frame(s) (%zu already there) -> '%s'; the "
                  "constraint graph and the source motion were not touched",
                  written, frames.size(), already, output_path.c_str());
    result.ok = true;
    result.log.push_back(log_line(LogLevel::Ok, buffer));
    return result;
}

}

Operator make_ik_takeover_operator() {
    Operator op{"ik_takeover", {kWayExecute | kWayInvoke, true, false, OperatorVisibility::Visible, false}};
    op.summary =
        "make sure the graph's controllers carry their own key on the frames you name (that key IS 'this frame is IK driven')";
    op.params = {
        {"model", false,
         "PMX/PMD file to read: the graph is checked against this model before any key is written, so a graph built for another model is refused. Needed on the command line; the window takes the model from the session",
         "", ParamType::Text, kWayExecute},
        {"bindings", false,
         "the constraint graph to read (written by fk_to_ik or ik_graph_from_model). Read only: this entry never rewrites it. Needed on the command line; the window takes the graph from the session",
         "", ParamType::Text, kWayExecute},
        {"motion", false,
         "the VMD motion whose controller keys decide what is already driven; the keys this entry has to add land in --output. Needed on the command line",
         "", ParamType::Text, kWayExecute},
        {"frame", false, "one frame to key, e.g. 12; give exactly one of --frame and --frames", "", ParamType::Integer,
         kWayExecute | kWayInvoke},
        {"frames", false,
         "a frame list or range: 0-30, 3,5,7-9 (sorted and deduplicated), or all for every frame of the motion given to --motion. Give exactly one of --frame and --frames",
         "", ParamType::Text, kWayExecute},
        {"output", false,
         "where the motion with the added controller keys is written. Not needed when every named controller already carries its key (then nothing is written at all)",
         "", ParamType::Text, kWayExecute},
        {"chain", false,
         "which chain this takeover is about (the window's grab-the-controller handle gesture): the controller's own name, a constraint name, or a constraint index. Only that gesture uses it",
         "", ParamType::Text, kWayInvoke},
        {"goal", false,
         "gone: the goal point is the controller's own key, so this entry refuses it by name (write the key with motion_set_key and hand the motion over instead)",
         "", ParamType::Numbers, kWayExecute},

    };
    op.rules_of_the_way = ik_takeover_flag_scope_error;
    op.context_requirements = kNeedsWindow | kNeedsSession | kNeedsIkConstraintGraph;
    op.execute = [](const Params &params) { return run_ik_takeover_execute(params); };
    op.invoke = [](const Params &params, InteractionContext &ctx) { return run_ik_takeover_invoke(params, ctx); };
    return op;
}

}
