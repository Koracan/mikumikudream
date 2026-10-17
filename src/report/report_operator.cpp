#include "core/flag_scope.h"
#include "core/switch.h"
#include "io/json_writer.h"
#include "operators/registry.h"
#include "report/compose.h"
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

static_assert(BT_BULLET_VERSION == 276, "MikuMikuDream only supports the vendored Bullet 2.76");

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
    // 起始帧不再是例外：世界仍在它上面从该帧的姿态、零速度建起来，但这一帧照常推进 N 个子步。
    if (manifest.physics.has_start_frame) {
        result.log.push_back(log_line(LogLevel::Info,
                                      "physics.start_frame=" + std::to_string(manifest.physics.start_frame) +
                                          ": the physics world is rebuilt at that frame from THAT frame's animated "
                                          "pose with zero velocities, and that frame then advances its substeps like "
                                          "every other visible frame (every visible frame advances N substeps). Its "
                                          "control bones are bit-equal to the authored pose; its physics bones are "
                                          "not"));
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
    Operator op{"report", {kWayExecute, /*writes_edit_data=*/false, /*answer_carries_data=*/false,
                           OperatorVisibility::Visible}};
    op.summary = "read, verify, compare or write a manifest.json (the record of what a bake read and wrote)";
    op.params = {
        {"manifest", false, true, "print a readable summary of this manifest.json. Only --format is honoured; any other flag is refused instead of being ignored", "", ParamType::Text},
        {"verify", false, true,
         "re-hash every input and output this manifest.json names; a mismatch fails the run. Only --format is honoured", "", ParamType::Text},
        {"compose", false, true,
         "combine the manifests of the upstream steps into one manifest for the whole pipeline (--from <a.json[,b.json...]>): paths are rewritten relative to the new manifest and every entry is re-hashed. Only --from, --inputs, --outputs, --operators, --stamp and --format are honoured", "", ParamType::Text},
        {"from", false, true, "comma separated manifest.json files (or directories holding one); only --compose reads it", "", ParamType::Text},
        {"artifacts", false, true,
         "recompute the stability statistics (H1) and the H2 status from the products this manifest.json points at; a directory means <dir>/manifest.json. This is the only entry point that computes H1, and the only one that honours --model, --samples, --output, --h2, --require-h2, --start, --end, the thresholds and --h1-mode", "", ParamType::Text},
        {"output", false, true, "write the machine-readable report (H1 and H2) here; only --artifacts reads it", "", ParamType::Text},
        {"h2", false, true,
         "only --artifacts: path of the H2 result file (default: h2.json next to the manifest, then the working directory). Missing or empty means the report must say NOT_EXECUTED, never pass", "", ParamType::Text},
        {"require-h2", false, true,
         "only --artifacts: off (default) = the result follows H1 only; on = also fail the run when H2 is FAIL or NOT_EXECUTED (NOT_EXECUTED counts as a failure too). The value is recorded in the report as require_h2", "", ParamType::Switch},
        {"samples", false, true,
         "only --artifacts: use this dump_bones JSONL instead of replaying the baked motion", "", ParamType::Text},
        {"model", false, true, "only --artifacts: use this PMX instead of the one the manifest points at", "", ParamType::Text},
        {"velocity-limit", false, true, "only --artifacts: threshold: highest allowed speed in MMD units per second (default: one second of free fall)", "", ParamType::Number},
        {"converge-limit", false, true, "only --artifacts: threshold: highest allowed speed over the last quarter of the frames (default 0.5)", "", ParamType::Number},
        {"displacement-limit", false, true, "only --artifacts: threshold: largest allowed distance from the first frame (default 4 x the model's extent + 1)", "", ParamType::Number},
        {"penetration-limit", false, true, "only --artifacts: threshold: deepest penetration in MMD units (default 1)", "", ParamType::Number},
        {"penetration-tolerance", false, true, "only --artifacts: threshold: depth that counts as a penetration at all (default 0.05)", "", ParamType::Number},
        {"persistent-frames", false, true, "only --artifacts: threshold: longest allowed run of penetrating frames (default 10)", "", ParamType::Integer},
        {"absolute-speed", false, true,
         "only --artifacts: off (default) = judge the convergence on speed relative to the root bone; on = judge it on absolute speed", "", ParamType::Switch},
        {"h1-mode", false, true,
         "only --artifacts: which criteria apply. stability (default) judges all seven; replay is for animation replays, where the two physics stability criteria cannot hold by definition, so they are reported as NOT_APPLICABLE and do not decide the verdict. The thresholds are the same in both modes", "", ParamType::Text},
        {"write-manifest", false, true,
         "write a manifest.json describing --inputs and --outputs. It honours --inputs, --outputs, --profile, --profile-name, --profile-version, --substeps, --gravity, --fps, --start, --end, --operators, --stamp and --format, and refuses any other flag", "", ParamType::Text},
        {"format", false, true, "text (default) or json; every entry point honours it", "", ParamType::Text},
        {"inputs", false, true, "only --compose and --write-manifest: input artifacts to record, as role=path[,role=path...]", "", ParamType::Text},
        {"outputs", false, true, "only --compose and --write-manifest: output artifacts to record, as role=path[,role=path...]", "", ParamType::Text},
        {"profile", false, true, "only --write-manifest (required there): physics profile file; its sha256 goes into the manifest", "", ParamType::Text},
        {"profile-name", false, true, "only --write-manifest: profile name (default: the profile file's name without its extension)", "", ParamType::Text},
        {"profile-version", false, true, "only --write-manifest: profile version, an integer >= 1 (default 1)", "", ParamType::Integer},
        {"substeps", false, true, "only --write-manifest: physics substeps per frame (default 1)", "", ParamType::Integer},
        {"gravity", false, true, "only --write-manifest: gravity vector x,y,z (default 0,-98,0)", "", ParamType::Numbers},
        {"fps", false, true, "only --write-manifest: frames per second of the timeline (default 30)", "", ParamType::Number},
        {"start", false, true, "first frame (default 0); --artifacts uses it as the first frame of the judged range, --write-manifest as the start of the timeline", "", ParamType::Integer},
        {"end", false, true, "last frame, included (required by --write-manifest); --artifacts uses it as the last frame of the judged range", "", ParamType::Integer},
        {"operators", false, true, "only --compose and --write-manifest: comma separated operator names to record", "", ParamType::Text},
        {"stamp", false, true,
         "only --compose, --artifacts and --write-manifest: off (default) = no timestamp; on = also write generated_at_utc (for people, never part of the determinism check)", "", ParamType::Switch},
    };
    op.rules_of_the_way = report_flag_scope_error;
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;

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
            //   --stamp 是**开关**：值由那个类型读；"这一格没点名"走默认值（假），与缺席 / 空串同一条规矩。
            Switch stamp_value = Switch::Off;
            if (has("stamp") && !parse_switch_or_default(get("stamp"), Switch::Off, &stamp_value)) {
                const std::string message = "--stamp expects 1 or 0, got '" + get("stamp") + "'";
                push_fail(result, json_mode, message);
                if (json_mode) push_json_failure(result, mode, message);
                return result;
            }
            options.stamp = stamp_value == Switch::On;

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
            Switch absolute_speed = Switch::Off;
            if (has("absolute-speed") && !parse_switch_or_default(get("absolute-speed"), Switch::Off, &absolute_speed)) {
                reject("--absolute-speed expects 1 or 0, got '" + get("absolute-speed") + "'");
                return result;
            }
            options.rig_relative = absolute_speed != Switch::On;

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

            Switch stamp_value = Switch::Off;
            if (has("stamp") && !parse_switch_or_default(get("stamp"), Switch::Off, &stamp_value)) {
                reject("--stamp expects 1 or 0, got '" + get("stamp") + "'");
                return result;
            }
            const bool stamp = stamp_value == Switch::On;
            Switch require_h2_value = Switch::Off;
            if (has("require-h2") && !parse_switch_or_default(get("require-h2"), Switch::Off, &require_h2_value)) {
                reject("--require-h2 expects 1 or 0, got '" + get("require-h2") + "'");
                return result;
            }
            const bool require_h2 = require_h2_value == Switch::On;
            const H2Status h2 = load_h2_status(manifest_path, has("h2") ? get("h2") : std::string());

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

        const std::string path = get("write-manifest");
        Manifest manifest;
        // manifest 记录的是"谁产生了这份产物"，两边各写各的名字就会漂。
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

        Switch stamp_value = Switch::Off;
        if (has("stamp") && !parse_switch_or_default(get("stamp"), Switch::Off, &stamp_value)) {
            reject("--stamp expects 1 or 0, got '" + get("stamp") + "'");
            return result;
        }
        const bool stamp = stamp_value == Switch::On;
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
