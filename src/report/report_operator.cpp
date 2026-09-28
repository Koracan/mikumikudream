// report 算子（票 08 拥有 src/report/；plan §5 的算子名）。
//
// 本段（t08a）实现三个**参数模式**（约定写进票面 Comments；plan §6.1 的模式是冻结的，参数入口是
// 本票的实现细节）：
//   mmdm report --manifest <manifest.json>             人类可读摘要 + [OK]
//   mmdm report --verify <manifest.json>               逐条重算 inputs/outputs 的 sha256 与字节数；
//                                                      有任一不一致 -> rc != 0 且逐条列出
//   mmdm report --write-manifest <out.json> ...        从 --inputs/--outputs/--profile 写一份 manifest
//                                                      （写侧的 CLI 缝：票 06/07 将来直接在 C++ 里调
//                                                        report/manifest.h，这个模式让"写出"也能在
//                                                        CLI 测试缝上被驱动与断言）
//
// --format json 时 **stdout 只有一份 JSON**（与票 03 的 inspect 同一约定，plan §6）；失败时的
// 人读 [FAIL] 行只走 stderr，rc 仍然非零。
//
// H1 不变量统计（位移上界 / 碰撞组内持续重叠 / 相邻帧速度上界）需要票 06 的烘焙产物，留给 t08b，
// 届时接到同一个算子的 --artifacts/--output 上。
#include "io/json_writer.h"
#include "operators/registry.h"
#include "report/compose.h"
#include "report/flag_scope.h"
#include "report/h1.h"
#include "report/h2.h"
#include "report/manifest.h"
#include "report/paths.h"

#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>

#include <btBulletDynamicsCommon.h>   // BT_BULLET_VERSION：manifest 的 bullet 段来自真正链接进来的 Bullet

static_assert(BT_BULLET_VERSION == 276, "MikuMikuDream 只支持 vendored 的 Bullet 2.76");

#ifndef MMDM_VERSION
#define MMDM_VERSION "0.0.0-unknown"
#endif
#ifndef MMDM_BUILD_KIND
#define MMDM_BUILD_KIND ""
#endif

