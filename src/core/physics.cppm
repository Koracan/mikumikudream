module;

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>
#include <array>
#include <memory>

export module mmdm.physics;

import mmdm.edit;
import mmdm.merkle;
import mmdm.model;
import mmdm.pose;
import mmdm.types;

export namespace mmdm {

struct PhysicsSolverSettings {
    int iterations = 10;
    bool split_impulse = true;
    float split_impulse_penetration_threshold = -0.02f;
};

struct PhysicsSleepingSettings {
    float linear_threshold = 0.01f;
    float angular_threshold_deg = 0.1f;
    bool disable_deactivation = true;
};

struct PhysicsAdditionalDampingSettings {
    bool enabled = true;
    float factor = 0.005f;
    float linear_threshold_sqr = 0.01f;
    float angular_threshold_sqr = 0.01f;
};

struct PhysicsJointSettings {
    bool disable_collisions_between_linked_bodies = true;
};

//   预滚曲线默认那一组：两端速度为零、缓入缓出。四个数只写在这里，其余都是它的读者。
inline constexpr InterpolationCurve kPrerollCurve = {53, 0, 74, 127};

//   预滚的起点：世界从哪一份姿态起跑。三个名字只写在这里，profile、读数与清单都是它的读者。
enum class PrerollSeed { RestPose, Stance, StartFramePose };

const char *preroll_seed_name(PrerollSeed seed);

//   起点那三个名字，按它们的序数排：profile 的加载器、布局表的闭集与算子的参数值都读这一份。
struct PrerollSeedNames {
    const char *const *names = nullptr;
    std::size_t count = 0;
};

PrerollSeedNames preroll_seed_names();

std::string preroll_seed_names_text(const char *separator = ", ");

bool preroll_seed_named(const std::string &name, PrerollSeed *out);

struct PhysicsPrerollSettings {
    PrerollSeed seed = PrerollSeed::Stance;
    int blend_steps = 20;
    int hold_steps = 200;
    InterpolationCurve curve = kPrerollCurve;

    //   起点=起始帧姿态时没有可扫的东西：混合步数按零读。生效值只在这里归一化，摘要是它的读者。
    int blend_steps_in_effect() const { return seed == PrerollSeed::StartFramePose ? 0 : blend_steps; }
    bool is_on() const { return blend_steps_in_effect() > 0 || hold_steps > 0; }
};

//   预滚那四格从哪来：profile 的预滚段，或者这份工程自己的那一格。
enum class PrerollSource { Profile, Document };

const char *preroll_source_name(PrerollSource source);

//   工程对那四格的整份覆写：overridden 为假时生效值出自 profile，settings 不参与。
struct PrerollOverride {
    bool overridden = false;
    PhysicsPrerollSettings settings;
};

//   生效的那一份：四格与它的来源。工程那一格优先，否则是 profile 的预滚段。
struct ResolvedPreroll {
    PhysicsPrerollSettings settings;
    PrerollSource source = PrerollSource::Profile;
};

struct PhysicsProfile {
    std::string name;

    float frame_rate = 30.0f;
    int substeps = 2;
    std::vector<int> allowed_substeps{1, 2, 4};

    PhysicsSolverSettings solver;
    float erp = 0.2f;
    float erp2 = 0.1f;

    PhysicsSleepingSettings sleeping;

    PhysicsAdditionalDampingSettings additional_damping;

    PhysicsJointSettings joints;

    PhysicsPrerollSettings preroll;

    enum class Origin { BuiltinDefault, FilePath, EnvProfilesDir, ExeRelativeProfilesDir };
    Origin origin = Origin::BuiltinDefault;
    std::string source_path;

    const char *origin_name() const;
    bool is_named_file() const { return origin != Origin::BuiltinDefault; }

    bool allows_substeps(int substeps_value) const;
    std::string allowed_substeps_text() const;
    double step_seconds(int substeps_value) const;
};

const PhysicsProfile &builtin_physics_profile();

std::string builtin_profile_canonical_text(const PhysicsProfile &profile);

bool is_documented_builtin_profile_name(const std::string &name_or_path);

}

