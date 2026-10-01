//      或用一份 dump_bones JSONL 当等价的逐帧世界矩阵来源。计算过程里不读 profile、不复跑物理、
//      于是每一条都有可执行的反证（tests/test_08_h1.py）。
//   3. **非有限值不许被抹平**：json::number 会把 nan/inf 写成 0（它只保证输出是合法 JSON），
//      所以统计里非有限值单独计数（non_finite），并在 JSON 里以 null 表示非有限的统计量。
// 反推（body = bone_world * offset，offset 与 physics_stepper_impl.cpp 建世界时的定义一致）。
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

struct H1DegenerateShape {
    std::string body;
    std::string shape;      // box / sphere / capsule
    std::string reason;     // 为什么算退化（例：box half extent z == 0 (zero thickness)）
};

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

bool compute_h1(const H1Options& options, H1Report* out, std::string* err);

std::string h1_number_text(double value);

std::vector<std::string> h1_text_lines(const H1Report& report);

std::string h1_json(const H1Report& report);

}  // namespace mmdm