namespace mmdm {
namespace {

std::string build_kind_text() {
    const std::string kind = MMDM_BUILD_KIND;
    return kind.empty() ? std::string("unknown") : kind;
}

std::string number_text(double value) { return json::number(value); }

std::vector<std::string> split_csv(const std::string& text) {
    std::vector<std::string> parts;
    std::size_t start = 0;
    while (true) {
        const std::size_t comma = text.find(',', start);
        const std::string raw =
            text.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
        const std::size_t begin = raw.find_first_not_of(" \t");
        if (begin != std::string::npos) {
            const std::size_t end = raw.find_last_not_of(" \t");
            parts.push_back(raw.substr(begin, end - begin + 1));
        }
        if (comma == std::string::npos) break;
        start = comma + 1;
    }
    return parts;
}

std::vector<std::string> split_lines(const std::string& text) {
    std::vector<std::string> lines;
    std::size_t start = 0;
    while (start <= text.size()) {
        const std::size_t nl = text.find('\n', start);
        const std::string line = text.substr(start, nl == std::string::npos ? std::string::npos : nl - start);
        if (!line.empty()) lines.push_back(line);
        if (nl == std::string::npos) break;
        start = nl + 1;
    }
    return lines;
}

bool parse_int_text(const std::string& text, long long* out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    *out = value;
    return true;
}

bool parse_double_text(const std::string& text, double* out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == nullptr || *end != '\0') return false;
    *out = value;
    return true;
}

bool parse_bool_text(const std::string& text, bool* out) {
    if (text.empty() || text == "1" || text == "true" || text == "yes" || text == "on") {
        *out = true;
        return true;
    }
    if (text == "0" || text == "false" || text == "no" || text == "off") {
        *out = false;
        return true;
    }
    return false;
}

// role=path[,role=path...] -> 逐条算 sha256 与字节数（make_entry 是写入侧唯一的一份实现）
bool parse_artifacts(const std::string& spec, const char* what, std::vector<ManifestEntry>* out, std::string* err) {
    for (const std::string& item : split_csv(spec)) {
        const std::size_t equals = item.find('=');
        if (equals == std::string::npos || equals == 0 || equals + 1 == item.size()) {
            *err = std::string("--") + what + " expects role=path[,role=path...], got '" + item + "'";
            return false;
        }
        ManifestEntry entry;
        std::string entry_error;
        if (!make_entry(item.substr(0, equals), item.substr(equals + 1), &entry, &entry_error)) {
            *err = std::string("--") + what + ": " + entry_error;
            return false;
        }
        out->push_back(entry);
    }
    return true;
}

// 摘要里的「警告」= 在磁盘上**便宜地**看出问题的条目（文件缺失 / 字节数不符）。
// 哈希是 --verify 的活；摘要不该悄悄做一遍全量哈希。
std::vector<std::string> collect_warnings(const std::string& manifest_path, const Manifest& manifest) {
    std::vector<std::string> warnings;
    const auto check = [&](const char* group, const std::vector<ManifestEntry>& entries) {
        for (std::size_t i = 0; i < entries.size(); ++i) {
            const ManifestEntry& entry = entries[i];
            const std::string where = std::string(group) + "[" + std::to_string(i) + "] " + entry.role + " " + entry.path;
            long long actual_bytes = 0;
            std::string file_error;
            if (!file_bytes(resolve_manifest_path(manifest_path, entry.path), &actual_bytes, &file_error)) {
                warnings.push_back(where + ": " + file_error);
                continue;
            }
            if (actual_bytes != entry.bytes) {
                warnings.push_back(where + ": bytes differ: recorded " + std::to_string(entry.bytes) + ", on disk " +
                                   std::to_string(actual_bytes) + " (run --verify to check the sha256)");
            }
        }
    };
    check("inputs", manifest.inputs);
    check("outputs", manifest.outputs);
    return warnings;
}

std::string entries_json(const std::vector<ManifestEntry>& entries) {
    std::string out = "[";
    for (std::size_t i = 0; i < entries.size(); ++i) {
        const ManifestEntry& entry = entries[i];
        if (i != 0) out += ",";
        out += "{\"role\":" + json::quote(entry.role) + ",\"path\":" + json::quote(entry.path) +
               ",\"sha256\":" + json::quote(entry.sha256) + ",\"bytes\":" + json::integer(entry.bytes) + "}";
    }
    out += "]";
    return out;
}

std::string operators_text(const std::vector<ManifestOperator>& operators) {
    std::string out;
    for (std::size_t i = 0; i < operators.size(); ++i) {
        if (i != 0) out += ", ";
        out += operators[i].name;
        if (!operators[i].params.empty()) {
            out += "(";
            bool first = true;
            for (const auto& kv : operators[i].params) {   // std::map：顺序稳定
                if (!first) out += ",";
                first = false;
                out += kv.first + "=" + kv.second;
            }
            out += ")";
        }
    }
    return out;
}

void push_summary_text(OperatorResult& result, const std::string& manifest_path, const Manifest& manifest,
                       const std::vector<std::string>& warnings) {
    char buffer[1024];
    result.log.push_back(log_line(LogLevel::Info, "manifest " + manifest_path + " (schema " + manifest.schema + ")"));
    std::snprintf(buffer, sizeof(buffer), "tool %s %s (%s) | Bullet %s (BT_BULLET_VERSION=%d)",
                  manifest.tool.name.c_str(), manifest.tool.version.c_str(), manifest.tool.build_kind.c_str(),
                  manifest.bullet.version.c_str(), manifest.bullet.bt_bullet_version);
    result.log.push_back(log_line(LogLevel::Info, buffer));
    result.log.push_back(log_line(LogLevel::Info,
                                  "conventions coordinate_system=" + manifest.conventions.coordinate_system +
                                      " handedness=" + manifest.conventions.handedness +
                                      " up_axis=" + manifest.conventions.up_axis +
                                      " unit=" + manifest.conventions.unit +
                                      " fps=" + number_text(manifest.conventions.fps)));
    result.log.push_back(log_line(LogLevel::Info,
                                  "timeline fps=" + number_text(manifest.timeline.fps) +
                                      " start=" + std::to_string(manifest.timeline.start) +
                                      " end=" + std::to_string(manifest.timeline.end) +
                                      " frames=" + std::to_string(manifest.timeline.frames)));
    result.log.push_back(log_line(LogLevel::Info,
                                  "physics profile=" + manifest.physics.profile_name +
                                      " version=" + std::to_string(manifest.physics.profile_version) +
                                      " sha256=" + manifest.physics.profile_sha256 +
                                      " substeps=" + std::to_string(manifest.physics.substeps) +
                                      " gravity=(" + number_text(manifest.physics.gravity[0]) + "," +
                                      number_text(manifest.physics.gravity[1]) + "," +
                                      number_text(manifest.physics.gravity[2]) + ")"));
    // 起始帧（ADR-0009）与它的**代价**：manifest 记了这一帧，报告就把这条语义连同代价一起说出来 ——
    // 「我们交付的第 0 帧（起始帧）比 MMD 渲染路径少一步物理」是这条 ADR 明写的代价，不许只写在 ADR 里。
    if (manifest.physics.has_start_frame) {
        result.log.push_back(log_line(LogLevel::Info,
                                      "physics.start_frame=" + std::to_string(manifest.physics.start_frame) +
                                          " (ADR-0009): the physics world is rebuilt at that frame from THAT frame's "
                                          "animated pose with zero velocities, and no physics is advanced within it -- "
                                          "that frame's output is bit-equal to its FK pose. Cost: the delivered frame " +
                                          std::to_string(manifest.physics.start_frame) +
                                          " has one physics step less than MMD's render path"));
    }
    const auto push_entries = [&](const char* label, const std::vector<ManifestEntry>& entries) {
        result.log.push_back(log_line(LogLevel::Info, std::string(label) + " (" + std::to_string(entries.size()) + "):"));
        for (const ManifestEntry& entry : entries) {
            result.log.push_back(log_line(LogLevel::Info, "  " + entry.role + " " + entry.path + " sha256=" +
                                                              entry.sha256 + " bytes=" +
                                                              std::to_string(entry.bytes)));
        }
    };
    push_entries("inputs", manifest.inputs);
    push_entries("outputs", manifest.outputs);
    result.log.push_back(log_line(LogLevel::Info, "operators (" + std::to_string(manifest.operators.size()) +
                                                      "): " + operators_text(manifest.operators)));
    if (!manifest.generated_at_utc.empty()) {
        result.log.push_back(log_line(LogLevel::Info, "generated_at_utc " + manifest.generated_at_utc +
                                                          " (human-facing; excluded from determinism checks)"));
    }
    result.log.push_back(log_line(LogLevel::Info, "warnings (" + std::to_string(warnings.size()) + ")"));
    for (const std::string& warning : warnings) {
        result.log.push_back(log_line(LogLevel::Warn, warning));
    }
}

// 失败：人读行一律进 stderr；text 模式再进 stdout 的 log，json 模式下 stdout 只留一份 JSON。
void push_fail(OperatorResult& result, bool json_mode, const std::string& message) {
    std::cerr << log_line(LogLevel::Fail, message) << std::endl;
    if (!json_mode) result.log.push_back(log_line(LogLevel::Fail, message));
    result.ok = false;
}

void push_json_failure(OperatorResult& result, const std::string& mode, const std::string& message) {
    result.log.push_back("{\"schema\":\"mmdm.report/1\",\"mode\":" + json::quote(mode) +
                         ",\"ok\":false,\"error\":" + json::quote(message) + "}");
}

}  // namespace

