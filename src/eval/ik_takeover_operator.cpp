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
            "with build_ik_graph and hand it to the session; refusing instead of pretending the frame was "
            "taken over");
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

}

Operator make_ik_takeover_operator() {
    Operator op{"ik_takeover", {kWayInvoke, true, false, OperatorVisibility::Visible, false}};
    op.summary =
        "make sure the graph's controllers carry their own key on the frames you name (that key IS 'this frame is IK driven')";
    op.params = {
        {"frame", false, "one frame to key, e.g. 12: a grab is one frame", "", ParamType::Integer, kWayInvoke},
        {"chain", false,
         "which chain this takeover is about (the window's grab-the-controller handle gesture): the controller's own name, a constraint name, or a constraint index",
         "", ParamType::Text, kWayInvoke},
    };
    op.rules_of_the_way = ik_takeover_flag_scope_error;
    op.context_requirements = kNeedsWindow | kNeedsSession | kNeedsIkConstraintGraph;
    op.invoke = [](const Params &params, InteractionContext &ctx) { return run_ik_takeover_invoke(params, ctx); };
    return op;
}

}
