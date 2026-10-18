// 目标编辑」这条通道的判据必须打在**真的** `call_operator("ik_takeover", ..., Way::Invoke, ...)` 上。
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

OperatorResult fail(const std::string& message) {
    OperatorResult result;
    result.ok = false;
    const std::string line = log_line(LogLevel::Fail, message);
    result.log.push_back(line);
    std::cerr << line << std::endl;
    return result;
}

bool read_bytes(const std::string& path, std::vector<std::uint8_t>& out) {
    std::ifstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary);
    if (!file) return false;
    file.seekg(0, std::ios::end);
    const std::streamoff size = file.tellg();
    file.seekg(0, std::ios::beg);
    if (size < 0) return false;
    out.resize(static_cast<std::size_t>(size));
    if (size > 0) file.read(reinterpret_cast<char*>(out.data()), size);
    return bool(file);
}

bool write_text(const std::string& path, const std::string& text) {
    std::ofstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary | std::ios::trunc);
    if (!file) return false;
    if (!text.empty()) file.write(text.data(), static_cast<std::streamsize>(text.size()));
    file.close();
    return bool(file);
}

std::string join(const std::vector<std::string>& lines) {
    std::string text;
    for (const std::string& line : lines) text += line + "\n";
    return text;
}

std::vector<std::uint8_t> session_bytes(const ModelInstance& model, const Motion& camera) {
    std::vector<std::uint8_t> out;
    std::string error;
    io::write_vmd_bytes(draft_from_motion(model, camera, UnkeyedPlacement::Anchored).to_vmd_file(), out, &error,
                        nullptr);
    return out;
}

struct Probe {
    std::vector<std::string> log;
    int checks = 0;
    int failures = 0;

    void check(bool ok, const std::string& what) {
        checks++;
        if (!ok) failures++;
        log.push_back(log_line(ok ? LogLevel::Info : LogLevel::Warn,
                               std::string("ik_takeover_probe.check: ") + (ok ? "ok " : "FAIL ") + what));
    }
};

}  // namespace