Operator make_report_operator() {
    Operator op;
    op.name = "report";
    op.summary = "summarize / verify / write a manifest.json (determinism and traceability for a bake)";
    op.params = {
        {"manifest", false, true, "print a human-readable summary of this manifest.json (this mode honors nothing else but --format; any other flag is rejected with rc=2 instead of being silently ignored)"},
        {"verify", false, true,
         "re-hash every input/output of this manifest.json; any mismatch -> non-zero exit code (this mode honors nothing else but --format; any other flag is rejected with rc=2 instead of being silently ignored)"},
        {"compose", false, true,
         "compose one manifest.json covering the whole pipeline out of the manifests written by the upstream "
         "operators (--from <a.json[,b.json...]>); entry paths are rewritten relative to the new manifest's own "
         "directory and every entry is re-hashed (honors --from/--inputs/--outputs/--operators/--stamp/--format; any other flag is rejected with rc=2 instead of being silently ignored)"},
        {"from", false, true, "comma-separated upstream manifest.json files (or directories holding manifest.json); only honored by --compose <out.json>"},
        {"artifacts", false, true,
         "recompute the H1 stability statistics and verdict from the products this manifest.json points at "
         "(PMX + baked VMD), and report the H2 status; a directory is taken as <dir>/manifest.json. This is the ONLY entry point that computes H1, and the only one that honors --model/--samples/--output/--h2/--require-h2/--start/--end/the H1 thresholds/--h1-mode: with any other entry point those flags are rejected with rc=2 instead of being silently ignored"},
        {"output", false, true, "write the machine-readable report (H1 + H2) to this file; only honored by --artifacts <manifest.json>"},
        {"h2", false, true,
         "only honored by --artifacts <manifest.json>: path of the ticket 09 result file (default: h2.json next to the manifest, then the cwd). Missing or "
         "empty -> the report must say NOT_EXECUTED / not executed, never pass"},
        {"require-h2", false, true,
         "only honored by --artifacts <manifest.json>: 1 = also fail the exit code when H2 is FAIL or NOT_EXECUTED (default 0: the exit code follows H1 only, "
         "which is ADR-0001's 'H1 hard, H2 lenient'). NOT_EXECUTED counts as a failure too: 'never ran' is the state "
         "most easily mistaken for 'no problem'. The value is recorded in the report JSON as require_h2"},
        {"samples", false, true,
         "only honored by --artifacts <manifest.json>: use this dump_bones JSONL (per-frame world matrices) instead of replaying the baked VMD"},
        {"model", false, true, "only honored by --artifacts <manifest.json>: override the PMX the artifacts manifest points at"},
        {"velocity-limit", false, true, "only honored by --artifacts <manifest.json>: H1 threshold: max speed in mmd units/s (default: |gravity|, i.e. one second of free fall)"},
        {"converge-limit", false, true, "only honored by --artifacts <manifest.json>: H1 threshold: max speed in the last 25% of the frames (default 0.5)"},
        {"displacement-limit", false, true, "only honored by --artifacts <manifest.json>: H1 threshold: max displacement from the first frame (default 4 x model extent + 1)"},
        {"penetration-limit", false, true, "only honored by --artifacts <manifest.json>: H1 threshold: deepest penetration in mmd units (default 1)"},
        {"penetration-tolerance", false, true, "only honored by --artifacts <manifest.json>: H1 threshold: depth that counts as penetrating at all (default 0.05)"},
        {"persistent-frames", false, true, "only honored by --artifacts <manifest.json>: H1 threshold: longest allowed run of penetrating frames (default 10)"},
        {"absolute-speed", false, true,
         "only honored by --artifacts <manifest.json>: 1 = judge the tail convergence on absolute speed instead of speed relative to the root bone (default 0)"},
        {"h1-mode", false, true,
         "only honored by --artifacts <manifest.json> (it needs the H1 computation to exist at all): applicability domain of the H1 judgement: 'stability' (default) judges all seven criteria; 'replay' is for "
         "animation replays, where 'final_velocity_converged' and 'penetration_not_persistent' are physics-stability "
         "criteria that by definition cannot hold, so they are listed as NOT_APPLICABLE (never PASS) and do not decide "
         "the verdict. Thresholds are identical in both modes"},
        {"write-manifest", false, true,
         "write a manifest.json describing --inputs/--outputs (CLI front end for report/manifest.h; honors --inputs/--outputs/--profile/--profile-name/--profile-version/--substeps/--gravity/--fps/--start/--end/--operators/--stamp/--format, and rejects any other flag with rc=2 instead of silently ignoring it; "
         "tickets 06/07 call the C++ API directly)"},
        {"format", false, true, "text (default) or json; honored by every entry point"},
        {"inputs", false, true, "only honored by --compose / --write-manifest: role=path[,role=path...] input artifacts to record"},
        {"outputs", false, true, "only honored by --compose / --write-manifest: role=path[,role=path...] output artifacts to record"},
        {"profile", false, true, "only honored by --write-manifest: physics profile file; its sha256 goes into the manifest (required by --write-manifest)"},
        {"profile-name", false, true, "only honored by --write-manifest: profile name (default: the profile file name without extension)"},
        {"profile-version", false, true, "only honored by --write-manifest: profile version, integer >= 1 (default 1)"},
        {"substeps", false, true, "only honored by --write-manifest: physics substeps per frame (default 1)"},
        {"gravity", false, true, "only honored by --write-manifest: gravity vector x,y,z (default 0,-98,0)"},
        {"fps", false, true, "only honored by --write-manifest: timeline fps (default 30)"},
        {"start", false, true, "first frame (default 0); honored by --artifacts (H1 frame range) and --write-manifest (timeline)"},
        {"end", false, true, "last frame, inclusive (required by --write-manifest); honored by --artifacts (H1 frame range) and --write-manifest (timeline)"},
        {"operators", false, true, "only honored by --compose / --write-manifest: comma-separated operator names to record in the manifest"},
        {"stamp", false, true,
         "only honored by --compose / --artifacts / --write-manifest: 1 = also write generated_at_utc (human-facing; never part of determinism checks), 0 = default"},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;

        // 票 23：同一个 flag 适用域守卫在算子内部也跑一遍。CLI 走 main.cpp 的检查拿到 **rc=2**；
        // 这里覆盖 Python 的 execute_operator 与任何直接调用 C++ 的路径（那边拿到 ok=false）。
        // 两边调的是同一个函数（report/flag_scope.cpp），不存在两份会漂的清单。
        if (const std::string problem = report_flag_scope_error(params); !problem.empty()) {
            push_fail(result, false, problem);
            return result;
        }

        const auto get = [&params](const char* key) -> std::string {
            const auto it = params.find(key);
            return it == params.end() ? std::string() : it->second;
        };
        const auto has = [&params](const char* key) {
            const auto it = params.find(key);
            return it != params.end() && !it->second.empty();
        };

        std::string format = "text";
        if (has("format")) format = get("format");
        if (format != "text" && format != "json") {
            push_fail(result, false, "unknown --format '" + format + "': expected text or json");
            return result;
        }
        const bool json_mode = format == "json";

        std::vector<std::string> modes;
        if (has("manifest")) modes.push_back("manifest");
        if (has("verify")) modes.push_back("verify");
        if (has("compose")) modes.push_back("compose");
        if (has("artifacts")) modes.push_back("artifacts");
        if (has("write-manifest")) modes.push_back("write-manifest");
        if (modes.size() != 1) {
            const std::string message =
                "report needs exactly one of --manifest <path>, --verify <path>, --compose <out.json>, "
                "--artifacts <manifest.json>, --write-manifest <path> (got " +
                std::to_string(modes.size()) + ")";
            push_fail(result, json_mode, message);
            if (json_mode) push_json_failure(result, modes.empty() ? "none" : modes.front(), message);
            return result;
        }
        const std::string mode = modes.front();

        // ------------------------------------------------------------------
        // --manifest <path>：人类可读摘要（只读；哈希校验是 --verify 的活）
        // ------------------------------------------------------------------
        if (mode == "manifest") {
            const std::string path = get("manifest");
            Manifest manifest;
            std::string error;
            if (!read_manifest(path, &manifest, &error)) {
                push_fail(result, json_mode, error);
                if (json_mode) push_json_failure(result, mode, error);
                return result;
            }
            const std::vector<std::string> warnings = collect_warnings(path, manifest);
            if (json_mode) {
                std::string manifest_text = manifest_json(manifest, false);
                while (!manifest_text.empty() &&
                       (manifest_text.back() == '\n' || manifest_text.back() == '\r')) {
                    manifest_text.pop_back();
                }
                std::string output = "{\"schema\":\"mmdm.report/1\",\"mode\":\"manifest\",\"ok\":true,\"manifest_path\":" +
                                     json::quote(path) + ",\"warning_count\":" +
                                     json::integer(static_cast<long long>(warnings.size())) + ",\"warnings\":[";
                for (std::size_t i = 0; i < warnings.size(); ++i) {
                    if (i != 0) output += ",";
                    output += json::quote(warnings[i]);
                }
                output += "],\"manifest\":" + manifest_text + "}";
                result.log.push_back(output);
            } else {
                push_summary_text(result, path, manifest, warnings);
                char buffer[256];
                std::snprintf(buffer, sizeof(buffer), "report: manifest %s summarized (inputs %zu, outputs %zu, warnings %zu)",
                              path.c_str(), manifest.inputs.size(), manifest.outputs.size(), warnings.size());
                result.log.push_back(log_line(LogLevel::Ok, buffer));
            }
            result.ok = true;
            return result;
        }

        // ------------------------------------------------------------------
        // --verify <path>：逐条重算 sha256 与字节数
        // ------------------------------------------------------------------
        if (mode == "verify") {
            const std::string path = get("verify");
            Manifest manifest;
            std::string error;
            if (!read_manifest(path, &manifest, &error)) {
                push_fail(result, json_mode, error);
                if (json_mode) push_json_failure(result, mode, error);
                return result;
            }
            const std::size_t total = manifest.inputs.size() + manifest.outputs.size();
            std::vector<VerifyIssue> issues;
            const bool ok = verify_manifest(path, &issues, &error);
            if (json_mode) {
                std::string output = "{\"schema\":\"mmdm.report/1\",\"mode\":\"verify\",\"ok\":" +
                                     std::string(ok ? "true" : "false") + ",\"manifest_path\":" + json::quote(path) +
                                     ",\"entries_checked\":" + json::integer(static_cast<long long>(total)) +
                                     ",\"entries_failed\":" + json::integer(static_cast<long long>(issues.size())) +
                                     ",\"problems\":[";
                for (std::size_t i = 0; i < issues.size(); ++i) {
                    if (i != 0) output += ",";
                    output += "{\"entry\":" + json::quote(issues[i].entry) + ",\"role\":" + json::quote(issues[i].role) +
                              ",\"path\":" + json::quote(issues[i].path) + ",\"message\":" +
                              json::quote(issues[i].message) + "}";
                }
                output += "]}";
                result.log.push_back(output);
                if (!ok) std::cerr << log_line(LogLevel::Fail, error) << std::endl;
            } else {
                result.log.push_back(log_line(LogLevel::Info, "verify manifest " + path + ": " + std::to_string(total) +
                                                                  " entries (" + std::to_string(manifest.inputs.size()) +
                                                                  " inputs, " + std::to_string(manifest.outputs.size()) +
                                                                  " outputs)"));
                if (ok) {
                    result.log.push_back(log_line(LogLevel::Ok, "report --verify: all sha256 digests and byte counts match"));
                } else {
                    result.log.push_back(log_line(LogLevel::Fail, error));
                    for (const VerifyIssue& issue : issues) {
                        result.log.push_back(log_line(LogLevel::Fail, issue.entry + " role=" + issue.role + " " +
                                                                         issue.path + ": " + issue.message));
                    }
                    std::cerr << log_line(LogLevel::Fail, error) << std::endl;
                }
            }
            result.ok = ok;
            return result;
        }

        // ------------------------------------------------------------------
        // --compose <out.json>：把上游（bake / export_abc 各自写的）manifest 合成一份
        // ------------------------------------------------------------------
        if (mode == "compose") {
            const std::string path = get("compose");
            ComposeOptions options;
            options.output_path = path;
            options.sources = has("from") ? split_csv(get("from")) : std::vector<std::string>();
            if (!has("from")) {
                const std::string message = "--compose needs --from <a.json[,b.json...]> (the manifests written by the "
                                            "upstream operators); a manifest that lists no upstream is not traceable";
                push_fail(result, json_mode, message);
                if (json_mode) push_json_failure(result, mode, message);
                return result;
            }
            std::string entry_error;
            if (has("inputs") && !parse_artifacts(get("inputs"), "inputs", &options.extra_inputs, &entry_error)) {
                push_fail(result, json_mode, entry_error);
                if (json_mode) push_json_failure(result, mode, entry_error);
                return result;
            }
            if (has("outputs") && !parse_artifacts(get("outputs"), "outputs", &options.extra_outputs, &entry_error)) {
                push_fail(result, json_mode, entry_error);
                if (json_mode) push_json_failure(result, mode, entry_error);
                return result;
            }
            if (has("operators")) options.extra_operators = split_csv(get("operators"));
            bool stamp = false;
            if (has("stamp") && !parse_bool_text(get("stamp"), &stamp)) {
                const std::string message = "--stamp expects 1 or 0, got '" + get("stamp") + "'";
                push_fail(result, json_mode, message);
                if (json_mode) push_json_failure(result, mode, message);
                return result;
            }
            options.stamp = stamp;

            std::string compose_error;
            std::string compose_info;
            if (!compose_manifest(options, &compose_error, &compose_info)) {
                push_fail(result, json_mode, compose_error);
                if (json_mode) push_json_failure(result, mode, compose_error);
                return result;
            }
            for (const std::string& line : split_lines(compose_info)) {
                result.log.push_back(log_line(LogLevel::Info, line));
            }

            // 合成完**立刻自校验**：新 manifest 里的路径是相对它自己的目录写的，所以从任何 cwd 都该通过。
            // 不通过说明路径重定位写错了 —— 那就不能对外声称"这份 manifest 可用"。
            std::vector<VerifyIssue> issues;
            std::string verify_error;
            Manifest composed;
            std::string read_error;
            if (!read_manifest(path, &composed, &read_error)) {
                push_fail(result, json_mode, "compose wrote '" + path + "' but it cannot be read back: " + read_error);
                if (json_mode) push_json_failure(result, mode, read_error);
                return result;
            }
            const bool verified = verify_manifest(path, &issues, &verify_error);
            long long written_bytes = 0;
            std::string stat_error;
            file_bytes(path, &written_bytes, &stat_error);
            const std::string digest = sha256_file(path, &verify_error);

            if (json_mode) {
                std::string output = "{\"schema\":\"mmdm.report/1\",\"mode\":\"compose\",\"ok\":" +
                                     std::string(verified ? "true" : "false") + ",\"manifest_path\":" +
                                     json::quote(path) + ",\"manifest_bytes\":" + json::integer(written_bytes) +
                                     ",\"manifest_sha256\":" + json::quote(digest) + ",\"inputs\":" +
                                     json::integer(static_cast<long long>(composed.inputs.size())) +
                                     ",\"outputs\":" + json::integer(static_cast<long long>(composed.outputs.size())) +
                                     ",\"operators\":" + json::integer(static_cast<long long>(composed.operators.size())) +
                                     ",\"verify\":{\"entries_checked\":" +
                                     json::integer(static_cast<long long>(composed.inputs.size() + composed.outputs.size())) +
                                     ",\"entries_failed\":" + json::integer(static_cast<long long>(issues.size())) +
                                     "},\"problems\":[";
                for (std::size_t i = 0; i < issues.size(); ++i) {
                    if (i != 0) output += ",";
                    output += "{\"entry\":" + json::quote(issues[i].entry) + ",\"role\":" + json::quote(issues[i].role) +
                              ",\"path\":" + json::quote(issues[i].path) + ",\"message\":" +
                              json::quote(issues[i].message) + "}";
                }
                output += "]}";
                result.log.push_back(output);
                if (!verified) std::cerr << log_line(LogLevel::Fail, verify_error) << std::endl;
            } else {
                if (verified) {
                    char buffer[512];
                    std::snprintf(buffer, sizeof(buffer),
                                  "report --compose: %s (schema %s, %lld bytes) self-verify PASS (%zu entries)",
                                  path.c_str(), composed.schema.c_str(), written_bytes,
                                  composed.inputs.size() + composed.outputs.size());
                    result.log.push_back(log_line(LogLevel::Ok, buffer));
                } else {
                    result.log.push_back(log_line(LogLevel::Fail, verify_error));
                    for (const VerifyIssue& issue : issues) {
                        result.log.push_back(log_line(LogLevel::Fail, issue.entry + " role=" + issue.role + " " +
                                                                         issue.path + ": " + issue.message));
                    }
                    std::cerr << log_line(LogLevel::Fail, verify_error) << std::endl;
                }
            }
            result.ok = verified;
            return result;
        }

        // ------------------------------------------------------------------
        // --artifacts <manifest.json>：从产物重算 H1（+ 09 的 H2 执行状态）
        // ------------------------------------------------------------------
        if (mode == "artifacts") {
            std::string manifest_path = get("artifacts");
            std::error_code dir_ec;
            if (std::filesystem::is_directory(std::filesystem::u8path(manifest_path), dir_ec)) {
                manifest_path = path_join_text(path_normalize(manifest_path), kManifestFileName);
            }
            Manifest manifest;
            std::string error;
            if (!read_manifest(manifest_path, &manifest, &error)) {
                push_fail(result, json_mode, error);
                if (json_mode) push_json_failure(result, mode, error);
                return result;
            }
            const auto reject = [&](const std::string& message) {
                push_fail(result, json_mode, message);
                if (json_mode) push_json_failure(result, mode, message);
            };

            // 产物从哪里来：model（输入）+ baked_motion（输出，回退到输入里的 motion）。
            const auto find_role = [&](const std::vector<ManifestEntry>& entries, const std::string& role)
                -> const ManifestEntry* {
                for (const ManifestEntry& entry : entries) {
                    if (entry.role == role) return &entry;
                }
                return nullptr;
            };
            std::string model_path = has("model") ? get("model") : std::string();
            if (model_path.empty()) {
                const ManifestEntry* entry = find_role(manifest.inputs, "model");
                if (entry == nullptr) {
                    reject("report --artifacts: the manifest names no input with role 'model', and no --model was "
                           "given: the rigid bodies and the bone hierarchy live in the model, so H1 cannot be "
                           "recomputed from the motions alone");
                    return result;
                }
                model_path = resolve_manifest_path(manifest_path, entry->path);
            }
            std::string samples_path = has("samples") ? get("samples") : std::string();
            std::string motion_path;
            if (samples_path.empty()) {
                const ManifestEntry* entry = find_role(manifest.outputs, "baked_motion");
                if (entry == nullptr) entry = find_role(manifest.inputs, "motion");
                if (entry == nullptr) {
                    reject("report --artifacts: the manifest carries neither an output with role 'baked_motion' nor "
                           "an input with role 'motion', and no --samples was given: H1 needs per-frame world "
                           "matrices to recompute anything");
                    return result;
                }
                motion_path = resolve_manifest_path(manifest_path, entry->path);
            }

            H1Options options;
            options.model_path = model_path;
            options.baked_motion_path = motion_path;
            options.samples_path = samples_path;
            options.fps = manifest.timeline.fps;
            options.start = manifest.timeline.start;
            options.end = manifest.timeline.end;
            options.gravity = std::sqrt(manifest.physics.gravity[0] * manifest.physics.gravity[0] +
                                        manifest.physics.gravity[1] * manifest.physics.gravity[1] +
                                        manifest.physics.gravity[2] * manifest.physics.gravity[2]);
            const auto number = [&](const char* key, double* out) {
                if (!has(key)) return true;
                if (!parse_double_text(get(key), out)) {
                    reject(std::string("--") + key + " expects a number, got '" + get(key) + "'");
                    return false;
                }
                return true;
            };
            if (!number("velocity-limit", &options.velocity_limit)) return result;
            if (!number("converge-limit", &options.converge_limit)) return result;
            if (!number("displacement-limit", &options.displacement_limit)) return result;
            if (!number("penetration-limit", &options.penetration_limit)) return result;
            if (!number("penetration-tolerance", &options.penetration_tolerance)) return result;
            if (has("persistent-frames")) {
                long long value = 0;
                if (!parse_int_text(get("persistent-frames"), &value) || value < 0) {
                    reject("--persistent-frames expects a non-negative integer, got '" + get("persistent-frames") + "'");
                    return result;
                }
                options.persistent_frames_limit = static_cast<int>(value);
            }
            if (has("start")) {
                if (!parse_int_text(get("start"), &options.start)) {
                    reject("--start expects an integer, got '" + get("start") + "'");
                    return result;
                }
            }
            if (has("end")) {
                if (!parse_int_text(get("end"), &options.end)) {
                    reject("--end expects an integer, got '" + get("end") + "'");
                    return result;
                }
            }
            bool absolute_speed = false;
            if (has("absolute-speed") && !parse_bool_text(get("absolute-speed"), &absolute_speed)) {
                reject("--absolute-speed expects 1 or 0, got '" + get("absolute-speed") + "'");
                return result;
            }
            options.rig_relative = !absolute_speed;

            // 适用域（A1）：stability = 七条全判（默认，既有数字不变）；replay = 动画重放，
            // "会停/穿透不持续"两条物理稳定性判据不参与判定（报告里仍然如实列出，绝不显示成 PASS）。
            if (has("h1-mode")) {
                const std::string mode = get("h1-mode");
                if (mode != "stability" && mode != "replay") {
                    reject("--h1-mode expects 'stability' or 'replay', got '" + mode + "'");
                    return result;
                }
                options.mode = mode;
            }

            H1Report h1;
            std::string h1_error;
            if (!compute_h1(options, &h1, &h1_error)) {
                reject(h1_error);
                if (json_mode) push_json_failure(result, mode, h1_error);
                return result;
            }

            bool stamp = false;
            if (has("stamp") && !parse_bool_text(get("stamp"), &stamp)) {
                reject("--stamp expects 1 or 0, got '" + get("stamp") + "'");
                return result;
            }
            bool require_h2 = false;
            if (has("require-h2") && !parse_bool_text(get("require-h2"), &require_h2)) {
                reject("--require-h2 expects 1 or 0, got '" + get("require-h2") + "'");
                return result;
            }
            // H2 的执行状态（票 09 的 h2.json）：不存在 / 读不了 / h2_executed=false / verdict 不是 PASS|FAIL
            // 一律是 NOT_EXECUTED，绝不会变成 pass（见 h2.h 的规则）。
            const H2Status h2 = load_h2_status(manifest_path, has("h2") ? get("h2") : std::string());

            // 退出码策略：默认只由 H1 决定（ADR-0001：H1 硬、H2 松）；--require-h2 打开后 H2 的 FAIL 与
            // NOT_EXECUTED 都要把 rc 打非零（"没执行"最容易被误当成"没问题"，所以它也算失败）。
            const bool h1_pass = h1.verdict == "PASS";
            const bool h2_gate_failed = require_h2 && !(h2.status == "EXECUTED" && h2.verdict == "PASS");
            const bool overall_ok = h1_pass && !h2_gate_failed;

            std::string report_error;
            const std::string digest = sha256_file(manifest_path, &report_error);
            std::string document = "{\"schema\":\"mmdm.report/1\",\"mode\":\"artifacts\",\"ok\":" +
                                   std::string(overall_ok ? "true" : "false") +
                                   ",\"manifest_path\":" + json::quote(manifest_path) +
                                   ",\"manifest_sha256\":" + json::quote(digest) +
                                   // 读的人必须能分辨「这次 rc=0 是因为没问题」还是「因为没开 --require-h2」。
                                   ",\"require_h2\":" + std::string(require_h2 ? "true" : "false") +
                                   ",\"exit_code_policy\":" +
                                   json::quote(require_h2 ? "h1 and h2 (--require-h2)"
                                                          : "h1 only (H2 is reported but does not gate the exit code; "
                                                            "pass --require-h2 1 to also gate on it)");
            if (stamp) document += ",\"generated_at_utc\":" + json::quote(utc_now_iso8601());
            document += ",\"h1\":" + h1_json(h1);
            document += h2_json(h2);
            document += "}";

            if (has("output")) {
                const std::string report_path = get("output");
                std::ofstream out(std::filesystem::u8path(report_path), std::ios::binary | std::ios::trunc);
                if (!out) {
                    reject("cannot open '" + report_path + "' for writing");
                    return result;
                }
                out << document << "\n";
                out.flush();
                if (!out) {
                    reject("failed to write '" + report_path + "'");
                    return result;
                }
            }
            std::string gate_message;
            if (h2_gate_failed) {
                gate_message = "--require-h2 is on and H2 is " +
                               (h2.verdict.empty() || h2.verdict == h2.status ? h2.status
                                                                             : h2.status + "/" + h2.verdict) +
                               ": the exit code is non-zero even though H1 did pass (H2 status '" + h2.status +
                               "', verdict '" + h2.verdict + "')";
            }
            if (json_mode) {
                result.log.push_back(document);
                if (!h1_pass) {
                    std::cerr << log_line(LogLevel::Fail, "H1 FAIL: see the criteria in the report") << std::endl;
                } else if (h2_gate_failed) {
                    std::cerr << log_line(LogLevel::Fail, gate_message) << std::endl;
                }
            } else {
                for (const std::string& line : h1_text_lines(h1)) result.log.push_back(line);
                for (const std::string& line : h2_text_lines(h2)) result.log.push_back(line);
                result.log.push_back(log_line(LogLevel::Info,
                                              std::string("exit code policy: ") +
                                                  (require_h2 ? "H1 and H2 (--require-h2 is on: H2 FAIL or "
                                                                "NOT_EXECUTED also fails the exit code)"
                                                              : "H1 only (H2 is reported but does not gate the exit "
                                                                "code; pass --require-h2 1 to also gate on it)")));
                if (!h1_pass) {
                    std::cerr << log_line(LogLevel::Fail, "H1 FAIL: see the criteria above") << std::endl;
                } else if (h2_gate_failed) {
                    result.log.push_back(log_line(LogLevel::Fail, gate_message));
                    std::cerr << log_line(LogLevel::Fail, gate_message) << std::endl;
                }
                if (has("output")) {
                    result.log.push_back(log_line(LogLevel::Info, "report written to " + get("output")));
                }
            }
            result.ok = overall_ok;
            return result;
        }

        // ------------------------------------------------------------------
        // --write-manifest <out.json>
        // ------------------------------------------------------------------
        const std::string path = get("write-manifest");
        Manifest manifest;
        // 工具自称与版本都取自顶层 CMakeLists.txt 的 project(MikuMikuDream VERSION 0.1.0)：
        // manifest 记录的是"谁产生了这份产物"，两边各写各的名字就会漂（plan §6.1 硬要求 5）。
        manifest.tool.name = kToolName;
        manifest.tool.version = MMDM_VERSION;
        manifest.tool.build_kind = build_kind_text();
        manifest.bullet.version = "2.76";
        manifest.bullet.bt_bullet_version = BT_BULLET_VERSION;

        const auto reject = [&](const std::string& message) {
            push_fail(result, json_mode, message);
            if (json_mode) push_json_failure(result, mode, message);
        };

        double fps = 30.0;
        if (has("fps") && !parse_double_text(get("fps"), &fps)) {
            reject("--fps expects a number, got '" + get("fps") + "'");
            return result;
        }
        if (!(fps > 0.0)) {
            reject("--fps must be positive");
            return result;
        }
        long long start = 0;
        if (has("start") && !parse_int_text(get("start"), &start)) {
            reject("--start expects an integer, got '" + get("start") + "'");
            return result;
        }
        if (!has("end")) {
            reject("--write-manifest requires --end <last frame>");
            return result;
        }
        long long end = 0;
        if (!parse_int_text(get("end"), &end)) {
            reject("--end expects an integer, got '" + get("end") + "'");
            return result;
        }
        if (end < start) {
            reject("--end (" + std::to_string(end) + ") must not be smaller than --start (" + std::to_string(start) + ")");
            return result;
        }
        manifest.conventions.fps = fps;
        manifest.timeline.fps = fps;
        manifest.timeline.start = start;
        manifest.timeline.end = end;
        manifest.timeline.frames = end - start + 1;

        if (!has("profile")) {
            reject("--write-manifest requires --profile <file> (name + version + sha256 are what makes a bake reproducible)");
            return result;
        }
        const std::string profile_path = get("profile");
        std::string hash_error;
        manifest.physics.profile_sha256 = sha256_file(profile_path, &hash_error);
        if (manifest.physics.profile_sha256.empty()) {
            reject("cannot hash --profile " + profile_path + ": " + hash_error);
            return result;
        }
        manifest.physics.profile_name = has("profile-name") ? get("profile-name") : std::string();
        if (manifest.physics.profile_name.empty()) {
            const std::size_t slash = profile_path.find_last_of("/\\");
            const std::string file = slash == std::string::npos ? profile_path : profile_path.substr(slash + 1);
            const std::size_t dot = file.find_last_of('.');
            manifest.physics.profile_name = dot == std::string::npos ? file : file.substr(0, dot);
        }
        manifest.physics.profile_version = 1;
        if (has("profile-version") && !parse_int_text(get("profile-version"), &manifest.physics.profile_version)) {
            reject("--profile-version expects an integer, got '" + get("profile-version") + "'");
            return result;
        }
        manifest.physics.substeps = 1;
        if (has("substeps")) {
            long long substeps = 0;
            if (!parse_int_text(get("substeps"), &substeps)) {
                reject("--substeps expects an integer, got '" + get("substeps") + "'");
                return result;
            }
            manifest.physics.substeps = static_cast<int>(substeps);
        }
        if (has("gravity")) {
            const std::vector<std::string> parts = split_csv(get("gravity"));
            if (parts.size() != 3) {
                reject("--gravity expects x,y,z, got '" + get("gravity") + "'");
                return result;
            }
            for (std::size_t i = 0; i < 3; ++i) {
                if (!parse_double_text(parts[i], &manifest.physics.gravity[i])) {
                    reject("--gravity expects x,y,z, got '" + get("gravity") + "'");
                    return result;
                }
            }
        }

        std::string entry_error;
        if (has("inputs") && !parse_artifacts(get("inputs"), "inputs", &manifest.inputs, &entry_error)) {
            reject(entry_error);
            return result;
        }
        if (has("outputs") && !parse_artifacts(get("outputs"), "outputs", &manifest.outputs, &entry_error)) {
            reject(entry_error);
            return result;
        }
        if (has("operators")) {
            for (const std::string& name : split_csv(get("operators"))) {
                ManifestOperator entry;
                entry.name = name;
                manifest.operators.push_back(entry);
            }
        }

        bool stamp = false;
        if (has("stamp") && !parse_bool_text(get("stamp"), &stamp)) {
            reject("--stamp expects 1 or 0, got '" + get("stamp") + "'");
            return result;
        }
        if (stamp) manifest.generated_at_utc = utc_now_iso8601();

        std::string write_error;
        if (!write_manifest(path, manifest, stamp, &write_error)) {
            reject("cannot write manifest '" + path + "': " + write_error);
            return result;
        }
        long long written_bytes = 0;
        std::string stat_error;
        file_bytes(path, &written_bytes, &stat_error);
        std::string digest_error;
        const std::string digest = sha256_file(path, &digest_error);

        if (json_mode) {
            result.log.push_back("{\"schema\":\"mmdm.report/1\",\"mode\":\"write-manifest\",\"ok\":true,"
                                 "\"manifest_path\":" + json::quote(path) + ",\"manifest_bytes\":" +
                                 json::integer(written_bytes) + ",\"manifest_sha256\":" + json::quote(digest) +
                                 ",\"inputs\":" + json::integer(static_cast<long long>(manifest.inputs.size())) +
                                 ",\"outputs\":" + json::integer(static_cast<long long>(manifest.outputs.size())) +
                                 ",\"stamped\":" + (stamp ? "true" : "false") + "}");
        } else {
            char buffer[512];
            std::snprintf(buffer, sizeof(buffer), "report: wrote manifest %s (%lld bytes, inputs %zu, outputs %zu%s)",
                          path.c_str(), written_bytes, manifest.inputs.size(), manifest.outputs.size(),
                          stamp ? ", stamped" : "");
            result.log.push_back(log_line(LogLevel::Ok, buffer));
        }
        result.ok = true;
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_report_registered = mmdm::add_operator(mmdm::make_report_operator());
}  // namespace
