#include "report/manifest.h"

#include "core/file_ops.h"
#include "io/json_writer.h"
#include "report/json_reader.h"
#include "report/sha256.h"

#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <system_error>

namespace mmdm {
namespace {

using json::Value;

constexpr std::size_t kHashChunk = 1u << 20;   // 1 MiB：真实 VMD 与 ABC 都可能远大于它（体量按政策移除），绝不整读进内存

void set_err(std::string* err, const std::string& message) {
    if (err != nullptr) *err = message;
}

std::filesystem::path fs_path(const std::string& path) {
    // 路径按 UTF-8 解释（Windows 的窄字符 API 用 ANSI 代码页，会把非 ASCII 路径解错）。
    return std::filesystem::u8path(path);
}

std::string leaf_key(const std::string& dotted) {
    const std::size_t dot = dotted.rfind('.');
    return dot == std::string::npos ? dotted : dotted.substr(dot + 1);
}

bool fail_missing(const std::string& manifest_path, const std::string& dotted, std::string* err) {
    set_err(err, "manifest '" + manifest_path + "' is missing required field '" + dotted + "'");
    return false;
}

bool fail_type(const std::string& manifest_path, const std::string& dotted, const char* expected, std::string* err) {
    set_err(err, "manifest '" + manifest_path + "' field '" + dotted + "' must be " + expected);
    return false;
}


bool take_string(const Value& object, const std::string& dotted, const std::string& manifest_path, bool required,
                 std::string* out, std::string* err) {
    const Value* value = object.find(leaf_key(dotted));
    if (value == nullptr) return required ? fail_missing(manifest_path, dotted, err) : true;
    if (!value->is_string()) return fail_type(manifest_path, dotted, "a string", err);
    if (out != nullptr) *out = value->text;
    return true;
}

bool take_int(const Value& object, const std::string& dotted, const std::string& manifest_path, bool required,
              long long* out, std::string* err) {
    const Value* value = object.find(leaf_key(dotted));
    if (value == nullptr) return required ? fail_missing(manifest_path, dotted, err) : true;
    if (!value->is_number() || !value->integral) return fail_type(manifest_path, dotted, "an integer", err);
    if (out != nullptr) *out = value->integer;
    return true;
}

bool take_double(const Value& object, const std::string& dotted, const std::string& manifest_path, bool required,
                 double* out, std::string* err) {
    const Value* value = object.find(leaf_key(dotted));
    if (value == nullptr) return required ? fail_missing(manifest_path, dotted, err) : true;
    if (!value->is_number()) return fail_type(manifest_path, dotted, "a number", err);
    if (out != nullptr) *out = value->number;
    return true;
}

bool take_object(const Value& object, const std::string& dotted, const std::string& manifest_path, bool required,
                 const Value** out, std::string* err) {
    const Value* value = object.find(leaf_key(dotted));
    if (value == nullptr) return required ? fail_missing(manifest_path, dotted, err) : true;
    if (!value->is_object()) return fail_type(manifest_path, dotted, "an object", err);
    if (out != nullptr) *out = value;
    return true;
}

bool take_array(const Value& object, const std::string& dotted, const std::string& manifest_path, bool required,
                const Value** out, std::string* err) {
    const Value* value = object.find(leaf_key(dotted));
    if (value == nullptr) return required ? fail_missing(manifest_path, dotted, err) : true;
    if (!value->is_array()) return fail_type(manifest_path, dotted, "an array", err);
    if (out != nullptr) *out = value;
    return true;
}

bool read_entry(const Value& value, const std::string& manifest_path, const std::string& where, ManifestEntry* out,
                std::string* err) {
    if (!value.is_object()) {
        set_err(err, "manifest '" + manifest_path + "' " + where + " must be an object");
        return false;
    }
    if (!take_string(value, where + ".role", manifest_path, true, &out->role, err)) return false;
    if (!take_string(value, where + ".path", manifest_path, true, &out->path, err)) return false;
    if (!take_string(value, where + ".sha256", manifest_path, true, &out->sha256, err)) return false;
    if (!take_int(value, where + ".bytes", manifest_path, true, &out->bytes, err)) return false;
    if (out->role.empty()) {
        set_err(err, "manifest '" + manifest_path + "' " + where + ".role must not be empty");
        return false;
    }
    if (out->path.empty()) {
        set_err(err, "manifest '" + manifest_path + "' " + where + ".path must not be empty");
        return false;
    }
    if (!is_sha256_hex(out->sha256)) {
        set_err(err, "manifest '" + manifest_path + "' " + where + ".sha256 is not a 64-char lowercase hex digest: '" +
                         out->sha256 + "'");
        return false;
    }
    if (out->bytes < 0) {
        set_err(err, "manifest '" + manifest_path + "' " + where + ".bytes must not be negative");
        return false;
    }
    return true;
}

bool read_operator(const Value& value, const std::string& manifest_path, const std::string& where,
                   ManifestOperator* out, std::string* err) {
    if (!value.is_object()) {
        set_err(err, "manifest '" + manifest_path + "' " + where + " must be an object");
        return false;
    }
    if (!take_string(value, where + ".name", manifest_path, true, &out->name, err)) return false;
    const Value* params = nullptr;
    if (!take_object(value, where + ".params", manifest_path, true, &params, err)) return false;
    for (const auto& kv : params->object) {
        if (!kv.second.is_string()) {
            set_err(err, "manifest '" + manifest_path + "' " + where + ".params." + kv.first + " must be a string");
            return false;
        }
        out->params[kv.first] = kv.second.text;
    }
    return true;
}

bool validate_entries(const std::vector<ManifestEntry>& entries, const std::string& field, std::string* err) {
    for (std::size_t i = 0; i < entries.size(); ++i) {
        const ManifestEntry& entry = entries[i];
        const std::string where = field + "[" + std::to_string(i) + "]";
        if (entry.role.empty()) {
            set_err(err, where + ".role must not be empty");
            return false;
        }
        if (forward_slashes(entry.path).empty()) {
            set_err(err, where + ".path must not be empty");
            return false;
        }
        if (!is_sha256_hex(entry.sha256)) {
            set_err(err, where + ".sha256 is not a 64-char lowercase hex digest: '" + entry.sha256 + "'");
            return false;
        }
        if (entry.bytes < 0) {
            set_err(err, where + ".bytes must not be negative");
            return false;
        }
    }
    return true;
}

bool validate_for_write(const Manifest& manifest, std::string* err) {
    if (manifest.schema != kManifestSchema) {
        set_err(err, "manifest schema must be '" + std::string(kManifestSchema) + "', got '" + manifest.schema + "'");
        return false;
    }
    if (!(manifest.timeline.fps > 0.0) || !std::isfinite(manifest.timeline.fps)) {
        set_err(err, "timeline.fps must be a positive finite number");
        return false;
    }
    if (manifest.timeline.frames != manifest.timeline.end - manifest.timeline.start + 1) {
        set_err(err, "timeline.frames (" + std::to_string(manifest.timeline.frames) + ") != end - start + 1 (" +
                         std::to_string(manifest.timeline.end - manifest.timeline.start + 1) + ")");
        return false;
    }
    if (manifest.physics.profile_name.empty()) {
        set_err(err, "physics.profile_name must not be empty (plan section 6.1 requirement 3)");
        return false;
    }
    if (manifest.physics.profile_version < 1) {
        set_err(err, "physics.profile_version must be >= 1");
        return false;
    }
    if (!is_sha256_hex(manifest.physics.profile_sha256)) {
        set_err(err, "physics.profile_sha256 is not a 64-char lowercase hex digest: '" + manifest.physics.profile_sha256 +
                         "'");
        return false;
    }
    if (manifest.physics.substeps < 1) {
        set_err(err, "physics.substeps must be >= 1");
        return false;
    }
    for (double component : manifest.physics.gravity) {
        if (!std::isfinite(component)) {
            set_err(err, "physics.gravity must be finite");
            return false;
        }
    }
    if (!validate_entries(manifest.inputs, "inputs", err)) return false;
    if (!validate_entries(manifest.outputs, "outputs", err)) return false;
    return true;
}

std::string entry_json(const ManifestEntry& entry) {
    return "{\"role\":" + json::quote(entry.role) + ",\"path\":" + json::quote(forward_slashes(entry.path)) +
           ",\"sha256\":" + json::quote(entry.sha256) + ",\"bytes\":" + json::integer(entry.bytes) + "}";
}

std::string operator_json(const ManifestOperator& op) {
    std::string params = "{";
    bool first = true;
    for (const auto& kv : op.params) {   // std::map：key 已排序 -> 顺序稳定
        if (!first) params += ",";
        first = false;
        params += json::quote(kv.first) + ":" + json::quote(kv.second);
    }
    params += "}";
    return "{\"name\":" + json::quote(op.name) + ",\"params\":" + params + "}";
}

template <typename T, typename Fn>
std::string list_json(const std::vector<T>& items, Fn fn) {
    std::string out = "[";
    for (std::size_t i = 0; i < items.size(); ++i) {
        if (i != 0) out += ",";
        out += fn(items[i]);
    }
    out += "]";
    return out;
}

}  // namespace

std::string forward_slashes(const std::string& path) {
    std::string out = path;
    for (char& c : out) {
        if (c == '\\') c = '/';
    }
    return out;
}

bool is_sha256_hex(const std::string& value) {
    if (value.size() != 64) return false;
    for (char c : value) {
        const bool digit = c >= '0' && c <= '9';
        const bool lower = c >= 'a' && c <= 'f';
        if (!digit && !lower) return false;   // 大写也不接受：哈希文本是逐位比较的
    }
    return true;
}

// std::ifstream 失败之后 Win32 的 last-error 已经被 CRT 覆盖，errno 是这一刻唯一还活着的系统层原因。
std::string errno_detail() {
    const int code = errno;
    if (code == 0) return "系统没有留下错误码";
    return std::string(std::strerror(code)) + "（errno " + std::to_string(code) + "）";
}

std::string sha256_file(const std::string& path, std::string* err) {
    std::ifstream in(fs_path(path), std::ios::binary);
    if (!in) {
        set_err(err, "cannot open '" + path + "' for hashing: " + errno_detail());
        return {};
    }
    Sha256 hash;
    std::vector<char> buffer(kHashChunk);
    while (in) {
        in.read(buffer.data(), static_cast<std::streamsize>(buffer.size()));
        const std::streamsize got = in.gcount();
        if (got > 0) hash.update(buffer.data(), static_cast<std::size_t>(got));
    }
    if (!in.eof()) {
        set_err(err, "failed while reading '" + path + "'");
        return {};
    }
    return hash.hex_digest();
}

bool file_bytes(const std::string& path, long long* out_bytes, std::string* err) {
    std::error_code ec;
    const std::filesystem::path fs = fs_path(path);
    const std::uintmax_t size = std::filesystem::file_size(fs, ec);
    if (ec) {
        const std::string detail = ec.message();
        std::error_code probe;
        const bool exists = std::filesystem::exists(fs, probe);
        const bool directory = exists && std::filesystem::is_directory(fs, probe);
        if (!exists) {
            set_err(err, "file not found: " + path);
        } else if (directory) {
            set_err(err, "not a regular file: " + path);
        } else {
            set_err(err, "cannot stat '" + path + "': " + detail);
        }
        return false;
    }
    if (out_bytes != nullptr) *out_bytes = static_cast<long long>(size);
    return true;
}

bool make_entry(const std::string& role, const std::string& path, ManifestEntry* out, std::string* err) {
    if (out == nullptr) {
        set_err(err, "make_entry: null output");
        return false;
    }
    if (role.empty()) {
        set_err(err, "make_entry: role must not be empty");
        return false;
    }
    const std::string normalized = forward_slashes(path);
    if (normalized.empty()) {
        set_err(err, "make_entry: path must not be empty");
        return false;
    }
    std::string hash_error;
    const std::string digest = sha256_file(normalized, &hash_error);
    if (digest.empty()) {
        set_err(err, "cannot hash '" + normalized + "': " + hash_error);
        return false;
    }
    long long bytes = 0;
    if (!file_bytes(normalized, &bytes, &hash_error)) {
        set_err(err, "cannot stat '" + normalized + "': " + hash_error);
        return false;
    }
    out->role = role;
    out->path = normalized;
    out->sha256 = digest;
    out->bytes = bytes;
    return true;
}

std::string manifest_json(const Manifest& manifest, bool stamp) {
    std::string out;
    out.reserve(1024);
    out += "{\"schema\":" + json::quote(manifest.schema);
    out += ",\"tool\":{\"name\":" + json::quote(manifest.tool.name) +
           ",\"version\":" + json::quote(manifest.tool.version) +
           ",\"build_kind\":" + json::quote(manifest.tool.build_kind) + "}";
    out += ",\"bullet\":{\"version\":" + json::quote(manifest.bullet.version) +
           ",\"bt_bullet_version\":" + json::integer(manifest.bullet.bt_bullet_version) + "}";
    out += ",\"conventions\":{\"coordinate_system\":" + json::quote(manifest.conventions.coordinate_system) +
           ",\"handedness\":" + json::quote(manifest.conventions.handedness) +
           ",\"up_axis\":" + json::quote(manifest.conventions.up_axis) +
           ",\"unit\":" + json::quote(manifest.conventions.unit) +
           ",\"fps\":" + json::number(manifest.conventions.fps) + "}";
    out += ",\"timeline\":{\"fps\":" + json::number(manifest.timeline.fps) +
           ",\"start\":" + json::integer(manifest.timeline.start) +
           ",\"end\":" + json::integer(manifest.timeline.end) +
           ",\"frames\":" + json::integer(manifest.timeline.frames) + "}";
    out += ",\"physics\":{\"profile_name\":" + json::quote(manifest.physics.profile_name) +
           ",\"profile_version\":" + json::integer(manifest.physics.profile_version) +
           ",\"profile_sha256\":" + json::quote(manifest.physics.profile_sha256) +
           ",\"substeps\":" + json::integer(manifest.physics.substeps) +
           ",\"gravity\":[" + json::number(manifest.physics.gravity[0]) + "," +
           json::number(manifest.physics.gravity[1]) + "," + json::number(manifest.physics.gravity[2]) + "]";
    if (manifest.physics.has_start_frame) {
        out += ",\"start_frame\":" + json::integer(manifest.physics.start_frame);
    }
    out += "}";
    out += ",\"inputs\":" + list_json(manifest.inputs, entry_json);
    out += ",\"outputs\":" + list_json(manifest.outputs, entry_json);
    out += ",\"operators\":" + list_json(manifest.operators, operator_json);
    if (stamp) {
        out += ",\"generated_at_utc\":" + json::quote(manifest.generated_at_utc);
    }
    out += "}\n";
    return out;
}

bool write_manifest(const std::string& path, const Manifest& manifest, bool stamp, std::string* err) {
    if (!validate_for_write(manifest, err)) return false;
    const std::string text = manifest_json(manifest, stamp);
    const std::string staging = path + "." + unique_suffix("staging");
    {
        std::ofstream out(fs_path(staging), std::ios::binary | std::ios::trunc);
        if (!out) {
            set_err(err, "cannot open the staging file '" + staging + "' for writing (the target '" + path +
                        "' is untouched): " + errno_detail());
            return false;
        }
        out.write(text.data(), static_cast<std::streamsize>(text.size()));
        out.flush();
        if (!out) {
            set_err(err, "failed while writing the staging file '" + staging + "' (the target '" + path +
                             "' is untouched)");
            std::error_code ignored;
            std::filesystem::remove(fs_path(staging), ignored);
            return false;
        }
    }
    std::error_code rename_error;
    std::filesystem::rename(fs_path(staging), fs_path(path), rename_error);
    if (rename_error) {
        set_err(err, "cannot install '" + path + "': renaming '" + staging + "' failed: " +
                         system_error_text(rename_error));
        std::error_code ignored;
        std::filesystem::remove(fs_path(staging), ignored);
        return false;
    }
    return true;
}

bool read_manifest(const std::string& path, Manifest* out, std::string* err) {
    if (out == nullptr) {
        set_err(err, "read_manifest: null output");
        return false;
    }
    std::ifstream in(fs_path(path), std::ios::binary);
    if (!in) {
        set_err(err, "cannot open manifest '" + path + "' for reading");
        return false;
    }
    std::string text((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());

    Value root;
    std::string parse_error;
    if (!json::parse(text, &root, &parse_error)) {
        set_err(err, "manifest '" + path + "' is not valid JSON: " + parse_error);
        return false;
    }
    if (!root.is_object()) {
        set_err(err, "manifest '" + path + "' must be a JSON object");
        return false;
    }

    Manifest manifest;
    std::string schema;
    if (!take_string(root, "schema", path, true, &schema, err)) return false;
    if (schema != kManifestSchema) {
        set_err(err, "manifest '" + path + "' has unsupported schema '" + schema + "': expected '" +
                         std::string(kManifestSchema) + "'");
        return false;
    }
    manifest.schema = schema;

    const Value* tool = nullptr;
    if (!take_object(root, "tool", path, true, &tool, err)) return false;
    if (!take_string(*tool, "tool.name", path, true, &manifest.tool.name, err)) return false;
    if (!take_string(*tool, "tool.version", path, true, &manifest.tool.version, err)) return false;
    if (!take_string(*tool, "tool.build_kind", path, true, &manifest.tool.build_kind, err)) return false;

    const Value* bullet = nullptr;
    if (!take_object(root, "bullet", path, true, &bullet, err)) return false;
    if (!take_string(*bullet, "bullet.version", path, true, &manifest.bullet.version, err)) return false;
    long long bt_version = 0;
    if (!take_int(*bullet, "bullet.bt_bullet_version", path, true, &bt_version, err)) return false;
    manifest.bullet.bt_bullet_version = static_cast<int>(bt_version);

    const Value* conventions = nullptr;
    if (!take_object(root, "conventions", path, true, &conventions, err)) return false;
    if (!take_string(*conventions, "conventions.coordinate_system", path, true, &manifest.conventions.coordinate_system, err))
        return false;
    if (!take_string(*conventions, "conventions.handedness", path, true, &manifest.conventions.handedness, err))
        return false;
    if (!take_string(*conventions, "conventions.up_axis", path, true, &manifest.conventions.up_axis, err)) return false;
    if (!take_string(*conventions, "conventions.unit", path, true, &manifest.conventions.unit, err)) return false;
    if (!take_double(*conventions, "conventions.fps", path, true, &manifest.conventions.fps, err)) return false;

    const Value* timeline = nullptr;
    if (!take_object(root, "timeline", path, true, &timeline, err)) return false;
    if (!take_double(*timeline, "timeline.fps", path, true, &manifest.timeline.fps, err)) return false;
    if (!take_int(*timeline, "timeline.start", path, true, &manifest.timeline.start, err)) return false;
    if (!take_int(*timeline, "timeline.end", path, true, &manifest.timeline.end, err)) return false;
    if (!take_int(*timeline, "timeline.frames", path, true, &manifest.timeline.frames, err)) return false;
    if (manifest.timeline.frames != manifest.timeline.end - manifest.timeline.start + 1) {
        set_err(err, "manifest '" + path + "' timeline.frames (" + std::to_string(manifest.timeline.frames) +
                         ") != end - start + 1 (" + std::to_string(manifest.timeline.end - manifest.timeline.start + 1) +
                         ")");
        return false;
    }

    const Value* physics = nullptr;
    if (!take_object(root, "physics", path, true, &physics, err)) return false;
    if (!take_string(*physics, "physics.profile_name", path, true, &manifest.physics.profile_name, err)) return false;
    if (!take_int(*physics, "physics.profile_version", path, true, &manifest.physics.profile_version, err)) return false;
    if (!take_string(*physics, "physics.profile_sha256", path, true, &manifest.physics.profile_sha256, err))
        return false;
    if (!is_sha256_hex(manifest.physics.profile_sha256)) {
        set_err(err, "manifest '" + path + "' physics.profile_sha256 is not a 64-char lowercase hex digest: '" +
                         manifest.physics.profile_sha256 + "'");
        return false;
    }
    long long substeps = 0;
    if (!take_int(*physics, "physics.substeps", path, true, &substeps, err)) return false;
    manifest.physics.substeps = static_cast<int>(substeps);
    const Value* gravity = nullptr;
    if (!take_array(*physics, "physics.gravity", path, true, &gravity, err)) return false;
    if (gravity->array.size() != 3) {
        set_err(err, "manifest '" + path + "' physics.gravity must have 3 numbers");
        return false;
    }
    for (std::size_t i = 0; i < 3; ++i) {
        if (!gravity->array[i].is_number()) {
            set_err(err, "manifest '" + path + "' physics.gravity[" + std::to_string(i) + "] must be a number");
            return false;
        }
        manifest.physics.gravity[i] = gravity->array[i].number;
    }
    if (const Value* start_frame = physics->find("start_frame"); start_frame != nullptr) {
        if (!start_frame->is_number()) {
            set_err(err, "manifest '" + path + "' physics.start_frame must be a number");
            return false;
        }
        manifest.physics.has_start_frame = true;
        manifest.physics.start_frame = start_frame->integer;
        if (manifest.physics.start_frame < 0) {
            set_err(err, "manifest '" + path + "' physics.start_frame must not be negative");
            return false;
        }
    }

    const Value* inputs = nullptr;
    if (!take_array(root, "inputs", path, true, &inputs, err)) return false;
    for (std::size_t i = 0; i < inputs->array.size(); ++i) {
        ManifestEntry entry;
        if (!read_entry(inputs->array[i], path, "inputs[" + std::to_string(i) + "]", &entry, err)) return false;
        manifest.inputs.push_back(entry);
    }
    const Value* outputs = nullptr;
    if (!take_array(root, "outputs", path, true, &outputs, err)) return false;
    for (std::size_t i = 0; i < outputs->array.size(); ++i) {
        ManifestEntry entry;
        if (!read_entry(outputs->array[i], path, "outputs[" + std::to_string(i) + "]", &entry, err)) return false;
        manifest.outputs.push_back(entry);
    }
    const Value* operators = nullptr;
    if (!take_array(root, "operators", path, true, &operators, err)) return false;
    for (std::size_t i = 0; i < operators->array.size(); ++i) {
        ManifestOperator op;
        if (!read_operator(operators->array[i], path, "operators[" + std::to_string(i) + "]", &op, err)) return false;
        manifest.operators.push_back(std::move(op));
    }

    // 可选字段，但**存在就必须是字符串**：类型不对不能悄悄放过（读侧不猜）。
    if (!take_string(root, "generated_at_utc", path, false, &manifest.generated_at_utc, err)) return false;

    *out = std::move(manifest);
    return true;
}

std::vector<std::string> manifest_path_candidates(const std::string& manifest_path, const std::string& entry_path) {
    std::vector<std::string> candidates;
    const std::filesystem::path entry = fs_path(forward_slashes(entry_path));
    if (entry.is_absolute()) {
        candidates.push_back(forward_slashes(entry_path));
        return candidates;
    }
    // 顺序 = manifest 所在目录优先（文档跟着产物走），cwd 只作兜底（manifest 与产物不在一起时）。
    std::error_code ec;
    const std::filesystem::path parent = fs_path(manifest_path).parent_path();
    if (!parent.empty()) {
        candidates.push_back(forward_slashes((parent / entry).lexically_normal().u8string()));
    }
    const std::filesystem::path cwd = std::filesystem::current_path(ec);
    const std::string via_cwd = forward_slashes((cwd / entry).lexically_normal().u8string());
    if (candidates.empty() || via_cwd != candidates.back()) candidates.push_back(via_cwd);
    return candidates;
}

std::string resolve_manifest_path(const std::string& manifest_path, const std::string& entry_path) {
    const std::vector<std::string> candidates = manifest_path_candidates(manifest_path, entry_path);
    std::error_code ec;
    for (const std::string& candidate : candidates) {
        if (std::filesystem::exists(fs_path(candidate), ec)) return candidate;
    }
    return candidates.front();
}

bool verify_manifest(const std::string& path, std::vector<VerifyIssue>* issues, std::string* err) {
    Manifest manifest;
    if (!read_manifest(path, &manifest, err)) return false;

    std::vector<VerifyIssue> found;
    std::size_t checked = 0;
    const auto check = [&](const char* group, const std::vector<ManifestEntry>& entries) {
        for (std::size_t i = 0; i < entries.size(); ++i) {
            const ManifestEntry& entry = entries[i];
            ++checked;
            VerifyIssue issue;
            issue.entry = std::string(group) + "[" + std::to_string(i) + "]";
            issue.role = entry.role;
            issue.path = entry.path;

            const std::string resolved = resolve_manifest_path(path, entry.path);
            std::string file_error;
            long long actual_bytes = 0;
            if (!file_bytes(resolved, &actual_bytes, &file_error)) {
                const std::vector<std::string> candidates = manifest_path_candidates(path, entry.path);
                std::string tried;
                if (candidates.size() > 1) tried = " (also tried " + candidates[1] + ")";
                issue.message = file_error + tried + " (recorded " + std::to_string(entry.bytes) + " bytes, sha256 " +
                                entry.sha256 + ")";
                found.push_back(issue);
                continue;
            }
            std::string hash_error;
            const std::string actual_hash = sha256_file(resolved, &hash_error);
            if (actual_hash.empty()) {
                issue.message = hash_error;
                found.push_back(issue);
                continue;
            }
            if (actual_hash != entry.sha256) {
                issue.message = "sha256 mismatch: expected " + entry.sha256 + ", actual " + actual_hash;
                if (actual_bytes != entry.bytes) {
                    issue.message += " (bytes mismatch: expected " + std::to_string(entry.bytes) + ", actual " +
                                     std::to_string(actual_bytes) + ")";
                }
                found.push_back(issue);
                continue;
            }
            if (actual_bytes != entry.bytes) {
                issue.message = "bytes mismatch: expected " + std::to_string(entry.bytes) + ", actual " +
                                std::to_string(actual_bytes) + " (sha256 matches)";
                found.push_back(issue);
            }
        }
    };
    check("inputs", manifest.inputs);
    check("outputs", manifest.outputs);

    if (issues != nullptr) *issues = found;
    if (!found.empty()) {
        set_err(err, "manifest '" + path + "': " + std::to_string(found.size()) + " of " + std::to_string(checked) +
                         " entries failed verification");
        return false;
    }
    return true;
}

std::string utc_now_iso8601() {
    const std::time_t now = std::time(nullptr);
    std::tm utc{};
#ifdef _MSC_VER
    gmtime_s(&utc, &now);
#else
    gmtime_r(&now, &utc);
#endif
    char buffer[32];
    std::snprintf(buffer, sizeof(buffer), "%04d-%02d-%02dT%02d:%02d:%02dZ", utc.tm_year + 1900, utc.tm_mon + 1,
                  utc.tm_mday, utc.tm_hour, utc.tm_min, utc.tm_sec);
    return buffer;
}

}  // namespace mmdm