export namespace mmdm {

struct PhysicsBodyReport {
    std::size_t model = 0;
    std::string model_name;
    int rigid_body_index = -1;
    std::string name;
    std::string mode;
    int mode_byte = -1;
    std::string shape;
    int bone = -1;
    float mass = 0.0f;
    int collision_group = 0;
    unsigned collision_mask = 0;
    float linear_damping_file = 0.0f, angular_damping_file = 0.0f;
    float linear_damping_effective = 0.0f, angular_damping_effective = 0.0f;
    float friction_file = 0.0f, friction_effective = 0.0f;
    float restitution_file = 0.0f, restitution_effective = 0.0f;
    bool damping_clamped = false;
    Vec3 initial_position;
    Vec4 initial_rotation;
    Vec3 initial_linear_velocity;
    Vec3 initial_angular_velocity;
    std::vector<std::string> extreme;
};

struct PhysicsJointReport {
    std::size_t model = 0;
    int joint_index = -1;
    std::string name;
    int type_byte = -1;
    std::string type;
    std::string mapping;
    bool approximate = false;
    std::string note;
};

struct PhysicsBonePose {
    std::size_t model = 0;
    int bone = -1;
    std::string name;
    Vec3 position;
    Vec4 rotation;
    bool physics_driven = false;
};

struct PhysicsBodySample {
    Vec3 position;
    Vec4 rotation;
    Vec3 linear_velocity;
    Vec3 angular_velocity;
    bool body_active = false;
};

struct PhysicsContactStats {
    int manifolds_same_model = 0;
    int manifolds_cross_model = 0;
    int contact_points_cross_model = 0;
};

struct PhysicsSettlingReport {
    int blend_steps = 0;
    int hold_steps = 0;
    long long steps = 0;
    int dynamic_bodies = 0;
    float max_linear_velocity = 0.0f;
    float max_angular_velocity = 0.0f;
    float max_step_displacement = 0.0f;
};

struct JointBoxBody {
    bool present = false;
    Vec3 position;
    Vec4 rotation;
};

using JointBoxBodies = std::vector<std::vector<JointBoxBody>>;

struct JointBoxFamily {
    int judged = 0;
    int violating = 0;
    double worst_excess = 0.0;
    std::string worst_joint;
    int worst_axis = -1;
};

struct JointBoxSnapshot {
    JointBoxFamily translation;
    JointBoxFamily angular;
};

// A named feasibility reading: the frame the point names, and the joint box families of the poses the world was
// holding when it got there. recorded is false until the run has reached that point.
struct PhysicsFeasibilitySnapshot {
    bool recorded = false;
    long long frame = 0;
    JointBoxSnapshot boxes;
};

struct ImplicitGroundReport {
    bool present = false;
    Vec3 normal;
    float offset = 0.0f;
    float friction = 0.0f;
    float restitution = 0.0f;
    bool filter_exempt = false;
    int collision_group = 0;
    int collision_mask = 0;
};

struct PhysicsRunReport {
    int substeps = 2;
    double step_seconds = 0.0;
    long long steps = 0;
    // The three families of rows. Each is built when somebody asks for the report and stays empty until then, so a
    // world that nobody reads a report from builds none of them; a world that is built again builds them again.
    std::vector<PhysicsBodyReport> bodies;
    std::vector<PhysicsJointReport> joints;
    std::vector<PhysicsBonePose> bones;
    // How many times the per-bone report was built by the end of the last frame: 0 means nobody asked for it.
    long long bone_report_builds = 0;
    std::vector<std::string> warnings;
    PhysicsSettlingReport settling;
    ImplicitGroundReport implicit_ground;

    bool world_rewound = false;
};

}

export namespace mmdm {

struct PhysicsTransformSnapshot {
    Vec3 position;
    std::array<float, 9> basis = {{1.0f, 0.0f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 1.0f}};
};

struct PhysicsBodySnapshot {
    PhysicsTransformSnapshot world;
    PhysicsTransformSnapshot interpolation;
    Vec3 linear_velocity;
    Vec3 angular_velocity;
    int activation_state = 1;
    float deactivation_time = 0.0f;
};

class WorldState {
  public:
    WorldState(std::vector<PhysicsBodySnapshot> bodies, FrameIndex frame, FrameIndex seed_frame, long long steps,
               long long steps_at_frame_begin, PhysicsSettlingReport settling, bool preroll_end_recorded,
               JointBoxSnapshot preroll_end_boxes, bool start_frame_recorded, JointBoxSnapshot start_frame_boxes);

