#include "report/h1.h"

#include "core/scene.h"
#include "eval/math.h"
#include "eval/motion_sampler.h"
#include "eval/skeleton_evaluator.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "report/json_reader.h"

#include <BulletCollision/CollisionDispatch/btCollisionObject.h>
#include <BulletCollision/CollisionDispatch/btCollisionWorld.h>
#include <BulletCollision/CollisionShapes/btBoxShape.h>
#include <BulletCollision/CollisionShapes/btCapsuleShape.h>
#include <BulletCollision/CollisionShapes/btSphereShape.h>
#include <BulletCollision/BroadphaseCollision/btDbvtBroadphase.h>
#include <BulletCollision/CollisionDispatch/btDefaultCollisionConfiguration.h>
#include <BulletCollision/CollisionDispatch/btCollisionDispatcher.h>
#include <LinearMath/btQuaternion.h>
#include <LinearMath/btTransform.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <map>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace {

// ---- 小工具 ----

bool finite_number(double value) { return value == value && value != HUGE_VAL && value != -HUGE_VAL; }

btVector3 to_bt(const Vec3& value) { return btVector3(value.x, value.y, value.z); }

// rotMat = Ry * Rx * Rz（plan §10.2）。与 physics_stepper_impl.cpp 建世界时的定义**必须**一致，
// 否则「从骨骼世界矩阵反推刚体世界变换」会整体偏一个旋转。
btMatrix3x3 rotation_matrix_mmd(const Vec3& euler_rad) {
    const btMatrix3x3 rx(btQuaternion(btVector3(1.0f, 0.0f, 0.0f), euler_rad.x));
    const btMatrix3x3 ry(btQuaternion(btVector3(0.0f, 1.0f, 0.0f), euler_rad.y));
    const btMatrix3x3 rz(btQuaternion(btVector3(0.0f, 0.0f, 1.0f), euler_rad.z));
    return ry * rx * rz;
}

btTransform mmd_transform(const Vec3& origin, const Vec3& euler_rad) {
    btTransform transform;
    transform.setBasis(rotation_matrix_mmd(euler_rad));
    transform.setOrigin(to_bt(origin));
    return transform;
}

btTransform translation_transform(const Vec3& origin) {
    btTransform transform;
    transform.setIdentity();
    transform.setOrigin(to_bt(origin));
    return transform;
}

// 行主序 Mat4 -> btTransform（bake/dump_bones 的世界矩阵布局：平移在 3/7/11）。
btTransform mat4_to_bt(const Mat4& m) {
    btTransform transform;
    transform.setBasis(btMatrix3x3(m.m[0], m.m[1], m.m[2], m.m[4], m.m[5], m.m[6], m.m[8], m.m[9], m.m[10]));
    transform.setOrigin(btVector3(m.m[3], m.m[7], m.m[11]));
    return transform;
}

bool finite_mat4(const Mat4& m) {
    for (int i = 0; i < 16; ++i) {
        if (!finite_number(static_cast<double>(m.m[i]))) return false;
    }
    return true;
}

Vec3 mat4_translation(const Mat4& m) { return Vec3{m.m[3], m.m[7], m.m[11]}; }

double length_of(const Vec3& v) {
    return std::sqrt(static_cast<double>(v.x) * v.x + static_cast<double>(v.y) * v.y +
                     static_cast<double>(v.z) * v.z);
}

// ---- 逐帧世界矩阵的来源 ----

struct FrameSource {
    long long start = 0;
    long long end = 0;
    std::size_t bone_count = 0;
    std::vector<std::vector<Mat4>> worlds;   // [frame - start][bone]
    std::string kind;                        // fk_replay_of_baked_vmd / samples_jsonl
    std::vector<std::string> notes;
};

bool load_worlds_by_replay(const H1Options& options, ModelInstance* model, FrameSource* out, std::string* err) {
    std::string error;
    LoadStats load_stats;
    if (!load_model_file(options.model_path, *model, error, &load_stats)) {
        *err = "H1: cannot read model '" + options.model_path + "': " + error;
        return false;
    }
    Motion camera;
    MotionLoadStats motion_stats;
    if (!options.baked_motion_path.empty()) {
        if (!load_motion_file(options.baked_motion_path, *model, camera, error, &motion_stats)) {
            *err = "H1: cannot read the baked motion '" + options.baked_motion_path + "': " + error;
            return false;
        }
    }
    const std::size_t bone_count = model->skeleton.bones.size();
    long long start = options.start;
    long long end = options.end;
    if (end < 0) {
        end = options.baked_motion_path.empty() ? start : static_cast<long long>(model->motion.max_frame);
    }
    if (end < start) {
        *err = "H1: end frame (" + std::to_string(end) + ") is before start frame (" + std::to_string(start) + ")";
        return false;
    }

    Scene scene;
    scene.models.push_back(*model);
    scene.timeline.start = static_cast<FrameIndex>(start);
    scene.timeline.end = static_cast<FrameIndex>(end);
    scene.timeline.fps = kTimelineFPS;
    // 空物理：产物已经是纯 FK（bake 的语义就是"塌陷成纯 FK"），H1 replay 只是把产物读回来。
    SkeletonEvaluator evaluator(nullptr, 1, "none");
    out->worlds.resize(static_cast<std::size_t>(end - start + 1));
    for (long long frame = start; frame <= end; ++frame) {
        evaluator.evaluate(scene, static_cast<FrameIndex>(frame));
        const std::vector<BonePose>& bones = evaluator.results().front().bones;
        std::vector<Mat4>& row = out->worlds[static_cast<std::size_t>(frame - start)];
        row.resize(bone_count);
        for (std::size_t i = 0; i < bone_count && i < bones.size(); ++i) row[i] = bones[i].world;
    }
    *model = std::move(scene.models.front());   // 物理没动过，原样带回去（刚体定义要用）
    out->start = start;
    out->end = end;
    out->bone_count = bone_count;
    out->kind = options.baked_motion_path.empty() ? "fk_replay_of_rest_pose" : "fk_replay_of_baked_vmd";
    out->notes.push_back("H1 replays the **product** (PMX + baked VMD) with the null physics stepper: bake's "
                         "contract is that the baked VMD is pure FK, so replaying it reproduces the evaluation "
                         "without re-simulating anything. The evaluation order is the same one the bake used "
                         "(morph -> append/IK -> physics -> skin).");
    if (options.baked_motion_path.empty()) {
        out->notes.push_back("no baked motion was given: the model stays at its rest pose, so the statistics only "
                             "describe the rest pose.");
    }
    return true;
}

