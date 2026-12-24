module;

#include <cmath>
#include <compare>
#include <cstdarg>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <iterator>
#include <memory>
#include <set>
#include <string>
#include <vector>

#include <btBulletDynamicsCommon.h>

// SAL is MSVC only; elsewhere the same printf check comes from the compiler's own format attribute.
#if defined(_MSC_VER)
#include <sal.h>
#define MMDM_PRINTF_FORMAT _Printf_format_string_
#define MMDM_PRINTF_FORMAT_CHECK
#elif defined(__GNUC__)
#define MMDM_PRINTF_FORMAT
#define MMDM_PRINTF_FORMAT_CHECK __attribute__((format(printf, 1, 2)))
#else
#define MMDM_PRINTF_FORMAT
#define MMDM_PRINTF_FORMAT_CHECK
#endif

export module mmdm.physics_bullet;

import mmdm.model;
import mmdm.physics;
import mmdm.pose;
import mmdm.text;
import mmdm.types;

export namespace mmdm {

// 重建世界的判据必须是世界输入，不是帧号：帧号只说「从头跑到哪一帧」。

constexpr std::uint64_t kPhysicsDigestSeed = 14695981039346656037ULL;

inline std::uint64_t digest_mix_bytes(std::uint64_t hash, const void *bytes, std::size_t size) {
    const unsigned char *data = static_cast<const unsigned char *>(bytes);
    for (std::size_t i = 0; i < size; ++i) {
        hash ^= static_cast<std::uint64_t>(data[i]);
        hash *= 1099511628211ULL;
    }
    return hash;
}

inline std::uint64_t digest_mix_u64(std::uint64_t hash, std::uint64_t value) {
    return digest_mix_bytes(hash, &value, sizeof(value));
}

inline std::uint64_t digest_mix_text(std::uint64_t hash, const std::string &text) {
    const std::uint64_t size = static_cast<std::uint64_t>(text.size());
    return digest_mix_bytes(digest_mix_u64(hash, size), text.data(), text.size());
}

inline std::uint64_t digest_mix_double(std::uint64_t hash, double value) {
    return digest_mix_bytes(hash, &value, sizeof(value));
}

inline std::uint64_t digest_mix_float(std::uint64_t hash, float value) {
    return digest_mix_bytes(hash, &value, sizeof(value));
}

inline std::uint64_t digest_mix_vec3(std::uint64_t hash, const Vec3 &value) {
    return digest_mix_float(digest_mix_float(digest_mix_float(hash, value.x), value.y), value.z);
}

inline std::uint64_t digest_mix_vec4(std::uint64_t hash, const Vec4 &value) {
    return digest_mix_float(digest_mix_float(digest_mix_float(digest_mix_float(hash, value.x), value.y), value.z),
                            value.w);
}

inline std::uint64_t physics_instance_identity_digest(const std::vector<PhysicsModelSource> &models) {
    std::uint64_t hash = kPhysicsDigestSeed;
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(models.size()));
    for (const PhysicsModelSource &model : models) {
        hash = digest_mix_text(hash, model.asset->name);
        hash = digest_mix_u64(hash, static_cast<std::uint64_t>(model.asset->skeleton.bones.size()));
        hash = digest_mix_u64(hash, static_cast<std::uint64_t>(model.asset->rigid_bodies.size()));
        hash = digest_mix_u64(hash, static_cast<std::uint64_t>(model.asset->joints.size()));
    }
    return hash;
}

struct ResolvedPhysicsInputs {
    bool physics = false;
    int substeps = 1;
    double frame_rate = 0.0;
    double step_seconds = 0.0;
    Vec3 gravity;
    std::string gravity_source;
    std::uint64_t inputs_digest = 0;
};

