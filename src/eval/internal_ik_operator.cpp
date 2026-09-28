// internal_ik 算子（票 07，**自检 + 编辑用**；与 eval_probe / physics_probe 同一路数）：
//
//   mmdm internal_ik --model <pmx> --chain <根,…> --end <末端骨>
//                    [--goal x,y,z | --goal-bone <骨>] [--initial <spec>] [--limits <spec>]
//                    [--iterations N] [--pmx_ik on|off] [--output <json>]
//
// 它把票 07 的验收问题搬到命令行（plan `7：唯一的测试缝是 CLI）：
//   * 残差与「是否零位移」打进 stdout（一行 internal_ik.residual，机器可判）；
//   * 不可达 / 共线奇异 / 初值在盒外三种情形各有一条**可判定的** [WARN] 行（code = 分类名）；
//   * 初值由调用方注入（--initial：与 VMD 骨键同义的局部欧拉角，外加 twist=：绕「链根→末端」轴后旋）；
//   * --pmx_ik off 是**自检开关**：把模型自带的 IK（Bone::ik）在内存里清掉（只影响这一份内存副本，
//     PMX 文件一个字节都不写）。它证明内部约束的求解**完全不经过** Bone::ik 那条路：
//     两次运行的 ik_bones_enabled 计数会变（开关确实动了那份数据），而内部解**逐位不变**。
//   * 内部约束**不写回 PMX、不进 VMD**：本算子读模型只为拿骨架层级与静置原点（ADR-0010）。
//
// rc 语义（票 07 的裁决 2）：不可达 / 共线奇异 / 停滞都是**有信息的结果** ⇒ rc=0 + [WARN]；
// 只有参数/骨架非法（链不合法、初值长度不符、迭代数 < 1、骨头查不到）才 rc=1。
// 代价付清：--output 的 JSON 里 result 带 outcome / converged / zero_displacement / residual /
// iterations_used / initial_outside_limit，逐节带 angle_* / clamped / clamp_* / final_euler_degrees /
// final_local_rotation —— 脚本只读 JSON 就能分辨「解出来了」与「没解」。
//
// 限位盒的语义（tech lead 裁决 1 = 语义 (c)）：盒是**解算的约束**，不是输入的合法性前提 ——
// 注入的初值逐位不改写；迭代里逐节夹取（夹取量逐节报告）；初值本来就在盒外时照实记录（警告
// internal_ik.initial_outside_limit）但照样解。
#include "eval/internal_ik.h"

#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "operators/registry.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

