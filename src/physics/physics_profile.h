// 不吃 Bullet 2.76 的引擎默认值。
// 注意 profile **不**包含每个刚体自己的阻尼/摩擦/弹性：那是资产作者写在 PMX 里的值，
// profile 不能替作者决定；越界值由 btRigidBody::setDamping 夹取，并在报告里各带一条警告。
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
    // （Bullet 默认 false）。会改变结果，所以也必须显式写进 profile。
    bool disable_collisions_between_linked_bodies = true;
};

// 预滚：世界在可见范围之前先沉下来。两段长度都以**物理步**计（不是帧），0 + 0 表示关闭。
// 它不是 Bullet 的参数，而是**世界初始化**的过程，所以与求解器设置分开成一节。
// 默认两段都开着：混合段只是把世界送到起始姿态，真正让动态侧停下来的是保持段，而它在真资产的长动作上
// 需要几百步（保持 20 步仍留下 9 个越界样本、保持 200 步为 0）—— 默认值因此不能取「各一段意思一下」。
struct PhysicsPrerollSettings {
    int blend_steps = 20;   // 从建模静置态缓动到动作在起始帧的姿态（两端速度为零）
    int hold_steps = 200;   // 控制骨完全不动，等动态侧收敛
};

extern const char* const kPhysicsProfileSchema;

struct PhysicsProfile {
    // ---- 身份（具名 profile 必须齐全：缺一个就报错，不许静默吃默认值）----
    std::string schema;
    std::string name;
    std::string version;
    std::string notes;      // 必须写明「附加阻尼与子步数 N 不可复合」

    float frame_rate = 30.0f;
    int substeps = 2;                          // 本 profile 默认的子步数
    std::vector<int> allowed_substeps{1, 2, 4}; // --substeps 允许的取值

    Vec3 gravity{0.0f, -98.0f, 0.0f};

    PhysicsSolverSettings solver;
    float erp = 0.2f;      // m_erp（引擎默认 0.2）
    float erp2 = 0.1f;     // m_erp2（引擎默认 0.1；只有 split_impulse 打开时才用）

    PhysicsSleepingSettings sleeping;

    PhysicsAdditionalDampingSettings additional_damping;

    PhysicsJointSettings joints;

    PhysicsPrerollSettings preroll;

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

// 内置默认那份 profile 的**规范文本**：字段全列、顺序固定。它是"内置来源"的摘要载体 —— 内置没有
// 字节可 hash，而"数值等价"不等于"同一个来源"（profiles/stable.json 的字节摘要与它不是同一个数）。
std::string builtin_profile_canonical_text(const PhysicsProfile& profile);

// 文档化的"用内置等价物"拼写：名字查不到时**只有**这几个允许退回内置默认。名单只有这一份
// （命令行解析与所有入口共用）—— 名单分两处就会漂，而"打错的名字"必须一律点名拒绝。
bool is_documented_builtin_profile_name(const std::string& name_or_path);

struct PhysicsProfileLoad {
    PhysicsProfile profile;
    std::vector<std::string> log;      // 已带 [INFO]/[WARN]/[FAIL] 前缀的日志行
    std::vector<std::string> errors;   // 非空 = 不能用这份 profile（调用方自己决定退出码）
    bool ok() const { return errors.empty(); }
};

// 值里带路径分隔符或 .json 后缀时按**路径**处理：文件不存在就是错误（不许静默退回内置默认，
// 那会让「路径打错」看起来像「跑成功了」）。名字才走 ②③④。
PhysicsProfileLoad resolve_physics_profile(const std::string& name_or_path);

PhysicsProfileLoad resolve_physics_profile_from(const std::string& name_or_path, const std::string& exe_dir,
                                                const std::string& env_profiles_dir);

PhysicsProfileLoad load_physics_profile_file(const std::string& path);

// 命令行覆写的解析："<blend_steps>,<hold_steps>"（两个整数，单位都是**物理步**，都必须 >= 0）。
// 成功返回 true；失败返回 false 并把整句理由写进 error（退出码由调用方决定）。
// 覆写只改这一次运行的**有效值**：它不改 profile 名、不写回文件，谁覆写了什么由调用方记账。
bool parse_preroll_override(const std::string& text, int& blend_steps, int& hold_steps, std::string& error);

std::string current_executable_dir();

}  // namespace mmdm