    Identity identity() const { return identity_; }
    std::size_t bytes() const { return bytes_; }
    const std::vector<PhysicsBodySnapshot> &bodies() const { return bodies_; }
    FrameIndex frame() const { return frame_; }
    FrameIndex seed_frame() const { return seed_frame_; }
    long long steps() const { return steps_; }
    long long steps_at_frame_begin() const { return steps_at_frame_begin_; }
    const PhysicsSettlingReport &settling() const { return settling_; }
    bool preroll_end_recorded() const { return preroll_end_recorded_; }
    const JointBoxSnapshot &preroll_end_boxes() const { return preroll_end_boxes_; }
    bool start_frame_recorded() const { return start_frame_recorded_; }
    const JointBoxSnapshot &start_frame_boxes() const { return start_frame_boxes_; }

  private:
    std::vector<PhysicsBodySnapshot> bodies_;
    FrameIndex frame_ = -1;
    FrameIndex seed_frame_ = 0;
    long long steps_ = 0;
    long long steps_at_frame_begin_ = 0;
    PhysicsSettlingReport settling_;
    bool preroll_end_recorded_ = false;
    JointBoxSnapshot preroll_end_boxes_;
    bool start_frame_recorded_ = false;
    JointBoxSnapshot start_frame_boxes_;
    Identity identity_;
    std::size_t bytes_ = 0;
};

}

// 物理侧不许自己累加时间：绝不让 Bullet 走 maxSubSteps 那条路。

export namespace mmdm {

//   One model as a physics call reads it, aligned with the model index the world numbers its bindings by: the shared
//   asset its rigid bodies, joints and skeleton come from and the motion value an edit against it is judged by. A
//   caller builds this table per call out of what it owns; the stepper keeps none of it -- what it keeps is the world
//   those inputs built.
struct PhysicsModelSource {
    const ModelAsset *asset = nullptr;
    const MotionValue *motion = nullptr;
};

struct PhysicsStepContext {
    FrameIndex frame = 0;
    int substep_index = 0;
    int substep_count = 0;
    double step_seconds = 0.0;
};

inline const PhysicsRunReport &empty_physics_run_report() {
    static const PhysicsRunReport report;
    return report;
}

// The two points of a run a joint box snapshot is named after: the end of the pre-roll and the end of the first
// visible frame.
enum class PhysicsBoxPoint { PrerollEnd, StartFrame };

struct PhysicsWorldReadings {
    bool has_world = false;
    // How many times this stepper has built its world: a world that is rebuilt counts again, and this number is
    // answered without building anything.
    long long world_builds = 0;
    FrameIndex world_frame = -1;
    long long steps = 0;
    long long steps_at_frame_begin = 0;
    std::uint64_t built_inputs_digest = 0;
    int substeps = 0;
    double step_seconds = 0.0;
    bool advanced_this_frame = false;
    // The bones that carry at least one of this world's rigid bodies (a model it holds none for is not physics's
    // business, so neither its bones nor itself are counted here), and how many models it holds none for.
    long long bones_touched = 0;
    long long models_skipped = 0;
    // What this world has paid so far: the host bone rows its pre-roll interpolation has read (a model it holds no
    // body for has none), the box snapshots it has built, and -- behind those -- the joint geometry they are made of.
    // All three count the world's whole life, and the last two stay 0 while nobody asks for a named reading.
    long long preroll_bone_reads = 0;
    long long box_snapshots = 0;
    long long joint_geometry_builds = 0;
    long long joint_geometry_reuses = 0;
};

// How many times each family of the run report was built: one per row, and every family is built when somebody asks
// for the report -- never with the world. Asking for these numbers builds nothing.
struct PhysicsReportBuilds {
    long long bodies = 0;
    long long joints = 0;
    long long bones = 0;
};

struct PhysicsWorldRebuildNote {
    FrameIndex previous_frame = -1;
    std::uint64_t previous_inputs_digest = 0;
    std::uint64_t wanted_inputs_digest = 0;
    //   One of the inputs that digest names: the gravity the world is built with from here on.
    Vec3 wanted_gravity;
};

class PhysicsStepper {
  public:
    virtual ~PhysicsStepper() = default;

