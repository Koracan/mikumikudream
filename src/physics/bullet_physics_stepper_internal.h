#pragma once

#include "core/physics_stepper.h"
#include "operators/registry.h"
#include "physics/physics_feasibility.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_impl.h"
#include "core/env.h"

#include <btBulletDynamicsCommon.h>

#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <memory>
#include <set>
#include <string>
#include <vector>

namespace mmdm {

namespace bullet_stepper_detail {

// windows.h（经 Bullet 平台头）把 min/max/fabs 做成宏：本文件不用 std::max/std::fabs。

inline double abs_of(double value) { return value < 0.0 ? -value : value; }
inline float abs_of(float value) { return value < 0.0f ? -value : value; }
template <typename T> inline T max_of(T a, T b) {
    // max_of 里 NaN 不许被后面的有限数顶掉：三目在 a 为 NaN 时返回 b。

    if (std::isnan(a))
        return a;
    return a > b ? a : b;
}

// 非有限判据用 std::isfinite：NaN 与任何数的比较都是假，跟界比大小会漏一类。

inline bool finite_of(float value) { return std::isfinite(value); }
inline bool finite_of(double value) { return std::isfinite(value); }
inline bool finite_of(const btVector3 &value) {
    return finite_of(value.x()) && finite_of(value.y()) && finite_of(value.z());
}
inline bool finite_of(const btQuaternion &value) {
    return finite_of(value.x()) && finite_of(value.y()) && finite_of(value.z()) && finite_of(value.w());
}
inline bool finite_of(const btTransform &value) {
    return finite_of(value.getOrigin()) && finite_of(value.getRotation());
}

inline btQuaternion quaternion_from_vec4(const Vec4 &value) {
    btQuaternion quaternion(value.x, value.y, value.z, value.w);
    if (quaternion.length2() > 0.0f) {
        quaternion.normalize();
    } else {
        quaternion = btQuaternion(0.0f, 0.0f, 0.0f, 1.0f);
    }
    return quaternion;
}
inline Vec3 to_vec3(const btVector3 &value) { return Vec3{value.x(), value.y(), value.z()}; }
inline Vec4 to_vec4(const btQuaternion &value) { return Vec4{value.x(), value.y(), value.z(), value.w()}; }

inline btTransform instance_bt_transform(const InstanceTransform &transform) {
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    btTransform out;
    out.setBasis(btMatrix3x3(basis.rotation[0], basis.rotation[1], basis.rotation[2], basis.rotation[3],
                             basis.rotation[4], basis.rotation[5], basis.rotation[6], basis.rotation[7],
                             basis.rotation[8]));
    out.setOrigin(to_bt(basis.translation));
    return out;
}

inline btTransform pose_sample_to_world(const InstanceTransform &transform, const BonePoseSample &sample) {
    btTransform local;
    local.setOrigin(to_bt(sample.position));
    local.setRotation(quaternion_from_vec4(sample.rotation));
    return instance_bt_transform(transform) * local;
}

inline btTransform channel_bone_world(const ModelInstance &model, std::size_t bone) {
    const BonePoseSample &sample = model.pose.bones[bone];
    if (instance_transform_is_identity(model.transform)) {
        btTransform pose;
        pose.setOrigin(to_bt(sample.position));
        pose.setRotation(quaternion_from_vec4(sample.rotation));
        return pose;
    }
    return pose_sample_to_world(model.transform, sample);
}

inline float axis_value(const Vec3 &value, int axis) {
    switch (axis) {
    case 0:
        return value.x;
    case 1:
        return value.y;
    default:
        return value.z;
    }
}

inline const char *mode_byte_name(RigidBodyMode mode) {
    switch (mode) {
    case RigidBodyMode::FollowBone:
        return "follow-bone";
    case RigidBodyMode::Physics:
        return "physics";
    case RigidBodyMode::PhysicsAndBone:
        return "physics-and-bone";
    default:
        return "unknown";
    }
}

inline int mode_byte(RigidBodyMode mode) {
    switch (mode) {
    case RigidBodyMode::FollowBone:
        return 0;
    case RigidBodyMode::Physics:
        return 1;
    case RigidBodyMode::PhysicsAndBone:
        return 2;
    default:
        return -1;
    }
}

class BoneDrivenMotionState : public btMotionState {
  public:
    void set_world(const btTransform &transform) { transform_ = transform; }
    void getWorldTransform(btTransform &out) const override { out = transform_; }
    void setWorldTransform(const btTransform &) override {}

  private:
    btTransform transform_;
};

struct GroundFilterCallback : public btOverlapFilterCallback {
    btBroadphaseProxy *ground = nullptr;

