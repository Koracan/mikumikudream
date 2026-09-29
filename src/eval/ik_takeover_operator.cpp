// ik_takeover 算子（票 08 的「动一帧的 IK 目标」+ 票 40 的**交互入口**）：
//
//   mmdm ik_takeover --model <pmx> [--motion <vmd>] --bindings <file.ikgraph>
//                    (--frame N | --frames <spec|all>) [--goal x,y,z]                    (execute)
//   invoke: --chain <IK 骨名|约束名|约束下标> --frame N (会话提供 model/动作/约束图)      (票 40)
//
// 它只改**约束图**那个工程内文件 / 会话内存里那份图的**逐帧脏标记**（ADR-0011 的惰性接管）：
//   * --frames 接受 '12' / '0-30' / '0,3,5-7'（升序去重）；--goal 只允许配**单帧**。
//   * **--frames all（票 10 的第一条）**：把 [0..max_frame] 全标成接管，需要 --motion。
//   * 不给 --goal = **快照**：这一帧被接管，目标点取该帧源姿态里那根 goal 骨的世界位置
//     （ADR-0011 的「把 IK 目标放在末端当前位置」）。
//   * 本算子**不碰动作**：源 VMD 一个字节都不写（塌陷才是写动作的那一步）。
//   * 与模型对账失败 ⇒ rc=1 且**不写**文件（把 A 的约束图套到 B 上会静默改坏 B 的动作）。
//
// ★ 票 40：两条入口走**同一份核心**（eval/ik_takeover.h 的 ik_takeover_mark_frames）★
//   execute —— 从 --bindings 读图、改完写回那个文件（无头：图就是文件）。
//   invoke  —— 图由**会话**持有（InteractionContext::ik_graph 那一格借用视图），本入口**不读文件、
//              不写文件**；产物是宿主的。两条入口的「哪一帧」判定与写入只经过那一个函数。
//   ★ 目标点**不进**交互通道 ★：它已经在 IK 骨自己的键里（MMD 语义），所以交互入口**点名拒绝
//   --goal**，并且用它**不接受的 flag**（--model/--motion/--bindings/--output/--frames）做同一件事：
//   拒绝而不是静默忽略（票 32 的 invoke 口径）。
//   ★ 抓 IK 骨但这一帧 IK 关着 ⇒ 点名拒绝 ★（票 19 的实测：骨自己动了 7.427 而画面一个像素都不变）：
//   判定走 motion_sampler.h 的 ik_switch_on（票 37 的「使能」判据的**唯一**实现，票 40 从
//   motion_edit.cpp 的匿名 namespace 里导出）。
#include "eval/ik_cli_text.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "eval/motion_sampler.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "io/text_encoding.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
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

// 交互入口的拒绝**不写 stderr**：它跑在宿主的进程里（GUI），拒绝是"这次手势没做"，
// 由宿主转达（与 motion_edit_operator.cpp 的 invoke 同一个口径）。
OperatorResult fail_quiet(const std::string& message) {
    OperatorResult result;
    result.ok = false;
    result.log.push_back(log_line(LogLevel::Fail, message));
    return result;
}

bool read_text_file(const std::string& path, std::string& text, std::string& error) {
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

bool write_text_file(const std::string& path, const std::string& text, std::string& error) {
    std::ofstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary | std::ios::trunc);
    if (!file) {
        error = "cannot open for writing: " + path;
        return false;
    }
    if (!text.empty()) file.write(text.data(), static_cast<std::streamsize>(text.size()));
    file.close();
    if (!file) {
        error = "write failed: " + path;
        return false;
    }
    return true;
}

const std::string* present(const Params& params, const char* key) {
    const auto it = params.find(key);
    if (it == params.end() || it->second.empty()) return nullptr;
    return &it->second;
}