namespace mmdm {
namespace {

constexpr double kDegreesToRadians = 3.14159265358979323846 / 180.0;

bool parse_int(const std::string& text, long long& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

bool parse_float(const std::string& text, double& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

std::string trim(const std::string& text) {
    std::size_t begin = 0, end = text.size();
    while (begin < end && (text[begin] == ' ' || text[begin] == '\t')) ++begin;
    while (end > begin && (text[end - 1] == ' ' || text[end - 1] == '\t')) --end;
    return text.substr(begin, end - begin);
}

std::vector<std::string> split(const std::string& text, char separator) {
    std::vector<std::string> out;
    std::string current;
    for (char c : text) {
        if (c == separator) {
            out.push_back(current);
            current.clear();
        } else {
            current.push_back(c);
        }
    }
    out.push_back(current);
    return out;
}

// "x,y,z" → Vec3（度 → 弧度的换算由调用方决定；这里只解析）。
bool parse_triple(const std::string& text, Vec3& out, std::string& error) {
    const std::vector<std::string> parts = split(text, ',');
    if (parts.size() != 3) {
        error = "expected three comma separated numbers, got '" + text + "'";
        return false;
    }
    double values[3] = {0.0, 0.0, 0.0};
    for (int i = 0; i < 3; i++) {
        if (!parse_float(trim(parts[static_cast<std::size_t>(i)]), values[i])) {
            error = "expected a number, got '" + trim(parts[static_cast<std::size_t>(i)]) + "' (in '" + text + "')";
            return false;
        }
    }
    out = Vec3{static_cast<float>(values[0]), static_cast<float>(values[1]), static_cast<float>(values[2])};
    return true;
}

Vec3 degrees_to_radians(const Vec3& degrees) {
    return Vec3{static_cast<float>(degrees.x * kDegreesToRadians), static_cast<float>(degrees.y * kDegreesToRadians),
                static_cast<float>(degrees.z * kDegreesToRadians)};
}

Vec3 radians_to_degrees(const Vec3& radians) {
    return Vec3{static_cast<float>(radians.x / kDegreesToRadians), static_cast<float>(radians.y / kDegreesToRadians),
                static_cast<float>(radians.z / kDegreesToRadians)};
}

std::string text_vec(const Vec3& v, const char* format) {
    char buffer[160];
    std::snprintf(buffer, sizeof(buffer), format, static_cast<double>(v.x), static_cast<double>(v.y),
                  static_cast<double>(v.z));
    return buffer;
}

std::string text_number(double value, const char* format) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), format, value);
    return buffer;
}

// 骨名解析：先按**下标**（纯数字），再按原名（UTF-8，与 VMD 的轨名同一套名字），最后按英文名。
// 英文名回退只影响我们自己的 CLI 参数（VMD 的骨名匹配仍然只按原名 —— motion_sampler.h:31 那条纪律
// 说的是**动作轨**，与本算子无关）。
BoneIndex resolve_bone(const DeformSkeleton& skeleton, const std::string& token, std::string& error) {
    const std::string name = trim(token);
    if (name.empty()) {
        error = "empty bone name";
        return -1;
    }
    long long index = 0;
    if (parse_int(name, index)) {
        if (index < 0 || static_cast<std::size_t>(index) >= skeleton.bones.size()) {
            error = "bone index " + name + " is not in this model (0.." + std::to_string(skeleton.bones.size() - 1) + ")";
            return -1;
        }
        return static_cast<BoneIndex>(index);
    }
    for (std::size_t i = 0; i < skeleton.bones.size(); i++) {
        if (skeleton.bones[i].name == name) return static_cast<BoneIndex>(i);
    }
    for (std::size_t i = 0; i < skeleton.bones.size(); i++) {
        if (skeleton.bones[i].name_en == name) return static_cast<BoneIndex>(i);
    }
    std::string available;
    for (std::size_t i = 0; i < skeleton.bones.size() && i < 24; i++) {
        available += (i == 0 ? "" : ", ") + skeleton.bones[i].name;
        if (!skeleton.bones[i].name_en.empty()) available += " (" + skeleton.bones[i].name_en + ")";
    }
    error = "no bone named '" + name + "' in this model; bones are: " + available +
            (skeleton.bones.size() > 24 ? ", ..." : "");
    return -1;
}

// 日志用的骨标签：'左足' (index 1)。
std::string bone_label(const DeformSkeleton& skeleton, BoneIndex bone) {
    const std::string& name = skeleton.bones[static_cast<std::size_t>(bone)].name;
    return "'" + (name.empty() ? std::string("(unnamed)") : name) + "' (index " + std::to_string(bone) + ")";
}

std::vector<BoneIndex> sanitized_parents(const DeformSkeleton& skeleton) {
    std::vector<BoneIndex> parent(skeleton.bones.size(), -1);
    for (std::size_t i = 0; i < skeleton.bones.size(); i++) {
        const BoneIndex p = skeleton.bones[i].parent;
        if (p < 0 || static_cast<std::size_t>(p) >= skeleton.bones.size() || static_cast<std::size_t>(p) == i) continue;
        parent[i] = p;
    }
    return parent;
}

// 静置姿态的**世界**姿态：静置没有旋转（PMX 的 bone 只有原点），平移沿层级累加。
std::vector<IkBoneTransform> rest_pose(const DeformSkeleton& skeleton) {
    std::vector<IkBoneTransform> pose(skeleton.bones.size());
    for (std::size_t i = 0; i < skeleton.bones.size(); i++) {
        pose[i].position = skeleton.bones[i].origin;
        pose[i].rotation = Quat{};
    }
    return pose;
}

std::vector<BoneIndex> subtree_of(const std::vector<BoneIndex>& parent, BoneIndex root) {
    std::vector<std::vector<BoneIndex>> children(parent.size());
    for (std::size_t i = 0; i < parent.size(); i++) {
        if (parent[i] >= 0) children[static_cast<std::size_t>(parent[i])].push_back(static_cast<BoneIndex>(i));
    }
    std::vector<BoneIndex> out;
    std::vector<BoneIndex> stack{root};
    while (!stack.empty()) {
        const BoneIndex bone = stack.back();
        stack.pop_back();
        out.push_back(bone);
        for (BoneIndex child : children[static_cast<std::size_t>(bone)]) stack.push_back(child);
    }
    return out;
}

}  // namespace

