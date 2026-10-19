// 非有限值不许抹平：json::number 会把 nan/inf 写成 0（它只保证输出是合法 JSON）。

#pragma once

#include <string>
#include <vector>

namespace mmdm {

struct H1Options {
    std::string model_path;
    std::string baked_motion_path;
    std::string samples_path;
    long long start = 0;
    long long end = -1;
    double fps = 30.0;
    double gravity = 98.0;
    double velocity_limit = 0.0;
    double converge_limit = 0.5;
    double displacement_limit = 0.0;
    double penetration_limit = 1.0;
    double penetration_tolerance = 0.05;
    int persistent_frames_limit = 10;
    bool rig_relative = true;
    std::string mode = "stability";
};

struct H1Criterion {
    std::string id;
    std::string quantity;
    bool pass = false;
    double observed = 0.0;
    double limit = 0.0;
    std::string comparison;
    std::string unit;
    std::string rule;
    std::string detail;
    bool applicable = true;
    std::string excluded_reason;
};

struct H1DegenerateShape {
    std::string body;
    std::string shape;
    std::string reason;
};

struct H1PenetrationPair {
    std::string a;
    std::string b;
    double max_depth = 0.0;
    long long worst_frame = -1;
    long long max_run = 0;
    long long run_first_frame = -1;
    long long run_last_frame = -1;
    std::vector<long long> frames;
    bool degenerate = false;
    std::vector<std::string> degenerate_reasons;
};

struct H1Report {
    std::string schema = "mmdm.h1/1";
    std::string verdict = "FAIL";
    std::string source;
    std::string model_path;
    std::string motion_path;
    std::string samples_path;
    long long frames = 0;
    long long bones = 0;
    long long samples = 0;
    long long non_finite = 0;
    bool stats_usable = true;
    std::string mode = "stability";
    bool rig_relative = true;
    std::string rig_bone;
    long long rigid_bodies = 0;
    long long body_pairs_checked = 0;
    double scene_extent = 0.0;
    double total_mass = 0.0;
    double max_abs_position = 0.0;
    double max_displacement = 0.0;
    double max_speed = 0.0;
    double max_rig_relative_speed = 0.0;
    double final_segment_max_speed = 0.0;
    double final_segment_peak_absolute_speed = 0.0;
    double max_kinetic_energy = 0.0;
    double final_segment_max_kinetic_energy = 0.0;
    double max_penetration_depth = 0.0;
    long long max_persistent_penetration_frames = 0;
    long long max_persistent_penetration_frames_non_degenerate = 0;
    long long degenerate_body_count = 0;
    std::vector<H1DegenerateShape> degenerate_shapes;
    std::vector<H1PenetrationPair> penetration_pairs;
    std::string worst_penetration_pair;
    long long worst_penetration_frame = -1;
    std::string worst_speed_bone;
    long long worst_speed_frame = -1;
    std::vector<H1Criterion> criteria;
    std::vector<std::string> notes;
};

bool compute_h1(const H1Options& options, H1Report* out, std::string* err);

std::string h1_number_text(double value);

std::vector<std::string> h1_text_lines(const H1Report& report);

std::string h1_json(const H1Report& report);

}
