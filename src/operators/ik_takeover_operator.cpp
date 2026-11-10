#include "core/log_line.h"
#include "eval/ik_cli_text.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"

#include <cstdio>
#include <iostream>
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

const std::string *present(const Params &params, const char *key) {
    const auto it = params.find(key);
    if (it == params.end() || it->second.empty())
        return nullptr;
    return &it->second;
}

std::string ik_takeover_flag_scope_error(const Params &params) {
    for (const char *key : {"model", "motion", "bindings", "output"}) {
        if (present(params, key) != nullptr) {
            return std::string("ik_takeover: --") + key +
                   " is not accepted by the interactive entry: the model, "
                   "the motion and the constraint graph come from the SESSION (the graph is the session's own "
                   "object -- the session holds it, not the edit data and not the seam), "
                   "and the product is the host's to save. The file you named would be silently ignored, so this "
                   "refuses instead";
        }
    }
    if (present(params, "frames") != nullptr) {
        return "ik_takeover: --frames is not accepted by the interactive entry: one grab is ONE frame (the "
               "gesture's granularity is the frame the user is on). Range/whole-motion keying belongs to the entry "
               "that owns the file, and this is not it";
    }
    if (present(params, "goal") != nullptr) {
        return "ik_takeover: --goal is not accepted by the interactive entry, and that is the point of the "
               "channel: the goal point IS the controller's own key (MMD's own semantics: the target is the "
               "world position of that bone), so a second copy in the request would be a second source of truth. "
               "The grab keys the controller itself; this entry only makes sure that key exists";
    }
    if (present(params, "chain") != nullptr) {
        return "ik_takeover: --chain belongs to the INTERACTIVE entry (one grabbed controller on one frame), and "
               "this is it: naming one chain here would be silently ignored, so this refuses instead";
    }
    return {};
}

//   这一条借了会话写回一条控制器键：它自己不落账，由会话记下这一次调用做了什么。
void note_the_call(WritingContext &ctx, const std::string &command, const OperatorResult &answer) {
    ctx.session.note_what_this_call_did(command, answer);
}

bool has_key_at(const MotionValue &motion, const std::string &bone, FrameIndex frame) {
    const BoneTrackValue *track = the_bone_track_named(motion, bone);
    return track != nullptr && track->keyframes.count_at(frame) != 0;
}

