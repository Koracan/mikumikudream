#pragma once

#include "core/key_types.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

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
    PrerollSeed seed = PrerollSeed::RestPose;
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