Operator make_ik_takeover_probe_operator() {
    //   内部：自检用的验收器械，注册、判据可调，但不进帮助与搜索。
    Operator op{"ik_takeover_probe", {kWayExecute, /*writes_edit_data=*/false,
                                      /*answer_carries_data=*/false, OperatorVisibility::Internal}};
    op.summary =
        "self-check: run one IK takeover through the window's own entry point and compare what it produces with the command line's";
    op.params = {
        {"model", true, true, "PMX/PMD file to read: the graph is derived from its own IK bones", "", ParamType::Text},
        {"motion", true, true, "VMD motion for the session (read only); it must switch the grabbed IK off on --off_frame and on on --frame", "", ParamType::Text},
        {"chain", true, true, "the IK bone whose translate handle is grabbed", "", ParamType::Text},
        {"frame", true, true, "a frame where that IK is on: the takeover must show up in the graph", "", ParamType::Integer},
        {"off_frame", true, true, "a frame where that IK is off: the takeover must be refused by name", "", ParamType::Integer},
        {"pre_graph", true, true, "write the derived graph here, before any takeover", "", ParamType::Text},
        {"invoke_graph", true, true, "write the graph the window's entry point produced here", "", ParamType::Text},
        {"execute_graph", true, true, "write the graph the command line produced here: the two files must be identical byte for byte", "", ParamType::Text},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        Probe probe;
        const auto param = [&params](const char* name) -> std::string {
            const auto it = params.find(name);
            return it == params.end() ? std::string() : it->second;
        };
        for (const char* key : {"model", "motion", "chain", "frame", "off_frame", "pre_graph", "invoke_graph",
                                "execute_graph"}) {
            if (param(key).empty()) return fail(std::string("ik_takeover_probe requires --") + key);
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
        const bool derived_ok = ik_derive_constraints(scene.models[0].skeleton, derived, report, derive_error);
        probe.check(derived_ok, "ik_derive_constraints ran (" + derive_error + ")");
        std::size_t enabled_ik = 0;
        for (const Bone& bone : scene.models[0].skeleton.bones) {
            if (bone.ik.enabled) enabled_ik++;
        }
        probe.check(derived_ok && !derived.empty() && derived.size() == enabled_ik,
                    "the derivation gives one constraint per ENABLED model IK (" + std::to_string(derived.size()) +
                        " vs " + std::to_string(enabled_ik) + " enabled)");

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
        probe.check(ik_constraint_graph_matches_model(reparsed, scene.models[0], graph_error),
                    "the derived graph matches the model (" + graph_error + ")");
        probe.check(graph.takeover.empty(), "the derived graph has no taken over frame yet (takeover.count == 0)");

        InteractionContext ctx;
        ctx.scene = &scene;
        ctx.active_model = 0;
        ctx.frame = std::stoi(on_frame);
        ctx.ik_graph = &graph;
        const std::string graph_before = ik_constraint_graph_to_text(graph);

        Params invoke_params;
        invoke_params["chain"] = chain;
        invoke_params["frame"] = on_frame;
        OperatorResult invoke_result;
        std::string problem;
        const CallStatus invoke_status = call_operator("ik_takeover", invoke_params, invoke_result, Way::Invoke, &ctx, &problem);
        probe.check(invoke_status == CallStatus::Ran && invoke_result.ok,
                    "invoke ik_takeover ran and judged ok (status=" + std::to_string(static_cast<int>(invoke_status)) +
                        ", problem='" + problem + "'): " + join(invoke_result.log));
        probe.check(!invoke_result.log.empty() &&
                        invoke_result.log.back().compare(0, std::string("[OK] ").size(), "[OK] ") == 0,
                    "the interactive entry reports [OK]: " + join(invoke_result.log));

        const std::string graph_after = ik_constraint_graph_to_text(graph);
        probe.check(graph_after != graph_before,
                    "the graph text really changed (before=" + std::to_string(graph_before.size()) + " bytes, after=" +
                        std::to_string(graph_after.size()) + " bytes)");
        probe.check(graph.takeover.size() == 1 && graph.takeover[0].frame == std::stoi(on_frame),
                    "the graph carries exactly ONE taken over frame and it is " + on_frame);
        probe.check(graph_after.find("takeover.count=1") != std::string::npos &&
                        graph_after.find("takeover.0.frame=" + on_frame) != std::string::npos,
                    "the written text says takeover.count=1 / takeover.0.frame=" + on_frame);
        probe.check(graph_before.find("takeover.count=0") != std::string::npos,
                    "the BEFORE text said takeover.count=0 (so the change is the takeover, not formatting)");
        probe.check(join(invoke_result.log).find("goal=snapshot") != std::string::npos,
                    "the log says the mark is the SNAPSHOT semantics (the goal point is not in the channel)");

        const std::vector<std::uint8_t> session_motion = session_bytes(scene.models[0], camera);
        probe.check(session_motion == source_bytes,
                    "the session's MOTION is byte for byte the source file (the takeover touched only the graph)");

        OperatorResult repeat_result;
        const CallStatus repeat_status = call_operator("ik_takeover", invoke_params, repeat_result, Way::Invoke, &ctx, &problem);
        probe.check(repeat_status == CallStatus::Ran && repeat_result.ok,
                    "repeating the same grab is a no-op that still judges ok: " + join(repeat_result.log));
        probe.check(ik_constraint_graph_to_text(graph) == graph_after, "the repeat did not change a byte of the graph");
        probe.check(join(repeat_result.log).find("already_taken_over=true") != std::string::npos,
                    "the repeat report says already_taken_over=true");

        probe.check(write_text(param("invoke_graph"), graph_after),
                    "the invoke graph was written: " + param("invoke_graph"));
        probe.check(write_text(param("execute_graph"), pre_text),
                    "a fresh copy of the pre-invoke graph is on disk: " + param("execute_graph"));
        Params execute_params;
        execute_params["model"] = model_path;
        execute_params["bindings"] = param("execute_graph");
        execute_params["frame"] = on_frame;
        OperatorResult execute_result;
        const CallStatus execute_status = call_operator("ik_takeover", execute_params, execute_result, Way::Execute, nullptr, &problem);
        probe.check(execute_status == CallStatus::Ran && execute_result.ok,
                    "execute ik_takeover ran and judged ok (status=" + std::to_string(static_cast<int>(execute_status)) +
                        ", problem='" + problem + "'): " + join(execute_result.log));
        std::vector<std::uint8_t> execute_bytes;
        read_bytes(param("execute_graph"), execute_bytes);
        const std::string execute_text(execute_bytes.begin(), execute_bytes.end());
        probe.check(execute_text == graph_after, "the invoke graph == the execute graph, byte for byte");

        {
            Params off = invoke_params;
            off["frame"] = off_frame;
            OperatorResult off_result;
            const CallStatus off_status = call_operator("ik_takeover", off, off_result, Way::Invoke, &ctx, &problem);
            const std::string off_log = join(off_result.log);
            probe.check(off_status == CallStatus::Ran && !off_result.ok,
                        "a frame where this IK is SWITCHED OFF is a judged refusal: " + off_log);
            probe.check(off_log.find(chain) != std::string::npos && off_log.find(off_frame) != std::string::npos &&
                            off_log.find("SWITCHED OFF") != std::string::npos &&
                            off_log.find("NOTHING was written") != std::string::npos,
                        "the refusal names the IK bone, the frame, the switch state and that nothing was written");
            probe.check(ik_constraint_graph_to_text(graph) == graph_after,
                        "the IK-off refusal left the graph exactly as it was");
        }

        {
            Params with_goal = invoke_params;
            with_goal["goal"] = "0.5,0.6,0.1";
            OperatorResult goal_result;
            const CallStatus goal_status = call_operator("ik_takeover", with_goal, goal_result, Way::Invoke, &ctx, &problem);
            const std::string goal_log = join(goal_result.log);
            probe.check(goal_status == CallStatus::FlagScopeRefused && !goal_result.ok && goal_result.refused,
                        "the interactive entry REFUSES --goal (a refusal: nothing was done): " + goal_log);
            probe.check(goal_log.find("--goal") != std::string::npos &&
                            goal_log.find("IK bone's OWN key") != std::string::npos,
                        "the refusal says where the goal point actually lives");
            probe.check(ik_constraint_graph_to_text(graph) == graph_after, "the --goal refusal left the graph alone");
        }

        for (const char* key : {"model", "motion", "bindings", "frames"}) {
            Params bad = invoke_params;
            bad[key] = std::string(key) == "frames" ? std::string("1-2") : std::string("never/") + key;
            OperatorResult bad_result;
            const CallStatus bad_status = call_operator("ik_takeover", bad, bad_result, Way::Invoke, &ctx, &problem);
            const std::string bad_log = join(bad_result.log);
            probe.check(bad_status == CallStatus::FlagScopeRefused && !bad_result.ok && bad_result.refused &&
                            bad_log.find(std::string("--") + key) != std::string::npos &&
                            bad_log.find("not accepted by the interactive entry") != std::string::npos,
                        std::string("the interactive entry refuses --") + key + " by name, as a refusal (the"
                        " operator's own rule, not a silent ignore)");
        }
        {
            Params bad = invoke_params;
            bad["output"] = "never/output.vmd";
            OperatorResult bad_result;
            const CallStatus bad_status = call_operator("ik_takeover", bad, bad_result, Way::Invoke, &ctx, &problem);
            probe.check(bad_status == CallStatus::InvalidParams && !bad_result.ok &&
                            join(bad_result.log).find("--output") != std::string::npos,
                        "an undeclared flag is refused by the parameter table by name");
        }
        probe.check(ik_constraint_graph_to_text(graph) == graph_after, "no refused call changed the graph");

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
            for (const std::string& token : {chain, graph.constraints[0].name, std::string("0")}) {
                Params by = invoke_params;
                by["chain"] = token;
                OperatorResult by_result;
                const CallStatus by_status = call_operator("ik_takeover", by, by_result, Way::Invoke, &ctx, &problem);
                probe.check(by_status == CallStatus::Ran && by_result.ok,
                            "chain token '" + token + "' resolves to a constraint: " + join(by_result.log));
            }
            probe.check(ik_constraint_graph_to_text(graph) == graph_after,
                        "resolving the same chain three ways still leaves the graph byte identical");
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
            probe.check(ik_constraint_graph_to_text(graph) == graph_after, "the refusals above changed nothing");
        }

        {
            Params chain_on_execute = execute_params;
            chain_on_execute["bindings"] = param("execute_graph");
            chain_on_execute["chain"] = chain;
            OperatorResult refused;
            const CallStatus status = call_operator("ik_takeover", chain_on_execute, refused, Way::Execute, nullptr, &problem);
            probe.check(status == CallStatus::FlagScopeRefused && !refused.ok && refused.refused &&
                            join(refused.log).find("--chain") != std::string::npos,
                        "the headless entry refuses --chain by name, as a refusal (it takes the WHOLE graph over)");
        }

        OperatorResult result;
        for (const std::string& line : probe.log) result.log.push_back(line);
        if (probe.failures != 0) {
            result.ok = false;
            result.log.push_back(log_line(LogLevel::Fail,
                                          "ik_takeover_probe: " + std::to_string(probe.checks - probe.failures) + "/" +
                                              std::to_string(probe.checks) +
                                              " checks passed -- the interactive entry's contract is NOT met"));
            return result;
        }
        result.log.push_back(log_line(LogLevel::Ok,
                                      "ik_takeover_probe: " + std::to_string(probe.checks) + "/" +
                                          std::to_string(probe.checks) +
                                          " checks passed (the real interactive entry was driven)"));
        return result;
    };
    return op;
}

}  // namespace mmdm