OperatorResult key_one_controller(WritingContext &ctx, const ModelAsset &asset, const MotionValue &motion,
                                  std::size_t model_index, const IkConstraint &constraint, FrameIndex frame,
                                  bool *wrote_key) {
    *wrote_key = false;
    const std::string controller = ik_constraint_controller_name(constraint);
    if (controller.empty()) {
        return fail_quiet("ik_takeover: the constraint '" + constraint.name +
                          "' has an explicit goal point, so there is no controller to key on frame " +
                          std::to_string(frame) + " -- nothing was written");
    }
    if (asset.skeleton.find(controller) < 0) {
        return fail_quiet("ik_takeover: the constraint '" + constraint.name + "' hangs off the controller '" +
                          controller +
                          "', which is not a bone of this model and this build has no controller store "
                          "yet: the value has no home, so nothing was written");
    }
    if (has_key_at(motion, controller, frame)) {
        OperatorResult result;
        result.ok = true;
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
    *wrote_key = outcome.ok && outcome.changed;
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
    for (const std::string &line : source.log)
        target.log.push_back(line);
}

OperatorResult run_ik_takeover_invoke_here(const Params &params, WritingContext &ctx) {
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

    if (ctx.read.edit == nullptr) {
        return fail_quiet("ik_takeover: this call carries no edit data (ctx.read.edit == nullptr), so there is nothing "
                          "to take over -- refusing instead of exiting 0 on a takeover that never happened");
    }
    if (ctx.read.active_model >= ctx.read.edit->models() || ctx.read.active_model >= ctx.read.assets.size() ||
        ctx.read.assets[ctx.read.active_model] == nullptr) {
        return fail_quiet("ik_takeover: model index " + std::to_string(ctx.read.active_model) +
                          " is out of range: the session has " + std::to_string(ctx.read.edit->models()) +
                          " model instance(s)");
    }
    if (ctx.read.ik_graph_read == nullptr) {
        return fail_quiet(
            "ik_takeover: this model carries NO constraint graph (WritingContext::ik_graph_read == nullptr): "
            "the graph is the model's own edit data (its text), and the parsed graph is what reading that text "
            "gives. Derive one with build_ik_graph and hand it to the session; refusing instead of pretending "
            "the frame was taken over");
    }
    const ModelAsset &model_asset = *ctx.read.assets[ctx.read.active_model];
    const MotionValue *held_motion = ctx.read.edit->motion_of(ctx.read.active_model);
    if (held_motion == nullptr) {
        return fail_quiet("ik_takeover: model index " + std::to_string(ctx.read.active_model) +
                          " names no motion in this session's edit data");
    }
    const MotionValue &model_motion = *held_motion;
    if (frame > model_motion.max_frame()) {
        return fail_quiet("ik_takeover: frame " + std::to_string(frame) + " is outside [0, " +
                          std::to_string(model_motion.max_frame()) +
                          "] (the session motion's max frame): extending a motion's "
                          "span is a separate operation -- nothing was written");
    }

    std::size_t constraint = 0;
    BoneIndex ik_bone = -1;
    std::string error;
    if (!ik_takeover_resolve_subject(*ctx.read.ik_graph_read, model_asset.skeleton, *chain, constraint, ik_bone,
                                     error)) {
        return fail_quiet("ik_takeover: " + error + " (nothing was written)");
    }

    MotionSampler sampler(model_asset, model_motion);
    SampledMotion sampled;
    sampled.resize(model_asset);
    sampler.sample(frame, sampled);
    if (!ik_switch_on(sampled, ik_bone)) {
        return fail_quiet(
            ik_takeover_ik_off_message(model_asset.skeleton, *ctx.read.ik_graph_read, constraint, ik_bone, frame));
    }

    bool wrote_key = false;
    OperatorResult keyed = key_one_controller(ctx, model_asset, model_motion, ctx.read.active_model,
                                              ctx.read.ik_graph_read->constraints[constraint], frame, &wrote_key);
    merge(result, keyed);
    if (!keyed.ok)
        return result;

    char buffer[2048];
    std::snprintf(buffer, sizeof(buffer),
                  "ik_takeover.invoke: active_model=%zu chain_requested='%s' constraint=%zu name=%s controller=%d(%s) "
                  "frame=%d wrote_key=%s",
                  ctx.read.active_model, chain->c_str(), constraint,
                  ctx.read.ik_graph_read->constraints[constraint].name.c_str(), ik_bone,
                  ik_bone_label(model_asset.skeleton, ik_bone).c_str(), frame, wrote_key ? "true" : "false");
    info(buffer);
    std::snprintf(buffer, sizeof(buffer),
                  "ik_takeover: frame %d is driven by the controller %s on model '%s'; that controller's own key is "
                  "the whole record -- the constraint graph was not touched, and neither was any file on disk",
                  frame, ik_bone_label(model_asset.skeleton, ik_bone).c_str(), model_asset.name.c_str());
    result.log.push_back(log_line(LogLevel::Ok, buffer));
    return result;
}

OperatorResult run_ik_takeover_invoke(const Params &params, WritingContext &ctx) {
    const OperatorResult answer = run_ik_takeover_invoke_here(params, ctx);
    note_the_call(ctx, "ik_takeover", answer);
    return answer;
}

}

Operator make_ik_takeover_operator() {
    Operator op{"ik_takeover", {AnswerShape::None, OperatorVisibility::Visible, kWritesTheDocument}};
    op.summary =
        "make sure the graph's controllers carry their own key on the frames you name (that key IS 'this frame is IK driven')";
    op.params = {
        {"frame", false, "one frame to key, e.g. 12: a grab is one frame", "", ParamType::Integer},
        {"chain", false,
         "which chain this takeover is about (the window's grab-the-controller handle gesture): the controller's own name, a constraint name, or a constraint index",
         "", ParamType::Text},
    };
    op.rules_of_the_call = ik_takeover_flag_scope_error;
    op.set_the_implementation(
        [](const Params &params, WritingContext &ctx) { return run_ik_takeover_invoke(params, ctx); });
    return op;
}

}
