// 物理 profile（票 05 拥有；放 src/physics 而不是 src/core/scene.h，避免与票 03 并行冲突）。
//
// 具名文件 `profiles/<name>.json`：步长、子步数、求解器迭代、ERP、睡眠阈值、附加阻尼全部从这里读，
// 不吃 Bullet 2.76 的引擎默认值（plan §10.1 的清单）。字段 → Bullet 成员的对应见 profiles/README.md。
//
// 注意 profile **不**包含每个刚体自己的阻尼/摩擦/弹性：那是资产作者写在 PMX 里的值，
// profile 不能替作者决定；越界值由 btRigidBody::setDamping 夹取并发警告（见 physics_stepper_impl.h）。
#pragma once

#include "core/scene.h"

#include <string>
#include <vector>

namespace mmdm {

struct PhysicsSolverSettings {
    int iterations = 10;                              // btContactSolverInfo::m_numIterations（引擎默认 10）
    bool split_impulse = true;                        // m_splitImpulse（引擎默认 false）
    float split_impulse_penetration_threshold = -0.02f;  // m_splitImpulsePenetrationThreshold（默认 -0.02）
};

struct PhysicsSleepingSettings {
    float linear_threshold = 0.01f;                   // btRigidBody::m_linearSleepingThreshold（引擎默认 0.8）
    float angular_threshold_deg = 0.1f;               // m_angularSleepingThreshold，弧度（profile 里写度）
    bool disable_deactivation = true;                 // setActivationState(DISABLE_DEACTIVATION)
};

struct PhysicsAdditionalDampingSettings {
    bool enabled = true;                              // m_additionalDamping（**引擎默认 false**）
    float factor = 0.005f;                            // m_additionalDampingFactor（引擎默认 0.005）
    float linear_threshold_sqr = 0.01f;               // m_additionalLinearDampingThresholdSqr（默认 0.01）
    float angular_threshold_sqr = 0.01f;              // m_additionalAngularDampingThresholdSqr（默认 0.01）
};

struct PhysicsJointSettings {
    // 由关节连起来的两个刚体要不要互相碰撞：addConstraint(c, disableCollisionsBetweenLinkedBodies)
    // （Bullet 默认 false）。会改变结果，所以也必须显式写进 profile。
    bool disable_collisions_between_linked_bodies = true;
};

// schema 标识（具名 profile 必须声明它，值不匹配就报错）
extern const char* const kPhysicsProfileSchema;

struct PhysicsProfile {
    // ---- 身份（具名 profile 必须齐全：缺一个就报错，不许静默吃默认值）----
    std::string schema;
    std::string name;
    std::string version;
    std::string notes;      // 必须写明「附加阻尼与子步数 N 不可复合」

    // ---- 时间与离散步长 ----
    float frame_rate = 30.0f;
    int substeps = 2;                          // 本 profile 默认的子步数
    std::vector<int> allowed_substeps{1, 2, 4}; // --substeps 允许的取值

    // ---- 世界 ----
    Vec3 gravity{0.0f, -98.0f, 0.0f};

    // ---- 求解器 ----
    PhysicsSolverSettings solver;
    float erp = 0.2f;      // m_erp（引擎默认 0.2）
    float erp2 = 0.1f;     // m_erp2（引擎默认 0.1；只有 split_impulse 打开时才用）

    // ---- 睡眠 / 反激活 ----
    PhysicsSleepingSettings sleeping;

    // ---- 附加阻尼（引擎默认关闭）----
    PhysicsAdditionalDampingSettings additional_damping;

    // ---- 关节 ----
    PhysicsJointSettings joints;

    // ---- 来源（诊断与报告用）----
    enum class Origin { BuiltinDefault, FilePath, EnvProfilesDir, ExeRelativeProfilesDir };
    Origin origin = Origin::BuiltinDefault;
    std::string source_path;    // origin != BuiltinDefault 时是读入的绝对/相对路径

    const char* origin_name() const;
    bool is_named_file() const { return origin != Origin::BuiltinDefault; }

    bool allows_substeps(int substeps_value) const;
    std::string allowed_substeps_text() const;   // "[1, 2, 4]"
    // 恰好 1/(frame_rate * N) 秒（时间永远由「整数帧 + 子步号」算出来，绝不做浮点累加）
    double step_seconds(int substeps_value) const;
};

// 内置默认：数值与 profiles/stable.json 相同，编译进二进制。只在 ④ 兜底与自检里用。
const PhysicsProfile& builtin_physics_profile();

struct PhysicsProfileLoad {
    PhysicsProfile profile;
    std::vector<std::string> log;      // 已带 [INFO]/[WARN]/[FAIL] 前缀的日志行
    std::vector<std::string> errors;   // 非空 = 不能用这份 profile（调用方自己决定退出码）
    bool ok() const { return errors.empty(); }
};

// --profile 的定位顺序（冻结契约，测试在别的目录下也要能找到）：
//   ① 值本身是一个存在的文件路径 → 用它
//   ② $MMDM_PROFILES_DIR/<name>.json
//   ③ <mmdm.exe 所在目录>/../profiles/<name>.json
//   ④ 内置默认（并 [WARN] 说明「用了内置默认，不是具名 profile」）
// 值里带路径分隔符或 .json 后缀时按**路径**处理：文件不存在就是错误（不许静默退回内置默认，
// 那会让「路径打错」看起来像「跑成功了」）。名字才走 ②③④。
PhysicsProfileLoad resolve_physics_profile(const std::string& name_or_path);

// 同上，但显式给 exe 目录与 $MMDM_PROFILES_DIR（自检/测试用；正常路径传 current_executable_dir() 与 getenv）。
PhysicsProfileLoad resolve_physics_profile_from(const std::string& name_or_path, const std::string& exe_dir,
                                                const std::string& env_profiles_dir);

// 只读一个 profile 文件（路径必须存在）。严格校验：schema 不认识、字段缺失、类型不对都进 errors。
PhysicsProfileLoad load_physics_profile_file(const std::string& path);

// 当前进程可执行文件所在目录（拿不到返回空串；失败不是致命错误，会影响 ③）。
std::string current_executable_dir();

}  // namespace mmdm
