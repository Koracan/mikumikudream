// H2 执行状态的消费方（票 08 / t08b）。接口由票 09 定义（assets/oracle/README.md 的 t09a4 一节）。
//
// 硬要求（票面原文）：**没有 h2.json、或 h2.json 里没有数据时，报告必须显示 NOT_EXECUTED / not executed，
// 绝对不许显示 pass**。本环境无法采集真实 MMD 数据（MMDBridge 只在 MMD "渲染到 AVI" 期间被调用，
// 需要真实 GUI），所以默认路径就是"未执行"，这一点必须是机器可断言的。
//
// 因此这里的判定是**悲观**的：
//   * 文件不存在 / 读不了 / JSON 不合法 / schema 不是 mmdm.h2/1 -> NOT_EXECUTED；
//   * h2_executed 不是 true -> NOT_EXECUTED；
//   * summary.verdict 不是 PASS/FAIL（空串、缺字段、别的值）-> NOT_EXECUTED；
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

// 稳态窗（票 03）：h2.json 里的 window 段。**可选**——老 h2.json 没有它，present=false。
// 语义：判定只在丢掉最前面 frames_dropped 帧之后的稳态窗（首帧 first_analyzed_frame）上做，
// 因为帧 0 的绝对量不可比（ADR-0009：我们这一侧是作者姿态 + 零速度，oracle 侧是采集历史量）。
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
    // ★ 机器可断言的稳定串 ★ 「帧 0 的绝对量不可比」这句必须在报告里出现，而且**无论 H2 执行没执行**
    //   都要出现（本环境默认路径就是"未执行"，只有把它写进未执行那一路才看得见）。理由见 ADR-0009 与
    //   scripts/h2_compare.py 的 WINDOW_NOTE：我们的起始帧输出是作者写下的姿态 + 零速度，而 oracle 侧
    //   （MMD 预览态）的帧 0 是采集历史量，两侧的帧 0 不是同一种东西。
    std::string frame_zero_note;
};

// 找 <manifest dir>/h2.json（再退回 cwd）。h2_path_override 非空时只看它。
H2Status load_h2_status(const std::string& manifest_path, const std::string& h2_path_override);

// 机器可读的一段（由调用方拼进报告），形如 ,"h2":{...}
std::string h2_json(const H2Status& status);
// 人读的若干行，已带 [INFO]/[OK]/[FAIL]/[WARN] 前缀。**未执行时一定有 "not executed" 字样**。
std::vector<std::string> h2_text_lines(const H2Status& status);

}  // namespace mmdm
