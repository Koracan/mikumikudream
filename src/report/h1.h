// H1 稳定性统计与判定（票 08 / t08b；ADR-0001 的硬门槛）。
//
// 定义来自 spec §验收 1：**把产出的 VMD 解析回来**，断言
//   * 位移有界；
//   * 碰撞组内无持续穿透；
//   * 相邻帧速度有界。
// 加上票面额外要求的「是否有非有限值（NaN/Inf）样本」与「末段速度是否收敛」。
//
// 三条纪律：
//   1. **从产物重算**，不是人工看数：输入只有 manifest 指到的产物（模型 PMX + 烘焙出来的 VMD），
//      或用一份 dump_bones JSONL 当等价的逐帧世界矩阵来源。计算过程里不读 profile、不复跑物理、
//      不看日志 —— 判据因此可以被任何人独立重算一遍。
//   2. **判定必须会红**：每条判据都是「观测值 vs 阈值」，阈值全部出现在报告里；阈值可以从命令行覆盖，
//      于是每一条都有可执行的反证（tests/test_08_h1.py）。
//   3. **非有限值不许被抹平**：json::number 会把 nan/inf 写成 0（它只保证输出是合法 JSON），
//      所以统计里非有限值单独计数（non_finite），并在 JSON 里以 null 表示非有限的统计量。
//
// 穿透怎么算：bake 的产物是纯 FK（VMD 里就是每根骨的终值），所以刚体的世界变换可以从骨骼世界矩阵
// 反推（body = bone_world * offset，offset 与 physics_stepper_impl.cpp 建世界时的定义一致）。
// 把每个刚体按碰撞组/掩码放进一个**只做碰撞检测**的 btCollisionWorld，逐帧
// performDiscreteCollisionDetection()，读 dispatcher 的 manifold 点距离：
// 距离 < 0 就是穿透，深度 = -距离。这与「谁碰到谁」用的是 Bullet 自己的窄相与过滤，不是我们另写一套。
#pragma once

#include <string>
#include <vector>