    bool needBroadphaseCollision(btBroadphaseProxy *proxy0, btBroadphaseProxy *proxy1) const override {
        if (proxy0 == ground || proxy1 == ground)
            return true;
        const bool collides = (proxy0->m_collisionFilterGroup & proxy1->m_collisionFilterMask) != 0;
        return collides && (proxy1->m_collisionFilterGroup & proxy0->m_collisionFilterMask) != 0;
    }
};

inline bool no_ground_red_arm() {
    static const bool set = [] {
        const char *text = mmdm::environment("MMDM_PHYSICS_NO_GROUND");
        return text != nullptr && std::strcmp(text, "1") == 0;
    }();
    return set;
}

inline bool no_pose_seed_red_arm() {
    static const bool set = [] {
        const char *text = mmdm::environment("MMDM_PHYSICS_NO_POSE_SEED");
        return text != nullptr && std::strcmp(text, "1") == 0;
    }();
    return set;
}

inline bool no_writeback_gate_red_arm() {
    static const bool set = [] {
        const char *text = mmdm::environment("MMDM_PHYSICS_NO_WRITEBACK_GATE");
        return text != nullptr && std::strcmp(text, "1") == 0;
    }();
    return set;
}

inline bool all_bones_red_arm() {
    static const bool set = [] {
        const char *text = mmdm::environment("MMDM_PHYSICS_ALL_BONES");
        return text != nullptr && std::strcmp(text, "1") == 0;
    }();
    return set;
}

inline bool eager_box_snapshot_red_arm() {
    static const bool set = [] {
        const char *text = mmdm::environment("MMDM_PHYSICS_EAGER_BOX_SNAPSHOT");
        return text != nullptr && std::strcmp(text, "1") == 0;
    }();
    return set;
}

inline bool stuck_bone_access_red_arm() {
    static const bool set = [] {
        const char *text = mmdm::environment("MMDM_PHYSICS_STUCK_BONE_ACCESS");
        return text != nullptr && std::strcmp(text, "1") == 0;
    }();
    return set;
}

inline bool eager_report_red_arm() {
    static const bool set = [] {
        const char *text = mmdm::environment("MMDM_PHYSICS_EAGER_REPORT");
        return text != nullptr && std::strcmp(text, "1") == 0;
    }();
    return set;
}

//   What only the world build can answer about a rigid body's report row: the mass Bullet was given, and the pose and
//   the velocity the body started with. Every other field of that row is the asset plus what Bullet made of it, so the
//   row is assembled when somebody asks for the report.
struct BodyRowSeed {
    float mass = 0.0f;
    Vec3 position;
    Vec4 rotation;
    Vec3 linear_velocity;
    Vec3 angular_velocity;
};

struct BodyBinding {
    std::size_t model = 0;
    int rigid_body_index = -1;
    int bone = -1;
    RigidBodyMode mode = RigidBodyMode::Unknown;
    btRigidBody *body = nullptr;
    BoneDrivenMotionState *kinematic_state = nullptr;
    btTransform offset;
    btTransform inverse_offset;
    BodyRowSeed row;
};

// The slot of a collision object: an index into the bindings, or bindings.size() for anything outside them (the
// ground plane is the only such object a world has).
inline std::size_t binding_index_of(const std::vector<std::unique_ptr<BodyBinding>> &bindings,
                                    const btCollisionObject *object) {
    for (std::size_t index = 0; index < bindings.size(); ++index) {
        if (static_cast<const btCollisionObject *>(bindings[index]->body) == object)
            return index;
    }
    return bindings.size();
}

//   What one joint of the asset says about the constraint a world makes of it, and what its report row says about that
//   decision. The mapping is chosen here, so the constraint that is built and the row that describes it are one fact.
enum class JointMapping { Spring, Dof6, PointToPoint, ConeTwist, Slider, Hinge };

struct JointRowShape {
    JointMapping kind = JointMapping::Spring;
    const char *mapping = "btGeneric6DofSpringConstraint";
    bool approximate = false;
    std::string note;
};

JointRowShape the_row_of_a_joint(const Joint &joint);

inline JointType spec_joint_type(int type_byte) {
    switch (type_byte) {
    case 0:
        return JointType::Spring6Dof;
    case 1:
        return JointType::Dof6;
    case 2:
        return JointType::P2P;
    case 3:
        return JointType::ConeTwist;
    case 4:
        return JointType::Slider;
    case 5:
        return JointType::Hinge;
    default:
        return JointType::Unknown;
    }
}

}

struct BulletPhysicsStepper::Impl {
    std::unique_ptr<btDefaultCollisionConfiguration> config;
    std::unique_ptr<btCollisionDispatcher> dispatcher;
    std::unique_ptr<btBroadphaseInterface> broadphase;
    std::unique_ptr<btSequentialImpulseConstraintSolver> solver;
    std::unique_ptr<btDiscreteDynamicsWorld> world;

