// 约束图 + 逐帧脏标记的实现（票 08）。
//
// ---- 文本格式（唯一持久化形态；.ikgraph）----
//
//     mmdm.ik.constraint-graph/1
//     model.name=左脚ＩＫ
//     model.bone.count=6
//     constraint.count=1
//     constraint.0.name=cli
//     constraint.0.end.bone=3
//     constraint.0.end.name=左足首
//     constraint.0.goal_bone=3
//     constraint.0.goal_position=0,0,0
//     constraint.0.iterations=40
//     constraint.0.link.count=2
//     constraint.0.link.0.bone=1
//     constraint.0.link.0.name=左足
//     constraint.0.link.0.limit=off
//     constraint.0.link.0.lower.degrees=0,0,0
//     constraint.0.link.0.upper.degrees=0,0,0
//     constraint.0.link.1.bone=2
//     constraint.0.link.1.name=左ひざ
//     constraint.0.link.1.limit=on
//     constraint.0.link.1.lower.degrees=-180,0,0
//     constraint.0.link.1.upper.degrees=-0.5,0,0
//     takeover.count=1
//     takeover.0.frame=12
//     takeover.0.goal=0.8,0.45,0
//
// 为什么是这个形状（而不是 JSON / 二进制）：
//   * **只有本算子认识**（ADR-0010 的导出面零开销）：文件第一行是自己的 magic，谁都不该拿它当交换格式；
//   * 逐行 key=value 让「哪一帧被接管」「链是哪几节」这两件事**肉眼可读、可以 grep、可以 diff**；
//   * 行里**没有路径、没有时间戳、没有随机数**：同一份工程数据两次写出逐字节相同（确定性，与
//     src/io/vmd_file.h 的写侧同一条纪律）。
// 限位盒写**度**（PMX 的角度限制在文件里也是给度数看的 UI 用；弧度只在解算内部）；
// 目标点/名字用 %.9g / 原文 —— %.9g 足够 float32 十进制往返（9 位有效数字）。
//
// ---- 为什么解析必须严格 ----
// 一个 typo 的 takeover.0.frame=（比如 key 拼错）如果被静默忽略，塌陷出来就是「未接管」的产物，
// 而验收里「只动一帧 ⇒ 恰好那一帧变」会变成假绿。所以：未知键、缺键、重复键、格式错一律失败。
#include "eval/ik_constraint_graph.h"

#include "eval/ik_cli_text.h"
#include "eval/ik_pose.h"

#include <algorithm>
#include <map>
#include <set>