    virtual void build_world(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                             FrameIndex seed_frame) = 0;

    virtual void request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote &note) = 0;

    virtual void reset_world() = 0;

    virtual void preroll(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) = 0;

    virtual void begin_frame(const std::vector<PhysicsModelSource> &models, const PoseSet &poses, FrameIndex frame) = 0;

    virtual void substep(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                         const PhysicsStepContext &context) = 0;

    virtual void end_frame(const std::vector<PhysicsModelSource> &models, PoseSet &poses, FrameIndex frame) = 0;

    virtual void continue_substeps(const std::vector<PhysicsModelSource> &models, PoseSet &poses, int count,
                                   double step_seconds) = 0;

    //   世界读的是姿态通道：同一帧的姿态又算了一遍（拖动、数值输入）时，通道在帧号不变的情况下前进了一格，
    //   而这一拍要按它摆锚。摆的那一份逐位没动就一次也不摆。不读姿态的 stepper 什么也不做。
    virtual void place_anchors(const std::vector<PhysicsModelSource> &models, const PoseSet &poses) {
        (void)models;
        (void)poses;
    }

    //   The report is built out of the world and of the models and the pose channel it was built on: the world is
    //   asked for it after the frame that produced it, so those two arrive with the question instead of being kept.
    virtual const PhysicsRunReport &report(const std::vector<PhysicsModelSource> &models,
                                           const PoseSet &poses) const = 0;
    virtual PhysicsWorldReadings readings() const = 0;
    virtual PhysicsReportBuilds report_builds() const { return PhysicsReportBuilds{}; }

    //   The named feasibility reading of a point this run has reached: the poses the world was holding there, run
    //   through the joint geometry of the assets. Asking is what builds it, and asking twice builds once.
    virtual PhysicsFeasibilitySnapshot feasibility(const std::vector<PhysicsModelSource> &models,
                                                   PhysicsBoxPoint point) const {
        (void)models;
        (void)point;
        return PhysicsFeasibilitySnapshot{};
    }

    virtual void set_substeps(int substeps) { (void)substeps; }

    //   The pre-roll the world is seeded with, put on it whole by the read that walks it: which of the three starts it
    //   begins from, both lengths and the blend's curve are one value, so a world never runs a mix of two of them.
    virtual void set_seed_preroll(const PhysicsPrerollSettings &preroll) { (void)preroll; }

    //   What the pre-roll of the world in hand ran: its two lengths, the dynamic bodies it moved and the residuals it
    //   settled to. Reading it assembles nothing; a stepper that never ran one answers a zero report.
    virtual PhysicsSettlingReport settling() const { return PhysicsSettlingReport{}; }

    virtual long long steps() const { return 0; }
    virtual bool last_frame_advanced() const { return false; }
    virtual PhysicsContactStats contacts() const { return PhysicsContactStats{}; }
    virtual void current_body_samples(std::vector<PhysicsBodySample> &out) const { out.clear(); }

    virtual std::shared_ptr<const WorldState> world_state() const { return nullptr; }
    virtual void resume_world(std::shared_ptr<const WorldState> state) { (void)state; }
};

class NullPhysicsStepper final : public PhysicsStepper {
  public:
    void build_world(const std::vector<PhysicsModelSource> &, const PoseSet &, FrameIndex) override {}
    void request_rebuild(FrameIndex, const PhysicsWorldRebuildNote &) override {}
    void reset_world() override {}
    void preroll(const std::vector<PhysicsModelSource> &, const PoseSet &) override {}
    void set_substeps(int) override {}
    void begin_frame(const std::vector<PhysicsModelSource> &, const PoseSet &, FrameIndex) override {}
    void substep(const std::vector<PhysicsModelSource> &, const PoseSet &, const PhysicsStepContext &) override {}
    void end_frame(const std::vector<PhysicsModelSource> &, PoseSet &, FrameIndex) override {}
    void continue_substeps(const std::vector<PhysicsModelSource> &, PoseSet &, int, double) override {}
    const PhysicsRunReport &report(const std::vector<PhysicsModelSource> &, const PoseSet &) const override {
        return empty_physics_run_report();
    }
    PhysicsWorldReadings readings() const override { return PhysicsWorldReadings{}; }
};

}
