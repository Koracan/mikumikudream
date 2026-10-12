//      write_manifest(..., stamp=true)，它只多写一个 generated_at_utc，且**不参与**确定性比较。
//   2. **字段顺序固定**：确定性比较是逐位比较，所以 JSON 的字段顺序在代码里写死（见 manifest.cpp）。
//      不共享写入路径的任何假设（和写入器共享假设的校验器抓不到写入器的错）。
#pragma once

#include "physics/physics_profile.h"

#include <map>
#include <string>
#include <vector>

// 构建期由 src/report/CMakeLists.txt 把 ${PROJECT_NAME} / ${PROJECT_VERSION} 注入进来
#ifndef MMDM_TOOL_NAME
#define MMDM_TOOL_NAME "MikuMikuDream"
#endif

namespace mmdm {

inline constexpr const char* kManifestSchema = "mmdm.manifest/1";
inline constexpr const char* kManifestFileName = "manifest.json";
inline constexpr const char* kToolName = MMDM_TOOL_NAME;

struct ManifestEntry {
    std::string role;    // "model" / "motion" / "baked_motion" / "mesh_abc" / ...
    std::string path;    // 一律**正斜杠**（硬要求 6）
    std::string sha256;  // 小写十六进制 64 位
    long long bytes = 0;
};

struct ManifestOperator {
    std::string name;
    std::map<std::string, std::string> params;
};

struct ManifestTool {
    std::string name = kToolName;  // = 顶层 CMakeLists.txt 的 project() 名（MikuMikuDream）
    std::string version;                 // = project(... VERSION 0.1.0)，构建期注入（MMDM_VERSION）
    std::string build_kind;              // 构建时写死（MMDM_BUILD_KIND）
};

struct ManifestBullet {
    std::string version = "2.76";
    int bt_bullet_version = 276;
};

struct ManifestConventions {
    std::string coordinate_system = "mmd";
    std::string handedness = "left";
    std::string up_axis = "y";
    std::string unit = "mmd_unit_8cm";
    double fps = 30.0;
};

struct ManifestTimeline {
    double fps = 30.0;
    long long start = 0;
    long long end = 0;
    long long frames = 0;  // 必须等于 end - start + 1（写侧校验，见 manifest.cpp）
};

struct ManifestPhysics {
    std::string profile_name;
    long long profile_version = 0;
    std::string profile_sha256;  // 只有名字不够：profile 是文件，文件会变（硬要求 3）
    int substeps = 1;
    double gravity[3] = {0.0, -98.0, 0.0};
    // 不置位时 JSON 里**不出现**这个字段 —— 让一个不认识它的写入方（export_abc）写个 0，
    // 就是把"没记过"伪装成"起始帧是 0"。
    bool has_start_frame = false;
    long long start_frame = 0;
};

// 这一次模拟的**完整有效输入集**（值 + 来源）。它与 physics 块里那几个数不是重复：
// Profile 的摘要是**来源**的摘要、不是数值的摘要，所以「有效值是什么、它从哪来」只能在这里记全。
// recorded = false 表示这份 manifest **没记过**它（不是"记了 0"）—— 合成时两份都记了才逐项比较。
struct ManifestPhysicsInputs {
    bool recorded = false;
    std::string profile_name;
    long long profile_version = 0;
    std::string profile_sha256;
    std::string profile_origin;   // profile 是从哪一步找到的（PhysicsProfile::origin_name()）
    std::string profile_source;   // file / builtin
    int substeps = 1;
    std::string substeps_source;  // profile / override
    double gravity[3] = {0.0, -98.0, 0.0};
    std::string gravity_source;   // profile
    long long start_frame = 0;
    std::string start_frame_source;   // invocation
    int preroll_blend_steps = 0;
    int preroll_hold_steps = 0;
    std::string preroll_source;   // profile / override
};

// 预滚结束时的收敛残差：两个速度是那一刻动态刚体的最大值，位移是预滚期间任何一步里
// 动态刚体移动的最大距离。只报不判，也绝不自动延长预滚。
struct ManifestSettling {
    bool recorded = false;
    int blend_steps = 0;
    int hold_steps = 0;
    long long steps = 0;
    int dynamic_bodies = 0;
    double max_linear_velocity = 0.0;
    double max_angular_velocity = 0.0;
    double max_step_displacement = 0.0;
};

struct ManifestJointBoxFamily {
    int judged = 0;               // 量到的关节数
    int violating = 0;            // 越界的关节数（零容差）
    double worst_excess = 0.0;
    std::string worst_joint;
    int worst_axis = -1;          // 0/1/2 = x/y/z，-1 = 没有越界
};

struct ManifestJointBoxSnapshot {
    long long frame = 0;
    ManifestJointBoxFamily translation;   // 两体都跟随骨的关节
    ManifestJointBoxFamily angular;       // 含「物理演算＋骨位置对齐」的关节
};

// 起始姿态可行性的两个单帧快照（零容差、只报不判）：预滚结束帧与可见起始帧。
struct ManifestStartPoseFeasibility {
    bool recorded = false;
    ManifestJointBoxSnapshot preroll_end;
    ManifestJointBoxSnapshot start_frame;
};

struct Manifest {
    std::string schema = kManifestSchema;
    ManifestTool tool;
    ManifestBullet bullet;
    ManifestConventions conventions;
    ManifestTimeline timeline;
    ManifestPhysics physics;
    ManifestPhysicsInputs physics_inputs;
    ManifestSettling settling;
    ManifestStartPoseFeasibility feasibility;
    std::vector<ManifestEntry> inputs;
    std::vector<ManifestEntry> outputs;
    std::vector<ManifestOperator> operators;
    std::string generated_at_utc;
};


// 路径统一成正斜杠（Windows 的 '\\' -> '/'）：跨机器比较时路径不变。
std::string forward_slashes(const std::string& path);

// 失败返回空串并把原因写进 err（err 可为 null）。
std::string sha256_file(const std::string& path, std::string* err);

// profile 的**来源摘要**（manifest 的 physics.profile_sha256 / physics_inputs.profile_sha256 就是它）：
//   * 来自文件 ⇒ 文件字节的 sha256；
//   * 来自内置默认 ⇒ 那套编译进去的值写成的规范文本的 sha256（内置没有字节可 hash）。
// 为什么它只有这一处：窗口会话要把这个数交给导出（T05 的身份交接：路径 + 来源摘要 + 有效值），两处各算
// 一次就会漂 —— 而"两个来源数值等价也不是同一个来源"这条纪律靠的正是这个数。
// 失败返回空串并把原因写进 err（err 可为 null）。
std::string profile_source_sha256(const PhysicsProfile& profile, std::string* err);

bool file_bytes(const std::string& path, long long* out_bytes, std::string* err);

bool is_sha256_hex(const std::string& value);

bool make_entry(const std::string& role, const std::string& path, ManifestEntry* out, std::string* err);


std::string manifest_json(const Manifest& manifest, bool stamp);

// 写入失败时不会留下半截文件（先拼完整字符串再落盘）。
bool write_manifest(const std::string& path, const Manifest& manifest, bool stamp, std::string* err);


// 未知字段放过（向前兼容），缺必需字段/类型不对一律失败并给出**字段全名**。
bool read_manifest(const std::string& path, Manifest* out, std::string* err);

struct VerifyIssue {
    std::string entry;    // "inputs[0]" / "outputs[1]"
    std::string role;
    std::string path;
    std::string message;  // 人读，含 expected / actual
};

bool verify_manifest(const std::string& path, std::vector<VerifyIssue>* issues, std::string* err);

// 顺序不能反：cwd 优先会让"换个目录跑 --verify"去核另一个同名文件、甚至核到别处的旧产物还报 OK，
std::vector<std::string> manifest_path_candidates(const std::string& manifest_path, const std::string& entry_path);

std::string resolve_manifest_path(const std::string& manifest_path, const std::string& entry_path);

// 绝不允许它混进别的字段，否则「同一输入连跑两次逐位相同」就没了。
std::string utc_now_iso8601();

}  // namespace mmdm
