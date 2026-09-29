// ik_takeover_probe 算子（票 40 的自检缝）：★ 走**真的交互入口** ★
//
//   mmdm ik_takeover_probe --model <pmx> --motion <vmd> --chain <IK 骨> --frame <N> --off_frame <N>
//                          --pre_graph <f> --invoke_graph <f> --execute_graph <f>
//
// 为什么需要它（而不是一个 C++ 单测目标）：**CLI 只走 execute**（src/cli 不在本票的边界里），
// Python 的 invoke_operator 是 NotImplementedError，GUI 的会话是票 17 的地盘 —— 而「抓 IK 骨 = 一次
// 目标编辑」这条通道的判据必须打在**真的** `run_operator_invoke("ik_takeover", ...)` 上。
// 本算子自己搭起会话（栈上的 Scene + 一份派生出来的图）再走那个入口 —— 这正是
// operators/interaction_context.h 记的先例（"无头 = 算子自己栈上的那个 Scene"，
// dump_bones_operator.cpp:174-190）。形状与 eval_probe / physics_selftest 同一个：**自检算子**，
// 每条检查一行 `ik_takeover_probe.check: ok|FAIL ...`，最后一行是 `N/N checks passed`；
// 任何一条红 ⇒ 算子 ok=false ⇒ rc=1。
//
// 它检查的（每条都会红；删一条会让 tests/test_40_ik_takeover_invoke.py 的检查数断言红）：
//   ① 派生 == 模型 enabled 的自带 IK 条数；② invoke 跑过且判定 ok；③ ★ 图真的变了 ★（前后文本 +
//   接管帧）；④ 会话的**动作一个字节都没动**；⑤ ★ invoke 的图 == execute 的图（逐字节）★；
//   ⑥ 幂等（already_taken_over=true，图不变）；⑦ 这一帧这条 IK **关着** ⇒ 点名拒绝；
//   ⑧ `--goal` 被拒（目标点不进这一格：它已经在 IK 骨自己的键里）；⑨ 文件类 flag 与 `--frames` 被拒；
//   ⑩ 未知链 / 没有图 / 没有会话 ⇒ 点名拒绝；⑪ `--chain` 三种写法指同一条约束；⑫ execute 拒绝 --chain。
//
// 它**产出三份证据文本**（宿主的判据要能独立对账）：
//   --pre_graph      派生出来的图（未接管）
//   --invoke_graph   invoke 那条路写出来的图
//   --execute_graph  execute 那条路写出来的图（从 pre_graph 的一份副本出发）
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

