// ik_takeover 算子（票 08 的「动一帧的 IK 目标」）：
//
//   mmdm ik_takeover --model <pmx> --bindings <file.ikgraph> (--frame N | --frames <spec>) [--goal x,y,z]
//
// 它只改**约束图**那个工程内文件里的**逐帧脏标记**（ADR-0011 的惰性接管）：
//   * --frames 接受 '12' / '0-30' / '0,3,5-7'（升序去重）；--goal 只允许配**单帧**（目标点是一帧一个量，
//     给一串帧配同一个目标点是没有意义的口径，与其猜不如拒绝）。
//   * 不给 --goal = **快照**：这一帧被接管，目标点取该帧末端骨自己的世界位置（ADR-0011 的
//     「把 IK 目标放在末端当前位置」）。给 --goal = 用户真的动过这一帧的目标；塌陷时解算就以
//     **该帧的源 FK 姿态**为初值、朝这个目标走。
//   * 本算子**不碰动作**：源 VMD 一个字节都不写（塌陷才是写动作的那一步）。
//   * 报出「这一帧其实真的被写进去没有」：与模型对账失败 ⇒ rc=1 且**不写**文件（把 A 的约束图套到
//     B 上会静默改坏 B 的动作，这是本项目最不能接受的一类事故）。
#include "eval/ik_cli_text.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_pose.h"
#include "io/pmx_reader.h"
#include "io/text_encoding.h"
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

}  // namespace

Operator make_ik_takeover_operator() {
    Operator op;
    op.name = "ik_takeover";
    op.summary =
        "ticket 08 lazy takeover: mark one frame (or a frame range) of a constraint graph as TAKEN OVER, optionally "
        "moving that frame's IK goal. It rewrites only the project only constraint graph -- the motion file is never "
        "touched; without --goal the frame keeps the snapshot semantics (the target sits on the frame's end effector)";
    op.params = {
        {"model", true, true, "PMX/PMD file to read: the constraint graph is checked against THIS model before a single "
                              "frame is marked (a graph built for another model is refused)"},
        {"bindings", true, true, "the constraint graph to update (written by fk_to_ik; THIS tool's own format)"},
        {"frame", false, true, "a single frame to take over, e.g. '12'. Give exactly one of --frame / --frames"},
        {"frames", false, true,
         "a frame list/range to take over: '0-30', '3,5,7-9' (sorted and deduplicated). Give exactly one of "
         "--frame / --frames; --goal cannot be combined with a multi frame list"},
        {"goal", false, true,
         "the explicit goal point for that ONE frame, 'x,y,z' in world coordinates (MMD units). Without it the frame "
         "gets the SNAPSHOT semantics: the target is that frame's own end effector position"},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;
        const auto param = [&params](const char* name) -> std::string {
            const auto it = params.find(name);
            return it == params.end() ? std::string() : it->second;
        };
        const auto info = [&result](const std::string& text) {
            result.log.push_back(log_line(LogLevel::Info, text));
        };

        const std::string model_path = param("model");
        if (model_path.empty()) return fail("ik_takeover requires --model <pmx>");
        const std::string bindings_path = param("bindings");
        if (bindings_path.empty()) return fail("ik_takeover requires --bindings <path> (written by fk_to_ik)");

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
        } else if (!ik_parse_frame_spec(frames_text, frames, parse_error)) {
            return fail("--frames: " + parse_error);
        }
        if (frames.empty()) return fail("--frames: no frame was given");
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
                        "take a frame over on (run fk_to_ik first)");
        }
        if (!ik_constraint_graph_matches_model(graph, model, error)) {
            return fail("the constraint graph '" + bindings_path + "' does not match '" + model_path + "': " + error);
        }

        std::size_t newly = 0;
        for (FrameIndex frame : frames) {
            const bool already = graph.covered(frame);
            graph.mark(frame, have_goal, goal);
            if (!already) newly++;
            char buffer[512];
            std::snprintf(buffer, sizeof(buffer), "ik_takeover.frame: frame=%d goal=%s already_taken_over=%s", frame,
                          have_goal ? ("explicit(" + ik_text_vec(goal) + ")").c_str() : "snapshot(end_effector)",
                          already ? "true" : "false");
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
                      model.name.c_str(), bindings_path.c_str(), newly, graph.takeover.size(), list.c_str(),
                      have_goal ? "explicit" : "snapshot");
        info(buffer);
        std::snprintf(buffer, sizeof(buffer),
                      "ik_takeover.graph: rewrote %s (%zu bytes, %zu constraint(s), %zu taken over frame(s)); the motion "
                      "was not touched",
                      bindings_path.c_str(), updated.size(), graph.constraints.size(), graph.takeover.size());
        result.log.push_back(log_line(LogLevel::Ok, buffer));
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_ik_takeover_registered = mmdm::add_operator(mmdm::make_ik_takeover_operator());
}  // namespace