// ---- invoke：宿主把会话交进来（**不读文件、不写文件**）----
OperatorResult run_ik_takeover_invoke(const Params& params, InteractionContext& ctx) {
    OperatorResult result;
    const auto info = [&result](const std::string& text) { result.log.push_back(log_line(LogLevel::Info, text)); };

    // ---- ① 这一入口不接受的 flag：一律**点名拒绝**（静默忽略是禁止的）----
    for (const char* key : {"model", "motion", "bindings", "output"}) {
        if (present(params, key) != nullptr) {
            return fail_quiet(std::string("ik_takeover: --") + key + " is not accepted by the interactive entry: the model, "
                        "the motion and the constraint graph come from the SESSION (the graph is the session's own "
                        "object -- ADR-0011's addendum says the session holds it, not the Scene and not the seam), "
                        "and the product is the host's to save. The file you named would be silently ignored, so this "
                        "refuses instead");
        }
    }
    if (present(params, "goal") != nullptr) {
        return fail_quiet("ik_takeover: --goal is not accepted by the interactive entry, and that is the point of the "
                    "channel: the goal point already lives in the IK bone's OWN key (MMD's own semantics: the target "
                    "IS the world position of that bone), so a second copy in the request would be a second source of "
                    "truth. Key the IK bone (motion_set_key on it) and take the frame over here; the mark this entry "
                    "writes is the snapshot semantics (collapse takes the goal from that frame's own pose)");
    }
    if (present(params, "frames") != nullptr) {
        return fail_quiet("ik_takeover: --frames is not accepted by the interactive entry: one grab is ONE frame (the "
                    "gesture's granularity is the frame the user is on). Range/whole-motion takeovers go through the "
                    "headless entry, which owns the file");
    }

    // ---- ② 哪条链 / 哪一帧 ----
    const std::string* chain = present(params, "chain");
    if (chain == nullptr) {
        return fail_quiet("ik_takeover: the interactive entry needs --chain <the IK bone you grabbed>: name the IK bone "
                    "itself (or the constraint's name / index). Without it there is no way to tell which chain this "
                    "gesture is about");
    }
    const std::string* frame_text = present(params, "frame");
    if (frame_text == nullptr) {
        return fail_quiet("ik_takeover: the interactive entry needs --frame <N> (the frame the user is on)");
    }
    long long frame_value = 0;
    if (!ik_parse_int(*frame_text, frame_value) || frame_value < 0 || frame_value > 0x7fffffffLL) {
        return fail_quiet("ik_takeover: --frame must be an integer in [0, 2147483647], got '" + *frame_text + "'");
    }
    const FrameIndex frame = static_cast<FrameIndex>(frame_value);

    // ---- ③ 会话（借用视图）----
    if (ctx.scene == nullptr) {
        return fail_quiet("ik_takeover: the interactive context carries no scene (ctx.scene == nullptr), so there is nothing "
                    "to take over -- refusing instead of exiting 0 on a takeover that never happened");
    }
    if (ctx.active_model >= ctx.scene->models.size()) {
        return fail_quiet("ik_takeover: model index " + std::to_string(ctx.active_model) + " is out of range: the scene has " +
                    std::to_string(ctx.scene->models.size()) + " model instance(s)");
    }
    if (ctx.ik_graph == nullptr) {
        return fail_quiet("ik_takeover: this session carries NO constraint graph (InteractionContext::ik_graph == nullptr): "
                    "the graph is the SESSION's object (ADR-0011's addendum: held next to the Scene, persisted as the "
                    "existing .ikgraph text, never inside the Scene and never inside the edit request). Derive one "
                    "with ik_graph_from_model / fk_to_ik and hand it to the session; refusing instead of pretending "
                    "the frame was taken over");
    }
    ModelInstance& model = ctx.scene->models[ctx.active_model];
    if (frame > model.motion.max_frame) {
        return fail_quiet("ik_takeover: frame " + std::to_string(frame) + " is outside [0, " +
                    std::to_string(model.motion.max_frame) + "] (the session motion's max frame): extending a motion's "
                    "span is a separate operation -- nothing was written");
    }

    // ---- ④ 哪条链（图里的哪条约束 / 哪根 IK 骨）----
    std::size_t constraint = 0;
    BoneIndex ik_bone = -1;
    std::string error;
    if (!ik_takeover_resolve_subject(*ctx.ik_graph, model.skeleton, *chain, constraint, ik_bone, error)) {
        return fail_quiet("ik_takeover: " + error + " (nothing was written)");
    }

    // ---- ⑤ 这一帧这条 IK 使能吗（★ 唯一实现：ik_switch_on ★）----
    MotionSampler sampler(model);
    SampledMotion sampled;
    sampled.resize(model);
    sampler.sample(frame, sampled);
    if (!ik_switch_on(sampled, ik_bone)) {
        return fail_quiet(ik_takeover_ik_off_message(model.skeleton, *ctx.ik_graph, constraint, ik_bone, frame));
    }

    // ---- ⑥ ★ 唯一的标记写点 ★（快照语义：has_goal = false）----
    const std::size_t before = ctx.ik_graph->takeover.size();
    const std::string text_before = ik_constraint_graph_to_text(*ctx.ik_graph);
    const IkTakeoverOutcome outcome = ik_takeover_mark_frames(*ctx.ik_graph, std::vector<FrameIndex>{frame}, false, Vec3{});
    const std::string text_after = ik_constraint_graph_to_text(*ctx.ik_graph);

    char buffer[2048];
    std::snprintf(buffer, sizeof(buffer),
                  "ik_takeover.invoke: active_model=%zu chain_requested='%s' constraint=%zu name=%s ik_bone=%d(%s) "
                  "frame=%d goal=snapshot(the IK bone's own key) already_taken_over=%s",
                  ctx.active_model, chain->c_str(), constraint, ctx.ik_graph->constraints[constraint].name.c_str(),
                  ik_bone, ik_bone_label(model.skeleton, ik_bone).c_str(), frame,
                  outcome.frames.size() == 1 && outcome.frames[0].already_taken_over ? "true" : "false");
    info(buffer);
    std::snprintf(buffer, sizeof(buffer),
                  "ik_takeover.graph: constraints=%zu taken_over=%zu (was %zu) graph_text_bytes=%zu (was %zu) -- the "
                  "SESSION's graph is the only thing this entry changed; the motion and every file on disk are "
                  "untouched",
                  ctx.ik_graph->constraints.size(), ctx.ik_graph->takeover.size(), before, text_after.size(),
                  text_before.size());
    info(buffer);
    std::snprintf(buffer, sizeof(buffer),
                  "ik_takeover: frame %d taken over through %s on model '%s'; the goal point stays where it already "
                  "is -- in the IK bone's own key",
                  frame, ik_bone_label(model.skeleton, ik_bone).c_str(), model.name.c_str());
    result.log.push_back(log_line(LogLevel::Ok, buffer));
    return result;
}