//   The digest of one world's inputs: the profile's own numbers and the pre-roll the world is actually seeded with,
//   which is the profile's segment unless the edit data rewrote it.
inline std::uint64_t physics_inputs_digest_of(const PhysicsProfile &profile, const PhysicsPrerollSettings &preroll,
                                              const ResolvedPhysicsInputs &inputs) {
    std::uint64_t hash = kPhysicsDigestSeed;
    hash = digest_mix_text(hash, "physics-inputs");
    hash = digest_mix_text(hash, profile.name);
    hash = digest_mix_text(hash, profile.origin_name());
    hash = digest_mix_text(hash, profile.source_path);
    hash = digest_mix_double(hash, inputs.frame_rate);
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(inputs.substeps));
    hash = digest_mix_double(hash, inputs.step_seconds);
    hash = digest_mix_vec3(hash, inputs.gravity);
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(profile.solver.iterations));
    hash = digest_mix_u64(hash, profile.solver.split_impulse ? 1u : 0u);
    hash = digest_mix_float(hash, profile.solver.split_impulse_penetration_threshold);
    hash = digest_mix_float(hash, profile.erp);
    hash = digest_mix_float(hash, profile.erp2);
    hash = digest_mix_float(hash, profile.sleeping.linear_threshold);
    hash = digest_mix_float(hash, profile.sleeping.angular_threshold_deg);
    hash = digest_mix_u64(hash, profile.sleeping.disable_deactivation ? 1u : 0u);
    hash = digest_mix_u64(hash, profile.additional_damping.enabled ? 1u : 0u);
    hash = digest_mix_float(hash, profile.additional_damping.factor);
    hash = digest_mix_float(hash, profile.additional_damping.linear_threshold_sqr);
    hash = digest_mix_float(hash, profile.additional_damping.angular_threshold_sqr);
    hash = digest_mix_u64(hash, profile.joints.disable_collisions_between_linked_bodies ? 1u : 0u);
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(preroll.seed));
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(preroll.blend_steps_in_effect()));
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(preroll.hold_steps));
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(preroll.curve.x1));
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(preroll.curve.y1));
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(preroll.curve.x2));
    return digest_mix_u64(hash, static_cast<std::uint64_t>(preroll.curve.y2));
}

inline std::uint64_t physics_world_digest(const ResolvedPhysicsInputs &inputs,
                                          const std::vector<PhysicsModelSource> &models) {
    return digest_mix_u64(inputs.inputs_digest, physics_instance_identity_digest(models));
}

//   The gravity is not a setting of the profile: it is the edit data's own cell, and every caller hands over the
//   one value its run stands on.
inline ResolvedPhysicsInputs resolve_physics_inputs(const PhysicsProfile &profile,
                                                    const PhysicsPrerollSettings &preroll, int substeps,
                                                    const Vec3 &gravity, const char *gravity_source = "project") {
    ResolvedPhysicsInputs inputs;
    inputs.physics = true;
    inputs.substeps = substeps > 0 ? substeps : 1;
    inputs.frame_rate = static_cast<double>(profile.frame_rate);
    inputs.step_seconds = profile.step_seconds(inputs.substeps);
    inputs.gravity = gravity;
    inputs.gravity_source = gravity_source;
    inputs.inputs_digest = physics_inputs_digest_of(profile, preroll, inputs);
    return inputs;
}

// One joint's rest frame seen from each of its two rigid bodies' rest frames: the half of a box snapshot that no
// world state moves.
struct JointBoxFrame {
    double rotation[9] = {1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0};
    double translation[3] = {0.0, 0.0, 0.0};
};

struct JointBoxStaticJoint {
    std::size_t model = 0;
    std::size_t body_a = 0;
    std::size_t body_b = 0;
    bool translation = false;
    bool angular = false;
    Vec3 linear_lower;
    Vec3 linear_upper;
    Vec3 angular_lower;
    Vec3 angular_upper;
    std::string name;
    JointBoxFrame frame_a;
    JointBoxFrame frame_b;
};

struct JointBoxStatic {
    std::vector<JointBoxStaticJoint> joints;
};

std::uint64_t joint_box_assets_digest(const std::vector<PhysicsModelSource> &models);

JointBoxStatic joint_box_static_geometry(const std::vector<PhysicsModelSource> &models);

JointBoxSnapshot joint_box_snapshot(const JointBoxStatic &geometry, const JointBoxBodies &bodies);

void mmd_rotation_matrix(const Vec3 &euler_rad, double out[9]);

