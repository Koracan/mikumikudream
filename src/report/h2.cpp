#include "report/h2.h"

#include "io/json_writer.h"
#include "report/json_reader.h"
#include "report/manifest.h"

#include <algorithm>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <sstream>

namespace mmdm {
namespace {

bool finite_number(double value) { return value == value && value != HUGE_VAL && value != -HUGE_VAL; }

std::string number_text(double value) {
    if (!finite_number(value)) return "null";
    return json::number(value);
}

const json::Value* field(const json::Value& value, const std::string& key) {
    return value.is_object() ? value.find(key) : nullptr;
}

std::string as_string(const json::Value* value) {
    return value != nullptr && value->is_string() ? value->text : std::string();
}

bool read_text_file(const std::string& path, std::string* out, std::string* err) {
    std::ifstream in(std::filesystem::u8path(path), std::ios::binary);
    if (!in) {
        *err = "cannot open '" + path + "' for reading";
        return false;
    }
    std::ostringstream buffer;
    buffer << in.rdbuf();
    *out = buffer.str();
    return true;
}

// 未执行的那个状态（唯一的构造点：任何"不明确"都走这里，verdict 永远是 NOT_EXECUTED）。
H2Status not_executed(const std::string& path, const std::string& reason, const std::string& detail) {
    H2Status status;
    status.status = "NOT_EXECUTED";
    status.verdict = "NOT_EXECUTED";
    status.executed = false;
    status.path = path;
    status.reason = reason;
    status.detail = detail;
    return status;
}

}  // namespace

H2Status load_h2_status(const std::string& manifest_path, const std::string& h2_path_override) {
    std::string path = h2_path_override;
    if (path.empty()) {
        // 与 entry 的路径解析同一条规则：先 manifest 所在目录，再 cwd（README t09a4：「相对产物目录的 h2.json」）。
        const std::vector<std::string> candidates = manifest_path_candidates(manifest_path, "h2.json");
        std::error_code ec;
        for (const std::string& candidate : candidates) {
            if (std::filesystem::exists(std::filesystem::u8path(candidate), ec)) {
                path = candidate;
                break;
            }
        }
        if (path.empty()) {
            return not_executed(candidates.empty() ? std::string("h2.json") : candidates.front(),
                                "oracle data was never collected, so the H2 comparison against real "
                                "MikuMikuDance has not been executed (this is the honest default: MMDBridge is a "
                                "GUI plugin that only runs while MMD renders to AVI, which CI cannot drive). "
                                "See assets/oracle/README.md and docs/mmd-oracle-refresh.md",
                                "h2.json does not exist at " +
                                    (candidates.empty() ? std::string("<manifest dir>/h2.json")
                                                        : candidates.front()) +
                                    " (nor next to the current working directory)");
        }
    }

    std::string text;
    std::string read_error;
    if (!read_text_file(path, &text, &read_error)) {
        return not_executed(path, "the H2 result file could not be read, so H2 is not executed as far as this "
                                  "report can tell (an unreadable file is never a pass)",
                            read_error);
    }
    json::Value document;
    std::string parse_error;
    if (!json::parse(text, &document, &parse_error) || !document.is_object()) {
        return not_executed(path, "the H2 result file is not a valid JSON object, so H2 is not executed",
                            parse_error.empty() ? std::string("not a JSON object") : parse_error);
    }
    const std::string schema = as_string(field(document, "schema"));
    if (schema != "mmdm.h2/1") {
        return not_executed(path, "the file is not an mmdm.h2/1 result (ticket 09's interface), so it cannot be "
                                  "used as an H2 verdict",
                            "schema is '" + schema + "', expected 'mmdm.h2/1'");
    }
    const json::Value* executed_value = field(document, "h2_executed");
    if (executed_value == nullptr || !executed_value->is_bool()) {
        return not_executed(path, "the H2 result file does not carry a boolean h2_executed, so whether it was "
                                  "executed is unknown -- and unknown is never a pass",
                            "h2_executed is " + (executed_value == nullptr ? std::string("missing")
                                                                          : std::string("not a boolean")));
    }
    if (!executed_value->boolean) {
        return not_executed(path,
                            as_string(field(document, "not_executed_reason")).empty()
                                ? "the H2 result says h2_executed=false"
                                : as_string(field(document, "not_executed_reason")),
                            "h2.json exists but carries no measurement (h2_executed=false)");
    }
    const json::Value* summary = field(document, "summary");
    const std::string verdict = summary == nullptr ? std::string() : as_string(field(*summary, "verdict"));
    if (verdict != "PASS" && verdict != "FAIL") {
        return not_executed(path, "the H2 result claims to be executed but carries no PASS/FAIL verdict, so it "
                                  "cannot be reported as a pass",
                            "summary.verdict is '" + verdict + "'");
    }

    H2Status status;
    status.status = "EXECUTED";
    status.verdict = verdict;
    status.executed = true;
    status.path = path;
    status.reason = as_string(field(document, "not_executed_reason"));
    if (const json::Value* provenance = field(document, "provenance");
        provenance != nullptr && provenance->is_object()) {
        const json::Value* synthetic = field(*provenance, "synthetic");
        status.synthetic = synthetic != nullptr && synthetic->is_bool() && synthetic->boolean;
    }
    const auto count = [&](const char* key, long long* out) {
        if (summary == nullptr) return;
        const json::Value* value = field(*summary, key);
        if (value != nullptr && value->is_number()) *out = value->integer;
    };
    count("criteria_total", &status.criteria_total);
    count("passed", &status.passed);
    count("failed", &status.failed);
    count("not_executed", &status.not_executed_criteria);
    if (const json::Value* criteria = field(document, "criteria"); criteria != nullptr && criteria->is_array()) {
        if (status.criteria_total == 0) status.criteria_total = static_cast<long long>(criteria->size());
        for (const json::Value& item : criteria->array) {
            H2Criterion criterion;
            criterion.id = as_string(field(item, "id"));
            criterion.verdict = as_string(field(item, "verdict"));
            criterion.unit = as_string(field(item, "unit"));
            criterion.reason = as_string(field(item, "reason"));
            criterion.has_ours = field(item, "ours") != nullptr && field(item, "ours")->is_number();
            criterion.has_oracle = field(item, "oracle") != nullptr && field(item, "oracle")->is_number();
            criterion.has_ratio = field(item, "ratio") != nullptr && field(item, "ratio")->is_number();
            if (criterion.has_ours) criterion.ours = field(item, "ours")->number;
            if (criterion.has_oracle) criterion.oracle = field(item, "oracle")->number;
            if (criterion.has_ratio) criterion.ratio = field(item, "ratio")->number;
            if (const json::Value* thresholds = field(item, "thresholds");
                thresholds != nullptr && thresholds->is_array() && thresholds->array.size() == 2 &&
                thresholds->array[0].is_number() && thresholds->array[1].is_number()) {
                criterion.has_range = true;
                criterion.low = thresholds->array[0].number;
                criterion.high = thresholds->array[1].number;
            }
            status.criteria.push_back(criterion);
        }
    }
    return status;
}

std::string h2_json(const H2Status& status) {
    std::string out = ",\"h2\":{\"schema\":" + json::quote(status.schema) + ",\"status\":" +
                      json::quote(status.status) + ",\"verdict\":" + json::quote(status.verdict) +
                      ",\"executed\":" + std::string(status.executed ? "true" : "false") + ",\"path\":" +
                      json::quote(status.path) + ",\"reason\":" + json::quote(status.reason) + ",\"detail\":" +
                      json::quote(status.detail) + ",\"synthetic\":" +
                      std::string(status.synthetic ? "true" : "false") + ",\"summary\":{\"criteria_total\":" +
                      std::to_string(status.criteria_total) + ",\"passed\":" + std::to_string(status.passed) +
                      ",\"failed\":" + std::to_string(status.failed) + ",\"not_executed\":" +
                      std::to_string(status.not_executed_criteria) + "},\"criteria\":[";
    for (std::size_t i = 0; i < status.criteria.size(); ++i) {
        const H2Criterion& criterion = status.criteria[i];
        if (i != 0) out += ",";
        out += "{\"id\":" + json::quote(criterion.id) + ",\"verdict\":" + json::quote(criterion.verdict) +
               ",\"ours\":" + (criterion.has_ours ? number_text(criterion.ours) : std::string("null")) +
               ",\"oracle\":" + (criterion.has_oracle ? number_text(criterion.oracle) : std::string("null")) +
               ",\"ratio\":" + (criterion.has_ratio ? number_text(criterion.ratio) : std::string("null")) +
               ",\"thresholds\":" +
               (criterion.has_range ? ("[" + number_text(criterion.low) + "," + number_text(criterion.high) + "]")
                                    : std::string("null")) +
               ",\"unit\":" + json::quote(criterion.unit) + ",\"reason\":" + json::quote(criterion.reason) + "}";
    }
    out += "]}";
    return out;
}

std::vector<std::string> h2_text_lines(const H2Status& status) {
    std::vector<std::string> lines;
    if (!status.executed) {
        lines.push_back("[WARN] H2: not executed -- " + status.reason);
        if (!status.detail.empty()) lines.push_back("[INFO] H2 not executed: " + status.detail);
        lines.push_back("[INFO] H2 status NOT_EXECUTED (executed=false, summary.verdict=NOT_EXECUTED): this is the "
                        "honest default and it is never rendered as pass");
        return lines;
    }
    // 注意措辞：已执行的那条 headline 里**不许**出现 "not executed" / "NOT_EXECUTED" 字样，
    // 否则「报告里有没有出现未执行」就不能当作机器可判的信号（判据里没有数据的条数写成 "without data"）。
    std::string headline = "[OK] H2 " + status.verdict + ": " + std::to_string(status.passed) + " PASS / " +
                           std::to_string(status.failed) + " FAIL / " + std::to_string(status.not_executed_criteria) +
                           " criteria without data (of " + std::to_string(status.criteria_total) + ")";
    if (status.verdict == "FAIL") headline = "[FAIL] H2 FAIL: " + std::to_string(status.failed) + " of " +
                                             std::to_string(status.criteria_total) + " criteria failed";
    lines.push_back(headline);
    if (status.synthetic) {
        lines.push_back("[WARN] H2: provenance.synthetic = true -- this is a synthetic control, NOT real "
                        "MikuMikuDance data; do not read it as 'our physics matches MMD'");
    }
    char buffer[384];
    for (const H2Criterion& criterion : status.criteria) {
        std::snprintf(buffer, sizeof(buffer), "[INFO] H2 criterion %s: %s ours=%s oracle=%s ratio=%s%s",
                      criterion.id.c_str(), criterion.verdict.c_str(),
                      criterion.has_ours ? number_text(criterion.ours).c_str() : "n/a",
                      criterion.has_oracle ? number_text(criterion.oracle).c_str() : "n/a",
                      criterion.has_ratio ? number_text(criterion.ratio).c_str() : "n/a",
                      criterion.has_range
                          ? (" allowed [" + number_text(criterion.low) + ", " + number_text(criterion.high) + "]").c_str()
                          : "");
        lines.push_back(buffer);
    }
    return lines;
}

}  // namespace mmdm
