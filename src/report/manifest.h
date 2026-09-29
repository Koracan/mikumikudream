// manifest 的写出、读回与校验（票 08 拥有 src/report/）。
//
// 模式是 plan §6.1 **冻结**的（tech lead，2026-09-28）：字段名、顺序、语义都照抄，不在这里自创。
// 票 06/07 是写入方（bake / export_abc 在输出目录写 manifest.json），票 09 是消费方。
//
// 三条纪律（对着票 08 的验收）：
//   1. **确定性**：manifest 里不得有墙钟时间、随机数或随机器变化的内容。要给人看的时间戳走
//      write_manifest(..., stamp=true)，它只多写一个 generated_at_utc，且**不参与**确定性比较。
//   2. **字段顺序固定**：确定性比较是逐位比较，所以 JSON 的字段顺序在代码里写死（见 manifest.cpp）。
//   3. **校验器独立**：verify_manifest 只按 manifest 自己写下的 sha256/bytes 重算比对，
//      不共享写入路径的任何假设（plan §13 的教训：和写入器共享假设的校验器抓不到写入器的错）。
#pragma once

#include <map>
#include <string>
#include <vector>

// 工具自称：**必须与顶层 CMakeLists.txt 的 project(...) 同源**，不能各写各的。
// 构建期由 src/report/CMakeLists.txt 把 ${PROJECT_NAME} / ${PROJECT_VERSION} 注入进来
// （MMDM_TOOL_NAME / MMDM_VERSION）；这里的字面量只是"没走我们的 CMake 时"的兜底。
#ifndef MMDM_TOOL_NAME
#define MMDM_TOOL_NAME "MikuMikuDream"
#endif