//   Reading a profile file. The file may also declare a gravity: that is not a setting of the profile but a value
//   the file imports into the edit data's own gravity cell, so it travels beside the profile, not inside it.
struct PhysicsProfileLoad {
    PhysicsProfile profile;
    bool declares_gravity = false;
    Vec3 gravity;
    std::vector<std::string> errors;
    bool ok() const { return errors.empty(); }
};

PhysicsProfileLoad resolve_physics_profile(const std::string &name_or_path);

PhysicsProfileLoad resolve_physics_profile_from(const std::string &name_or_path, const std::string &exe_dir,
                                                const std::string &env_profiles_dir);

PhysicsProfileLoad load_physics_profile_file(const std::string &path);

std::string current_executable_dir();

//   How far one frame of the world steps and how long each step is. Both are read off the profile here and nowhere
//   else, so the export preview and the bake cannot walk a frame by two rules.
struct FrameStep {
    int substeps = 1;
    double step_seconds = 0.0;
};

inline int substeps_in_hand(int substeps) { return substeps > 0 ? substeps : 1; }

inline FrameStep step_of_profile(const PhysicsProfile &profile, int substeps) {
    FrameStep step;
    step.substeps = substeps_in_hand(substeps);
    step.step_seconds = profile.step_seconds(step.substeps);
    return step;
}

//   One walk of the world: the frames it runs and the slice of them the caller keeps, plus the two moments a caller
//   takes part in - the pose the world is about to place its bodies on, and the frame it has just left. Every walked
//   frame is counted and handed to the second; only the frames at or after keep_from are kept, and a frame before it is
//   walked for the world it carries and never for its own value. That slice is the whole of what a write window is.
struct FrameWalk {
    FrameIndex first = 0;
    FrameIndex last = 0;
    FrameIndex keep_from = 0;
    FrameStep step;
    std::function<void(FrameIndex)> pose_of_frame;
    std::function<void(FrameIndex, FrameStep)> frame_is_walked;
    std::function<void(FrameIndex)> keep_frame;
};

struct FrameWalkResult {
    long long frames = 0;
    long long steps = 0;
};

inline FrameWalkResult walk_frames(PhysicsStepper &stepper, const std::vector<PhysicsModelSource> &models,
                                   PoseSet &poses, const FrameWalk &walk) {
    FrameWalkResult result;
    stepper.set_substeps(walk.step.substeps);
    for (long long index = walk.first; index <= static_cast<long long>(walk.last); ++index) {
        const FrameIndex frame = static_cast<FrameIndex>(index);
        if (walk.pose_of_frame)
            walk.pose_of_frame(frame);
        stepper.begin_frame(models, poses, frame);
        for (int substep = 0; substep < walk.step.substeps; ++substep) {
            PhysicsStepContext context;
            context.frame = frame;
            context.substep_index = substep;
            context.substep_count = walk.step.substeps;
            context.step_seconds = walk.step.step_seconds;
            stepper.substep(models, poses, context);
        }
        stepper.end_frame(models, poses, frame);
        ++result.frames;
        result.steps += walk.step.substeps;
        if (walk.frame_is_walked)
            walk.frame_is_walked(frame, walk.step);
        if (frame >= walk.keep_from && walk.keep_frame)
            walk.keep_frame(frame);
    }
    return result;
}

//   The bone that carries a model's whole stance: the one the standard skeleton names, the root when the skeleton has
//   no such name (the bone without a parent and with the lowest index), and none at all for a skeleton without bones.
BoneIndex master_bone_of(const Skeleton &skeleton);

//   The name of that bone, or the empty string for a skeleton that has none.
std::string master_bone_name_of(const Skeleton &skeleton);

std::unique_ptr<PhysicsStepper> make_bullet_physics_stepper(const PhysicsProfile &profile, Vec3 gravity);

}

