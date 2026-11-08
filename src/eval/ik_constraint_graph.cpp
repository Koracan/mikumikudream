#include "eval/ik_constraint_graph.h"

#include "eval/ik_cli_text.h"
#include "eval/ik_pose.h"
#include "eval/motion_edit.h"

#include <algorithm>
#include <map>
#include <set>

namespace mmdm {
namespace {

const char kMagic[] = "mmdm.ik.constraint-graph/2";
const char kMagicFamily[] = "mmdm.ik.constraint-graph/";

std::string format_limit_degrees(const Vec3 &radians) { return ik_text_vec(ik_radians_to_degrees(radians)); }

bool valid_single_line(const std::string &text) {
    return text.find('\n') == std::string::npos && text.find('\r') == std::string::npos &&
           text.find('=') == std::string::npos;
}

}

const char *ik_goal_kind_name(IkGoalKind kind) {
    switch (kind) {
    case IkGoalKind::kBone:
        return "bone";
    case IkGoalKind::kController:
        return "controller";
    case IkGoalKind::kPoint:
        return "point";
    }
    return "bone";
}

bool ik_goal_kind_from_name(const std::string &name, IkGoalKind &out) {
    if (name == "bone") {
        out = IkGoalKind::kBone;
        return true;
    }
    if (name == "controller") {
        out = IkGoalKind::kController;
        return true;
    }
    if (name == "point") {
        out = IkGoalKind::kPoint;
        return true;
    }
    return false;
}

const char *ik_constraint_source_name(IkConstraintSource source) {
    return source == IkConstraintSource::kController ? "controller" : "model";
}

bool ik_constraint_source_from_name(const std::string &name, IkConstraintSource &out) {
    if (name == "model") {
        out = IkConstraintSource::kModel;
        return true;
    }
    if (name == "controller") {
        out = IkConstraintSource::kController;
        return true;
    }
    return false;
}

std::string ik_constraint_controller_name(const IkConstraint &constraint) {
    switch (constraint.goal_kind) {
    case IkGoalKind::kBone:
        return constraint.goal_bone_name;
    case IkGoalKind::kController:
        return constraint.goal_controller;
    case IkGoalKind::kPoint:
        return std::string();
    }
    return std::string();
}

std::size_t IkConstraintGraph::count_with_source(IkConstraintSource source) const {
    std::size_t count = 0;
    for (const IkConstraint &constraint : constraints) {
        if (constraint.source == source)
            count++;
    }
    return count;
}

std::vector<FrameIndex> ik_constraint_graph_driven_frame_list(const IkConstraintGraph &graph,
                                                              const MotionValue &motion) {
    std::set<std::string> controllers;
    for (const IkConstraint &constraint : graph.constraints) {
        const std::string name = ik_constraint_controller_name(constraint);
        if (!name.empty())
            controllers.insert(name);
    }
    std::set<FrameIndex> frames;
    if (controllers.empty())
        return std::vector<FrameIndex>();
    //   骨型控制器的键住在骨键里，非骨控制器的键住在它自己那一份里：两处都读，否则「这一帧由控制器驱动」
    //   对生成出来的控制器永远答「没有」。
    motion.bone_tracks().for_each([&](const BoneTrackValue &track) {
        if (controllers.count(track.bone_name) == 0)
            return;
        track.keyframes.for_each([&](const BoneKeyframe &key) { frames.insert(key.frame); });
    });
    motion.controller_tracks().for_each([&](const ControllerTrackValue &track) {
        if (controllers.count(track.name) == 0)
            return;
        track.keyframes.for_each([&](const ControllerKeyframe &key) { frames.insert(key.frame); });
    });
    return std::vector<FrameIndex>(frames.begin(), frames.end());
}

std::size_t ik_constraint_graph_driven_frames(const IkConstraintGraph &graph, const MotionValue &motion) {
    return ik_constraint_graph_driven_frame_list(graph, motion).size();
}

void ik_constraint_graph_capture_model(IkConstraintGraph &graph, const DeformSkeleton &skeleton,
                                       const std::string &model_name) {
    graph.model_name = model_name;
    graph.model_bone_count = skeleton.bones.size();
}

std::string ik_constraint_graph_to_text(const IkConstraintGraph &graph) {
    std::string out;
    out += kMagic;
    out += "\n";
    out += "model.name=" + graph.model_name + "\n";
    out += "model.bone.count=" + std::to_string(graph.model_bone_count) + "\n";
    out += "constraint.count=" + std::to_string(graph.constraints.size()) + "\n";
    for (std::size_t i = 0; i < graph.constraints.size(); i++) {
        const IkConstraint &constraint = graph.constraints[i];
        const std::string at = "constraint." + std::to_string(i) + ".";
        out += at + "name=" + constraint.name + "\n";
        out += at + "end.bone=" + std::to_string(constraint.end_bone) + "\n";
        out += at + "end.name=" + constraint.end_name + "\n";
        out += at + "goal.kind=" + ik_goal_kind_name(constraint.goal_kind) + "\n";
        out += at + "goal.bone=" + std::to_string(constraint.goal_bone) + "\n";
        out += at + "goal.bone.name=" + constraint.goal_bone_name + "\n";
        out += at + "goal.controller=" + constraint.goal_controller + "\n";
        out += at + "goal.position=" + ik_text_vec(constraint.goal_position) + "\n";
        out += at + "pole.controller=" + constraint.pole_controller + "\n";
        out += at + "source=" + ik_constraint_source_name(constraint.source) + "\n";
        out += at + "iterations=" + std::to_string(constraint.iteration_count) + "\n";
        out += at + "link.count=" + std::to_string(constraint.links.size()) + "\n";
        for (std::size_t k = 0; k < constraint.links.size(); k++) {
            const IkConstraintLink &link = constraint.links[k];
            const std::string at_link = at + "link." + std::to_string(k) + ".";
            out += at_link + "bone=" + std::to_string(link.bone) + "\n";
            out += at_link + "name=" + link.bone_name + "\n";
            out += at_link + "limit=" + std::string(link.limit.enabled ? "on" : "off") + "\n";
            out += at_link + "lower.degrees=" + format_limit_degrees(link.limit.lower) + "\n";
            out += at_link + "upper.degrees=" + format_limit_degrees(link.limit.upper) + "\n";
        }
    }
    return out;
}

bool ik_constraint_graph_from_text(const std::string &text, IkConstraintGraph &graph, std::string &error) {
    graph = IkConstraintGraph{};
    std::map<std::string, std::string> values;
    std::string magic;
    std::size_t line_number = 0;
    for (const std::string &raw_line : ik_split(text, '\n')) {
        line_number++;
        const std::string line = ik_trim(raw_line);
        if (line.empty())
            continue;
        if (line[0] == '#')
            continue;
        const std::size_t equals = line.find('=');
        if (equals == std::string::npos) {
            if (magic.empty() && values.empty() &&
                line.compare(0, std::string(kMagicFamily).size(), kMagicFamily) == 0) {
                magic = line;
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
    if (magic.empty()) {
        error = "the file does not start with '" + std::string(kMagic) +
                "' (this file is only recognized by this tool's own operators; it is not a PMX/VMD and no other "
                "program should read it)";
        return false;
    }
    if (magic != kMagic) {
        error = "the magic of this file is '" + magic + "' but this build only reads '" + std::string(kMagic) +
                "': version 1 of the constraint graph carried a per frame takeover account and one goal bone per "
                "constraint, and version 2 has no home for that account (a frame is driven by a controller when this "
                "motion carries that controller's key, so the account is gone). Dropping an account on the way in "
                "would silently change which frames the fold drives, so reading a version 1 graph is refused by name "
                "-- re-derive it with build_ik_graph and mark the frames again";
        return false;
    }

    std::set<std::string> consumed;
    const auto require = [&](const std::string &key, std::string &out) {
        const auto it = values.find(key);
        if (it == values.end()) {
            error = "missing key '" + key + "'";
            return false;
        }
        consumed.insert(key);
        out = it->second;
        return true;
    };
    const auto require_name = [&](const std::string &key, std::string &out) {
        if (!require(key, out))
            return false;
        if (!valid_single_line(out)) {
            error = "key '" + key + "': a name must be one line and must not carry '=', got '" + out + "'";
            return false;
        }
        return true;
    };
    const auto require_index = [&](const std::string &key, long long limit, long long &out) {
        std::string text_value;
        if (!require(key, text_value))
            return false;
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
    const auto require_degrees = [&](const std::string &key, Vec3 &out) {
        std::string text_value;
        if (!require(key, text_value))
            return false;
        std::string triple_error;
        if (!ik_parse_triple(text_value, out, triple_error)) {
            error = "key '" + key + "': " + triple_error;
            return false;
        }
        out = ik_degrees_to_radians(out);
        return true;
    };

    long long model_bones = 0;
    if (!require_name("model.name", graph.model_name))
        return false;
    if (!require_index("model.bone.count", -1, model_bones))
        return false;
    if (model_bones < 0) {
        error = "key 'model.bone.count': must not be negative, got " + std::to_string(model_bones);
        return false;
    }
    graph.model_bone_count = static_cast<std::size_t>(model_bones);

    long long constraint_count = 0;
    if (!require_index("constraint.count", -1, constraint_count))
        return false;
    if (constraint_count < 0 || constraint_count > 4096) {
        error = "key 'constraint.count': must be in [0, 4096], got " + std::to_string(constraint_count);
        return false;
    }
    graph.constraints.resize(static_cast<std::size_t>(constraint_count));
    for (long long i = 0; i < constraint_count; i++) {
        IkConstraint &constraint = graph.constraints[static_cast<std::size_t>(i)];
        const std::string at = "constraint." + std::to_string(i) + ".";
        if (!require_name(at + "name", constraint.name))
            return false;
        long long end_bone = 0;
        if (!require_index(at + "end.bone", -1, end_bone))
            return false;
        constraint.end_bone = static_cast<BoneIndex>(end_bone);
        if (!require_name(at + "end.name", constraint.end_name))
            return false;
        std::string kind_text;
        if (!require(at + "goal.kind", kind_text))
            return false;
        if (!ik_goal_kind_from_name(kind_text, constraint.goal_kind)) {
            error = "key '" + at + "goal.kind': expected 'bone', 'controller' or 'point', got '" + kind_text + "'";
            return false;
        }
        long long goal_bone = 0;
        if (!require_index(at + "goal.bone", -1, goal_bone))
            return false;
        constraint.goal_bone = static_cast<BoneIndex>(goal_bone);
        if (!require_name(at + "goal.bone.name", constraint.goal_bone_name))
            return false;
        if (!require_name(at + "goal.controller", constraint.goal_controller))
            return false;
        std::string goal_text;
        if (!require(at + "goal.position", goal_text))
            return false;
        std::string triple_error;
        if (!ik_parse_triple(goal_text, constraint.goal_position, triple_error)) {
            error = "key '" + at + "goal.position': " + triple_error;
            return false;
        }
        if (!require_name(at + "pole.controller", constraint.pole_controller))
            return false;
        std::string source_text;
        if (!require(at + "source", source_text))
            return false;
        if (!ik_constraint_source_from_name(source_text, constraint.source)) {
            error = "key '" + at + "source': expected 'model' or 'controller', got '" + source_text + "'";
            return false;
        }
        const auto refuse_goal = [&](const std::string &why) {
            error = "key '" + at + "goal.kind=" + kind_text + "': " + why;
            return false;
        };
        if (constraint.goal_kind == IkGoalKind::kBone) {
            if (constraint.goal_bone < 0 || constraint.goal_bone_name.empty()) {
                return refuse_goal("a bone goal needs both 'goal.bone' and 'goal.bone.name' (a bone index without the "
                                   "name it belongs to cannot be checked against a model)");
            }
            if (!constraint.goal_controller.empty())
                return refuse_goal("a bone goal must not name a controller as well: that would be two goals");
        } else if (constraint.goal_kind == IkGoalKind::kController) {
            if (constraint.goal_controller.empty())
                return refuse_goal("a controller goal needs 'goal.controller' (the controller is addressed by name)");
            if (constraint.goal_bone >= 0 || !constraint.goal_bone_name.empty())
                return refuse_goal("a controller goal must not carry a bone index or a bone name as well");
        } else {
            if (constraint.goal_bone >= 0 || !constraint.goal_bone_name.empty() || !constraint.goal_controller.empty())
                return refuse_goal("a point goal is the world coordinate in 'goal.position' and nothing else");
        }
        long long iterations = 0;
        if (!require_index(at + "iterations", -1, iterations))
            return false;
        if (iterations < 1 || iterations > 100000) {
            error = "key '" + at + "iterations': must be in [1, 100000], got " + std::to_string(iterations);
            return false;
        }
        constraint.iteration_count = static_cast<int>(iterations);
        long long link_count = 0;
        if (!require_index(at + "link.count", -1, link_count))
            return false;
        if (link_count < 1 || link_count > 4096) {
            error = "key '" + at + "link.count': must be in [1, 4096], got " + std::to_string(link_count);
            return false;
        }
        constraint.links.resize(static_cast<std::size_t>(link_count));
        for (long long k = 0; k < link_count; k++) {
            IkConstraintLink &link = constraint.links[static_cast<std::size_t>(k)];
            const std::string at_link = at + "link." + std::to_string(k) + ".";
            long long bone = 0;
            if (!require_index(at_link + "bone", -1, bone))
                return false;
            link.bone = static_cast<BoneIndex>(bone);
            if (!require_name(at_link + "name", link.bone_name))
                return false;
            std::string limit_text;
            if (!require(at_link + "limit", limit_text))
                return false;
            if (limit_text == "on") {
                link.limit.enabled = true;
            } else if (limit_text == "off") {
                link.limit.enabled = false;
            } else {
                error = "key '" + at_link + "limit': expected 'on' or 'off', got '" + limit_text + "'";
                return false;
            }
            if (!require_degrees(at_link + "lower.degrees", link.limit.lower))
                return false;
            if (!require_degrees(at_link + "upper.degrees", link.limit.upper))
                return false;
            for (int axis = 0; axis < 3; axis++) {
                const float lower =
                    axis == 0 ? link.limit.lower.x : (axis == 1 ? link.limit.lower.y : link.limit.lower.z);
                const float upper =
                    axis == 0 ? link.limit.upper.x : (axis == 1 ? link.limit.upper.y : link.limit.upper.z);
                if (lower > upper) {
                    error = "key '" + at_link + "lower.degrees': the lower bound is above the upper bound on axis " +
                            std::to_string(axis) + ": the box would be empty";
                    return false;
                }
            }
        }
    }

    for (const auto &entry : values) {
        if (consumed.count(entry.first) != 0)
            continue;
        error = "unknown key '" + entry.first +
                "': this reader refuses unknown keys (a typo would silently drop a constraint or one of its facts)";
        return false;
    }
    return true;
}

bool ik_constraint_graph_matches_model(const IkConstraintGraph &graph, const DeformSkeleton &skeleton,
                                       const std::string &model_name, const MotionValue &motion, std::string &error) {
    if (graph.model_bone_count != skeleton.bones.size()) {
        error = "the constraint graph was built for a model with " + std::to_string(graph.model_bone_count) +
                " bones but this model has " + std::to_string(skeleton.bones.size()) +
                ": bone indices would point at different bones";
        return false;
    }
    if (!graph.model_name.empty() && !model_name.empty() && graph.model_name != model_name) {
        error = "the constraint graph was built for model '" + graph.model_name + "' but this model is '" + model_name +
                "': refusing to apply one model's constraint graph to another (re-derive it with build_ik_graph)";
        return false;
    }
    const auto check_bone = [&](BoneIndex bone, const std::string &name, const char *what) {
        if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size()) {
            error = std::string(what) + " index " + std::to_string(bone) + " is not in this model (" +
                    std::to_string(skeleton.bones.size()) + " bones)";
            return false;
        }
        if (skeleton.bones[static_cast<std::size_t>(bone)].name != name) {
            error = std::string(what) + " index " + std::to_string(bone) + " is '" +
                    skeleton.bones[static_cast<std::size_t>(bone)].name +
                    "' in this model but the constraint graph "
                    "says '" +
                    name + "': the graph was built against a different model";
            return false;
        }
        return true;
    };
    //   控制器按名字寻址：名字同时是一根骨时它住在骨键里，否则问动作里有没有这一条控制器轨道。
    //   两处都问不到就点名拒绝：静默丢掉一个谁也驱动不了的控制器，等于把一条约束读成了半条。
    const auto check_controller = [&](const std::string &name, const char *what) {
        if (locate_controller(skeleton, motion, name).kind != ControllerKind::Missing)
            return true;
        error = std::string(what) + " names controller '" + name + "', which is not a bone of this model ('" +
                model_name + "') and the motion holds no controller track under that name (" +
                std::to_string(motion.controller_tracks().size()) +
                " controller track(s)): the name resolves to nothing, so the constraint could never be solved -- "
                "refusing instead of carrying a controller nothing drives";
        return false;
    };
    for (const IkConstraint &constraint : graph.constraints) {
        const std::string at = "the constraint '" + constraint.name + "' ";
        if (!check_bone(constraint.end_bone, constraint.end_name, "the end bone"))
            return false;
        if (constraint.goal_kind == IkGoalKind::kBone) {
            if (!check_bone(constraint.goal_bone, constraint.goal_bone_name, "the goal bone"))
                return false;
        } else if (constraint.goal_kind == IkGoalKind::kController) {
            if (!check_controller(constraint.goal_controller, at.c_str()))
                return false;
        }
        if (constraint.has_pole() &&
            !check_controller(constraint.pole_controller, (at + "has a pole vector that").c_str()))
            return false;
        for (const IkConstraintLink &link : constraint.links) {
            if (!check_bone(link.bone, link.bone_name, "a chain link"))
                return false;
        }
    }
    return true;
}

bool ik_parse_limits(const DeformSkeleton &skeleton, const std::string &spec, IkConstraint &constraint,
                     std::string &error) {
    for (const std::string &raw_entry : ik_split(spec, ';')) {
        const std::string entry = ik_trim(raw_entry);
        if (entry.empty())
            continue;
        const std::size_t equals = entry.find('=');
        if (equals == std::string::npos) {
            error = "entry '" + entry + "' must look like 'bone=lx,ly,lz,ux,uy,uz' or 'bone=off'";
            return false;
        }
        const BoneIndex bone = ik_resolve_bone(skeleton, entry.substr(0, equals), error);
        if (bone < 0)
            return false;
        IkConstraintLink *target = nullptr;
        for (IkConstraintLink &link : constraint.links) {
            if (link.bone == bone)
                target = &link;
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
                error =
                    "entry '" + entry + "': '" + ik_trim(numbers[static_cast<std::size_t>(i)]) + "' is not a number";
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

std::vector<BoneIndex> ik_constraint_affected_bones(const DeformSkeleton &skeleton,
                                                    const std::vector<IkConstraint> &constraints) {
    const std::size_t count = skeleton.bones.size();
    std::vector<BoneIndex> parent(count, -1);
    std::vector<std::vector<BoneIndex>> children(count);
    for (std::size_t i = 0; i < count; i++) {
        const BoneIndex p = skeleton.bones[i].parent;
        if (p < 0 || static_cast<std::size_t>(p) >= count || static_cast<std::size_t>(p) == i)
            continue;
        bool loop = false;
        BoneIndex walk = p;
        for (std::size_t step = 0; step <= count; step++) {
            if (walk == static_cast<BoneIndex>(i)) {
                loop = true;
                break;
            }
            const BoneIndex next = skeleton.bones[static_cast<std::size_t>(walk)].parent;
            if (next < 0 || static_cast<std::size_t>(next) >= count || next == walk)
                break;
            walk = next;
        }
        if (loop)
            continue;
        parent[i] = p;
    }
    for (std::size_t i = 0; i < count; i++) {
        if (parent[i] >= 0)
            children[static_cast<std::size_t>(parent[i])].push_back(static_cast<BoneIndex>(i));
    }

    std::vector<char> seen(count, 0);
    for (const IkConstraint &constraint : constraints) {
        for (const IkConstraintLink &link : constraint.links) {
            if (link.bone < 0 || static_cast<std::size_t>(link.bone) >= count)
                continue;
            std::vector<BoneIndex> stack{link.bone};
            while (!stack.empty()) {
                const BoneIndex bone = stack.back();
                stack.pop_back();
                if (seen[static_cast<std::size_t>(bone)] != 0)
                    continue;
                seen[static_cast<std::size_t>(bone)] = 1;
                for (BoneIndex child : children[static_cast<std::size_t>(bone)])
                    stack.push_back(child);
            }
        }
    }
    std::vector<BoneIndex> out;
    for (std::size_t i = 0; i < count; i++) {
        if (seen[i] != 0)
            out.push_back(static_cast<BoneIndex>(i));
    }
    return out;
}

}
