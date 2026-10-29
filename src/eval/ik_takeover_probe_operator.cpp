#include "core/scene.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_derive.h"
#include "eval/vmd_draft.h"
#include "io/pmx_reader.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"
#include "io/vmd_reader.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"

#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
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

bool read_bytes(const std::string &path, std::vector<std::uint8_t> &out) {
    std::ifstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary);
    if (!file)
        return false;
    file.seekg(0, std::ios::end);
    const std::streamoff size = file.tellg();
    file.seekg(0, std::ios::beg);
    if (size < 0)
        return false;
    out.resize(static_cast<std::size_t>(size));
    if (size > 0)
        file.read(reinterpret_cast<char *>(out.data()), size);
    return bool(file);
}

bool write_text(const std::string &path, const std::string &text) {
    std::ofstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary | std::ios::trunc);
    if (!file)
        return false;
    if (!text.empty())
        file.write(text.data(), static_cast<std::streamsize>(text.size()));
    file.close();
    return bool(file);
}

std::string join(const std::vector<std::string> &lines) {
    std::string text;
    for (const std::string &line : lines)
        text += line + "\n";
    return text;
}

bool motion_bytes(const ModelInstance &model, const Motion &camera, std::vector<std::uint8_t> &out) {
    std::string error;
    io::write_vmd_bytes(draft_from_motion(model, camera, UnkeyedPlacement::Anchored).to_vmd_file(), out, &error,
                        nullptr);
    return out.size() != 0;
}

bool controller_has_key(const Motion &motion, const std::string &bone, FrameIndex frame) {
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

struct Probe {
    std::vector<std::string> log;
    int checks = 0;
    int failures = 0;

    void check(bool ok, const std::string &what) {
        checks++;
        if (!ok)
            failures++;
        log.push_back(log_line(ok ? LogLevel::Info : LogLevel::Warn,
                               std::string("ik_takeover_probe.check: ") + (ok ? "ok " : "FAIL ") + what));
    }
};

}