namespace mmdm {
namespace {

const char kMagic[] = "mmdm.ik.constraint-graph/1";

std::string format_limit_degrees(const Vec3& radians) {
    return ik_text_vec(ik_radians_to_degrees(radians));
}

// 名字字段：值是**原文**（骨名可以有空格/非 ASCII），只有当它跨行才是错的。
bool valid_single_line(const std::string& text) {
    return text.find('\n') == std::string::npos && text.find('\r') == std::string::npos &&
           text.find('=') == std::string::npos;
}

}  // namespace

bool IkConstraintGraph::covered(FrameIndex frame) const {
    for (const IkTakeoverFrame& entry : takeover) {
        if (entry.frame == frame) return true;
    }
    return false;
}

const IkTakeoverFrame* IkConstraintGraph::takeover_of(FrameIndex frame) const {
    for (const IkTakeoverFrame& entry : takeover) {
        if (entry.frame == frame) return &entry;
    }
    return nullptr;
}

void IkConstraintGraph::mark(FrameIndex frame, bool has_goal, const Vec3& goal) {
    for (IkTakeoverFrame& entry : takeover) {
        if (entry.frame != frame) continue;
        entry.has_goal = has_goal;
        if (has_goal) entry.goal = goal;   // 「取消显式目标」= 再 mark 一次 has_goal=false
        return;
    }
    IkTakeoverFrame entry;
    entry.frame = frame;
    entry.has_goal = has_goal;
    entry.goal = goal;
    takeover.push_back(entry);
    std::sort(takeover.begin(), takeover.end(),
              [](const IkTakeoverFrame& a, const IkTakeoverFrame& b) { return a.frame < b.frame; });
}

void ik_constraint_graph_capture_model(IkConstraintGraph& graph, const ModelInstance& model) {
    graph.model_name = model.name;
    graph.model_bone_count = model.skeleton.bones.size();
}

std::string ik_constraint_graph_to_text(const IkConstraintGraph& graph) {
    std::string out;
    out += kMagic;
    out += "\n";
    out += "model.name=" + graph.model_name + "\n";
    out += "model.bone.count=" + std::to_string(graph.model_bone_count) + "\n";
    out += "constraint.count=" + std::to_string(graph.constraints.size()) + "\n";
    for (std::size_t i = 0; i < graph.constraints.size(); i++) {
        const IkConstraint& constraint = graph.constraints[i];
        const std::string at = "constraint." + std::to_string(i) + ".";
        out += at + "name=" + constraint.name + "\n";
        out += at + "end.bone=" + std::to_string(constraint.end_bone) + "\n";
        out += at + "end.name=" + constraint.end_name + "\n";
        out += at + "goal_bone=" + std::to_string(constraint.goal_bone) + "\n";
        out += at + "goal_position=" + ik_text_vec(constraint.goal_position) + "\n";
        out += at + "iterations=" + std::to_string(constraint.iteration_count) + "\n";
        out += at + "link.count=" + std::to_string(constraint.links.size()) + "\n";
        for (std::size_t k = 0; k < constraint.links.size(); k++) {
            const IkConstraintLink& link = constraint.links[k];
            const std::string at_link = at + "link." + std::to_string(k) + ".";
            out += at_link + "bone=" + std::to_string(link.bone) + "\n";
            out += at_link + "name=" + link.bone_name + "\n";
            out += at_link + "limit=" + std::string(link.limit.enabled ? "on" : "off") + "\n";
            out += at_link + "lower.degrees=" + format_limit_degrees(link.limit.lower) + "\n";
            out += at_link + "upper.degrees=" + format_limit_degrees(link.limit.upper) + "\n";
        }
    }
    out += "takeover.count=" + std::to_string(graph.takeover.size()) + "\n";
    for (std::size_t j = 0; j < graph.takeover.size(); j++) {
        const IkTakeoverFrame& entry = graph.takeover[j];
        const std::string at = "takeover." + std::to_string(j) + ".";
        out += at + "frame=" + std::to_string(entry.frame) + "\n";
        // 没有这一行 = 这一帧没有显式目标（快照语义：目标点取该帧末端的世界位置）。
        if (entry.has_goal) out += at + "goal=" + ik_text_vec(entry.goal) + "\n";
    }
    return out;
}

bool ik_constraint_graph_from_text(const std::string& text, IkConstraintGraph& graph, std::string& error) {
    graph = IkConstraintGraph{};
    // 1) 逐行拆开：magic 行 + key=value 行；空行与 # 注释跳过。
    std::map<std::string, std::string> values;
    bool magic_seen = false;
    std::size_t line_number = 0;
    for (const std::string& raw_line : ik_split(text, '\n')) {
        line_number++;
        const std::string line = ik_trim(raw_line);
        if (line.empty()) continue;
        if (line[0] == '#') continue;
        const std::size_t equals = line.find('=');
        if (equals == std::string::npos) {
            if (!magic_seen && values.empty() && line == kMagic) {
                magic_seen = true;
                continue;
            }
            error = "line " + std::to_string(line_number) + ": expected 'key=value' or the '" + std::string(kMagic) +
                    "' magic line, got '" + line + "'";
            return false;
        }
        const std::string key = ik_trim(line.substr(0, equals));
        const std::string value = line.substr(equals + 1);
        if (key.empty()) {
            error = "line " + std::to_string(line_number) + ": empty key";
            return false;
        }
        if (!values.emplace(key, value).second) {
            error = "line " + std::to_string(line_number) + ": duplicate key '" + key + "'";
            return false;
        }
    }
    if (!magic_seen) {
        error = "the file does not start with '" + std::string(kMagic) +
                "' (this file is only recognized by this tool's own operators; it is not a PMX/VMD and no other "
                "program should read it)";
        return false;
    }

    // 2) 取用 + 记账：consumed 里的键才算「认识」，剩下的键一律报未知（严格）。
    std::set<std::string> consumed;
    const auto require = [&](const std::string& key, std::string& out) {
        const auto it = values.find(key);
        if (it == values.end()) {
            error = "missing key '" + key + "'";
            return false;
        }
        consumed.insert(key);
        out = it->second;
        return true;
    };
    const auto require_index = [&](const std::string& key, long long limit, long long& out) {
        std::string text_value;
        if (!require(key, text_value)) return false;
        if (!ik_parse_int(text_value, out)) {
            error = "key '" + key + "': expected an integer, got '" + text_value + "'";
            return false;
        }
        if (limit >= 0 && (out < 0 || out >= limit)) {
            error = "key '" + key + "': index " + std::to_string(out) + " is out of range [0, " +
                    std::to_string(limit) + ")";
            return false;
        }
        return true;
    };
    const auto require_degrees = [&](const std::string& key, Vec3& out) {
        std::string text_value;
        if (!require(key, text_value)) return false;
        std::string triple_error;
        if (!ik_parse_triple(text_value, out, triple_error)) {
            error = "key '" + key + "': " + triple_error;
            return false;
        }
        out = ik_degrees_to_radians(out);
        return true;
    };

    std::string text_value;
    long long model_bones = 0;
    if (!require("model.name", graph.model_name)) return false;
    if (!require_index("model.bone.count", -1, model_bones)) return false;
    if (model_bones < 0) {
        error = "key 'model.bone.count': must not be negative, got " + std::to_string(model_bones);
        return false;
    }
    graph.model_bone_count = static_cast<std::size_t>(model_bones);

    long long constraint_count = 0;
    if (!require_index("constraint.count", -1, constraint_count)) return false;
    if (constraint_count < 0 || constraint_count > 4096) {
        error = "key 'constraint.count': must be in [0, 4096], got " + std::to_string(constraint_count);
        return false;
    }
    graph.constraints.resize(static_cast<std::size_t>(constraint_count));
    for (long long i = 0; i < constraint_count; i++) {
        IkConstraint& constraint = graph.constraints[static_cast<std::size_t>(i)];
        const std::string at = "constraint." + std::to_string(i) + ".";
        if (!require(at + "name", constraint.name)) return false;
        long long end_bone = 0;
        if (!require_index(at + "end.bone", -1, end_bone)) return false;
        constraint.end_bone = static_cast<BoneIndex>(end_bone);
        if (!require(at + "end.name", constraint.end_name)) return false;
        long long goal_bone = 0;
        if (!require_index(at + "goal_bone", -1, goal_bone)) return false;
        constraint.goal_bone = static_cast<BoneIndex>(goal_bone);
        std::string goal_text;
        if (!require(at + "goal_position", goal_text)) return false;
        std::string triple_error;
        if (!ik_parse_triple(goal_text, constraint.goal_position, triple_error)) {
            error = "key '" + at + "goal_position': " + triple_error;
            return false;
        }
        long long iterations = 0;
        if (!require_index(at + "iterations", -1, iterations)) return false;
        if (iterations < 1 || iterations > 100000) {
            error = "key '" + at + "iterations': must be in [1, 100000], got " + std::to_string(iterations);
            return false;
        }
        constraint.iteration_count = static_cast<int>(iterations);
        long long link_count = 0;
        if (!require_index(at + "link.count", -1, link_count)) return false;
        if (link_count < 1 || link_count > 4096) {
            error = "key '" + at + "link.count': must be in [1, 4096], got " + std::to_string(link_count);
            return false;
        }
        constraint.links.resize(static_cast<std::size_t>(link_count));
        for (long long k = 0; k < link_count; k++) {
            IkConstraintLink& link = constraint.links[static_cast<std::size_t>(k)];
            const std::string at_link = at + "link." + std::to_string(k) + ".";
            long long bone = 0;
            if (!require_index(at_link + "bone", -1, bone)) return false;
            link.bone = static_cast<BoneIndex>(bone);
            if (!require(at_link + "name", link.bone_name)) return false;
            std::string limit_text;
            if (!require(at_link + "limit", limit_text)) return false;
            if (limit_text == "on") {
                link.limit.enabled = true;
            } else if (limit_text == "off") {
                link.limit.enabled = false;
            } else {
                error = "key '" + at_link + "limit': expected 'on' or 'off', got '" + limit_text + "'";
                return false;
            }
            if (!require_degrees(at_link + "lower.degrees", link.limit.lower)) return false;
            if (!require_degrees(at_link + "upper.degrees", link.limit.upper)) return false;
            for (int axis = 0; axis < 3; axis++) {
                const float lower = axis == 0 ? link.limit.lower.x : (axis == 1 ? link.limit.lower.y : link.limit.lower.z);
                const float upper = axis == 0 ? link.limit.upper.x : (axis == 1 ? link.limit.upper.y : link.limit.upper.z);
                if (lower > upper) {
                    error = "key '" + at_link + "lower.degrees': the lower bound is above the upper bound on axis " +
                            std::to_string(axis) + ": the box would be empty";
                    return false;
                }
            }
        }
    }

    long long takeover_count = 0;
    if (!require_index("takeover.count", -1, takeover_count)) return false;
    if (takeover_count < 0 || takeover_count > 1000000) {
        error = "key 'takeover.count': must be in [0, 1000000], got " + std::to_string(takeover_count);
        return false;
    }
    for (long long j = 0; j < takeover_count; j++) {
        const std::string at = "takeover." + std::to_string(j) + ".";
        IkTakeoverFrame entry;
        long long frame = 0;
        if (!require_index(at + "frame", -1, frame)) return false;
        if (frame < 0) {
            error = "key '" + at + "frame': must not be negative, got " + std::to_string(frame);
            return false;
        }
        entry.frame = static_cast<FrameIndex>(frame);
        const auto goal_it = values.find(at + "goal");
        if (goal_it != values.end()) {
            consumed.insert(at + "goal");
            std::string triple_error;
            if (!ik_parse_triple(goal_it->second, entry.goal, triple_error)) {
                error = "key '" + at + "goal': " + triple_error;
                return false;
            }
            entry.has_goal = true;
        }
        if (graph.covered(entry.frame)) {
            error = "key '" + at + "frame': frame " + std::to_string(entry.frame) +
                    " appears twice: the per frame dirty mark must be one entry per frame";
            return false;
        }
        graph.takeover.push_back(entry);
    }
    std::sort(graph.takeover.begin(), graph.takeover.end(),
              [](const IkTakeoverFrame& a, const IkTakeoverFrame& b) { return a.frame < b.frame; });

    for (const auto& entry : values) {
        if (consumed.count(entry.first) != 0) continue;
        error = "unknown key '" + entry.first +
                "': this reader refuses unknown keys (a typo would silently drop a constraint or a dirty mark)";
        return false;
    }
    return true;
}

bool ik_constraint_graph_matches_model(const IkConstraintGraph& graph, const ModelInstance& model,
                                       std::string& error) {
    const DeformSkeleton& skeleton = model.skeleton;
    if (graph.model_bone_count != skeleton.bones.size()) {
        error = "the constraint graph was built for a model with " + std::to_string(graph.model_bone_count) +
                " bones but this model has " + std::to_string(skeleton.bones.size()) +
                ": bone indices would point at different bones";
        return false;
    }
    if (!graph.model_name.empty() && !model.name.empty() && graph.model_name != model.name) {
        error = "the constraint graph was built for model '" + graph.model_name + "' but this model is '" + model.name +
                "': refusing to apply one model's constraint graph to another (re-run fk_to_ik to rebuild it)";
        return false;
    }
    const auto check_bone = [&](BoneIndex bone, const std::string& name, const char* what) {
        if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size()) {
            error = std::string(what) + " index " + std::to_string(bone) + " is not in this model (" +
                    std::to_string(skeleton.bones.size()) + " bones)";
            return false;
        }
        if (skeleton.bones[static_cast<std::size_t>(bone)].name != name) {
            error = std::string(what) + " index " + std::to_string(bone) + " is '" +
                    skeleton.bones[static_cast<std::size_t>(bone)].name + "' in this model but the constraint graph "
                    "says '" + name + "': the graph was built against a different model";
            return false;
        }
        return true;
    };
    for (const IkConstraint& constraint : graph.constraints) {
        if (!check_bone(constraint.end_bone, constraint.end_name, "the end bone")) return false;
        if (constraint.has_goal_bone() && constraint.goal_bone >= static_cast<BoneIndex>(skeleton.bones.size())) {
            error = "the goal bone index " + std::to_string(constraint.goal_bone) + " is not in this model";
            return false;
        }
        for (const IkConstraintLink& link : constraint.links) {
            if (!check_bone(link.bone, link.bone_name, "a chain link")) return false;
        }
    }
    return true;
}