bool load_worlds_by_samples(const H1Options& options, ModelInstance* model, FrameSource* out, std::string* err) {
    std::string error;
    LoadStats load_stats;
    if (!load_model_file(options.model_path, *model, error, &load_stats)) {
        *err = "H1: cannot read model '" + options.model_path + "': " + error;
        return false;
    }
    std::ifstream in(options.samples_path, std::ios::binary);
    if (!in) {
        *err = "H1: cannot open the samples file '" + options.samples_path + "'";
        return false;
    }
    const std::size_t bone_count = model->skeleton.bones.size();
    long long start = options.start;
    long long end = options.end;
    struct Row { long long frame; std::size_t bone; Mat4 world; };
    std::vector<Row> rows;
    std::map<std::string, std::size_t> by_name;
    for (std::size_t i = 0; i < bone_count; ++i) by_name[model->skeleton.bones[i].name] = i;

    std::string line;
    long long line_number = 0;
    long long max_frame = start;
    while (std::getline(in, line)) {
        ++line_number;
        if (line.empty() || line[0] == '#') continue;
        json::Value value;
        std::string parse_error;
        if (!json::parse(line, &value, &parse_error)) {
            *err = "H1: " + options.samples_path + ":" + std::to_string(line_number) + ": " + parse_error;
            return false;
        }
        const json::Value* frame_value = value.find("frame");
        const json::Value* matrix_value = value.find("m");
        if (frame_value == nullptr || !frame_value->is_number() || matrix_value == nullptr || !matrix_value->is_array()) {
            *err = "H1: " + options.samples_path + ":" + std::to_string(line_number) +
                   ": expected {\"frame\":N,\"bone\":\"name\"|\"idx\":i,\"m\":[16 numbers]}";
            return false;
        }
        std::size_t bone = bone_count;
        if (const json::Value* index_value = value.find("idx"); index_value != nullptr && index_value->is_number()) {
            if (index_value->integer < 0 || static_cast<std::size_t>(index_value->integer) >= bone_count) {
                *err = "H1: " + options.samples_path + ":" + std::to_string(line_number) + ": idx " +
                       std::to_string(index_value->integer) + " is out of range (model has " +
                       std::to_string(bone_count) + " bones)";
                return false;
            }
            bone = static_cast<std::size_t>(index_value->integer);
        } else if (const json::Value* name_value = value.find("bone");
                   name_value != nullptr && name_value->is_string()) {
            const auto it = by_name.find(name_value->text);
            if (it == by_name.end()) {
                *err = "H1: " + options.samples_path + ":" + std::to_string(line_number) + ": no bone named '" +
                       name_value->text + "' in " + options.model_path;
                return false;
            }
            bone = it->second;
        }
        if (bone == bone_count) {
            *err = "H1: " + options.samples_path + ":" + std::to_string(line_number) +
                   ": neither \"idx\" nor \"bone\" identifies a bone";
            return false;
        }
        Mat4 world;
        const std::vector<json::Value>& items = matrix_value->array;
        std::size_t flat = items.size();
        if (flat == 4 && items[0].is_array()) {
            flat = 16;
            std::size_t at = 0;
            for (const json::Value& row_value : items) {
                if (!row_value.is_array() || row_value.array.size() != 4) {
                    *err = "H1: " + options.samples_path + ":" + std::to_string(line_number) +
                           ": expected a 4x4 matrix";
                    return false;
                }
                for (const json::Value& cell : row_value.array) {
                    if (!cell.is_number()) {
                        *err = "H1: " + options.samples_path + ":" + std::to_string(line_number) +
                               ": matrix entries must be numbers";
                        return false;
                    }
                    world.m[at++] = static_cast<float>(cell.number);
                }
            }
        } else if (flat == 16) {
            for (std::size_t i = 0; i < 16; ++i) {
                if (!items[i].is_number()) {
                    *err = "H1: " + options.samples_path + ":" + std::to_string(line_number) +
                           ": matrix entries must be numbers";
                    return false;
                }
                world.m[i] = static_cast<float>(items[i].number);
            }
        } else {
            *err = "H1: " + options.samples_path + ":" + std::to_string(line_number) + ": expected 16 numbers (or "
                   "a 4x4 array), got " + std::to_string(items.size());
            return false;
        }
        const long long frame = frame_value->integer;
        max_frame = std::max(max_frame, frame);
        rows.push_back(Row{frame, bone, world});
    }
    if (rows.empty()) {
        *err = "H1: the samples file '" + options.samples_path + "' has no samples";
        return false;
    }
    if (end < 0) end = max_frame;
    if (end < start) {
        *err = "H1: end frame (" + std::to_string(end) + ") is before start frame (" + std::to_string(start) + ")";
        return false;
    }
    const std::size_t frames = static_cast<std::size_t>(end - start + 1);
    out->worlds.assign(frames, std::vector<Mat4>{});
    std::vector<std::vector<char>> seen(frames, std::vector<char>(bone_count, 0));
    for (const Row& row : rows) {
        if (row.frame < start || row.frame > end) {
            *err = "H1: " + options.samples_path + ": sample frame " + std::to_string(row.frame) +
                   " is outside [" + std::to_string(start) + ", " + std::to_string(end) + "]";
            return false;
        }
        const std::size_t at = static_cast<std::size_t>(row.frame - start);
        if (out->worlds[at].size() != bone_count) out->worlds[at].assign(bone_count, Mat4{});
        out->worlds[at][row.bone] = row.world;
        seen[at][row.bone] = 1;
    }
    long long missing = 0;
    for (std::size_t f = 0; f < frames; ++f) {
        for (std::size_t b = 0; b < bone_count; ++b) {
            if (!seen[f][b]) ++missing;
        }
    }
    out->start = start;
    out->end = end;
    out->bone_count = bone_count;
    out->kind = "samples_jsonl";
    char buffer[256];
    std::snprintf(buffer, sizeof(buffer),
                  "H1 uses the given per-frame world matrices (%lld samples); %lld (frame, bone) slots are missing "
                  "and keep the rest-pose value", static_cast<long long>(rows.size()), missing);
    out->notes.push_back(buffer);
    return true;
}

// ---- 刚体世界变换（从骨骼世界矩阵反推）----

struct DetBody {
    int index = -1;
    std::string name;
    int bone = -1;
    int group = 1;          // Bullet 的 group 位（1 << PMX 的碰撞组号），与 stepper 一致
    unsigned mask = 0;
    float mass = 0.0f;
    bool dynamic = false;
    btTransform offset;
    std::unique_ptr<btCollisionShape> shape;
    std::unique_ptr<btCollisionObject> object;
};