Operator make_ik_takeover_probe_operator() {
    Operator op{"ik_takeover_probe", {kWayExecute, false, false, OperatorVisibility::Internal, true}};
    op.summary =
        "self-check: run one grab through the window's own entry point and compare the controller key it writes with the command line's";
    op.params = {
        {"model", true, "PMX/PMD file to read: the graph is derived from its own IK bones", "", ParamType::Text},
        {"motion", true,
         "VMD motion for the session (read only); it must switch the grabbed controller off on --off_frame and on on --frame",
         "", ParamType::Text},
        {"chain", true, "the controller whose translate handle is grabbed", "", ParamType::Text},
        {"frame", true, "a frame where that controller is on: the key must show up in the motion", "",
         ParamType::Integer},
        {"off_frame", true, "a frame where that controller is off: the grab must be refused by name", "",
         ParamType::Integer},
        {"pre_graph", true, "write the derived graph here, before any grab", "", ParamType::Text},
        {"invoke_motion", true, "write the motion the window's entry point produced here", "", ParamType::Text},
        {"execute_motion", true,
         "write the motion the command line produced here: the two files must be identical byte for byte", "",
         ParamType::Text},
    };
    op.execute = [](const Params &params) -> OperatorResult {
        Probe probe;
        const auto param = [&params](const char *name) -> std::string {
            const auto it = params.find(name);
            return it == params.end() ? std::string() : it->second;
        };
        for (const char *key :
             {"model", "motion", "chain", "frame", "off_frame", "pre_graph", "invoke_motion", "execute_motion"}) {
            if (param(key).empty())
                return fail(std::string("ik_takeover_probe requires --") + key);
        }
        const std::string model_path = param("model");
        const std::string motion_path = param("motion");
        const std::string chain = param("chain");
        const std::string on_frame = param("frame");
        const std::string off_frame = param("off_frame");

        std::vector<std::uint8_t> source_bytes;
        probe.check(read_bytes(motion_path, source_bytes), "source motion is readable: " + motion_path);
        ModelInstance model;
        Motion camera;
        std::string error;
        probe.check(load_model_file(model_path, model, error), "model read (" + error + ")");
        probe.check(load_motion_file(motion_path, model, camera, error), "motion read (" + error + ")");
        Scene scene;
        scene.timeline.start = 0;
        scene.timeline.end = model.motion.max_frame;
        scene.models.push_back(std::move(model));

        std::vector<IkConstraint> derived;
        IkDeriveReport report;
        std::string derive_error;
        const bool derived_ok = ik_derive_constraints(scene.models[0].skeleton(), derived, report, derive_error);
        probe.check(derived_ok, "ik_derive_constraints ran (" + derive_error + ")");
        std::size_t enabled_ik = 0;
        for (const Bone &bone : scene.models[0].skeleton().bones) {
            if (bone.ik.enabled)
                enabled_ik++;
        }
        probe.check(derived_ok && !derived.empty() && derived.size() == enabled_ik,
                    "the derivation gives one constraint per ENABLED model IK (" + std::to_string(derived.size()) +
                        " vs " + std::to_string(enabled_ik) + " enabled)");
        std::size_t from_model = 0;
        for (const IkConstraint &constraint : derived) {
            if (constraint.source == IkConstraintSource::kModel)
                from_model++;
        }
        probe.check(from_model == derived.size(), "every derived constraint says source=model");

        IkConstraintGraph graph;
        ik_constraint_graph_capture_model(graph, scene.models[0]);
        graph.constraints = derived;
        std::string graph_error;
        const std::string pre_text = ik_constraint_graph_to_text(graph);
        probe.check(write_text(param("pre_graph"), pre_text),
                    "the derived graph was written for the independent front: " + param("pre_graph"));
        IkConstraintGraph reparsed;
        probe.check(ik_constraint_graph_from_text(pre_text, reparsed, graph_error),
                    "the derived graph parses back (" + graph_error + ")");
        probe.check(ik_constraint_graph_to_text(reparsed) == pre_text, "the derived graph round trips byte for byte");
        probe.check(ik_constraint_graph_matches_model(reparsed, scene.models[0], graph_error),
                    "the derived graph matches the model (" + graph_error + ")");

        InteractionContext ctx;
        ctx.scene = &scene;
        ctx.active_model = 0;
        ctx.frame = std::stoi(on_frame);
        ctx.ik_graph = &graph;

        Params invoke_params;
        invoke_params["chain"] = chain;
        invoke_params["frame"] = on_frame;
        OperatorResult invoke_result;
        std::string problem;
        const CallStatus invoke_status =
            call_operator("ik_takeover", invoke_params, invoke_result, Way::Invoke, &ctx, &problem);
        probe.check(invoke_status == CallStatus::Ran && invoke_result.ok,
                    "invoke ik_takeover ran and judged ok (status=" + std::to_string(static_cast<int>(invoke_status)) +
                        ", problem='" + problem + "'): " + join(invoke_result.log));
        probe.check(!invoke_result.log.empty() &&
                        invoke_result.log.back().compare(0, std::string("[OK] ").size(), "[OK] ") == 0,
                    "the interactive entry reports [OK]: " + join(invoke_result.log));
        probe.check(ik_constraint_graph_to_text(graph) == pre_text,
                    "the grab left the constraint graph byte identical");
        probe.check(controller_has_key(scene.models[0].motion, chain, static_cast<FrameIndex>(std::stoi(on_frame))),
                    "the grabbed controller carries a key at frame " + on_frame + " in the session's motion");
        probe.check(
            !controller_has_key(scene.models[0].motion, chain, static_cast<FrameIndex>(std::stoi(on_frame) + 1)),
            "no key was written on the frame next to it (one grab is ONE frame)");

        std::vector<std::uint8_t> invoke_motion;
        probe.check(motion_bytes(scene.models[0], camera, invoke_motion),
                    "the session's motion re-encodes for the independent front");
        probe.check(invoke_motion != source_bytes,
                    "the session's motion is NOT the source file any more (the grab wrote the controller's key)");
        probe.check(write_text(param("invoke_motion"), std::string(invoke_motion.begin(), invoke_motion.end())),
                    "the invoke motion was written: " + param("invoke_motion"));

        OperatorResult repeat_result;
        const CallStatus repeat_status =
            call_operator("ik_takeover", invoke_params, repeat_result, Way::Invoke, &ctx, &problem);
        probe.check(repeat_status == CallStatus::Ran && repeat_result.ok,
                    "repeating the same grab is a no-op that still judges ok: " + join(repeat_result.log));
        probe.check(join(repeat_result.log).find("already carries a key") != std::string::npos,
                    "the repeat report says the controller already carries a key there");
        std::vector<std::uint8_t> repeat_motion;
        motion_bytes(scene.models[0], camera, repeat_motion);
        probe.check(repeat_motion == invoke_motion, "the repeat did not change a byte of the motion");

        Params execute_params;
        execute_params["model"] = model_path;
        execute_params["bindings"] = param("pre_graph");
        execute_params["motion"] = motion_path;
        execute_params["frame"] = on_frame;
        execute_params["output"] = param("execute_motion");
        OperatorResult execute_result;
        const CallStatus execute_status =
            call_operator("ik_takeover", execute_params, execute_result, Way::Execute, nullptr, &problem);
        probe.check(
            execute_status == CallStatus::Ran && execute_result.ok,
            "execute ik_takeover ran and judged ok (status=" + std::to_string(static_cast<int>(execute_status)) +
                ", problem='" + problem + "'): " + join(execute_result.log));
        std::vector<std::uint8_t> execute_bytes;
        read_bytes(param("execute_motion"), execute_bytes);
        probe.check(execute_bytes == invoke_motion, "the invoke motion == the execute motion, byte for byte");

        {
            Params off = invoke_params;
            off["frame"] = off_frame;
            OperatorResult off_result;
            const CallStatus off_status = call_operator("ik_takeover", off, off_result, Way::Invoke, &ctx, &problem);
            const std::string off_log = join(off_result.log);
            probe.check(off_status == CallStatus::Ran && !off_result.ok,
                        "a frame where this controller is SWITCHED OFF is a judged refusal: " + off_log);
            probe.check(off_log.find(chain) != std::string::npos && off_log.find(off_frame) != std::string::npos &&
                            off_log.find("SWITCHED OFF") != std::string::npos &&
                            off_log.find("NOTHING was written") != std::string::npos,
                        "the refusal names the controller, the frame, the switch state and that nothing was written");
            std::vector<std::uint8_t> off_motion;
            motion_bytes(scene.models[0], camera, off_motion);
            probe.check(off_motion == invoke_motion, "the IK-off refusal left the motion exactly as it was");
        }

        {
            Params with_goal = invoke_params;
            with_goal["goal"] = "0.5,0.6,0.1";
            OperatorResult goal_result;
            const CallStatus goal_status =
                call_operator("ik_takeover", with_goal, goal_result, Way::Invoke, &ctx, &problem);
            const std::string goal_log = join(goal_result.log);
            probe.check(goal_status == CallStatus::FlagScopeRefused && !goal_result.ok && goal_result.refused,
                        "the interactive entry REFUSES --goal (a refusal: nothing was done): " + goal_log);
            probe.check(goal_log.find("--goal") != std::string::npos &&
                            goal_log.find("controller's own key") != std::string::npos,
                        "the refusal says where the goal point actually lives");
        }

        for (const char *key : {"model", "motion", "bindings"}) {
            Params bad = invoke_params;
            bad[key] = std::string("never/") + key;
            OperatorResult bad_result;
            const CallStatus bad_status = call_operator("ik_takeover", bad, bad_result, Way::Invoke, &ctx, &problem);
            const std::string bad_log = join(bad_result.log);
            probe.check(bad_status == CallStatus::FlagScopeRefused && !bad_result.ok && bad_result.refused &&
                            bad_log.find(std::string("--") + key) != std::string::npos &&
                            bad_log.find("not accepted by the interactive entry") != std::string::npos,
                        std::string("the interactive entry refuses --") + key +
                            " by name, as a refusal (the"
                            " operator's own rule, not a silent ignore)");
        }
        {
            Params bad = invoke_params;
            bad["threshold"] = "1";
            OperatorResult bad_result;
            const CallStatus bad_status = call_operator("ik_takeover", bad, bad_result, Way::Invoke, &ctx, &problem);
            probe.check(bad_status == CallStatus::InvalidParams && !bad_result.ok &&
                            join(bad_result.log).find("--threshold") != std::string::npos,
                        "an undeclared flag is refused by the parameter table by name");
        }
        {
            std::vector<std::uint8_t> after_refusals;
            motion_bytes(scene.models[0], camera, after_refusals);
            probe.check(after_refusals == invoke_motion, "no refused call changed the motion");
        }

        {
            Params unknown = invoke_params;
            unknown["chain"] = "this-chain-does-not-exist";
            OperatorResult unknown_result;
            const CallStatus unknown_status =
                call_operator("ik_takeover", unknown, unknown_result, Way::Invoke, &ctx, &problem);
            const std::string unknown_log = join(unknown_result.log);
            probe.check(unknown_status == CallStatus::Ran && !unknown_result.ok &&
                            unknown_log.find("this-chain-does-not-exist") != std::string::npos &&
                            unknown_log.find("no chain in this constraint graph matches") != std::string::npos,
                        "an unknown chain is a NAMED refusal");
        }

        {
            InteractionContext no_graph = ctx;
            no_graph.ik_graph = nullptr;
            OperatorResult no_graph_result;
            const CallStatus no_graph_status =
                call_operator("ik_takeover", invoke_params, no_graph_result, Way::Invoke, &no_graph, &problem);
            const std::string no_graph_log = join(no_graph_result.log);
            probe.check(no_graph_status == CallStatus::ContextRefused && !no_graph_result.ok &&
                            no_graph_log.find("ik_graph == nullptr") != std::string::npos,
                        "a session without a constraint graph is a NAMED refusal");

            InteractionContext no_scene;
            no_scene.ik_graph = &graph;
            OperatorResult no_scene_result;
            const CallStatus no_scene_status =
                call_operator("ik_takeover", invoke_params, no_scene_result, Way::Invoke, &no_scene, &problem);
            probe.check(no_scene_status == CallStatus::ContextRefused && !no_scene_result.ok &&
                            join(no_scene_result.log).find("no scene") != std::string::npos,
                        "a context without a scene is a NAMED refusal");
        }

        {
            Params chain_on_execute = execute_params;
            chain_on_execute["chain"] = chain;
            OperatorResult refused;
            const CallStatus status =
                call_operator("ik_takeover", chain_on_execute, refused, Way::Execute, nullptr, &problem);
            probe.check(status == CallStatus::FlagScopeRefused && !refused.ok && refused.refused &&
                            join(refused.log).find("--chain") != std::string::npos,
                        "the headless entry refuses --chain by name, as a refusal (it keys the WHOLE graph)");
        }

        OperatorResult result;
        for (const std::string &line : probe.log)
            result.log.push_back(line);
        if (probe.failures != 0) {
            result.ok = false;
            result.log.push_back(
                log_line(LogLevel::Fail, "ik_takeover_probe: " + std::to_string(probe.checks - probe.failures) + "/" +
                                             std::to_string(probe.checks) +
                                             " checks passed -- the interactive entry's contract is NOT met"));
            return result;
        }
        result.log.push_back(log_line(LogLevel::Ok, "ik_takeover_probe: " + std::to_string(probe.checks) + "/" +
                                                        std::to_string(probe.checks) +
                                                        " checks passed (the real interactive entry was driven)"));
        return result;
    };
    return op;
}

}