bool ik_parse_limits(const DeformSkeleton& skeleton, const std::string& spec, IkConstraint& constraint,
                     std::string& error) {
    for (const std::string& raw_entry : ik_split(spec, ';')) {
        const std::string entry = ik_trim(raw_entry);
        if (entry.empty()) continue;
        const std::size_t equals = entry.find('=');
        if (equals == std::string::npos) {
            error = "entry '" + entry + "' must look like 'bone=lx,ly,lz,ux,uy,uz' or 'bone=off'";
            return false;
        }
        const BoneIndex bone = ik_resolve_bone(skeleton, entry.substr(0, equals), error);
        if (bone < 0) return false;
        IkConstraintLink* target = nullptr;
        for (IkConstraintLink& link : constraint.links) {
            if (link.bone == bone) target = &link;
        }
        if (target == nullptr) {
            error = "entry '" + entry + "' names " + ik_bone_label(skeleton, bone) +
                    ", which is not one of the chain links: a limit box belongs to a chain link, otherwise it would "
                    "never take effect";
            return false;
        }
        const std::string box = ik_trim(entry.substr(equals + 1));
        if (box == "off" || box == "none") {
            target->limit.enabled = false;
            continue;
        }
        const std::vector<std::string> numbers = ik_split(box, ',');
        if (numbers.size() != 6) {
            error = "entry '" + entry + "' needs six numbers 'lx,ly,lz,ux,uy,uz' in degrees";
            return false;
        }
        double values[6] = {0.0, 0.0, 0.0, 0.0, 0.0, 0.0};
        for (int i = 0; i < 6; i++) {
            if (!ik_parse_float(numbers[static_cast<std::size_t>(i)], values[i])) {
                error = "entry '" + entry + "': '" + ik_trim(numbers[static_cast<std::size_t>(i)]) +
                        "' is not a number";
                return false;
            }
        }
        target->limit.enabled = true;
        target->limit.lower = ik_degrees_to_radians(
            Vec3{static_cast<float>(values[0]), static_cast<float>(values[1]), static_cast<float>(values[2])});
        target->limit.upper = ik_degrees_to_radians(
            Vec3{static_cast<float>(values[3]), static_cast<float>(values[4]), static_cast<float>(values[5])});
        for (int axis = 0; axis < 3; axis++) {
            const float lower =
                axis == 0 ? target->limit.lower.x : (axis == 1 ? target->limit.lower.y : target->limit.lower.z);
            const float upper =
                axis == 0 ? target->limit.upper.x : (axis == 1 ? target->limit.upper.y : target->limit.upper.z);
            if (lower > upper) {
                error = "entry '" + entry + "' has a lower bound above its upper bound on axis " +
                        std::to_string(axis) + ": the box would be empty, nothing could ever be inside";
                return false;
            }
        }
    }
    return true;
}