namespace mmdm {

// 冻结的模式串与文件名（plan §6.1）。
inline constexpr const char* kManifestSchema = "mmdm.manifest/1";
inline constexpr const char* kManifestFileName = "manifest.json";
// 工具名 = 顶层 CMakeLists.txt 的 project() 名（见上面的 MMDM_TOOL_NAME）。
inline constexpr const char* kToolName = MMDM_TOOL_NAME;

// 一个输入/输出条目：role + 路径 + sha256 + 字节数（plan §6.1 硬要求 2）。
struct ManifestEntry {
    std::string role;    // "model" / "motion" / "baked_motion" / "mesh_abc" / ...
    std::string path;    // 一律**正斜杠**（硬要求 6）
    std::string sha256;  // 小写十六进制 64 位
    long long bytes = 0;
};

// 参与本次产出的算子及其参数（plan §6.1 的 operators[]）。
struct ManifestOperator {
    std::string name;
    // 参数用 std::map：顺序按 key 排序 —— 字段顺序稳定才谈得上逐位比较。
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
    // 起始帧（CONTEXT.md 的「起始帧」；ADR-0009）：物理世界的初态取自**这一帧的动画姿态 + 零速度**，
    // 而且**这一帧内不推进物理** —— 它的输出逐位等于该帧的 FK 姿态，物理从下一帧开始。
    // 它与「帧 0」不是一回事：bake --start 10 的起始帧是 10（这时 timeline.start 也是 10，但那是
    // "烘了哪一段"的区间起点，这里是"物理从哪一帧起跑"的语义字段 —— ADR-0009 的代价正落在这里）。
    // **可选**：只有真正按 ADR-0009 驱动物理、并且知道自己的起始帧的写入方（票 06 的 bake）才置位；
    // 不置位时 JSON 里**不出现**这个字段 —— 让一个不认识它的写入方（export_abc）写个 0，
    // 就是把"没记过"伪装成"起始帧是 0"。
    bool has_start_frame = false;
    long long start_frame = 0;
};

struct Manifest {
    std::string schema = kManifestSchema;
    ManifestTool tool;
    ManifestBullet bullet;
    ManifestConventions conventions;
    ManifestTimeline timeline;
    ManifestPhysics physics;
    std::vector<ManifestEntry> inputs;
    std::vector<ManifestEntry> outputs;
    std::vector<ManifestOperator> operators;
    // 只给人看的时间戳（UTC，ISO-8601）。只有 stamp=true 才写出；默认不参与确定性比较。
    std::string generated_at_utc;
};

// --- 基础工具 ---

// 路径统一成正斜杠（Windows 的 '\\' -> '/'）。plan §6.1 硬要求 6：跨机器比较时路径不变。
std::string forward_slashes(const std::string& path);

// 流式算一个文件的 （数字按政策移除） 一块，**不**整读进内存：那份第三方模型见证 的 VMD （体积数字按政策移除），ABC 更大）。
// 失败返回空串并把原因写进 err（err 可为 null）。
std::string sha256_file(const std::string& path, std::string* err);

// 文件字节数。失败返回 false 并把原因写进 err（可为 null）。
bool file_bytes(const std::string& path, long long* out_bytes, std::string* err);

// sha256 文本形状：64 位小写十六进制。
bool is_sha256_hex(const std::string& value);

// 生成一条 entry（role + 正斜杠路径 + sha256 + 字节数）。票 06/07 与 report 共用这一份实现。
bool make_entry(const std::string& role, const std::string& path, ManifestEntry* out, std::string* err);

// --- 写出 ---

// manifest 的**紧凑** JSON 文本，字段顺序固定（schema, tool, bullet, conventions, timeline,
// physics, inputs, outputs, operators[, generated_at_utc]）。同一份 Manifest 两次调用逐位相同。
std::string manifest_json(const Manifest& manifest, bool stamp);

// 写 manifest.json。成功返回 true；失败（字段不自洽、路径打不开）返回 false 并写 err。
// 写入失败时不会留下半截文件（先拼完整字符串再落盘）。
bool write_manifest(const std::string& path, const Manifest& manifest, bool stamp, std::string* err);

// --- 读回与校验 ---

// 读回并按 plan §6.1 逐字段校验（schema、必需字段、类型、sha256 形状、frames 自洽）。
// 未知字段放过（向前兼容），缺必需字段/类型不对一律失败并给出**字段全名**。
bool read_manifest(const std::string& path, Manifest* out, std::string* err);

// 一条校验失败：哪一条（inputs[2]/outputs[0]）、role、路径、以及期望值 vs 实际值。
struct VerifyIssue {
    std::string entry;    // "inputs[0]" / "outputs[1]"
    std::string role;
    std::string path;
    std::string message;  // 人读，含 expected / actual
};

// 读回 manifest 并**逐条重算** inputs 与 outputs 的 sha256 与字节数，与 manifest 里写的比对。
// 条目里的相对路径按「manifest 所在目录 -> 当前工作目录」的顺序解析（见 manifest_path_candidates）。
// 全部一致 -> true。否则 false：逐条问题进 issues（可为 null），摘要进 err（可为 null）。
bool verify_manifest(const std::string& path, std::vector<VerifyIssue>* issues, std::string* err);

// 一个 entry 的路径候选（verify 与 report 摘要共用同一规则）：
//   * 绝对路径 -> 只有它自己；
//   * 相对路径 -> 先按 **manifest 所在目录**（manifest 是**跟着产物一起走**的文档，
//     它写的 path 就是"我旁边这个文件"），再按**当前工作目录**（兜底：manifest 与产物不放在一起时）。
// 顺序不能反：cwd 优先会让"换个目录跑 --verify"去核另一个同名文件、甚至核到别处的旧产物还报 OK，
// 与"可复现、可追溯"正好相反。两条候选只在文本不同时才算两条（去重）。
std::vector<std::string> manifest_path_candidates(const std::string& manifest_path, const std::string& entry_path);

// 解析成「第一个真实存在的候选」；都不存在时返回主候选（manifest 所在目录口径），
// 这样"文件找不到"的报错给出的就是 manifest 自己指的那个路径。
std::string resolve_manifest_path(const std::string& manifest_path, const std::string& entry_path);

// 当前 UTC 时间的 ISO-8601 文本（YYYY-MM-DDTHH:MM:SSZ）。**只**用于 stamp=true 的 generated_at_utc：
// 绝不允许它混进别的字段，否则「同一输入连跑两次逐位相同」就没了（plan §6.1 硬要求 1）。
std::string utc_now_iso8601();

}  // namespace mmdm