// 与 physics_stepper_impl.cpp 的建世界分支一一对应（那里在 build() 里内联，本文件不引用它，
// 所以这段 switch 必须与它保持同步：形状参数、退化盒子的处理、跳过的情形都照抄）。
bool make_shape(const RigidBody& rb, std::unique_ptr<btCollisionShape>* out, std::string* why_skipped) {
    switch (rb.shape) {
    case RigidBodyShape::Sphere:
        if (!(rb.size.x > 0.0f)) {
            *why_skipped = "sphere radius must be > 0";
            return false;
        }
        *out = std::make_unique<btSphereShape>(rb.size.x);
        return true;
    case RigidBodyShape::Box:
        if (!(rb.size.x >= 0.0f && rb.size.y >= 0.0f && rb.size.z >= 0.0f)) {
            *why_skipped = "box half extents must not be negative";
            return false;
        }
        *out = std::make_unique<btBoxShape>(to_bt(rb.size));
        return true;
    case RigidBodyShape::Capsule:
        if (!(rb.size.x > 0.0f && rb.size.y >= 0.0f)) {
            *why_skipped = "capsule radius must be > 0 and height >= 0";
            return false;
        }
        *out = std::make_unique<btCapsuleShape>(rb.size.x, rb.size.y);
        return true;
    default:
        *why_skipped = "unknown shape byte";
        return false;
    }
}

// A2：退化形状（零厚度/退化碰撞体）—— 它们按**构造**必然持续重叠，所以"穿透不持续"这条判据对它们
// 不适用（不是放宽阈值）。点名而不是当成"无害"。
std::string degenerate_reason(const RigidBody& rb) {
    const auto zero = [](float value) { return value == 0.0f; };
    switch (rb.shape) {
    case RigidBodyShape::Box:
        if (zero(rb.size.x)) return "box half extent x == 0 (zero thickness)";
        if (zero(rb.size.y)) return "box half extent y == 0 (zero thickness)";
        if (zero(rb.size.z)) return "box half extent z == 0 (zero thickness)";
        return std::string();
    case RigidBodyShape::Capsule:
        if (zero(rb.size.y)) return "capsule height == 0 (degenerate capsule)";
        return std::string();
    default:
        return std::string();
    }
}

const char* shape_name(RigidBodyShape shape) {
    switch (shape) {
    case RigidBodyShape::Sphere: return "sphere";
    case RigidBodyShape::Box: return "box";
    case RigidBodyShape::Capsule: return "capsule";
    default: return "unknown";
    }
}

bool static_group_filter(unsigned group_a, unsigned mask_a, unsigned group_b, unsigned mask_b) {
    return (group_a & mask_b) != 0 && (group_b & mask_a) != 0;
}

}  // namespace

std::string h1_number_text(double value) {
    if (!finite_number(value)) return "null";   // inf/nan 绝不写成数字（也不悄悄写 0）
    return json::number(value);
}