std::vector<BoneIndex> ik_constraint_affected_bones(const DeformSkeleton& skeleton,
                                                    const std::vector<IkConstraint>& constraints) {
    const std::size_t count = skeleton.bones.size();
    std::vector<BoneIndex> parent(count, -1);
    std::vector<std::vector<BoneIndex>> children(count);
    for (std::size_t i = 0; i < count; i++) {
        const BoneIndex p = skeleton.bones[i].parent;
        if (p < 0 || static_cast<std::size_t>(p) >= count || static_cast<std::size_t>(p) == i) continue;
        bool loop = false;
        BoneIndex walk = p;
        for (std::size_t step = 0; step <= count; step++) {
            if (walk == static_cast<BoneIndex>(i)) {
                loop = true;
                break;
            }
            const BoneIndex next = skeleton.bones[static_cast<std::size_t>(walk)].parent;
            if (next < 0 || static_cast<std::size_t>(next) >= count || next == walk) break;
            walk = next;
        }
        if (loop) continue;
        parent[i] = p;
    }
    for (std::size_t i = 0; i < count; i++) {
        if (parent[i] >= 0) children[static_cast<std::size_t>(parent[i])].push_back(static_cast<BoneIndex>(i));
    }

    std::vector<char> seen(count, 0);
    for (const IkConstraint& constraint : constraints) {
        for (const IkConstraintLink& link : constraint.links) {
            if (link.bone < 0 || static_cast<std::size_t>(link.bone) >= count) continue;
            // 链节的子树（含链节自己）：CCD 的 rotate_subtree 绕链节原点刚性旋转整棵子树。
            std::vector<BoneIndex> stack{link.bone};
            while (!stack.empty()) {
                const BoneIndex bone = stack.back();
                stack.pop_back();
                if (seen[static_cast<std::size_t>(bone)] != 0) continue;
                seen[static_cast<std::size_t>(bone)] = 1;
                for (BoneIndex child : children[static_cast<std::size_t>(bone)]) stack.push_back(child);
            }
        }
    }
    std::vector<BoneIndex> out;
    for (std::size_t i = 0; i < count; i++) {
        if (seen[i] != 0) out.push_back(static_cast<BoneIndex>(i));
    }
    return out;
}

}  // namespace mmdm