namespace mmdm {

//   What a world build warns about, one kind per distinct thing said. A kind is an identity and never a text: one
//   warning is a kind plus the model and the body or joint it is about, and a sentence is written only when the
//   warning is handed over.
enum class WarningKind {
    WorldFirstBuild,
    WorldRewound,
    WorldInputsChanged,
    ContinueWithoutWorld,
    NoBeginFrame,
    BadSubstepRange,
    BadStepSeconds,
    BodyShapeSkipped,
    BoxDegenerate,
    HostBoneMissing,
    MassNotPositive,
    CollisionGroupOutOfRange,
    CollisionMaskEmpty,
    FrictionNotFinite,
    RestitutionNotFinite,
    LinearDampingNotFinite,
    AngularDampingNotFinite,
    LinearDampingClamped,
    AngularDampingClamped,
    WriteBackNotFinite,
    JointPairInvalid,
    JointBodySkipped,
    JointTypeMismatch,
    JointTypeFallback,
    JointMappingApproximate,
    kCount,
};

//   One warning's identity: the kind and what it is about, the model and that model's rigid body or joint. A note
//   about the world itself is about no model, so it is one warning per kind.
struct WarningKey {
    WarningKind kind = WarningKind::kCount;
    int model = -1;
    int index = -1;

    static WarningKey world(WarningKind kind) { return WarningKey{kind, -1, -1}; }
    static WarningKey body(WarningKind kind, std::size_t model, int rigid_body) {
        return WarningKey{kind, static_cast<int>(model), rigid_body};
    }
    static WarningKey joint(WarningKind kind, std::size_t model, int joint_index) {
        return WarningKey{kind, static_cast<int>(model), joint_index};
    }

    auto operator<=>(const WarningKey &) const = default;
};

inline btVector3 to_bt(const Vec3 &value) { return btVector3(value.x, value.y, value.z); }

inline btMatrix3x3 rotation_matrix_mmd(const Vec3 &euler_rad) {
    const btMatrix3x3 rx(btQuaternion(btVector3(1.0f, 0.0f, 0.0f), euler_rad.x));
    const btMatrix3x3 ry(btQuaternion(btVector3(0.0f, 1.0f, 0.0f), euler_rad.y));
    const btMatrix3x3 rz(btQuaternion(btVector3(0.0f, 0.0f, 1.0f), euler_rad.z));
    return ry * rx * rz;
}

inline btTransform mmd_transform(const Vec3 &origin, const Vec3 &euler_rad) {
    btTransform transform;
    transform.setBasis(rotation_matrix_mmd(euler_rad));
    transform.setOrigin(to_bt(origin));
    return transform;
}

inline btTransform translation_transform(const Vec3 &origin) {
    btTransform transform;
    transform.setIdentity();
    transform.setOrigin(to_bt(origin));
    return transform;
}

MMDM_PRINTF_FORMAT_CHECK inline std::string format_text(MMDM_PRINTF_FORMAT const char *format, ...) {
    std::vector<char> buffer(256);
    for (;;) {
        va_list args;
        va_start(args, format);
        const int written = std::vsnprintf(buffer.data(), buffer.size(), format, args);
        va_end(args);
        if (written < 0)
            return std::string();
        if (static_cast<std::size_t>(written) < buffer.size()) {
            return std::string(buffer.data(), static_cast<std::size_t>(written));
        }
        buffer.resize(static_cast<std::size_t>(written) + 1);
    }
}

class BulletPhysicsStepper final : public PhysicsStepper {
  public:
    BulletPhysicsStepper(const PhysicsProfile &profile, Vec3 gravity);
    ~BulletPhysicsStepper() override;

    void build_world(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                     FrameIndex seed_frame) override;
    void request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote &note) override;
    void reset_world() override;
    void preroll(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) override;
    void begin_frame(const std::vector<PhysicsModelSource> &models, const PoseSet &poses, FrameIndex frame) override;
    void substep(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                 const PhysicsStepContext &context) override;
    void end_frame(const std::vector<PhysicsModelSource> &models, PoseSet &poses, FrameIndex frame) override;
    void continue_substeps(const std::vector<PhysicsModelSource> &models, PoseSet &poses, int count,
                           double step_seconds) override;
    void place_anchors(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) override;
    const PhysicsRunReport &report(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) const override;
    PhysicsWorldReadings readings() const override;
    PhysicsReportBuilds report_builds() const override;
    PhysicsFeasibilitySnapshot feasibility(const std::vector<PhysicsModelSource> &models,
                                           PhysicsBoxPoint point) const override;

    void set_substeps(int substeps) override;
    void set_seed_preroll(const PhysicsPrerollSettings &preroll) override;
    PhysicsSettlingReport settling() const override;