bool compute_h1(const H1Options& options, H1Report* out, std::string* err) {
    if (options.model_path.empty()) {
        *err = "H1: no model was given (the model is where the rigid bodies and the bone hierarchy come from)";
        return false;
    }
    if (options.baked_motion_path.empty() && options.samples_path.empty()) {
        *err = "H1: no source of per-frame world matrices: give the baked VMD (report --artifacts <manifest>) or a "
               "dump_bones JSONL (--samples <file.jsonl>)";
        return false;
    }

    ModelInstance model;
    FrameSource source;
    if (!options.samples_path.empty()) {
        if (!load_worlds_by_samples(options, &model, &source, err)) return false;
    } else if (!load_worlds_by_replay(options, &model, &source, err)) {
        return false;
    }

    H1Report report;
    report.source = source.kind;
    report.model_path = options.model_path;
    report.motion_path = options.baked_motion_path;
    report.samples_path = options.samples_path;
    report.frames = source.end - source.start + 1;
    report.bones = static_cast<long long>(source.bone_count);
    report.samples = report.frames * report.bones;
    report.notes = source.notes;

    const std::size_t frames = static_cast<std::size_t>(report.frames);
    const std::size_t bone_count = source.bone_count;

    // 场景尺度：骨骼建模原点的最大范数（位移上界的基准）。PMX 里原点都是**建模姿态**，
    // scene 没被物理写回时它就是资产值。
    double extent = 0.0;
    for (const Bone& bone : model.skeleton.bones) extent = std::max(extent, length_of(bone.origin));
    report.scene_extent = std::max(extent, 1.0);

    // ---- 逐帧位置、有限性、根骨（"整机"参考系）----
    std::vector<std::vector<Vec3>> positions(frames, std::vector<Vec3>(bone_count, Vec3{0.0f, 0.0f, 0.0f}));
    std::size_t root_bone = bone_count;
    for (std::size_t b = 0; b < bone_count; ++b) {
        if (model.skeleton.bones[b].parent < 0) { root_bone = b; break; }
    }
    for (std::size_t f = 0; f < frames; ++f) {
        for (std::size_t b = 0; b < bone_count; ++b) {
            const Mat4& world = source.worlds[f][b];
            if (!finite_mat4(world)) {
                ++report.non_finite;
                // 非有限的平移不能参与后续统计（否则整份报告都是 nan）：记位置为零，但非有限计数已经记下。
                // 这是"尽力而为"：stats_usable=false 明确告诉消费者下面的统计量不可当作可信数据。
                positions[f][b] = Vec3{0.0f, 0.0f, 0.0f};
            } else {
                positions[f][b] = mat4_translation(world);
            }
        }
    }

    report.rig_relative = options.rig_relative;
    if (root_bone < bone_count) report.rig_bone = model.skeleton.bones[root_bone].name;
    // 参考系的**数学事实**（票 02 返工时提出的，tech lead 要求记账）：它决定后来的样机设计者能验什么。
    // 相对速度 = |(p[f-1] - p[f]) + (root[f] - root[f-1])| * fps，所以世界里绝对静止的刚体的相对速度
    // **恰好等于**根骨速度。"世界里地面绝对静止"与"相对末段 < 门槛、绝对峰值 > 门槛"不可能同时成立：
    // 想验"世界静止"就不能用相对口径，整机必须一起平移。
    report.notes.push_back("rig-relative speed is |(p[f-1] - p[f]) + (root[f] - root[f-1])| * fps, so a body that is "
                           "ABSOLUTELY static in the world has a rig-relative speed exactly equal to the root bone's "
                           "own speed. 'A ground that is static in the world' and 'rig-relative tail below the limit "
                           "while the absolute tail peak is above it' can therefore never both hold: the whole rig "
                           "has to translate together. To verify that something is static in the world you cannot "
                           "use the rig-relative speed");
    if (!options.rig_relative) {
        report.notes.push_back("--absolute-speed 1 is on: the tail convergence is judged on the ABSOLUTE speed of "
                               "every bone (no rig-relative subtraction)");
    } else if (report.rig_bone.empty()) {
        report.notes.push_back("the model has no parentless bone, so there is no rig frame to be relative to: the "
                               "tail convergence is judged on the absolute speed");
    }
    report.stats_usable = report.non_finite == 0;
    if (!report.stats_usable) {
        report.notes.push_back(std::to_string(report.non_finite) + " non-finite component(s) were replaced by zero so "
                               "that the rest of the report stays readable; the statistics below are best-effort "
                               "(stats_usable=false) and the finite_samples criterion fails, which fails H1");
    }

    std::vector<Vec3> rig(frames, Vec3{0.0f, 0.0f, 0.0f});
    if (root_bone < bone_count) {
        for (std::size_t f = 0; f < frames; ++f) rig[f] = positions[f][root_bone];
    }

    // ---- 位移 / 速度 ----
    const double fps = options.fps > 0.0 ? options.fps : 30.0;
    const std::size_t tail_frames = std::max<std::size_t>(3, (frames + 3) / 4);
    const std::size_t tail_begin = frames > tail_frames ? frames - tail_frames : 0;
    for (std::size_t f = 0; f < frames; ++f) {
        for (std::size_t b = 0; b < bone_count; ++b) {
            const Vec3 delta = positions[f][b] - positions[0][b];
            const double displacement = length_of(delta);
            if (displacement > report.max_displacement) report.max_displacement = displacement;
            const double absolute = length_of(positions[f][b]);
            if (absolute > report.max_abs_position) report.max_abs_position = absolute;
            if (f == 0) continue;
            const Vec3 previous = positions[f - 1][b] - positions[f][b];
            const double speed = length_of(previous) * fps;
            if (speed > report.max_speed) {
                report.max_speed = speed;
                report.worst_speed_bone = model.skeleton.bones[b].name;
                report.worst_speed_frame = source.start + static_cast<long long>(f);
            }
            const Vec3 rig_velocity = rig[f] - rig[f - 1];
            const double relative =
                length_of(Vec3{(previous.x + rig_velocity.x) * static_cast<float>(fps),
                               (previous.y + rig_velocity.y) * static_cast<float>(fps),
                               (previous.z + rig_velocity.z) * static_cast<float>(fps)});
            if (relative > report.max_rig_relative_speed) report.max_rig_relative_speed = relative;
            if (f >= tail_begin) {
                const double judged = options.rig_relative ? relative : speed;
                if (judged > report.final_segment_max_speed) report.final_segment_max_speed = judged;
                if (speed > report.final_segment_peak_absolute_speed) {
                    report.final_segment_peak_absolute_speed = speed;
                }
            }
        }
    }

    // ---- 刚体：世界变换（从骨骼反推）----
    std::unique_ptr<btDefaultCollisionConfiguration> configuration(new btDefaultCollisionConfiguration());
    std::unique_ptr<btCollisionDispatcher> dispatcher(new btCollisionDispatcher(configuration.get()));
    std::unique_ptr<btBroadphaseInterface> broadphase(new btDbvtBroadphase());
    std::unique_ptr<btCollisionWorld> world(new btCollisionWorld(dispatcher.get(), broadphase.get(),
                                                                 configuration.get()));
    std::vector<DetBody> bodies;
    std::vector<std::string> skipped;
    for (std::size_t i = 0; i < model.rigid_bodies.size(); ++i) {
        const RigidBody& rb = model.rigid_bodies[i];
        DetBody body;
        body.index = static_cast<int>(i);
        body.name = rb.name;
        body.bone = rb.bone;
        int group_index = rb.collision_group;
        if (group_index < 0 || group_index > 15) group_index &= 15;
        body.group = 1 << group_index;
        body.mask = rb.collision_mask;
        body.dynamic = rb.mode != RigidBodyMode::FollowBone;
        body.mass = body.dynamic ? rb.mass : 0.0f;
        std::string why;
        if (!make_shape(rb, &body.shape, &why)) {
            skipped.push_back("rigid body " + std::to_string(i) + " '" + rb.name + "' is skipped: " + why);
            continue;
        }
        const std::string degenerate = degenerate_reason(rb);
        if (!degenerate.empty()) {
            H1DegenerateShape entry;
            entry.body = rb.name;
            entry.shape = shape_name(rb.shape);
            entry.reason = degenerate;
            report.degenerate_shapes.push_back(entry);
        }
        const btTransform bone_world = (rb.bone >= 0 && static_cast<std::size_t>(rb.bone) < bone_count)
                                           ? translation_transform(model.skeleton.bones[static_cast<std::size_t>(rb.bone)].origin)
                                           : translation_transform(rb.origin);
        body.offset = bone_world.inverse() * mmd_transform(rb.origin, rb.orientation);
        body.object = std::make_unique<btCollisionObject>();
        body.object->setCollisionShape(body.shape.get());
        body.object->setWorldTransform(mmd_transform(rb.origin, rb.orientation));
        report.total_mass += body.dynamic && rb.mass > 0.0f ? rb.mass : 0.0f;
        bodies.push_back(std::move(body));
    }
    // userPointer 在**所有** DetBody 都落位之后再设：bodies 是 vector，提前取地址会被重新分配搬走。
    // manifold 里要认回是哪一个刚体，只能靠它（Bullet 2.76 的 btCollisionObject 没有 userIndex）。
    for (DetBody& body : bodies) {
        body.object->setUserPointer(&body);
        world->addCollisionObject(body.object.get(), static_cast<short>(body.group), static_cast<short>(body.mask));
    }
    for (const std::string& note : skipped) report.notes.push_back(note);
    report.rigid_bodies = static_cast<long long>(bodies.size());
    report.degenerate_body_count = static_cast<long long>(report.degenerate_shapes.size());
    const auto is_degenerate_body = [&report](const std::string& name) {
        for (const H1DegenerateShape& entry : report.degenerate_shapes) {
            if (entry.body == name) return true;
        }
        return false;
    };
    const auto degenerate_reasons_of = [&report](const std::string& name) {
        std::vector<std::string> reasons;
        for (const H1DegenerateShape& entry : report.degenerate_shapes) {
            if (entry.body == name) reasons.push_back(entry.shape + ": " + entry.reason);
        }
        return reasons;
    };
    if (skipped.size() > 0) {
        report.notes.push_back(std::to_string(skipped.size()) + " rigid body/bodies are not in the penetration check "
                               "(invalid shape); they are still part of the model, just not measurable this way");
    }
    long long pairs = 0;
    for (std::size_t i = 0; i < bodies.size(); ++i) {
        for (std::size_t j = i + 1; j < bodies.size(); ++j) {
            if (static_group_filter(static_cast<unsigned>(bodies[i].group), bodies[i].mask,
                                    static_cast<unsigned>(bodies[j].group), bodies[j].mask)) {
                ++pairs;
            }
        }
    }
    report.body_pairs_checked = pairs;

    // ---- 穿透：逐帧把刚体摆到「骨骼世界矩阵 * offset」，只跑碰撞检测 ----
    // 连续的同一对刚体穿透帧数（>= tolerance 才算"穿透"，静止接触的稳态浅穿透不算）。
    std::map<std::pair<int, int>, long long> run;
    // A2 的明细：每一对刚体的「深度 > 容差」帧列表、最深值、最长连续段（用来回答"21 帧是谁"）。
    struct PairTrace {
        double max_depth = 0.0;
        long long worst_frame = -1;
        std::vector<long long> frames;
        long long max_run = 0;
        long long run_first = -1;
        long long run_last = -1;
    };
    std::map<std::pair<int, int>, PairTrace> traces;
    const double tolerance = options.penetration_tolerance;
    for (std::size_t f = 0; f < frames; ++f) {
        for (DetBody& body : bodies) {
            btTransform bone_world;
            if (body.bone >= 0 && static_cast<std::size_t>(body.bone) < bone_count) {
                bone_world = mat4_to_bt(source.worlds[f][static_cast<std::size_t>(body.bone)]);
            } else {
                bone_world.setIdentity();
            }
            body.object->setWorldTransform(bone_world * body.offset);
        }
        world->performDiscreteCollisionDetection();
        std::map<std::pair<int, int>, double> deepest;
        const int manifold_count = dispatcher->getNumManifolds();
        for (int m = 0; m < manifold_count; ++m) {
            const btPersistentManifold* manifold = dispatcher->getManifoldByIndexInternal(m);
            // 2.76 的 getBody0/1 返回 void*（physics_stepper_impl.cpp 里也踩过同一条）。
            const auto* a = static_cast<const DetBody*>(static_cast<const btCollisionObject*>(manifold->getBody0())->getUserPointer());
            const auto* b = static_cast<const DetBody*>(static_cast<const btCollisionObject*>(manifold->getBody1())->getUserPointer());
            if (a == nullptr || b == nullptr) continue;
            const std::pair<int, int> key = std::minmax(a->index, b->index);
            for (int p = 0; p < manifold->getNumContacts(); ++p) {
                const btManifoldPoint& point = manifold->getContactPoint(p);
                const double distance = static_cast<double>(point.getDistance());
                if (!(distance < 0.0)) continue;
                const double depth = -distance;
                if (depth > report.max_penetration_depth) {
                    report.max_penetration_depth = depth;
                    report.worst_penetration_frame = source.start + static_cast<long long>(f);
                    report.worst_penetration_pair = a->name + " <-> " + b->name;
                }
                auto it = deepest.find(key);
                if (it == deepest.end() || depth > it->second) deepest[key] = depth;
            }
        }
        for (auto& item : deepest) {
            const long long frame = source.start + static_cast<long long>(f);
            PairTrace& trace = traces[item.first];
            if (item.second > trace.max_depth) {
                trace.max_depth = item.second;
                trace.worst_frame = frame;
            }
            if (item.second > tolerance) {
                const long long length = ++run[item.first];
                trace.frames.push_back(frame);
                if (length > trace.max_run) {
                    trace.max_run = length;
                    trace.run_first = frame - (length - 1);
                    trace.run_last = frame;
                }
                if (length > report.max_persistent_penetration_frames) {
                    report.max_persistent_penetration_frames = length;
                }
            }
        }
        for (auto it = run.begin(); it != run.end();) {
            if (deepest.count(it->first) == 0 || deepest[it->first] <= tolerance) {
                it = run.erase(it);
            } else {
                ++it;
            }
        }
    }

    // ---- A2：把明细整理成人读/机读的形状，并把退化（零厚度）形状单独记账 ----
    const auto body_name = [&bodies](int index) {
        for (const DetBody& body : bodies) {
            if (body.index == index) return body.name;
        }
        return std::string("rigid body ") + std::to_string(index);
    };
    for (const auto& item : traces) {
        H1PenetrationPair pair;
        pair.a = body_name(item.first.first);
        pair.b = body_name(item.first.second);
        pair.max_depth = item.second.max_depth;
        pair.worst_frame = item.second.worst_frame;
        pair.max_run = item.second.max_run;
        pair.run_first_frame = item.second.run_first;
        pair.run_last_frame = item.second.run_last;
        pair.frames = item.second.frames;
        pair.degenerate_reasons = degenerate_reasons_of(pair.a);
        for (const std::string& reason : degenerate_reasons_of(pair.b)) pair.degenerate_reasons.push_back(reason);
        pair.degenerate = !pair.degenerate_reasons.empty();
        if (!pair.degenerate && pair.max_run > report.max_persistent_penetration_frames_non_degenerate) {
            report.max_persistent_penetration_frames_non_degenerate = pair.max_run;
        }
        report.penetration_pairs.push_back(std::move(pair));
    }
    std::sort(report.penetration_pairs.begin(), report.penetration_pairs.end(),
              [](const H1PenetrationPair& left, const H1PenetrationPair& right) {
                  if (left.max_run != right.max_run) return left.max_run > right.max_run;
                  return left.max_depth > right.max_depth;
              });

    // ---- 动能（物理刚体的质量来自 PMX；速度相对整机）----
    for (std::size_t f = 1; f < frames; ++f) {
        double energy = 0.0;
        for (const DetBody& body : bodies) {
            if (!body.dynamic || !(body.mass > 0.0f)) continue;
            if (body.bone < 0 || static_cast<std::size_t>(body.bone) >= bone_count) continue;
            const btTransform previous = mat4_to_bt(source.worlds[f - 1][static_cast<std::size_t>(body.bone)]) * body.offset;
            const btTransform current = mat4_to_bt(source.worlds[f][static_cast<std::size_t>(body.bone)]) * body.offset;
            const btVector3 velocity = (current.getOrigin() - previous.getOrigin()) * static_cast<btScalar>(fps);
            const btVector3 rig_delta = to_bt(rig[f] - rig[f - 1]) * static_cast<btScalar>(fps);
            const btVector3 rig_velocity = options.rig_relative ? rig_delta : btVector3(0.0f, 0.0f, 0.0f);
            const btVector3 relative = velocity - rig_velocity;
            energy += 0.5 * static_cast<double>(body.mass) * static_cast<double>(relative.length2());
        }
        report.max_kinetic_energy = std::max(report.max_kinetic_energy, energy);
        if (f >= tail_begin) {
            report.final_segment_max_kinetic_energy = std::max(report.final_segment_max_kinetic_energy, energy);
        }
    }

    // ---- 阈值与判定 ----
    const double velocity_limit = options.velocity_limit > 0.0 ? options.velocity_limit : options.gravity;
    const double displacement_limit =
        options.displacement_limit > 0.0 ? options.displacement_limit : 4.0 * report.scene_extent + 1.0;
    const double energy_limit = 0.5 * report.total_mass * velocity_limit * velocity_limit;

    const auto add = [&report](const std::string& id, const std::string& quantity, double observed, double limit,
                               const std::string& comparison, const std::string& unit, const std::string& rule,
                               const std::string& detail) {
        H1Criterion criterion;
        criterion.id = id;
        criterion.quantity = quantity;
        criterion.observed = observed;
        criterion.limit = limit;
        criterion.comparison = comparison;
        criterion.unit = unit;
        criterion.rule = rule;
        criterion.pass = comparison == "==" ? observed == limit : observed <= limit;
        std::string text = detail;
        if (!text.empty()) text += " | ";
        char buffer[160];
        std::snprintf(buffer, sizeof(buffer), "observed %s %s limit %s", h1_number_text(observed).c_str(),
                      comparison.c_str(), h1_number_text(limit).c_str());
        criterion.detail = text + buffer;
        report.criteria.push_back(criterion);
    };

    add("finite_samples", "number of non-finite components in the per-frame world matrices",
        static_cast<double>(report.non_finite), 0.0, "<=", "components",
        "no sample may contain NaN or Inf: a non-finite world matrix is not a physically meaningful state, and every "
        "later statistic would be poisoned by it",
        report.non_finite == 0 ? std::string() : std::string("the product contains non-finite values"));
    add("displacement_bounded", "largest |p(frame) - p(first frame)| over all bones", report.max_displacement,
        displacement_limit, "<=", "mmd units",
        "a bound derived from the model itself: 4 x the model's own extent + 1 (the extent is the largest |static "
        "bone origin|). Anything beyond that is not the model moving, it is the simulation escaping",
        "largest |world position| = " + h1_number_text(report.max_abs_position) + " mmd units");
    add("velocity_bounded", "largest |p(frame) - p(frame-1)| * fps over all bones", report.max_speed, velocity_limit,
        "<=", "mmd units/s",
        "the default limit is one second of unopposed gravity (|gravity| from the manifest's physics section): a "
        "speed above that cannot come from falling, it is an explosion or a body that left the world",
        "fastest bone " + report.worst_speed_bone + " at frame " + std::to_string(report.worst_speed_frame));
    add("energy_bounded", "largest kinetic energy sum(0.5 * m * |v - v_rig|^2) over the physics bodies",
        report.max_kinetic_energy, energy_limit, "<=", "mmd units^2 * kg / s^2",
        "0.5 * total mass * velocity_limit^2: the energy of every physics body moving at the velocity bound; masses "
        "come from the PMX rigid bodies (mode 0 bodies are kinematic and excluded)",
        "total mass " + h1_number_text(report.total_mass));
    add("final_velocity_converged", "largest speed in the last 25% of the frames",
        report.final_segment_max_speed, options.converge_limit, "<=", "mmd units/s",
        "the tail must settle: the physics result has to come to rest (relative to the moving rig when --rig-relative "
        "is on), otherwise the bake never converges and every later frame is a different answer. Note the arithmetic: "
        "the rig-relative speed is |(p[f-1] - p[f]) + (root[f] - root[f-1])| * fps, so a body that is absolutely "
        "static in the world has a rig-relative speed exactly equal to the root bone's own speed -- 'the ground is "
        "static in the world' and 'rig-relative tail below the limit while the absolute tail peak is above it' can "
        "never both hold, the whole rig has to translate together",
        "peak absolute speed in the tail = " + h1_number_text(report.final_segment_peak_absolute_speed) +
            " mmd units/s" + (options.rig_relative ? " (the judgement is rig-relative)" : ""));
    add("penetration_bounded", "deepest penetration among colliding rigid bodies", report.max_penetration_depth,
        options.penetration_limit, "<=", "mmd units",
        "one mmd unit is about 8 cm; the deepest contact must stay well below the size of the bodies involved. The "
        "check uses Bullet's own narrow phase on the rigid bodies reconstructed from the baked bone matrices",
        "deepest pair " + report.worst_penetration_pair + " at frame " + std::to_string(report.worst_penetration_frame) +
            " (" + std::to_string(report.rigid_bodies) + " bodies, " + std::to_string(report.body_pairs_checked) +
            " collidable pairs)");
    add("penetration_not_persistent", "longest run of consecutive frames in which one pair stays deeper than the tolerance",
        static_cast<double>(report.max_persistent_penetration_frames),
        static_cast<double>(options.persistent_frames_limit), "<=", "frames",
        "a pair that keeps overlapping deeper than the tolerance for more than a third of a second is a body sinking "
        "through another one, not a contact. Shallow steady-state contact penetration (below the tolerance) is normal "
        "for a resting body and is not counted. Degenerate (zero-thickness) collision shapes are counted here like "
        "any other pair -- they overlap by construction, so a run driven by one is not evidence of a physics failure; "
        "the report names them separately (stats.degenerate_body_count / degenerate_shapes, and "
        "penetration_pairs[].degenerate) so the two cases can be told apart. Measured on a real full-character path: "
        "the longest run comes from 下半身 <-> L_belt_0_1, i.e. a body/accessory overlap in a real model, NOT from the "
        "degenerate zero-thickness boxes at all (historical trigger; the witness was removed by policy, its numbers "
        "are not reproducible and are no longer a criterion)",
        "tolerance " + h1_number_text(tolerance) + " mmd units | longest run over all pairs " +
            std::to_string(report.max_persistent_penetration_frames) + " frames, over non-degenerate pairs " +
            std::to_string(report.max_persistent_penetration_frames_non_degenerate) + " frames, " +
            std::to_string(report.degenerate_body_count) + " degenerate shapes");

    // ---- 适用域（A1）：这两条是"物理稳定性"判据，动画重放按定义不会停 ----
    // replay 模式下它们**不参与判定**，但仍然如实列出观测值/阈值，并且带 excluded_reason；
    // 绝不显示成 PASS（verdict 是 NOT_APPLICABLE，人读文本也是"not judged"）。
    report.mode = options.mode;
    if (options.mode == "replay") {
        const std::string why =
            "this criterion is about physics STABILITY (the simulation has to come to rest); an animation replay "
            "does not come to rest by definition, so the criterion is not judged here. The observed value is still "
            "reported. Use --h1-mode stability (the default) to judge it. No threshold was widened";
        const std::string why_penetration =
            "this criterion is about physics STABILITY (a contact must not stay sunk); an animation replay is pure FK, "
            "so nothing pushes overlapping bodies apart: any pair that is animated into an overlap -- real models ship "
            "body/accessory boxes that overlap by design, e.g. the flagship path's 21-frame run is 下半身 <-> "
            "L_belt_0_1 -- stays sunk for the whole clip. The observed value is still reported. Use --h1-mode stability "
            "(the default) to judge it. No threshold was widened";
        for (H1Criterion& criterion : report.criteria) {
            if (criterion.id == "final_velocity_converged") {
                criterion.applicable = false;
                criterion.excluded_reason = why;
            } else if (criterion.id == "penetration_not_persistent") {
                criterion.applicable = false;
                criterion.excluded_reason = why_penetration;
            }
        }
        report.notes.push_back("h1 mode 'replay': 'final_velocity_converged' and 'penetration_not_persistent' are "
                               "physics-stability criteria and are NOT judged (verdict NOT_APPLICABLE, never PASS); "
                               "the other five criteria are judged exactly as in 'stability' mode, with the same "
                               "thresholds");
    }

    bool all_pass = true;
    for (const H1Criterion& criterion : report.criteria) {
        if (!criterion.applicable) continue;
        all_pass = all_pass && criterion.pass;
    }
    report.verdict = all_pass ? "PASS" : "FAIL";
    *out = std::move(report);
    return true;
}