// ---- execute：读文件 -> 同一个核心 -> 写回文件 ----
OperatorResult run_ik_takeover_execute(const Params& params) {
    OperatorResult result;
    const auto param = [&params](const char* name) -> std::string {
        const auto it = params.find(name);
        return it == params.end() ? std::string() : it->second;
    };
    const auto info = [&result](const std::string& text) { result.log.push_back(log_line(LogLevel::Info, text)); };

    // --chain 是交互入口的那一格（"接管哪条链"）：无头入口按帧表接管整张图，给了它只能是**静默忽略**
    // ⇒ 点名拒绝（票 06 的 flag 适用域教训）。
    if (present(params, "chain") != nullptr) {
        return fail("ik_takeover: --chain belongs to the INTERACTIVE entry (one grabbed IK bone on one frame). The "
                    "headless entry takes frames over for the WHOLE graph (which is what makes 'carry every "
                    "intersecting constraint' a construction property); naming one chain here would be silently "
                    "ignored, so this refuses instead");
    }

    const std::string model_path = param("model");
    const std::string bindings_path = param("bindings");
    if (model_path.empty() || bindings_path.empty()) {
        // 这两个 flag 在**共享参数表**里是 optional：交互入口从会话拿模型与图，并且**点名拒绝**它们
        // （静默忽略是禁止的）。所以 `required=true` 表达不了「哪条入口需要它」，只能由每条入口自己判 ——
        // 判出来仍然是 rc=1 的点名拒绝（与 motion_set_key 的 model/motion/output 同一个形状）。
        std::string missing;
        if (model_path.empty()) missing += " --model <pmx>";
        if (bindings_path.empty()) missing += " --bindings <path> (written by fk_to_ik / ik_graph_from_model)";
        return fail("ik_takeover: the headless entry needs" + missing +
                    ". (They are optional in the shared parameter table because the INTERACTIVE entry takes the "
                    "model and the constraint graph from the session and refuses these flags; nothing was written.)");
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
        if (!ik_parse_frame_spec(frame_text, frames, parse_error)) return fail("--frame: " + parse_error);
        if (frames.size() != 1) {
            return fail("--frame expects exactly one frame number, got '" + frame_text + "'");
        }
    } else if (frames_text == "all") {
        // 整段（票 10）：帧号从 --motion 的 max_frame 来。
        if (ik_trim(param("motion")).empty()) {
            return fail("--frames all needs --motion <vmd>: the constraint graph does not record how long the "
                        "motion is, so 'every frame' would have no upper bound (and taking over frames beyond the "
                        "motion's last keyframe would solve on a constant extrapolation)");
        }
    } else if (!ik_parse_frame_spec(frames_text, frames, parse_error)) {
        return fail("--frames: " + parse_error);
    }
    if (frames.empty() && frames_text != "all") return fail("--frames: no frame was given");
    const bool have_goal = !ik_trim(param("goal")).empty();
    Vec3 goal;
    if (have_goal) {
        if (!ik_parse_triple(param("goal"), goal, parse_error)) return fail("--goal: " + parse_error);
        if (frames.size() != 1) {
            return fail("--goal can only be combined with a single frame: the goal point is a per frame quantity, "
                        "and giving " + std::to_string(frames.size()) +
                        " frames the same point is a different intent (take them over one at a time if that is "
                        "what you mean)");
        }
    }

    ModelInstance model;
    std::string error;
    LoadStats load_stats;
    if (!load_model_file(model_path, model, error, &load_stats)) {
        return fail("cannot read model '" + model_path + "': " + error);
    }

    std::string text;
    if (!read_text_file(bindings_path, text, error)) return fail(error);
    IkConstraintGraph graph;
    if (!ik_constraint_graph_from_text(text, graph, error)) {
        return fail("cannot read the constraint graph '" + bindings_path + "': " + error);
    }
    if (graph.constraints.empty()) {
        return fail("the constraint graph '" + bindings_path + "' has no constraint at all: there is nothing to "
                    "take a frame over on (run fk_to_ik / ik_graph_from_model first)");
    }
    if (!ik_constraint_graph_matches_model(graph, model, error)) {
        return fail("the constraint graph '" + bindings_path + "' does not match '" + model_path + "': " + error);
    }

    // ---- '--frames all'：把动作的 [0..max_frame] 展开成逐帧标记（票 10） ----
    if (frames_text == "all") {
        Motion camera_motion;
        MotionLoadStats motion_stats;
        const std::string motion_path = ik_trim(param("motion"));
        if (!load_motion_file(motion_path, model, camera_motion, error, &motion_stats)) {
            return fail("cannot read the motion '" + motion_path + "': " + error);
        }
        for (const SceneWarning& warning : model.warnings) {
            result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
        }
        const FrameIndex last_frame = model.motion.max_frame;
        if (last_frame < 0) {
            return fail("--frames all: the motion '" + motion_path + "' carries no keyframe at all, so there is "
                        "no frame to take over");
        }
        for (FrameIndex frame = 0; frame <= last_frame; frame++) frames.push_back(frame);
        char buffer[1024];
        std::snprintf(buffer, sizeof(buffer),
                      "ik_takeover.all: motion='%s' max_frame=%d -> frames=[0..%d] (%zu frame(s), every one of "
                      "them snapshot unless --goal moves it) -- the whole motion is now constraint driven",
                      motion_path.c_str(), last_frame, last_frame, frames.size());
        info(buffer);
    }

    // ---- ★ 唯一的标记写点（execute 与 invoke 共用同一个核心）★ ----
    const IkTakeoverOutcome outcome = ik_takeover_mark_frames(graph, frames, have_goal, goal);
    for (const IkTakeoverFrameState& state : outcome.frames) {
        char buffer[512];
        std::snprintf(buffer, sizeof(buffer), "ik_takeover.frame: frame=%d goal=%s already_taken_over=%s", state.frame,
                      have_goal ? ("explicit(" + ik_text_vec(goal) + ")").c_str() : "snapshot(end_effector)",
                      state.already_taken_over ? "true" : "false");
        info(buffer);
    }
    const std::string updated = ik_constraint_graph_to_text(graph);
    if (!write_text_file(bindings_path, updated, error)) return fail(error);

    std::string list;
    for (const IkTakeoverFrame& entry : graph.takeover) {
        list += (list.empty() ? "" : ",") + std::to_string(entry.frame);
    }
    char buffer[1024];
    std::snprintf(buffer, sizeof(buffer),
                  "ik_takeover: model='%s' bindings=%s newly_taken_over=%zu frames=%zu [%s] goal=%s",
                  model.name.c_str(), bindings_path.c_str(), outcome.newly_taken_over, graph.takeover.size(),
                  list.c_str(), have_goal ? "explicit" : "snapshot");
    info(buffer);
    std::snprintf(buffer, sizeof(buffer),
                  "ik_takeover.graph: rewrote %s (%zu bytes, %zu constraint(s), %zu taken over frame(s)); the motion "
                  "was not touched",
                  bindings_path.c_str(), updated.size(), graph.constraints.size(), graph.takeover.size());
    result.log.push_back(log_line(LogLevel::Ok, buffer));
    return result;
}

}  // namespace