namespace mmdm {

struct H1Options {
    std::string model_path;          // 必需：PMX（刚体/骨骼的来源）
    std::string baked_motion_path;   // 产物：烘焙出来的 VMD
    std::string samples_path;        // 替代来源：dump_bones --format json 的 JSONL（给了就不用 VMD 重放）
    long long start = 0;
    long long end = -1;              // < 0 = 用动作的最后一帧
    double fps = 30.0;
    double gravity = 98.0;           // |gravity|，来自 manifest 的 physics 段（默认速度上界 = 一秒自由落体）
    double velocity_limit = 0.0;     // <= 0 = 默认 gravity（一秒不受阻的自由落体速度）
    double converge_limit = 0.5;     // 末段速度上界（MMD 单位/秒）
    double displacement_limit = 0.0; // <= 0 = 默认 4 * 场景尺度 + 1
    double penetration_limit = 1.0;  // 单帧最大穿透深度上界（MMD 单位）
    double penetration_tolerance = 0.05;  // 「算作穿透」的深度门槛（静止接触的稳态穿透不该算持续穿透）
    int persistent_frames_limit = 10;     // 同一对刚体连续穿透的最长允许帧数
    bool rig_relative = true;             // 末段速度相对「根骨」的位移来算（整机被动作平移不是物理不稳定）
    std::string mode = "stability";       // 适用域：stability = 七条全判（默认）；replay = 动画重放，
                                          // "会停/穿透不持续"两条物理稳定性判据不参与判定（仍如实列出）
};

struct H1Criterion {
    std::string id;
    std::string quantity;     // 这一条量的是什么
    bool pass = false;
    double observed = 0.0;
    double limit = 0.0;
    std::string comparison;   // "<=" / "==" （人读）
    std::string unit;
    std::string rule;         // 判定规则（人读，含为什么这个阈值）
    std::string detail;       // 观测细节（哪个骨/哪一对刚体/哪一帧）
    bool applicable = true;   // false = 这条判据在当前 h1.mode 下不参与判定（绝不许显示成 PASS）
    std::string excluded_reason;   // applicable == false 时的理由（人读，进 JSON）
};

// 退化形状（A2）：零厚度/退化碰撞体按构造必然持续重叠，必须点名而不是当成"无害"。
struct H1DegenerateShape {
    std::string body;
    std::string shape;      // box / sphere / capsule
    std::string reason;     // 为什么算退化（例：box half extent z == 0 (zero thickness)）
};

// 穿透明细（A2）：哪两个刚体、哪几帧、多深；degenerate = 任一端是退化形状。
struct H1PenetrationPair {
    std::string a;
    std::string b;
    double max_depth = 0.0;
    long long worst_frame = -1;
    long long max_run = 0;                 // 最长连续「深度 > tolerance」的帧数
    long long run_first_frame = -1;        // 最长那一段的起止（绝对帧号）
    long long run_last_frame = -1;
    std::vector<long long> frames;         // 所有「深度 > tolerance」的帧（升序，绝对帧号）
    bool degenerate = false;
    std::vector<std::string> degenerate_reasons;
};

struct H1Report {
    std::string schema = "mmdm.h1/1";
    std::string verdict = "FAIL";        // PASS / FAIL
    std::string source;                  // fk_replay_of_baked_vmd / samples_jsonl
    std::string model_path;
    std::string motion_path;
    std::string samples_path;
    long long frames = 0;
    long long bones = 0;
    long long samples = 0;
    long long non_finite = 0;            // 世界矩阵里非有限的**分量**个数
    bool stats_usable = true;            // false = 有非有限样本，下面的统计是"尽力而为"（非有限平移按 0 记账）
    std::string mode = "stability";      // stability / replay（适用域，见 H1Options）
    bool rig_relative = true;            // 末段速度是否按"相对根骨"判定（--absolute-speed 1 关掉）
    std::string rig_bone;                // 参考系用的根骨名（无父骨的那一根）；空 = 模型里没有，退化成绝对口径
    long long rigid_bodies = 0;          // 参与穿透检测的刚体数（非法形状被跳过）
    long long body_pairs_checked = 0;    // 允许互相碰撞的刚体对数
    double scene_extent = 0.0;           // 骨骼建模原点的最大范数（用来定位移上界）
    double total_mass = 0.0;
    double max_abs_position = 0.0;
    double max_displacement = 0.0;       // 相对首帧的最大位移
    double max_speed = 0.0;              // |Δp| * fps
    double max_rig_relative_speed = 0.0;
    double final_segment_max_speed = 0.0;    // 末段（最后 25% 帧）的判定用速度（rig_relative 时是相对根骨的值）
    double final_segment_peak_absolute_speed = 0.0;
    double max_kinetic_energy = 0.0;
    double final_segment_max_kinetic_energy = 0.0;
    double max_penetration_depth = 0.0;
    long long max_persistent_penetration_frames = 0;          // 全部刚体对（含退化形状）
    long long max_persistent_penetration_frames_non_degenerate = 0;   // 判据用：排除退化（零厚度）形状
    long long degenerate_body_count = 0;
    std::vector<H1DegenerateShape> degenerate_shapes;
    std::vector<H1PenetrationPair> penetration_pairs;   // 深度 > 容差的对，按最长连续帧数/深度排序
    std::string worst_penetration_pair;
    long long worst_penetration_frame = -1;
    std::string worst_speed_bone;
    long long worst_speed_frame = -1;
    std::vector<H1Criterion> criteria;
    std::vector<std::string> notes;      // 计算期的事实与警告（含"用了空物理"这类前提）
};

// 从产物重算 H1。失败（读不了输入、没有可用的来源）返回 false 并把原因写进 err。
bool compute_h1(const H1Options& options, H1Report* out, std::string* err);

// 报告里用到的字段名：统计量写 JSNO 时非有限值写 null（json::number 会把它们写成 0，那是给
// 别处的"永远合法"约定用的，H1 的报告不能悄悄把 inf 变成 0）。
std::string h1_number_text(double value);

// 人读的统计 + 判定（一行一条，[OK]/[FAIL] 供 CLI 缝断言）。
// 文本里**一定**包含"参考系"那一段：末段收敛是按相对根骨判的，理由要写在用户看得见的地方
//（ADR-0001 的 H1 判的是仿真是否稳定，整机被动作平移不是不稳定），不能只写在票面里。
std::vector<std::string> h1_text_lines(const H1Report& report);

// 机器可读的一段 JSON（不含外层 {"h1": ...}，由调用方拼）。
std::string h1_json(const H1Report& report);

}  // namespace mmdm
