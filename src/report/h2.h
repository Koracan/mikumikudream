// 需要真实 GUI），所以默认路径就是"未执行"，这一点必须是机器可断言的。
//   * 只要不是「明确执行过且明确给了 PASS/FAIL」，就**只能**是 NOT_EXECUTED。
// 而且从报告里再看：executed=false 时 verdict 永远是 NOT_EXECUTED —— "未执行"不可能被渲染成 pass。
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
    double low = 0.0, high = 0.0;   // thresholds[0..1]
    bool has_range = false;
};

// 因为帧 0 的绝对量不可比（我们这一侧是作者姿态 + 零速度，oracle 侧是采集历史量）。
struct H2Window {
    bool present = false;
    long long frames_dropped = 0;
    long long frames_aligned = 0;
    long long frames_analyzed = 0;
    long long first_analyzed_frame = 0;
    bool explicit_window = false;      // true = --window 显式覆盖；false = 默认 auto 规则
    std::string rule;
};

struct H2Status {
    std::string schema = "mmdm.h2/1";
    std::string status = "NOT_EXECUTED";   // EXECUTED / NOT_EXECUTED
    std::string verdict = "NOT_EXECUTED";  // PASS / FAIL / NOT_EXECUTED
    bool executed = false;
    std::string path;                       // 实际看的那个路径
    std::string reason;                     // not_executed_reason（或我们给的理由）
    std::string detail;                     // 为什么没把它当成已执行
    bool synthetic = false;                 // provenance.synthetic == true（合成对照，不是真 MMD 数据）
    long long criteria_total = 0;
    long long passed = 0;
    long long failed = 0;
    long long not_executed_criteria = 0;
    std::vector<H2Criterion> criteria;
    H2Window window;
    //   scripts/h2_compare.py 的 WINDOW_NOTE：我们的起始帧是这一帧推进 N 个子步之后的结果（控制骨是作者
    //   写下的姿态，物理骨不是 FK 姿态），而 oracle 侧（MMD 预览态）的帧 0 是采集历史量，两侧不是同一种东西。
    std::string frame_zero_note;
};

H2Status load_h2_status(const std::string& manifest_path, const std::string& h2_path_override);

std::string h2_json(const H2Status& status);
std::vector<std::string> h2_text_lines(const H2Status& status);

}  // namespace mmdm