    int substeps() const;
    long long steps() const override;
    double step_seconds() const { return step_seconds_; }

    bool last_frame_advanced() const override;

    void current_body_samples(std::vector<PhysicsBodySample> &out) const override;
    PhysicsContactStats contacts() const override;

    std::shared_ptr<const WorldState> world_state() const override;
    void resume_world(std::shared_ptr<const WorldState> state) override;

  private:
    void perform_rebuild(const std::vector<PhysicsModelSource> &models, const PoseSet &poses, FrameIndex seed_frame,
                         const PhysicsWorldRebuildNote &note);
    void start_frame_transition(const std::vector<PhysicsModelSource> &models, const PoseSet &poses, FrameIndex frame);
    PhysicsProfile seeded_profile() const;
    void capture_bone_names(const std::vector<PhysicsModelSource> &models);
    void build_bone_report(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) const;
    struct Impl;
    std::unique_ptr<Impl> impl_;
    PhysicsProfile profile_;
    //   The gravity this world is built with: not a second copy of the edit data's cell, but the world input that
    //   cell resolved into when the world was (last) built.
    Vec3 gravity_;
    mutable PhysicsRunReport report_;
    double step_seconds_ = 0.0;
    //   The pre-roll this world is seeded with: the profile's segment until the read that walks it puts its own on.
    PhysicsPrerollSettings seed_preroll_;

    bool rebuild_pending_ = false;
    FrameIndex rebuild_seed_frame_ = -1;
    PhysicsWorldRebuildNote rebuild_note_;
    std::vector<std::vector<std::string>> bone_names_;
    mutable long long bone_report_builds_ = 0;
    mutable bool bone_report_dirty_ = true;
    mutable bool bone_state_at_frame_end_ = false;
};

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
PhysicsTransformSnapshot transform_snapshot(const btTransform &value);
btTransform to_transform(const PhysicsTransformSnapshot &value);