Operator make_ik_takeover_operator() {
    Operator op;
    op.name = "ik_takeover";
    op.summary =
        "ticket 08 lazy takeover + ticket 40's interactive entry: mark one frame, a frame range, or (with --frames "
        "all) the WHOLE motion of a constraint graph as TAKEN OVER, optionally moving that frame's IK goal. The "
        "headless entry rewrites only the project only constraint graph file -- the motion file is never touched; "
        "without --goal the frame keeps the snapshot semantics (the target sits on the frame's end effector), which "
        "is what makes 'take the WHOLE motion over' a no-op edit whose export is pure FK. The INTERACTIVE entry is "
        "the GUI gesture 'grab the IK bone's own translate handle': --chain names WHICH chain (the IK bone) and "
        "--frame WHICH frame; the graph is the session's own (borrowed through InteractionContext::ik_graph, "
        "ADR-0011's addendum), the goal point is NOT part of the channel (it already lives in the IK bone's own "
        "key), and a frame where that IK is switched OFF is refused BY NAME instead of silently doing nothing";
    op.params = {
        {"model", false, true, "PMX/PMD file to read: the constraint graph is checked against THIS model before a single "
                              "frame is marked (a graph built for another model is refused). NEEDED by the headless "
                              "entry (which refuses the call without it, naming the flag); the interactive entry takes "
                              "the model from the session and refuses the flag instead of ignoring it. It is optional "
                              "in this SHARED table because each entry judges it itself"},
        {"bindings", false, true, "the constraint graph to update (written by fk_to_ik / ik_graph_from_model; THIS "
                                 "tool's own format). NEEDED by the headless entry; the interactive entry gets the "
                                 "graph from the session (InteractionContext::ik_graph) and refuses the flag"},
        {"motion", false, true,
         "the source VMD motion; ONLY needed with '--frames all' (that is how the operator learns max_frame -- the "
         "constraint graph does not record how long the motion is). Opened READ ONLY: this operator never writes a "
         "motion byte. The interactive entry refuses the flag (the motion is the session's)"},
        {"frame", false, true, "a single frame to take over, e.g. '12'. Give exactly one of --frame / --frames (the "
                               "interactive entry takes exactly one frame: the grab gesture's granularity is the frame)"},
        {"frames", false, true,
         "a frame list/range to take over: '0-30', '3,5,7-9' (sorted and deduplicated), or 'all' = every frame of "
         "the motion given to --motion (ticket 10's 'convert the WHOLE motion to constraint driven' in one command). "
         "Give exactly one of --frame / --frames; --goal cannot be combined with a multi frame list. The interactive "
         "entry refuses it (one grab = one frame)"},
        {"goal", false, true,
         "the explicit goal point for that ONE frame, 'x,y,z' in world coordinates (MMD units). Without it the frame "
         "gets the SNAPSHOT semantics: the target is that frame's own end effector position. The INTERACTIVE entry "
         "refuses this flag: the goal point already lives in the IK bone's own key (a second copy would be a second "
         "source of truth)"},
        {"chain", false, true,
         "WHICH CHAIN this takeover is about -- used by the INTERACTIVE entry only (the gesture 'grab the IK bone's "
         "translate handle' is about exactly one chain): the IK bone's own name (e.g. the model's '左足ＩＫ'), a "
         "constraint name, or a constraint index. The session's graph must attach that constraint to an ENABLED IK "
         "bone of the active model, and the frame's IK state is judged at that bone (a frame where that IK is "
         "switched OFF is refused by name). The headless entry refuses the flag instead of silently ignoring it: it "
         "takes over the WHOLE graph by frame list, which is exactly what makes 'carry every intersecting "
         "constraint' true by construction"},
    };
    op.execute = [](const Params& params) { return run_ik_takeover_execute(params); };
    op.invoke = [](const Params& params, InteractionContext& ctx) { return run_ik_takeover_invoke(params, ctx); };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_ik_takeover_registered = mmdm::add_operator(mmdm::make_ik_takeover_operator());
}  // namespace