    std::vector<std::unique_ptr<btCollisionShape>> shapes;
    std::vector<std::unique_ptr<bullet_stepper_detail::BoneDrivenMotionState>> kinematic_states;
    std::vector<std::unique_ptr<btDefaultMotionState>> dynamic_states;
    std::vector<std::unique_ptr<btRigidBody>> bodies;
    std::vector<std::unique_ptr<btTypedConstraint>> constraints;
    std::vector<std::unique_ptr<bullet_stepper_detail::BodyBinding>> bindings;

    std::unique_ptr<btStaticPlaneShape> ground_shape;
    std::unique_ptr<btDefaultMotionState> ground_state;
    std::unique_ptr<btRigidBody> ground_body;
    std::unique_ptr<bullet_stepper_detail::GroundFilterCallback> ground_filter;

    std::vector<btTransform> instance_world;
    std::vector<btTransform> instance_world_inverse;

    std::vector<std::vector<btTransform>> bone_pose;
    std::vector<std::vector<char>> driven_position;
    std::vector<std::vector<char>> driven_rotation;

    // What this world drives, one row per model: the bones that carry at least one of its rigid bodies (sorted, no
    // duplicates), whether the model holds a body at all (a model whose bodies name no bone has no host bone but is
    // not a skipped model), and the two halves of the binding list -- the ones that are placed and the ones that
    // write back.
    std::vector<std::vector<BoneIndex>> host_bones;
    std::vector<char> model_holds_bodies;
    std::vector<const bullet_stepper_detail::BodyBinding *> kinematic_bindings;
    std::vector<const bullet_stepper_detail::BodyBinding *> writeback_bindings;
    // The scene the world was built on: the pose of a bone it does not drive lives in that scene's channel, not here.
    const Scene *built_on = nullptr;

    std::vector<std::vector<btTransform>> rest_pose;
    std::vector<std::vector<btTransform>> blend_target;

    // What a named box snapshot is made of. The poses are everything every body's world transform was at the moment
    // the point was reached (cheap, and it cannot be recovered later: the world moves on). The joint geometry behind
    // them depends on the scene's assets and on nothing this world moves, so it is computed by the first snapshot
    // that needs it and reused by every later one -- including the snapshots of a world rebuilt on the same assets.
    JointBoxBodies preroll_end_poses;
    JointBoxBodies start_frame_poses;
    bool preroll_end_reached = false;
    bool start_frame_reached = false;
    JointBoxSnapshot preroll_end_boxes;
    JointBoxSnapshot start_frame_boxes;
    bool preroll_end_boxes_built = false;
    bool start_frame_boxes_built = false;
    std::uint64_t joint_assets = 0;
    JointBoxStatic joint_geometry;
    bool joint_geometry_holds = false;
    long long joint_geometry_builds = 0;
    long long joint_geometry_reuses = 0;

    FrameIndex seed_frame = 0;
    bool want_start_snapshot = false;

    int substeps = 2;
    long long steps = 0;

    // What this world has built or walked so far: how many times it was built at all, the rows of the two report
    // families that are assembled when somebody asks for the report, the bone rows of the models it holds bodies for,
    // the models it holds none for, and what the pre-roll and the box snapshots cost.
    long long world_builds = 0;
    long long body_report_builds = 0;
    long long joint_report_builds = 0;
    long long bones_touched = 0;
    long long models_skipped = 0;
    long long preroll_bone_reads = 0;
    long long box_snapshots = 0;
    //   Whether this world still owes the row families of the run report: nobody has asked for them since the world
    //   was built, and a world that is built again owes them again.
    bool body_rows_dirty = true;
    bool joint_rows_dirty = true;

    // The world's own memory of where it has been: one snapshot every interval frames, the newest kept, the oldest
    // dropped. A world that is thrown away takes its snapshots with it (reset_world).
    std::deque<PhysicsWorldSnapshot> snapshots;
    bool snapshots_on = true;
    int snapshot_interval = 0;
    std::size_t snapshot_capacity = 0;
    long long snapshot_captures = 0;
    long long snapshot_restores = 0;
    FrameIndex last_restored_frame = -1;
    PhysicsSnapshotBytes snapshot_bytes_last;
    long long snapshot_bytes_retained = 0;
    double snapshot_capture_ms_last = 0.0;
    double snapshot_capture_ms_total = 0.0;
    double snapshot_restore_ms_last = 0.0;
    double snapshot_restore_ms_total = 0.0;
    void keep_snapshot(PhysicsWorldSnapshot &&snapshot);
    FrameIndex snapshot_before(FrameIndex target) const;