inline btTransform channel_bone_world(const PoseChannel &channel, std::size_t bone) {
    const BonePoseSample &sample = channel.bones[bone];
    btTransform pose;
    pose.setOrigin(to_bt(sample.position));
    pose.setRotation(quaternion_from_vec4(sample.rotation));
    return pose;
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

JointRowShape row_of_a_joint(const Joint &joint);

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
    // The pools outlive one scratch world; every world owns a fresh configuration and solvers of its own.
    std::unique_ptr<btDefaultCollisionConfiguration> pool_storage;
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

    std::vector<std::vector<btTransform>> rest_pose;
    std::vector<std::vector<btTransform>> blend_target;

    bool preroll_end_recorded = false;
    JointBoxSnapshot preroll_end_boxes;
    bool start_frame_recorded = false;
    JointBoxSnapshot start_frame_boxes;
    std::uint64_t joint_assets = 0;
    JointBoxStatic joint_geometry_cache;
    bool joint_geometry_holds = false;
    long long joint_geometry_builds = 0;
    long long joint_geometry_reuses = 0;

    FrameIndex seed_frame = 0;

    std::vector<bullet_stepper_detail::BodyRowSeed> initial_rows;
    std::shared_ptr<const WorldState> current_state;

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

    bool built = false;
    bool advanced_this_frame = false;
    long long steps_at_begin_frame = 0;
    std::uint64_t built_digest = 0;
    FrameIndex last_frame = 0;
    bool has_last_frame = false;
    std::vector<std::string> warnings;
    std::set<WarningKey> warned;

    // 析构顺序：先 bodies/constraints 再 world，反序会让世界握着已释放的指针（实测）。

    void reset_scratch() {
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
        bone_pose.clear();
        driven_position.clear();
        driven_rotation.clear();
        host_bones.clear();
        model_holds_bodies.clear();
        kinematic_bindings.clear();
        writeback_bindings.clear();
        rest_pose.clear();
        blend_target.clear();
        built = false;
    }

    void reset_world() {
        reset_scratch();
        current_state.reset();
        initial_rows.clear();
        preroll_end_recorded = false;
        preroll_end_boxes = JointBoxSnapshot{};
        start_frame_recorded = false;
        start_frame_boxes = JointBoxSnapshot{};
        has_last_frame = false;
        advanced_this_frame = false;
        steps_at_begin_frame = 0;
    }

    ~Impl() { reset_scratch(); }

    template <typename Say> void warn_once(const WarningKey &key, Say &&say) {
        if (!warned.insert(key).second)
            return;
        TextBuilder line;
        say(line);
        warnings.push_back(line.take());
    }

    void build(const std::vector<PhysicsModelSource> &models, const PoseSet &poses, const PhysicsProfile &profile,
               const Vec3 &gravity, PhysicsRunReport &report);
    void build_frame(const std::vector<PhysicsModelSource> &models, const PoseSet &poses, const PhysicsProfile &profile,
                     const Vec3 &gravity, const WorldState &base, PhysicsRunReport &report);
    void begin_transition(const std::vector<PhysicsModelSource> &models, const PoseSet &poses, FrameIndex frame,
                          PhysicsRunReport &report);
    void create_world(const PhysicsProfile &profile, const Vec3 &gravity, PhysicsRunReport &report);
    void init_bone_storage(const std::vector<PhysicsModelSource> &models);
    void build_ground(PhysicsRunReport &report);
    void build_host_index();
    bool channel_poses_model(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                             std::size_t model) const;
    bool is_a_host_bone(std::size_t model, std::size_t bone) const;
    btTransform pose_a_refresh_would_write(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                                           std::size_t model, std::size_t bone, bool posed) const;
    void seed_bone_poses(const std::vector<PhysicsModelSource> &models, const PoseSet &poses);
    void seed_by_preroll_start(const std::vector<PhysicsModelSource> &models, const PoseSet &poses, PrerollSeed start);
    void refresh_bone_poses(const std::vector<PhysicsModelSource> &models, const PoseSet &poses);
    void walk_bone_poses(const std::vector<PhysicsModelSource> &models, const PoseSet &poses, bool whole_storage);
    void place_kinematic_bodies();
    void place_anchors(const std::vector<PhysicsModelSource> &models, const PoseSet &poses);
    void capture_blend_target(const std::vector<PhysicsModelSource> &models, const PoseSet &poses);
    void apply_blend_pose(double progress);
    void run_preroll(const std::vector<PhysicsModelSource> &models, const PhysicsProfile &profile,
                     PhysicsRunReport &report);
    void preroll(const std::vector<PhysicsModelSource> &models, const PhysicsProfile &profile,
                 PhysicsRunReport &report);
    JointBoxSnapshot boxes_of_current_bodies(const std::vector<PhysicsModelSource> &models);
    void record_preroll_end(const std::vector<PhysicsModelSource> &models);
    void record_start_frame(const std::vector<PhysicsModelSource> &models);
    const JointBoxStatic &joint_geometry(const std::vector<PhysicsModelSource> &models);
    PhysicsFeasibilitySnapshot feasibility(const std::vector<PhysicsModelSource> &models, PhysicsBoxPoint point);
    void restore_metadata(const WorldState &state);
    std::shared_ptr<const WorldState> capture_state(const PhysicsSettlingReport &settling, FrameIndex frame,
                                                    long long steps_value, long long steps_at_begin) const;
    void capture_body_states(std::vector<PhysicsBodySnapshot> &out) const;
    void apply_body_state(bullet_stepper_detail::BodyBinding &binding, const PhysicsBodySnapshot &state);
    void build_body(const std::vector<PhysicsModelSource> &models, const PhysicsProfile &profile,
                    std::size_t model_index, int rigid_body_index);
    void build_joint(const std::vector<PhysicsModelSource> &models, const PhysicsProfile &profile,
                     std::size_t model_index, int joint_index);
    void build_body_rows(const std::vector<PhysicsModelSource> &models, PhysicsRunReport &report);
    void build_joint_rows(const std::vector<PhysicsModelSource> &models, PhysicsRunReport &report);
    void build_bone_report(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                           PhysicsRunReport &report) const;
    btRigidBody *find_body(std::size_t model_index, int rigid_body_index) const;

    std::uint64_t current_world_digest(const std::vector<PhysicsModelSource> &models, const PhysicsProfile &profile,
                                       const Vec3 &gravity) const;
};

}