std::vector<std::string> h1_text_lines(const H1Report& report) {
    std::vector<std::string> lines;
    char buffer[512];
    lines.push_back("[INFO] H1 " + report.verdict + " | source=" + report.source + " frames=" +
                    std::to_string(report.frames) + " bones=" + std::to_string(report.bones) + " samples=" +
                    std::to_string(report.samples));
    std::snprintf(buffer, sizeof(buffer),
                  "H1 stats: non_finite=%lld | max_abs_position=%s | max_displacement=%s | max_speed=%s | "
                  "final_segment_speed=%s (peak absolute %s) | max_kinetic_energy=%s (tail max %s) | "
                  "max_penetration=%s | longest_persistent_penetration=%lld frames",
                  report.non_finite, h1_number_text(report.max_abs_position).c_str(),
                  h1_number_text(report.max_displacement).c_str(), h1_number_text(report.max_speed).c_str(),
                  h1_number_text(report.final_segment_max_speed).c_str(),
                  h1_number_text(report.final_segment_peak_absolute_speed).c_str(),
                  h1_number_text(report.max_kinetic_energy).c_str(),
                  h1_number_text(report.final_segment_max_kinetic_energy).c_str(),
                  h1_number_text(report.max_penetration_depth).c_str(),
                  report.max_persistent_penetration_frames);
    lines.push_back(std::string("[INFO] ") + buffer);
    // 适用域要写在用户看得见的地方（A1）：replay 下那两条稳定性判据不判，但绝不显示成 PASS。
    if (report.mode == "replay") {
        lines.push_back("[INFO] H1 mode: replay -- 'final_velocity_converged' and 'penetration_not_persistent' are "
                        "physics-stability criteria and are not judged for an animation replay (they are listed "
                        "below as NOT_APPLICABLE with their observed values, never as PASS); the other five criteria "
                        "use the same thresholds as in stability mode");
    } else {
        lines.push_back("[INFO] H1 mode: stability -- all seven criteria are judged (this is the default)");
    }
    // 参考系要写在用户看得见的地方（不只是票面）：ADR-0001 的 H1 判的是**仿真**是否稳定，
    // 动作把整机（root 骨）整体平移不是不稳定，所以末段收敛按"相对根骨"判；绝对峰值同时报出来，
    // 想要绝对口径就 --absolute-speed 1。
    if (report.rig_relative && !report.rig_bone.empty()) {
        lines.push_back("[INFO] H1 frame of reference: 'final_velocity_converged' judges the tail on the speed of every "
                        "bone RELATIVE to the root bone '" + report.rig_bone + "' (rig-relative). ADR-0001's H1 asks "
                        "whether the simulation is stable, and a motion that translates the whole rig is not an "
                        "instability -- the absolute tail speed would measure that translation instead. Absolute peak "
                        "in the last 25% of frames = " + h1_number_text(report.final_segment_peak_absolute_speed) +
                        " mmd units/s (reported for reference; --absolute-speed 1 judges on it instead).");
    } else if (report.rig_relative) {
        lines.push_back("[INFO] H1 frame of reference: the model has no parentless bone, so there is no rig to be "
                        "relative to and the tail is judged on the absolute speed; absolute peak in the last 25% of "
                        "frames = " + h1_number_text(report.final_segment_peak_absolute_speed) + " mmd units/s.");
    } else {
        lines.push_back("[INFO] H1 frame of reference: --absolute-speed 1 is on, so the tail is judged on the ABSOLUTE "
                        "speed of every bone (no rig-relative subtraction); absolute peak in the last 25% of frames = " +
                        h1_number_text(report.final_segment_peak_absolute_speed) + " mmd units/s.");
    }
    for (const H1Criterion& criterion : report.criteria) {
        const std::string verdict = !criterion.applicable ? "NOT_APPLICABLE" : (criterion.pass ? "PASS" : "FAIL");
        if (!criterion.applicable) {
            // 不判的判据绝不出现 PASS/FAIL 字样（只列观测值与阈值 + 为什么这一条不适用于本模式）。
            std::snprintf(buffer, sizeof(buffer), "[----] H1 criterion %s: NOT_APPLICABLE (observed %s vs limit %s)",
                          criterion.id.c_str(), h1_number_text(criterion.observed).c_str(),
                          h1_number_text(criterion.limit).c_str());
        } else {
            std::snprintf(buffer, sizeof(buffer), "%s H1 criterion %s: %s (observed %s %s limit %s)",
                          criterion.pass ? "[OK]" : "[FAIL]", criterion.id.c_str(), verdict.c_str(),
                          h1_number_text(criterion.observed).c_str(), criterion.comparison.c_str(),
                          h1_number_text(criterion.limit).c_str());
        }
        lines.push_back(buffer);
        if (!criterion.applicable) {
            lines.push_back("[INFO]   not judged in this mode: " + criterion.excluded_reason);
        } else if (!criterion.pass) {
            lines.push_back("[INFO]   rule: " + criterion.rule);
            lines.push_back("[INFO]   detail: " + criterion.detail);
        }
    }
    // A2：退化形状与 21 帧那一对要能一眼看到（人读）。
    if (report.degenerate_body_count > 0) {
        lines.push_back("[INFO] H1 degenerate collision shapes: " + std::to_string(report.degenerate_body_count) +
                        " rigid body/bodies have a zero-thickness (degenerate) shape [" +
                        report.degenerate_shapes[0].body + ": " + report.degenerate_shapes[0].reason +
                        (report.degenerate_body_count > 1 ? ", ..." : "") +
                        "]; they keep overlapping BY CONSTRUCTION, so they are still counted by the persistence "
                        "criterion but are named separately (non-degenerate pairs: " +
                        std::to_string(report.max_persistent_penetration_frames_non_degenerate) +
                        " frames; all pairs: " + std::to_string(report.max_persistent_penetration_frames) +
                        " frames) -- a run driven by a degenerate shape is not evidence of a physics failure");
    }
    for (const H1PenetrationPair& pair : report.penetration_pairs) {
        if (pair.max_run < 2) continue;   // 只列持续两帧以上的（"21 帧是谁"这类问题的答案）
        std::string line = "[INFO] H1 penetration run: " + pair.a + " <-> " + pair.b + " -- " +
                           std::to_string(pair.max_run) + " consecutive frames (" + std::to_string(pair.run_first_frame) +
                           ".." + std::to_string(pair.run_last_frame) + "), deepest " + h1_number_text(pair.max_depth) +
                           " at frame " + std::to_string(pair.worst_frame);
        if (pair.degenerate) {
            line += " [DEGENERATE shape: ";
            for (std::size_t i = 0; i < pair.degenerate_reasons.size(); ++i) {
                if (i != 0) line += "; ";
                line += pair.degenerate_reasons[i];
            }
            line += "]";
        }
        lines.push_back(line);
    }
    for (const std::string& note : report.notes) lines.push_back("[INFO] H1 note: " + note);
    size_t failed = 0;
    size_t judged = 0;
    for (const H1Criterion& criterion : report.criteria) {
        if (!criterion.applicable) continue;
        ++judged;
        failed += criterion.pass ? 0 : 1;
    }
    lines.push_back(std::string(report.verdict == "PASS" ? "[OK] " : "[FAIL] ") + "H1 " + report.verdict + " (" +
                    std::to_string(judged - failed) + " of " + std::to_string(judged) + " judged criteria pass" +
                    (judged == report.criteria.size() ? std::string()
                                                      : ", " + std::to_string(report.criteria.size() - judged) +
                                                            " not judged in mode '" + report.mode + "'") + ")");
    return lines;
}