// 会话里那份动作**重新编码**出来的字节（Anchored 摆位 = 编辑算子写盘用的同一套）。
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
    Operator op;
    op.name = "ik_takeover_probe";
    op.summary =
        "ticket 40 self check: drive the REAL interactive entry (run_operator_invoke on ik_takeover) from a session "
        "this operator builds itself (a stack Scene + a graph derived from the model's own IK), and check the "
        "channel's whole contract: the derivation's count, the graph really changing (text + taken over frame), the "
        "motion not changing a byte, invoke's graph == execute's graph byte for byte, idempotence, the named "
        "refusal when that IK is switched OFF at the frame, --goal being refused (the goal point lives in the IK "
        "bone's own key), file flags and --frames being refused, unknown chain / no graph / no scene being named "
        "refusals, and the three ways of naming a chain. It writes THREE evidence texts (--pre_graph, "
        "--invoke_graph, --execute_graph) so an independent front can compare bytes; exits 1 if any check fails";
    op.params = {
        {"model", true, true, "PMX/PMD file to read: the graph is derived from ITS own IK (eval/ik_derive.h)"},
        {"motion", true, true, "VMD motion for the session (read only): it must switch the grabbed IK OFF on "
                               "--off_frame and ON on --frame (the same file the session motion and the product "
                               "byte comparison use)"},
        {"chain", true, true, "the IK bone whose translate handle is 'grabbed' (passed to the interactive entry as "
                              "--chain; also used for the constraint-name and index token checks)"},
        {"frame", true, true, "the frame where that IK is ON: the interactive entry marks it and the mark must show "
                              "up in the graph"},
        {"off_frame", true, true, "a frame where that IK is OFF: the interactive entry must REFUSE by name (ticket "
                                  "19's silent no-op)"},
        {"pre_graph", true, true, "write the derived (not yet taken over) graph here: the independent front compares "
                                  "it with what the CLI's ik_graph_from_model writes"},
        {"invoke_graph", true, true, "write the graph the INTERACTIVE entry produced here"},
        {"execute_graph", true, true, "write the graph the HEADLESS entry produced here (it starts from a fresh copy "
                                      "of --pre_graph): the two files must be byte for byte identical"},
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

        // ---- ⓪ 载体：源动作字节 / 模型 / 会话 ----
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

        // ---- ① 派生（eval/ik_derive.h，唯一一份）----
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

        // ---- ② 会话的图（宿主持有；invoke 只借一格视图）----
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

        // ---- ③ invoke：抓 IK 骨的那一帧 ----
        Params invoke_params;
        invoke_params["chain"] = chain;
        invoke_params["frame"] = on_frame;
        OperatorResult invoke_result;
        std::string problem;
        const InvokeStatus invoke_status = run_operator_invoke("ik_takeover", invoke_params, ctx, invoke_result, &problem);
        probe.check(invoke_status == InvokeStatus::Ok && invoke_result.ok,
                    "invoke ik_takeover ran and judged ok (status=" + std::to_string(static_cast<int>(invoke_status)) +
                        ", problem='" + problem + "'): " + join(invoke_result.log));
        probe.check(!invoke_result.log.empty() &&
                        invoke_result.log.back().compare(0, std::string("[OK] ").size(), "[OK] ") == 0,
                    "the interactive entry reports [OK]: " + join(invoke_result.log));

        // ---- ④ ★ 图真的变了 ★（ADR-0011 的补记：注入式反证先证明注入改了图）----
        const std::string graph_after = ik_constraint_graph_to_text(graph);
        probe.check(graph_after != graph_before,
                    "★ the graph text really changed (before=" + std::to_string(graph_before.size()) + " bytes, after=" +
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

        // ---- ⑤ 会话的动作一个字节都没动 ----
        const std::vector<std::uint8_t> session_motion = session_bytes(scene.models[0], camera);
        probe.check(session_motion == source_bytes,
                    "the session's MOTION is byte for byte the source file (the takeover touched only the graph)");

        // ---- ⑥ 幂等 ----
        OperatorResult repeat_result;
        const InvokeStatus repeat_status = run_operator_invoke("ik_takeover", invoke_params, ctx, repeat_result, &problem);
        probe.check(repeat_status == InvokeStatus::Ok && repeat_result.ok,
                    "repeating the same grab is a no-op that still judges ok: " + join(repeat_result.log));
        probe.check(ik_constraint_graph_to_text(graph) == graph_after, "the repeat did not change a byte of the graph");
        probe.check(join(repeat_result.log).find("already_taken_over=true") != std::string::npos,
                    "the repeat report says already_taken_over=true");

        // ---- ⑦ ★ invoke 的图 == execute 的图（逐字节）★ ----
        probe.check(write_text(param("invoke_graph"), graph_after),
                    "the invoke graph was written: " + param("invoke_graph"));
        probe.check(write_text(param("execute_graph"), pre_text),
                    "a fresh copy of the pre-invoke graph is on disk: " + param("execute_graph"));
        Params execute_params;
        execute_params["model"] = model_path;
        execute_params["bindings"] = param("execute_graph");
        execute_params["frame"] = on_frame;
        OperatorResult execute_result;
        const RunStatus execute_status = run_operator("ik_takeover", execute_params, execute_result, &problem);
        probe.check(execute_status == RunStatus::Ok && execute_result.ok,
                    "execute ik_takeover ran and judged ok (status=" + std::to_string(static_cast<int>(execute_status)) +
                        ", problem='" + problem + "'): " + join(execute_result.log));
        std::vector<std::uint8_t> execute_bytes;
        read_bytes(param("execute_graph"), execute_bytes);
        const std::string execute_text(execute_bytes.begin(), execute_bytes.end());
        probe.check(execute_text == graph_after, "★ the invoke graph == the execute graph, byte for byte");

        // ---- ⑧ 这一帧这条 IK 关着 ⇒ 点名拒绝 ----
        {
            Params off = invoke_params;
            off["frame"] = off_frame;
            OperatorResult off_result;
            const InvokeStatus off_status = run_operator_invoke("ik_takeover", off, ctx, off_result, &problem);
            const std::string off_log = join(off_result.log);
            probe.check(off_status == InvokeStatus::Ok && !off_result.ok,
                        "a frame where this IK is SWITCHED OFF is a judged refusal: " + off_log);
            probe.check(off_log.find(chain) != std::string::npos && off_log.find(off_frame) != std::string::npos &&
                            off_log.find("SWITCHED OFF") != std::string::npos &&
                            off_log.find("NOTHING was written") != std::string::npos,
                        "the refusal names the IK bone, the frame, the switch state and that nothing was written");
            probe.check(ik_constraint_graph_to_text(graph) == graph_after,
                        "the IK-off refusal left the graph exactly as it was");
        }

        // ---- ⑨ --goal 被拒绝（★ 目标点不进这一格 ★）----
        {
            Params with_goal = invoke_params;
            with_goal["goal"] = "0.5,0.6,0.1";
            OperatorResult goal_result;
            const InvokeStatus goal_status = run_operator_invoke("ik_takeover", with_goal, ctx, goal_result, &problem);
            const std::string goal_log = join(goal_result.log);
            probe.check(goal_status == InvokeStatus::Ok && !goal_result.ok,
                        "the interactive entry REFUSES --goal: " + goal_log);
            probe.check(goal_log.find("--goal") != std::string::npos &&
                            goal_log.find("IK bone's OWN key") != std::string::npos,
                        "the refusal says where the goal point actually lives");
            probe.check(ik_constraint_graph_to_text(graph) == graph_after, "the --goal refusal left the graph alone");
        }

        // ---- ⑩ 文件路径类 flag 与 --frames 被拒绝 ----
        for (const char* key : {"model", "motion", "bindings", "frames"}) {
            Params bad = invoke_params;
            bad[key] = std::string(key) == "frames" ? std::string("1-2") : std::string("never/") + key;
            OperatorResult bad_result;
            const InvokeStatus bad_status = run_operator_invoke("ik_takeover", bad, ctx, bad_result, &problem);
            const std::string bad_log = join(bad_result.log);
            probe.check(bad_status == InvokeStatus::Ok && !bad_result.ok &&
                            bad_log.find(std::string("--") + key) != std::string::npos &&
                            bad_log.find("not accepted by the interactive entry") != std::string::npos,
                        std::string("the interactive entry refuses --") + key + " by name (the operator, not a silent "
                        "ignore)");
        }
        {
            Params bad = invoke_params;
            bad["output"] = "never/output.vmd";
            OperatorResult bad_result;
            const InvokeStatus bad_status = run_operator_invoke("ik_takeover", bad, ctx, bad_result, &problem);
            probe.check(bad_status == InvokeStatus::InvalidParams && !bad_result.ok &&
                            join(bad_result.log).find("--output") != std::string::npos,
                        "an undeclared flag is refused by the parameter table by name");
        }
        probe.check(ik_constraint_graph_to_text(graph) == graph_after, "no refused call changed the graph");

        // ---- ⑪ 未知链点名拒绝 ----
        {
            Params unknown = invoke_params;
            unknown["chain"] = "this-chain-does-not-exist";
            OperatorResult unknown_result;
            const InvokeStatus unknown_status =
                run_operator_invoke("ik_takeover", unknown, ctx, unknown_result, &problem);
            const std::string unknown_log = join(unknown_result.log);
            probe.check(unknown_status == InvokeStatus::Ok && !unknown_result.ok &&
                            unknown_log.find("this-chain-does-not-exist") != std::string::npos &&
                            unknown_log.find("no chain in this constraint graph matches") != std::string::npos,
                        "an unknown chain is a NAMED refusal");
        }

        // ---- ⑫ 链的三种写法指到同一条约束 ----
        {
            for (const std::string& token : {chain, graph.constraints[0].name, std::string("0")}) {
                Params by = invoke_params;
                by["chain"] = token;
                OperatorResult by_result;
                const InvokeStatus by_status = run_operator_invoke("ik_takeover", by, ctx, by_result, &problem);
                probe.check(by_status == InvokeStatus::Ok && by_result.ok,
                            "chain token '" + token + "' resolves to a constraint: " + join(by_result.log));
            }
            probe.check(ik_constraint_graph_to_text(graph) == graph_after,
                        "resolving the same chain three ways still leaves the graph byte identical");
        }

        // ---- ⑬ 没有图 / 没有会话 ⇒ 点名拒绝 ----
        {
            InteractionContext no_graph = ctx;
            no_graph.ik_graph = nullptr;
            OperatorResult no_graph_result;
            const InvokeStatus no_graph_status =
                run_operator_invoke("ik_takeover", invoke_params, no_graph, no_graph_result, &problem);
            const std::string no_graph_log = join(no_graph_result.log);
            probe.check(no_graph_status == InvokeStatus::Ok && !no_graph_result.ok &&
                            no_graph_log.find("ik_graph == nullptr") != std::string::npos,
                        "a session without a constraint graph is a NAMED refusal");

            InteractionContext no_scene;
            no_scene.ik_graph = &graph;
            OperatorResult no_scene_result;
            const InvokeStatus no_scene_status =
                run_operator_invoke("ik_takeover", invoke_params, no_scene, no_scene_result, &problem);
            probe.check(no_scene_status == InvokeStatus::Ok && !no_scene_result.ok &&
                            join(no_scene_result.log).find("no scene") != std::string::npos,
                        "a context without a scene is a NAMED refusal");
            probe.check(ik_constraint_graph_to_text(graph) == graph_after, "the refusals above changed nothing");
        }

        // ---- ⑭ execute 拒绝 --chain（那一格只属于交互入口）----
        {
            Params chain_on_execute = execute_params;
            chain_on_execute["bindings"] = param("execute_graph");
            chain_on_execute["chain"] = chain;
            OperatorResult refused;
            const RunStatus status = run_operator("ik_takeover", chain_on_execute, refused, &problem);
            probe.check(status == RunStatus::Ok && !refused.ok && join(refused.log).find("--chain") != std::string::npos,
                        "the headless entry refuses --chain by name (it takes the WHOLE graph over)");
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

namespace {
const bool k_ik_takeover_probe_registered = mmdm::add_operator(mmdm::make_ik_takeover_probe_operator());
}  // namespace