    bool built = false;
    bool advanced_this_frame = false;
    long long steps_at_begin_frame = 0;
    std::uint64_t built_digest = 0;
    FrameIndex last_frame = 0;
    bool has_last_frame = false;
    std::vector<std::string> warnings;
    std::set<std::string> warned;

    // 析构顺序：先 bodies/constraints 再 world，反序会让世界握着已释放的指针（实测）。

    void reset_world() {
        world.reset();
        ground_body.reset();
        ground_state.reset();
        ground_shape.reset();
        ground_filter.reset();
        constraints.clear();
        bodies.clear();
        dynamic_states.clear();
        kinematic_states.clear();
        shapes.clear();
        bindings.clear();
        solver.reset();
        broadphase.reset();
        dispatcher.reset();
        config.reset();
        instance_world.clear();
        instance_world_inverse.clear();
        bone_pose.clear();
        driven_position.clear();
        driven_rotation.clear();
        host_bones.clear();
        model_holds_bodies.clear();
        kinematic_bindings.clear();
        writeback_bindings.clear();
        built_on = nullptr;
        rest_pose.clear();
        blend_target.clear();
        preroll_end_poses.clear();
        start_frame_poses.clear();
        preroll_end_reached = false;
        start_frame_reached = false;
        preroll_end_boxes = JointBoxSnapshot{};
        start_frame_boxes = JointBoxSnapshot{};
        preroll_end_boxes_built = false;
        start_frame_boxes_built = false;
        snapshots.clear();
        built = false;
    }

    ~Impl() { reset_world(); }

    void warn_once(const std::string &key, const std::string &message) {
        if (warned.insert(key).second) {
            warnings.push_back(log_line(LogLevel::Warn, message));
        }
    }

    void build(Scene &scene, const PhysicsProfile &profile, PhysicsRunReport &report);
    void build_ground(PhysicsRunReport &report);
    void build_the_host_index();
    bool the_edit_reaches_the_world(const Scene &scene, const PhysicsEditTouch &touch, FrameIndex world_frame) const;
    bool the_channel_poses_the_model(const Scene &scene, std::size_t model) const;
    bool is_a_host_bone(std::size_t model, std::size_t bone) const;
    btTransform pose_a_refresh_would_write(const Scene &scene, std::size_t model, std::size_t bone, bool posed) const;
    void seed_bone_poses(Scene &scene);
    void refresh_bone_poses(Scene &scene);
    void walk_bone_poses(Scene &scene, bool the_whole_storage);
    void place_kinematic_bodies();
    void capture_blend_target(Scene &scene);
    void apply_blend_pose(double progress);
    void run_preroll(Scene &scene, const PhysicsProfile &profile, PhysicsRunReport &report);
    void preroll(Scene &scene, const PhysicsProfile &profile, PhysicsRunReport &report);
    void capture_box_poses(const Scene &scene, JointBoxBodies &out) const;
    void reach_the_preroll_end(Scene &scene);
    void reach_the_start_frame(Scene &scene);
    const JointBoxStatic &the_joint_geometry();
    const JointBoxSnapshot &built_boxes(PhysicsBoxPoint point);
    PhysicsFeasibilitySnapshot feasibility(PhysicsBoxPoint point);
    void build_body(Scene &scene, const PhysicsProfile &profile, std::size_t model_index, int rigid_body_index);
    void build_joint(Scene &scene, const PhysicsProfile &profile, std::size_t model_index, int joint_index);
    void build_body_rows(PhysicsRunReport &report);
    void build_joint_rows(PhysicsRunReport &report);
    btRigidBody *find_body(std::size_t model_index, int rigid_body_index) const;

    std::uint64_t current_world_digest(const Scene &scene, const PhysicsProfile &profile) const;

    const btTransform &instance_of(std::size_t model) const {
        static const btTransform identity = btTransform::getIdentity();
        return model < instance_world.size() ? instance_world[model] : identity;
    }
    const btTransform &instance_inverse_of(std::size_t model) const {
        static const btTransform identity = btTransform::getIdentity();
        return model < instance_world_inverse.size() ? instance_world_inverse[model] : identity;
    }
};

}