Operator make_internal_ik_operator() {
    Operator op;
    op.name = "internal_ik";
    op.summary =
        "ticket 07: solve an internal (project only) IK constraint from an injected initial pose and report the "
        "residual; the constraint is never written back to PMX/VMD (ADR-0010)";
    op.params = {
        {"model", true, true, "PMX/PMD file to read (the solver only uses its bone hierarchy and rest origins)"},
        {"chain", true, true,
         "the constraint's ordered chain, ROOT BONE FIRST: comma separated bone names (or indices), e.g. "
         "'hip,knee'. The structure is an arbitrary chain; a leg chain is what ticket 07 tests"},
        {"end", true, true,
         "the chain's end bone (PMX's 'IK target bone' = effector), e.g. 'ankle'. It must be a descendant of the "
         "last chain link: rotating the chain has to move it"},
        {"goal", false, true,
         "goal point in world coordinates (MMD units) as 'x,y,z', e.g. '0.5,-0.15,0'. Required unless --goal_bone "
         "is given"},
        {"goal_bone", false, true,
         "goal bone: use ITS world position as the goal point instead of --goal (the MMD 'IK bone' arrangement)"},
        {"initial", false, true,
         "injected initial value (default 'rest'): semicolon separated 'bone:x,y,z' local euler degrees applied on "
         "top of the rest pose (the same thing as a VMD bone key, i.e. the smallest reproducible form of 'the "
         "frame's source FK pose'), plus the special entry 'twist=<deg>' which rolls the chain root around the "
         "chain root -> end axis (that is the 35 degree twist ambiguity of the spec). The solver must converge to "
         "different solutions for different initial values"},
        {"limits", false, true,
         "per link limit boxes in DEGREES: semicolon separated 'bone=lx,ly,lz,ux,uy,uz' -- three LOWER bounds "
         "then three UPPER bounds, e.g. 'knee=-180,0,0,-0.5,0,0' is X in [-180,-0.5], Y and Z pinned at 0 -- or "
         "'bone=off' for a link whose limit switch is off. Links not listed have no limit box. A box constrains "
         "the SOLVE only: the injected initial pose is never rewritten (if it starts outside a box that is "
         "reported and the solve still runs), while every iteration keeps the link's total local rotation inside "
         "the box, and the clamped amount is reported per link"},
        {"iterations", false, true, "solver iterations (default 40); our own number, it does not have to match PMX"},
        {"pmx_ik", false, true,
         "self check knob (default 'on'): 'off' clears the model's built-in IK (Bone::ik) IN MEMORY ONLY (the PMX "
         "file is never written), proving that the internal constraint never goes through that path. The printed "
         "ik_bones_enabled count changes, the internal solve must stay bit-identical"},
        {"output", false, true,
         "write the JSON result (residual, per link angles, initial vs solved pose, warnings) to this path"},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;
        const auto fail = [&result](const std::string& message) {
            result.ok = false;
            const std::string line = log_line(LogLevel::Fail, message);
            result.log.push_back(line);
            std::cerr << line << std::endl;
            return result;
        };
        const auto param = [&params](const char* name) -> std::string {
            const auto it = params.find(name);
            return it == params.end() ? std::string() : it->second;
        };

        const std::string model_path = param("model");
        if (model_path.empty()) return fail("internal_ik requires --model <pmx>");
        const std::string chain_text = param("chain");
        if (chain_text.empty()) return fail("internal_ik requires --chain <root bone, ..., tip bone>");
        const std::string end_text = param("end");
        if (end_text.empty()) return fail("internal_ik requires --end <bone>");

        long long iterations = 40;
        if (!param("iterations").empty() && !parse_int(param("iterations"), iterations)) {
            return fail("--iterations must be an integer, got '" + param("iterations") + "'");
        }
        if (iterations < 1 || iterations > 100000) {
            return fail("--iterations must be in [1, 100000], got " + std::to_string(iterations));
        }
        std::string pmx_ik = param("pmx_ik");
        if (pmx_ik.empty()) pmx_ik = "on";
        if (pmx_ik != "on" && pmx_ik != "off") {
            return fail("--pmx_ik must be 'on' or 'off', got '" + pmx_ik + "'");
        }

        const bool have_goal = !param("goal").empty();
        const bool have_goal_bone = !param("goal_bone").empty();
        if (have_goal == have_goal_bone) {
            return fail("give exactly one of --goal <x,y,z> and --goal-bone <bone> ("
                        + std::string(have_goal ? "both were given" : "neither was given") + ")");
        }
        Vec3 goal_position;
        if (have_goal) {
            std::string error;
            if (!parse_triple(param("goal"), goal_position, error)) return fail("--goal: " + error);
        }

        ModelInstance model;
        std::string error;
        LoadStats load_stats;
        if (!load_model_file(model_path, model, error, &load_stats)) {
            return fail("cannot read model '" + model_path + "': " + error);
        }
        const DeformSkeleton& skeleton = model.skeleton;
        if (skeleton.bones.empty()) return fail("model '" + model_path + "' has no bones: nothing to solve");

        std::size_t ik_bones_read = 0;
        for (const Bone& bone : skeleton.bones) {
            if (bone.ik.enabled) ++ik_bones_read;
        }
        std::size_t ik_bones_enabled = ik_bones_read;
        if (pmx_ik == "off") {
            // 自检：只动这一份**内存副本**。PMX 文件与 disk 上的一切都不碰（ADR-0010：PMX 是只读资产）。
            for (Bone& bone : const_cast<DeformSkeleton&>(skeleton).bones) {
                bone.ik.enabled = false;
            }
            ik_bones_enabled = 0;
        }

        // ---- 链 / 末端 / 目标骨 ----
        IkConstraint constraint;
        constraint.name = "cli";
        constraint.iteration_count = static_cast<int>(iterations);
        std::vector<std::string> chain_tokens = split(chain_text, ',');
        for (const std::string& token : chain_tokens) {
            if (trim(token).empty()) return fail("--chain has an empty entry: '" + chain_text + "'");
            IkConstraintLink link;
            link.bone = resolve_bone(skeleton, token, error);
            if (link.bone < 0) return fail("--chain: " + error);
            constraint.links.push_back(link);
        }
        constraint.end_bone = resolve_bone(skeleton, end_text, error);
        if (constraint.end_bone < 0) return fail("--end: " + error);
        if (have_goal_bone) {
            constraint.goal_bone = resolve_bone(skeleton, param("goal_bone"), error);
            if (constraint.goal_bone < 0) return fail("--goal-bone: " + error);
        } else {
            constraint.goal_position = goal_position;
        }

        // ---- 限位盒（度 → 弧度）----
        const std::string limits_text = param("limits");
        if (!limits_text.empty()) {
            for (const std::string& entry : split(limits_text, ';')) {
                const std::string item = trim(entry);
                if (item.empty()) continue;
                const std::size_t eq = item.find('=');
                if (eq == std::string::npos) {
                    return fail("--limits entry '" + item + "' must look like 'bone=lx,ly,lz,ux,uy,uz' or 'bone=off'");
                }
                const BoneIndex bone = resolve_bone(skeleton, item.substr(0, eq), error);
                if (bone < 0) return fail("--limits: " + error);
                IkConstraintLink* target = nullptr;
                for (IkConstraintLink& link : constraint.links) {
                    if (link.bone == bone) target = &link;
                }
                if (target == nullptr) {
                    return fail("--limits names bone index " + std::to_string(bone) +
                                ", which is not one of the chain links: a limit box belongs to a chain link, "
                                "otherwise it would never take effect");
                }
                const std::string box = trim(item.substr(eq + 1));
                if (box == "off" || box == "none") {
                    target->limit.enabled = false;
                    continue;
                }
                const std::vector<std::string> numbers = split(box, ',');
                if (numbers.size() != 6) {
                    return fail("--limits entry '" + item + "' needs six numbers 'lx,ly,lz,ux,uy,uz' in degrees");
                }
                double values[6] = {0.0, 0.0, 0.0, 0.0, 0.0, 0.0};
                for (int i = 0; i < 6; i++) {
                    if (!parse_float(trim(numbers[static_cast<std::size_t>(i)]), values[i])) {
                        return fail("--limits entry '" + item + "': '" + trim(numbers[static_cast<std::size_t>(i)]) +
                                    "' is not a number");
                    }
                }
                target->limit.enabled = true;
                target->limit.lower = degrees_to_radians(
                    Vec3{static_cast<float>(values[0]), static_cast<float>(values[1]), static_cast<float>(values[2])});
                target->limit.upper = degrees_to_radians(
                    Vec3{static_cast<float>(values[3]), static_cast<float>(values[4]), static_cast<float>(values[5])});
                for (int axis = 0; axis < 3; axis++) {
                    const float lower = axis == 0 ? target->limit.lower.x
                                                  : (axis == 1 ? target->limit.lower.y : target->limit.lower.z);
                    const float upper = axis == 0 ? target->limit.upper.x
                                                  : (axis == 1 ? target->limit.upper.y : target->limit.upper.z);
                    if (lower > upper) {
                        return fail("--limits entry '" + item + "' has a lower bound above its upper bound on axis " +
                                    std::to_string(axis) + ": the box would be empty, nothing could ever be inside");
                    }
                }
            }
        }

        // ---- 初值（注入的姿态）----
        const std::vector<BoneIndex> parent = sanitized_parents(skeleton);
        std::vector<Quat> local(skeleton.bones.size(), Quat{});
        std::vector<IkBoneTransform> initial = rest_pose(skeleton);
        const std::string initial_spec = param("initial");
        double twist_degrees = 0.0;
        if (!trim(initial_spec).empty() && trim(initial_spec) != "rest") {
            for (const std::string& entry : split(initial_spec, ';')) {
                const std::string item = trim(entry);
                if (item.empty()) continue;
                const std::size_t colon = item.find(':');
                const std::size_t eq = item.find('=');
                if (eq != std::string::npos && (colon == std::string::npos || eq < colon)) {
                    const std::string key = trim(item.substr(0, eq));
                    if (key != "twist") {
                        return fail("--initial entry '" + item + "': only 'twist=<deg>' may use '=' (bone rotations "
                                    "are written 'bone:x,y,z')");
                    }
                    if (!parse_float(trim(item.substr(eq + 1)), twist_degrees)) {
                        return fail("--initial twist= needs a number of degrees, got '" + item + "'");
                    }
                    continue;
                }
                if (colon == std::string::npos) {
                    return fail("--initial entry '" + item + "' must look like 'bone:x,y,z' (degrees) or 'twist=<deg>'");
                }
                const BoneIndex bone = resolve_bone(skeleton, item.substr(0, colon), error);
                if (bone < 0) return fail("--initial: " + error);
                Vec3 degrees;
                if (!parse_triple(item.substr(colon + 1), degrees, error)) {
                    return fail("--initial entry '" + item + "': " + error);
                }
                local[static_cast<std::size_t>(bone)] = quat_from_euler_xyz(degrees_to_radians(degrees));
            }
        }
        // 静置姿态 + 注入的局部旋转 → 世界姿态（与求值器「动画旋转作用在静置之上」同一个意思）。
        {
            std::vector<char> done(skeleton.bones.size(), 0);
            for (std::size_t i = 0; i < skeleton.bones.size(); i++) {
                std::vector<std::size_t> chain;
                std::size_t walk = i;
                while (!done[walk]) {
                    chain.push_back(walk);
                    const BoneIndex p = parent[walk];
                    if (p < 0) break;
                    if (std::find(chain.begin(), chain.end(), static_cast<std::size_t>(p)) != chain.end()) break;
                    walk = static_cast<std::size_t>(p);
                }
                for (std::size_t k = chain.size(); k-- > 0;) {
                    const std::size_t index = chain[k];
                    const BoneIndex p = parent[index];
                    const Vec3 local_translate =
                        skeleton.bones[index].origin -
                        (p >= 0 ? skeleton.bones[static_cast<std::size_t>(p)].origin : Vec3{});
                    if (p >= 0 && done[static_cast<std::size_t>(p)]) {
                        const IkBoneTransform& parent_pose = initial[static_cast<std::size_t>(p)];
                        initial[index].position =
                            parent_pose.position + quat_rotate(parent_pose.rotation, local_translate);
                        initial[index].rotation =
                            quat_normalize(quat_mul(parent_pose.rotation, local[index]));
                    } else {
                        initial[index].position = skeleton.bones[index].origin;
                        initial[index].rotation = quat_normalize(local[index]);
                    }
                    done[index] = 1;
                }
            }
        }
        if (twist_degrees != 0.0) {
            const BoneIndex root = constraint.links.front().bone;
            const Vec3 axis = initial[static_cast<std::size_t>(constraint.end_bone)].position -
                              initial[static_cast<std::size_t>(root)].position;
            if (length(axis) < 1.0e-7f) {
                return fail("--initial twist= cannot be applied: the chain root and the end bone are at the same "
                            "position, so there is no axis to twist around");
            }
            const Quat delta = quat_from_axis_angle(normalize(axis),
                                                    static_cast<float>(twist_degrees * kDegreesToRadians));
            const Vec3 pivot = initial[static_cast<std::size_t>(root)].position;
            for (BoneIndex bone : subtree_of(parent, root)) {
                IkBoneTransform& pose = initial[static_cast<std::size_t>(bone)];
                pose.position = pivot + quat_rotate(delta, pose.position - pivot);
                pose.rotation = quat_normalize(quat_mul(delta, pose.rotation));
            }
        }

        // ---- 求解 ----
        IkSolveResult solved;
        const bool ran = solve_internal_ik(skeleton, constraint, initial, solved);

        // ---- 日志 ----
        {
            char buffer[512];
            std::snprintf(buffer, sizeof(buffer), "internal_ik: model='%s' (%zu bones) pmx_ik=%s ik_bones_enabled=%zu",
                          model.name.c_str(), skeleton.bones.size(), pmx_ik.c_str(), ik_bones_enabled);
            result.log.push_back(log_line(LogLevel::Info, buffer));
            std::string chain_text_readable;
            for (std::size_t k = 0; k < constraint.links.size(); k++) {
                const BoneIndex bone = constraint.links[k].bone;
                chain_text_readable += (k == 0 ? "" : ",") + skeleton.bones[static_cast<std::size_t>(bone)].name +
                                       "(" + std::to_string(bone) + ")";
            }
            std::snprintf(buffer, sizeof(buffer), "internal_ik.constraint: chain=%s end=%s(%d) iterations=%lld "
                                                  "initial='%s' initial_twist_deg=%.9g",
                          chain_text_readable.c_str(),
                          skeleton.bones[static_cast<std::size_t>(constraint.end_bone)].name.c_str(),
                          constraint.end_bone, iterations, initial_spec.empty() ? "rest" : initial_spec.c_str(),
                          twist_degrees);
            result.log.push_back(log_line(LogLevel::Info, buffer));
            std::snprintf(buffer, sizeof(buffer),
                          "internal_ik.goal: source=%s value=(%s) chain_root=(%s) chain_length=%.9g root_to_goal=%.9g",
                          have_goal_bone ? "goal_bone" : "explicit", text_vec(solved.goal, "%.9g,%.9g,%.9g").c_str(),
                          text_vec(solved.root_position, "%.9g,%.9g,%.9g").c_str(),
                          static_cast<double>(solved.chain_length), static_cast<double>(solved.root_to_goal));
            result.log.push_back(log_line(LogLevel::Info, buffer));
        }
        for (std::size_t k = 0; k < constraint.links.size(); k++) {
            const BoneIndex bone = constraint.links[k].bone;
            const IkLinkSolution& solution = solved.links[k];
            const IkLinkLimit& limit = constraint.links[k].limit;
            std::string limit_text = "off";
            if (limit.enabled) {
                const Vec3 lower = radians_to_degrees(limit.lower);
                const Vec3 upper = radians_to_degrees(limit.upper);
                char box[192];
                std::snprintf(box, sizeof(box), "box_deg=[%.6g,%.6g]x[%.6g,%.6g]x[%.6g,%.6g]",
                              static_cast<double>(lower.x), static_cast<double>(upper.x),
                              static_cast<double>(lower.y), static_cast<double>(upper.y),
                              static_cast<double>(lower.z), static_cast<double>(upper.z));
                limit_text = box;
            }
            char buffer[640];
            std::snprintf(buffer, sizeof(buffer),
                          "internal_ik.link: bone=%s limit=%s initial_euler_deg=(%s) outside_limit=%s angle_deg=%.9g "
                          "clamped=%s clamp_deg=%.9g final_euler_deg=(%s)",
                          bone_label(skeleton, bone).c_str(), limit_text.c_str(),
                          text_vec(radians_to_degrees(solution.initial_euler), "%.9g,%.9g,%.9g").c_str(),
                          solution.initial_outside_limit ? "true" : "false",
                          static_cast<double>(solution.angle_radians) / kDegreesToRadians,
                          solution.clamped ? "true" : "false",
                          static_cast<double>(solution.clamp_radians) / kDegreesToRadians,
                          text_vec(radians_to_degrees(solution.final_euler), "%.9g,%.9g,%.9g").c_str());
            result.log.push_back(log_line(LogLevel::Info, buffer));
        }
        if (ran) {
            for (const IkSolveWarning& warning : solved.warnings) {
                result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
            }
            for (std::size_t i = 0; i < solved.bones.size(); i++) {
                const IkBoneTransform& before = initial[i];
                const IkBoneTransform& after = solved.bones[i];
                const bool identical = before.position.x == after.position.x && before.position.y == after.position.y &&
                                       before.position.z == after.position.z && before.rotation.x == after.rotation.x &&
                                       before.rotation.y == after.rotation.y && before.rotation.z == after.rotation.z &&
                                       before.rotation.w == after.rotation.w;
                char buffer[640];
                std::snprintf(buffer, sizeof(buffer),
                              "internal_ik.pose: bone=%s bit_identical=%s initial_pos=(%s) initial_rot=(%.9g,%.9g,%.9g,"
                              "%.9g) solved_pos=(%s) solved_rot=(%.9g,%.9g,%.9g,%.9g)",
                              bone_label(skeleton, static_cast<BoneIndex>(i)).c_str(), identical ? "true" : "false",
                              text_vec(before.position, "%.9g,%.9g,%.9g").c_str(), static_cast<double>(before.rotation.x),
                              static_cast<double>(before.rotation.y), static_cast<double>(before.rotation.z),
                              static_cast<double>(before.rotation.w), text_vec(after.position, "%.9g,%.9g,%.9g").c_str(),
                              static_cast<double>(after.rotation.x), static_cast<double>(after.rotation.y),
                              static_cast<double>(after.rotation.z), static_cast<double>(after.rotation.w));
                result.log.push_back(log_line(identical ? LogLevel::Info : LogLevel::Info, buffer));
            }
            char buffer[512];
            std::snprintf(buffer, sizeof(buffer),
                          "internal_ik.residual: value=%.9g value_6dp=%.6f zero_displacement=%s moved=%s outcome=%s "
                          "iterations_used=%d chain_length=%.9g root_to_goal=%.9g",
                          static_cast<double>(solved.residual), static_cast<double>(solved.residual),
                          solved.zero_displacement ? "true" : "false", solved.moved ? "true" : "false",
                          ik_solve_outcome_name(solved.outcome), solved.iterations_used,
                          static_cast<double>(solved.chain_length), static_cast<double>(solved.root_to_goal));
            result.log.push_back(log_line(LogLevel::Info, buffer));
        } else {
            for (const IkSolveWarning& warning : solved.warnings) {
                result.log.push_back(log_line(LogLevel::Fail, warning.code + ": " + warning.message));
            }
        }

        // ---- JSON ----
        if (!param("output").empty()) {
            std::string json = "{";
            json += "\"operator\":\"internal_ik\"";
            json += ",\"model\":{\"path\":" + json::quote(model_path) + ",\"name\":" + json::quote(model.name) +
                    ",\"bones\":" + json::integer(static_cast<long long>(skeleton.bones.size())) +
                    ",\"ik_bones_read\":" + json::integer(static_cast<long long>(ik_bones_read)) +
                    ",\"ik_bones_enabled\":" + json::integer(static_cast<long long>(ik_bones_enabled)) +
                    ",\"pmx_ik\":" + json::quote(pmx_ik) + "}";
            json += ",\"constraint\":{\"iterations\":" + json::integer(iterations) + ",\"end\":{\"index\":" +
                    json::integer(constraint.end_bone) +
                    ",\"name\":" + json::quote(skeleton.bones[static_cast<std::size_t>(constraint.end_bone)].name) +
                    "},\"goal_bone\":";
            if (constraint.has_goal_bone()) {
                json += "{\"index\":" + json::integer(constraint.goal_bone) +
                        ",\"name\":" +
                        json::quote(skeleton.bones[static_cast<std::size_t>(constraint.goal_bone)].name) + "}";
            } else {
                json += "null";
            }
            json += ",\"links\":[";
            for (std::size_t k = 0; k < constraint.links.size(); k++) {
                if (k != 0) json += ",";
                json += "{\"index\":" + json::integer(constraint.links[k].bone) +
                        ",\"name\":" +
                        json::quote(skeleton.bones[static_cast<std::size_t>(constraint.links[k].bone)].name) +
                        ",\"limit_enabled\":" +
                        std::string(constraint.links[k].limit.enabled ? "true" : "false") +
                        ",\"limit_lower_degrees\":[" + json::number(radians_to_degrees(constraint.links[k].limit.lower).x) +
                        "," + json::number(radians_to_degrees(constraint.links[k].limit.lower).y) + "," +
                        json::number(radians_to_degrees(constraint.links[k].limit.lower).z) +
                        "],\"limit_upper_degrees\":[" +
                        json::number(radians_to_degrees(constraint.links[k].limit.upper).x) + "," +
                        json::number(radians_to_degrees(constraint.links[k].limit.upper).y) + "," +
                        json::number(radians_to_degrees(constraint.links[k].limit.upper).z) + "]}";
            }
            json += "]}";
            json += ",\"initial\":{\"spec\":" + json::quote(initial_spec.empty() ? std::string("rest") : initial_spec) +
                    ",\"twist_degrees\":" + json::number(twist_degrees) + "}";
            json += ",\"result\":{\"ok\":" + std::string(solved.ok ? "true" : "false") + ",\"outcome\":" +
                    json::quote(ik_solve_outcome_name(solved.outcome)) +
                    ",\"converged\":" + std::string(solved.converged() ? "true" : "false") +
                    ",\"initial_outside_limit\":" +
                    std::string(solved.initial_outside_limit ? "true" : "false") +
                    ",\"residual\":" + json::number(solved.residual) +
                    ",\"residual_6dp\":" + json::quote(text_number(solved.residual, "%.6f")) +
                    ",\"zero_displacement\":" + std::string(solved.zero_displacement ? "true" : "false") +
                    ",\"moved\":" + std::string(solved.moved ? "true" : "false") +
                    ",\"iterations_used\":" + json::integer(solved.iterations_used) +
                    ",\"chain_length\":" + json::number(solved.chain_length) +
                    ",\"root_to_goal\":" + json::number(solved.root_to_goal) +
                    ",\"goal\":[" + json::number(solved.goal.x) + "," + json::number(solved.goal.y) + "," +
                    json::number(solved.goal.z) + "]";
            json += ",\"links\":[";
            for (std::size_t k = 0; k < solved.links.size(); k++) {
                if (k != 0) json += ",";
                const IkLinkSolution& solution = solved.links[k];
                json += "{\"index\":" + json::integer(solution.bone) + ",\"name\":" +
                        json::quote(skeleton.bones[static_cast<std::size_t>(solution.bone)].name) +
                        ",\"angle_radians\":" + json::number(solution.angle_radians) +
                        ",\"angle_degrees\":" + json::number(solution.angle_radians / static_cast<float>(kDegreesToRadians)) +
                        ",\"clamped\":" + std::string(solution.clamped ? "true" : "false") +
                        ",\"clamp_radians\":" + json::number(solution.clamp_radians) +
                        ",\"clamp_degrees\":" +
                        json::number(solution.clamp_radians / static_cast<float>(kDegreesToRadians)) +
                        ",\"initial_outside_limit\":" +
                        std::string(solution.initial_outside_limit ? "true" : "false") +
                        ",\"initial_euler_degrees\":[" + json::number(radians_to_degrees(solution.initial_euler).x) +
                        "," + json::number(radians_to_degrees(solution.initial_euler).y) + "," +
                        json::number(radians_to_degrees(solution.initial_euler).z) +
                        "],\"final_euler_degrees\":[" + json::number(radians_to_degrees(solution.final_euler).x) + "," +
                        json::number(radians_to_degrees(solution.final_euler).y) + "," +
                        json::number(radians_to_degrees(solution.final_euler).z) +
                        "],\"final_local_rotation\":[" + json::number(solution.final_local.x) + "," +
                        json::number(solution.final_local.y) + "," + json::number(solution.final_local.z) + "," +
                        json::number(solution.final_local.w) + "]}";
            }
            json += "]";
            json += ",\"bones\":[";
            for (std::size_t i = 0; i < solved.bones.size(); i++) {
                if (i != 0) json += ",";
                const IkBoneTransform& before = initial[i];
                const IkBoneTransform& after = solved.bones[i];
                const bool identical = before.position.x == after.position.x && before.position.y == after.position.y &&
                                       before.position.z == after.position.z && before.rotation.x == after.rotation.x &&
                                       before.rotation.y == after.rotation.y && before.rotation.z == after.rotation.z &&
                                       before.rotation.w == after.rotation.w;
                json += "{\"index\":" + json::integer(static_cast<long long>(i)) + ",\"name\":" +
                        json::quote(skeleton.bones[i].name) +
                        ",\"bit_identical\":" + std::string(identical ? "true" : "false") + ",\"initial\":{\"position\":[" +
                        json::number(before.position.x) + "," + json::number(before.position.y) + "," +
                        json::number(before.position.z) + "],\"rotation\":[" + json::number(before.rotation.x) + "," +
                        json::number(before.rotation.y) + "," + json::number(before.rotation.z) + "," +
                        json::number(before.rotation.w) + "]},\"solved\":{\"position\":[" + json::number(after.position.x) +
                        "," + json::number(after.position.y) + "," + json::number(after.position.z) + "],\"rotation\":[" +
                        json::number(after.rotation.x) + "," + json::number(after.rotation.y) + "," +
                        json::number(after.rotation.z) + "," + json::number(after.rotation.w) + "]}}";
            }
            json += "]";
            json += ",\"warnings\":[";
            for (std::size_t i = 0; i < solved.warnings.size(); i++) {
                if (i != 0) json += ",";
                json += "{\"code\":" + json::quote(solved.warnings[i].code) +
                        ",\"message\":" + json::quote(solved.warnings[i].message) + "}";
            }
            json += "]}}";

            std::ofstream out(param("output"), std::ios::binary | std::ios::trunc);
            if (!out) return fail("cannot open --output " + param("output") + " for writing");
            out << json;
            out.flush();
            if (!out) return fail("failed to write --output " + param("output"));
            result.log.push_back(log_line(LogLevel::Info,
                                          "wrote " + param("output") + " (" + std::to_string(json.size()) + " bytes)"));
        }

        if (ran) {
            char summary[512];
            std::snprintf(summary, sizeof(summary), "internal_ik: outcome=%s residual=%.9g zero_displacement=%s",
                          ik_solve_outcome_name(solved.outcome), static_cast<double>(solved.residual),
                          solved.zero_displacement ? "true" : "false");
            result.log.push_back(log_line(LogLevel::Ok, summary));
        }
        result.ok = ran;
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_internal_ik_registered = mmdm::add_operator(mmdm::make_internal_ik_operator());
}  // namespace
