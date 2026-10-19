#pragma once

#include <string>
#include <vector>

namespace mmdm {

struct H2Criterion {
    std::string id;
    std::string verdict;
    std::string unit;
    std::string reason;
    double ours = 0.0, oracle = 0.0, ratio = 0.0;
    bool has_ours = false, has_oracle = false, has_ratio = false;
    double low = 0.0, high = 0.0;
    bool has_range = false;
};

struct H2Window {
    bool present = false;
    long long frames_dropped = 0;
    long long frames_aligned = 0;
    long long frames_analyzed = 0;
    long long first_analyzed_frame = 0;
    bool explicit_window = false;
    std::string rule;
};

struct H2Status {
    std::string schema = "mmdm.h2/1";
    std::string status = "NOT_EXECUTED";
    std::string verdict = "NOT_EXECUTED";
    bool executed = false;
    std::string path;
    std::string reason;
    std::string detail;
    bool synthetic = false;
    long long criteria_total = 0;
    long long passed = 0;
    long long failed = 0;
    long long not_executed_criteria = 0;
    std::vector<H2Criterion> criteria;
    H2Window window;
    std::string frame_zero_note;
};

H2Status load_h2_status(const std::string& manifest_path, const std::string& h2_path_override);

std::string h2_json(const H2Status& status);
std::vector<std::string> h2_text_lines(const H2Status& status);

}