std::string h1_json(const H1Report& report) {
    std::string out = "{\"schema\":" + json::quote(report.schema) + ",\"verdict\":" + json::quote(report.verdict) +
                      ",\"source\":" + json::quote(report.source) + ",\"model_path\":" +
                      json::quote(report.model_path) + ",\"baked_motion_path\":" +
                      json::quote(report.motion_path) + ",\"samples_path\":" + json::quote(report.samples_path);
    char buffer[512];
    std::snprintf(buffer, sizeof(buffer),
                  ",\"frames\":%lld,\"bones\":%lld,\"samples\":%lld,\"non_finite_components\":%lld"
                  ",\"rigid_bodies\":%lld,\"body_pairs_checked\":%lld",
                  report.frames, report.bones, report.samples, report.non_finite, report.rigid_bodies,
                  report.body_pairs_checked);
    out += buffer;
    out += ",\"mode\":" + json::quote(report.mode);
    out += ",\"stats_usable\":" + std::string(report.stats_usable ? "true" : "false");
    out += ",\"rig_relative\":" + std::string(report.rig_relative ? "true" : "false") +
           ",\"rig_bone\":" + json::quote(report.rig_bone);
    out += ",\"stats\":{\"scene_extent\":" + h1_number_text(report.scene_extent) +
           ",\"total_mass\":" + h1_number_text(report.total_mass) +
           ",\"max_abs_position\":" + h1_number_text(report.max_abs_position) +
           ",\"max_displacement\":" + h1_number_text(report.max_displacement) +
           ",\"max_speed\":" + h1_number_text(report.max_speed) +
           ",\"max_rig_relative_speed\":" + h1_number_text(report.max_rig_relative_speed) +
           ",\"final_segment_max_speed\":" + h1_number_text(report.final_segment_max_speed) +
           ",\"final_segment_peak_absolute_speed\":" + h1_number_text(report.final_segment_peak_absolute_speed) +
           ",\"max_kinetic_energy\":" + h1_number_text(report.max_kinetic_energy) +
           ",\"final_segment_max_kinetic_energy\":" + h1_number_text(report.final_segment_max_kinetic_energy) +
           ",\"max_penetration_depth\":" + h1_number_text(report.max_penetration_depth) +
           ",\"max_persistent_penetration_frames\":" + std::to_string(report.max_persistent_penetration_frames) +
           ",\"max_persistent_penetration_frames_non_degenerate\":" +
           std::to_string(report.max_persistent_penetration_frames_non_degenerate) +
           ",\"degenerate_body_count\":" + std::to_string(report.degenerate_body_count) +
           ",\"worst_speed_bone\":" + json::quote(report.worst_speed_bone) +
           ",\"worst_speed_frame\":" + std::to_string(report.worst_speed_frame) +
           ",\"worst_penetration_pair\":" + json::quote(report.worst_penetration_pair) +
           ",\"worst_penetration_frame\":" + std::to_string(report.worst_penetration_frame) + "}";
    out += ",\"criteria\":[";
    for (std::size_t i = 0; i < report.criteria.size(); ++i) {
        const H1Criterion& criterion = report.criteria[i];
        if (i != 0) out += ",";
        out += "{\"id\":" + json::quote(criterion.id) + ",\"verdict\":" +
               json::quote(!criterion.applicable ? "NOT_APPLICABLE" : (criterion.pass ? "PASS" : "FAIL")) +
               ",\"applicable\":" + std::string(criterion.applicable ? "true" : "false") +
               ",\"excluded_reason\":" + json::quote(criterion.excluded_reason) +
               ",\"quantity\":" + json::quote(criterion.quantity) +
               ",\"observed\":" + h1_number_text(criterion.observed) + ",\"observed_is_finite\":" +
               std::string(finite_number(criterion.observed) ? "true" : "false") + ",\"comparison\":" +
               json::quote(criterion.comparison) + ",\"limit\":" + h1_number_text(criterion.limit) + ",\"unit\":" +
               json::quote(criterion.unit) + ",\"rule\":" + json::quote(criterion.rule) + ",\"detail\":" +
               json::quote(criterion.detail) + "}";
    }
    out += "],\"degenerate_shapes\":[";
    for (std::size_t i = 0; i < report.degenerate_shapes.size(); ++i) {
        if (i != 0) out += ",";
        out += "{\"body\":" + json::quote(report.degenerate_shapes[i].body) + ",\"shape\":" +
               json::quote(report.degenerate_shapes[i].shape) + ",\"reason\":" +
               json::quote(report.degenerate_shapes[i].reason) + "}";
    }
    out += "],\"penetration_pairs\":[";
    for (std::size_t i = 0; i < report.penetration_pairs.size(); ++i) {
        const H1PenetrationPair& pair = report.penetration_pairs[i];
        if (i != 0) out += ",";
        out += "{\"a\":" + json::quote(pair.a) + ",\"b\":" + json::quote(pair.b) + ",\"max_depth\":" +
               h1_number_text(pair.max_depth) + ",\"worst_frame\":" + std::to_string(pair.worst_frame) +
               ",\"max_run\":" + std::to_string(pair.max_run) + ",\"run_first_frame\":" +
               std::to_string(pair.run_first_frame) + ",\"run_last_frame\":" + std::to_string(pair.run_last_frame) +
               ",\"degenerate\":" + std::string(pair.degenerate ? "true" : "false") + ",\"degenerate_reasons\":[";
        for (std::size_t r = 0; r < pair.degenerate_reasons.size(); ++r) {
            if (r != 0) out += ",";
            out += json::quote(pair.degenerate_reasons[r]);
        }
        out += "],\"frames_over_tolerance\":[";
        for (std::size_t f = 0; f < pair.frames.size(); ++f) {
            if (f != 0) out += ",";
            out += std::to_string(pair.frames[f]);
        }
        out += "]}";
    }
    out += "],\"notes\":[";
    for (std::size_t i = 0; i < report.notes.size(); ++i) {
        if (i != 0) out += ",";
        out += json::quote(report.notes[i]);
    }
    out += "]}";
    return out;
}

}  // namespace mmdm
