#include "physics/physics_profile.h"

#include "operators/registry.h"   // log_line（日志格式全仓库统一；符号在最终链接时由 mmdm_operators 提供）
#include "physics/json_value.h"

#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <sstream>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#endif

namespace mmdm {

const char* const kPhysicsProfileSchema = "mmdm.physics.profile/1";

namespace {

constexpr const char* kNonComposableNote =
    "附加阻尼与子步数 N 不可复合：btRigidBody::applyDamping 的低速死区每步把速度乘一次 factor（不是 pow(factor, dt)），"
    "子步越细、低速死区判定越频繁，同一帧的减速结果随 N 改变；纯阻尼用 pow(1-d, dt)，可以精确复合。";

bool read_text_file(const std::string& path, std::string& out) {
    std::ifstream input(std::filesystem::path(path), std::ios::binary);
    if (!input) return false;
    std::ostringstream buffer;
    buffer << input.rdbuf();
    out = buffer.str();
    return true;
}

bool file_exists(const std::string& path) {
    std::error_code code;
    return std::filesystem::is_regular_file(std::filesystem::path(path), code);
}

// ---- 取值助手：缺字段、类型不对都进 errors，并尽量继续收集后面的问题 ----

const pjson::Value* require_member(const pjson::Value& object, const std::string& path, const char* key,
                                   std::vector<std::string>& errors) {
    const pjson::Value* value = object.find(key);
    if (value == nullptr) {
        errors.push_back(path + "." + key +
                         " is missing: every profile field must be explicit (the loader does not fall back to "
                         "Bullet's engine defaults)");
    }
    return value;
}

bool read_number(const pjson::Value& object, const std::string& path, const char* key, double& out,
                 std::vector<std::string>& errors) {
    const pjson::Value* value = require_member(object, path, key, errors);
    if (value == nullptr) return false;
    if (!value->is_number()) {
        errors.push_back(path + "." + key + ": expected a number, got " + value->kind_name());
        return false;
    }
    out = value->number;
    return true;
}

bool read_int(const pjson::Value& object, const std::string& path, const char* key, int& out,
              std::vector<std::string>& errors) {
    double value = 0.0;
    if (!read_number(object, path, key, value, errors)) return false;
    if (value != static_cast<double>(static_cast<long long>(value))) {
        errors.push_back(path + "." + key + ": expected an integer, got " + std::to_string(value));
        return false;
    }
    out = static_cast<int>(value);
    return true;
}

bool read_bool(const pjson::Value& object, const std::string& path, const char* key, bool& out,
               std::vector<std::string>& errors) {
    const pjson::Value* value = require_member(object, path, key, errors);
    if (value == nullptr) return false;
    if (!value->is_bool()) {
        errors.push_back(path + "." + key + ": expected true/false, got " + value->kind_name());
        return false;
    }
    out = value->boolean;
    return true;
}

bool read_string(const pjson::Value& object, const std::string& path, const char* key, std::string& out,
                 std::vector<std::string>& errors) {
    const pjson::Value* value = require_member(object, path, key, errors);
    if (value == nullptr) return false;
    if (!value->is_string()) {
        errors.push_back(path + "." + key + ": expected a string, got " + value->kind_name());
        return false;
    }
    out = value->text;
    return true;
}

bool read_vec3(const pjson::Value& object, const std::string& path, const char* key, Vec3& out,
               std::vector<std::string>& errors) {
    const pjson::Value* value = require_member(object, path, key, errors);
    if (value == nullptr) return false;
    if (!value->is_array() || value->array.size() != 3) {
        errors.push_back(path + "." + key + ": expected an array of 3 numbers, got " + value->kind_name());
        return false;
    }
    float values[3] = {0.0f, 0.0f, 0.0f};
    for (int i = 0; i < 3; ++i) {
        if (!value->array[static_cast<std::size_t>(i)].is_number()) {
            errors.push_back(path + "." + key + "[" + std::to_string(i) + "]: expected a number");
            return false;
        }
        values[i] = static_cast<float>(value->array[static_cast<std::size_t>(i)].number);
    }
    out = Vec3{values[0], values[1], values[2]};
    return true;
}

const pjson::Value* require_object(const pjson::Value& object, const std::string& path, const char* key,
                                   std::vector<std::string>& errors) {
    const pjson::Value* value = require_member(object, path, key, errors);
    if (value == nullptr) return nullptr;
    if (!value->is_object()) {
        errors.push_back(path + "." + key + ": expected an object, got " + value->kind_name());
        return nullptr;
    }
    return value;
}

void report_unknown_keys(const pjson::Value& object, const std::string& path,
                         const std::vector<std::string>& known, std::vector<std::string>& log) {
    for (const auto& member : object.members) {
        bool is_known = false;
        for (const auto& key : known) {
            if (member.first == key) {
                is_known = true;
                break;
            }
        }
        if (!is_known) {
            log.push_back(log_line(LogLevel::Warn, path + "." + member.first +
                                                     " is not a known profile field and is ignored (typo?)"));
        }
    }
}

}  // namespace

const char* PhysicsProfile::origin_name() const {
    switch (origin) {
    case Origin::BuiltinDefault: return "builtin-default";
    case Origin::FilePath: return "file-path";
    case Origin::EnvProfilesDir: return "MMDM_PROFILES_DIR";
    case Origin::ExeRelativeProfilesDir: return "exe-relative-profiles";
    }
    return "?";
}

bool PhysicsProfile::allows_substeps(int substeps_value) const {
    for (int allowed : allowed_substeps) {
        if (allowed == substeps_value) return true;
    }
    return false;
}

std::string PhysicsProfile::allowed_substeps_text() const {
    std::string out = "[";
    for (std::size_t i = 0; i < allowed_substeps.size(); ++i) {
        if (i != 0) out += ", ";
        out += std::to_string(allowed_substeps[i]);
    }
    out += "]";
    return out;
}

double PhysicsProfile::step_seconds(int substeps_value) const {
    // 时间永远由「整数帧 + 子步号」算出来：这里是一次除法，不做任何累加。
    return 1.0 / (static_cast<double>(frame_rate) * static_cast<double>(substeps_value));
}

const PhysicsProfile& builtin_physics_profile() {
    static const PhysicsProfile profile = [] {
        PhysicsProfile p;
        p.schema = kPhysicsProfileSchema;
        p.name = "stable";
        p.version = "1.0.0";
        p.notes = std::string("内置默认（数值等同于 profiles/stable.json，编译进二进制；只在 --profile 定位失败时用，"
                              "一定会发 [WARN]）。") + kNonComposableNote;
        // ★ 票 09 ★：`数值等同于 profiles/stable.json` 这句话原来**不成立**：结构默认值 solver.split_impulse
        //   是 Bullet 2.76 的引擎默认 true（physics_profile.h:19），而那个文件显式写 false（profiles/README.md
        //   说了为什么）。bake 的缺省路径（bake_operator.cpp:487-495）在**调用方**就地把它对齐成 false，于是
        //   "bake 不给 --profile"（对齐过）与"窗口会话 profile 定位失败"（没对齐，走这里）会得出**两份不同的
        //   结果 —— 而票 09 要的正是"会话默认 = CLI 默认 = 内置的 stable 等价物"。
        //   修在这里（唯一一处"内置默认"的定义处）：让这个对象真的等于那个文件，两边都不再需要各自对齐。
        //   bake 那三行对齐留着不动（成了无害的重复），票 06 的钉子 test_builtin_default_matches_the_named_stable_profile
        //   与票 09 的 test_the_builtin_fallback_is_the_same_profile_as_the_named_one 双向盯着这件事。
        p.solver.split_impulse = false;
        p.origin = PhysicsProfile::Origin::BuiltinDefault;
        return p;
    }();
    return profile;
}

namespace {

// 语义校验（对读进来的文件与内置默认都跑一遍）。
void validate_profile(const PhysicsProfile& profile, std::vector<std::string>& errors) {
    if (profile.schema != kPhysicsProfileSchema) {
        errors.push_back("schema must be \"" + std::string(kPhysicsProfileSchema) + "\", got \"" + profile.schema + "\"");
    }
    if (profile.name.empty()) errors.push_back("name must not be empty");
    if (!(profile.frame_rate > 0.0f)) errors.push_back("frame_rate must be > 0");
    if (profile.allowed_substeps.empty()) {
        errors.push_back("substeps.allowed must not be empty");
    }
    for (std::size_t i = 0; i < profile.allowed_substeps.size(); ++i) {
        if (profile.allowed_substeps[i] < 1) {
            errors.push_back("substeps.allowed[" + std::to_string(i) + "] must be >= 1");
        }
    }
    if (!profile.allows_substeps(profile.substeps)) {
        errors.push_back("substeps.default (" + std::to_string(profile.substeps) +
                         ") must be one of substeps.allowed " + profile.allowed_substeps_text());
    }
    if (profile.solver.iterations < 1) errors.push_back("solver.iterations must be >= 1");
    if (!(profile.erp > 0.0f && profile.erp <= 1.0f)) errors.push_back("erp must be in (0, 1]");
    if (!(profile.erp2 >= 0.0f && profile.erp2 <= 1.0f)) errors.push_back("erp2 must be in [0, 1]");
    if (profile.sleeping.linear_threshold < 0.0f) errors.push_back("sleeping.linear_threshold must be >= 0");
    if (profile.sleeping.angular_threshold_deg < 0.0f) errors.push_back("sleeping.angular_threshold_deg must be >= 0");
    if (!(profile.additional_damping.factor > 0.0f && profile.additional_damping.factor <= 1.0f)) {
        errors.push_back("additional_damping.factor must be in (0, 1]");
    }
    if (profile.additional_damping.linear_threshold_sqr < 0.0f) {
        errors.push_back("additional_damping.linear_threshold_sqr must be >= 0");
    }
    if (profile.additional_damping.angular_threshold_sqr < 0.0f) {
        errors.push_back("additional_damping.angular_threshold_sqr must be >= 0");
    }
}

PhysicsProfileLoad load_from_text(const std::string& text, const std::string& display_path,
                                  PhysicsProfile::Origin origin) {
    PhysicsProfileLoad result;
    pjson::Value root;
    std::string error;
    if (!pjson::parse(text, root, error)) {
        result.errors.push_back(display_path + ": invalid JSON: " + error);
        return result;
    }
    if (!root.is_object()) {
        result.errors.push_back(display_path + ": the top level must be a JSON object");
        return result;
    }

    PhysicsProfile& p = result.profile;
    p.origin = origin;
    p.source_path = origin == PhysicsProfile::Origin::BuiltinDefault ? std::string() : display_path;

    read_string(root, "profile", "schema", p.schema, result.errors);
    read_string(root, "profile", "name", p.name, result.errors);
    read_string(root, "profile", "version", p.version, result.errors);
    read_string(root, "profile", "notes", p.notes, result.errors);

    double frame_rate = 0.0;
    if (read_number(root, "profile", "frame_rate", frame_rate, result.errors)) p.frame_rate = static_cast<float>(frame_rate);

    if (const pjson::Value* substeps = require_object(root, "profile", "substeps", result.errors)) {
        int default_substeps = 0;
        if (read_int(*substeps, "profile.substeps", "default", default_substeps, result.errors)) {
            p.substeps = default_substeps;
        }
        if (const pjson::Value* allowed = require_member(*substeps, "profile.substeps", "allowed", result.errors)) {
            if (!allowed->is_array()) {
                result.errors.push_back("profile.substeps.allowed: expected an array of integers, got " +
                                        std::string(allowed->kind_name()));
            } else {
                p.allowed_substeps.clear();
                for (std::size_t i = 0; i < allowed->array.size(); ++i) {
                    const pjson::Value& item = allowed->array[i];
                    if (!item.is_number()) {
                        result.errors.push_back("profile.substeps.allowed[" + std::to_string(i) + "]: expected a number");
                        continue;
                    }
                    p.allowed_substeps.push_back(static_cast<int>(item.number));
                }
            }
        }
        report_unknown_keys(*substeps, "profile.substeps", {"default", "allowed"}, result.log);
    }

    read_vec3(root, "profile", "gravity", p.gravity, result.errors);

    if (const pjson::Value* solver = require_object(root, "profile", "solver", result.errors)) {
        read_int(*solver, "profile.solver", "iterations", p.solver.iterations, result.errors);
        read_bool(*solver, "profile.solver", "split_impulse", p.solver.split_impulse, result.errors);
        double threshold = 0.0;
        if (read_number(*solver, "profile.solver", "split_impulse_penetration_threshold", threshold, result.errors)) {
            p.solver.split_impulse_penetration_threshold = static_cast<float>(threshold);
        }
        report_unknown_keys(*solver, "profile.solver",
                            {"iterations", "split_impulse", "split_impulse_penetration_threshold"}, result.log);
    }

    double erp = 0.0;
    if (read_number(root, "profile", "erp", erp, result.errors)) p.erp = static_cast<float>(erp);
    double erp2 = 0.0;
    if (read_number(root, "profile", "erp2", erp2, result.errors)) p.erp2 = static_cast<float>(erp2);

    if (const pjson::Value* sleeping = require_object(root, "profile", "sleeping", result.errors)) {
        double linear = 0.0;
        if (read_number(*sleeping, "profile.sleeping", "linear_threshold", linear, result.errors)) {
            p.sleeping.linear_threshold = static_cast<float>(linear);
        }
        double angular = 0.0;
        if (read_number(*sleeping, "profile.sleeping", "angular_threshold_deg", angular, result.errors)) {
            p.sleeping.angular_threshold_deg = static_cast<float>(angular);
        }
        read_bool(*sleeping, "profile.sleeping", "disable_deactivation", p.sleeping.disable_deactivation, result.errors);
        report_unknown_keys(*sleeping, "profile.sleeping",
                            {"linear_threshold", "angular_threshold_deg", "disable_deactivation"}, result.log);
    }

    if (const pjson::Value* damping = require_object(root, "profile", "additional_damping", result.errors)) {
        read_bool(*damping, "profile.additional_damping", "enabled", p.additional_damping.enabled, result.errors);
        double factor = 0.0;
        if (read_number(*damping, "profile.additional_damping", "factor", factor, result.errors)) {
            p.additional_damping.factor = static_cast<float>(factor);
        }
        double linear_sqr = 0.0;
        if (read_number(*damping, "profile.additional_damping", "linear_threshold_sqr", linear_sqr, result.errors)) {
            p.additional_damping.linear_threshold_sqr = static_cast<float>(linear_sqr);
        }
        double angular_sqr = 0.0;
        if (read_number(*damping, "profile.additional_damping", "angular_threshold_sqr", angular_sqr, result.errors)) {
            p.additional_damping.angular_threshold_sqr = static_cast<float>(angular_sqr);
        }
        report_unknown_keys(*damping, "profile.additional_damping",
                            {"enabled", "factor", "linear_threshold_sqr", "angular_threshold_sqr"}, result.log);
    }

    if (const pjson::Value* joints = require_object(root, "profile", "joints", result.errors)) {
        read_bool(*joints, "profile.joints", "disable_collisions_between_linked_bodies",
                  p.joints.disable_collisions_between_linked_bodies, result.errors);
        report_unknown_keys(*joints, "profile.joints", {"disable_collisions_between_linked_bodies"}, result.log);
    }

    report_unknown_keys(root, "profile",
                        {"schema", "name", "version", "notes", "frame_rate", "substeps", "gravity", "solver", "erp",
                         "erp2", "sleeping", "additional_damping", "joints"},
                        result.log);

    if (result.errors.empty()) validate_profile(p, result.errors);
    return result;
}

}  // namespace

PhysicsProfileLoad load_physics_profile_file(const std::string& path) {
    PhysicsProfileLoad result;
    std::string text;
    if (!read_text_file(path, text)) {
        result.errors.push_back("cannot read physics profile file: " + path);
        return result;
    }
    result = load_from_text(text, path, PhysicsProfile::Origin::FilePath);
    if (result.errors.empty()) {
        result.log.insert(result.log.begin(),
                          log_line(LogLevel::Info, "physics profile: " + path + " (name '" + result.profile.name +
                                                       "', schema " + result.profile.schema + ", substeps default " +
                                                       std::to_string(result.profile.substeps) + " allowed " +
                                                       result.profile.allowed_substeps_text() + ")"));
    }
    return result;
}

PhysicsProfileLoad resolve_physics_profile_from(const std::string& name_or_path, const std::string& exe_dir,
                                                const std::string& env_profiles_dir) {
    PhysicsProfileLoad result;

    if (name_or_path.empty()) {
        result.errors.push_back("--profile must not be empty (give a profile name like 'stable', or a path to a .json)");
        return result;
    }

    const bool looks_like_path = name_or_path.find('/') != std::string::npos ||
                                 name_or_path.find('\\') != std::string::npos;
    const bool has_json_suffix = name_or_path.size() > 5 &&
                                 name_or_path.compare(name_or_path.size() - 5, 5, ".json") == 0;

    // ① 值本身是一个存在的文件路径
    if (looks_like_path) {
        if (!file_exists(name_or_path)) {
            result.errors.push_back("physics profile path does not exist: " + name_or_path +
                                    " (a value with a path separator is treated as a path: a typo must not silently "
                                    "fall back to the built-in default)");
            return result;
        }
        PhysicsProfileLoad loaded = load_physics_profile_file(name_or_path);
        loaded.profile.origin = PhysicsProfile::Origin::FilePath;
        return loaded;
    }

    // 名字（允许写成 stable.json）
    std::string name = name_or_path;
    if (has_json_suffix) name = name.substr(0, name.size() - 5);
    const std::string file_name = name + ".json";

    // ② $MMDM_PROFILES_DIR/<name>.json
    if (!env_profiles_dir.empty()) {
        const std::string candidate = (std::filesystem::path(env_profiles_dir) / file_name).string();
        if (file_exists(candidate)) {
            PhysicsProfileLoad loaded = load_physics_profile_file(candidate);
            loaded.profile.origin = PhysicsProfile::Origin::EnvProfilesDir;
            return loaded;
        }
        result.log.push_back(log_line(LogLevel::Warn, "MMDM_PROFILES_DIR is set to '" + env_profiles_dir +
                                                          "' but " + candidate + " does not exist; continuing with the "
                                                          "next lookup step"));
    }

    // ③ <mmdm.exe 所在目录>/../profiles/<name>.json
    if (!exe_dir.empty()) {
        std::error_code code;
        std::filesystem::path candidate =
            std::filesystem::path(exe_dir) / ".." / "profiles" / file_name;
        const std::string display = candidate.lexically_normal().string();
        candidate = std::filesystem::weakly_canonical(candidate, code);
        const std::string resolved = code ? display : candidate.string();
        if (!code && file_exists(resolved)) {
            PhysicsProfileLoad loaded = load_physics_profile_file(resolved);
            loaded.profile.origin = PhysicsProfile::Origin::ExeRelativeProfilesDir;
            return loaded;
        }
        result.log.push_back(log_line(LogLevel::Info, "physics profile '" + name + "': no profiles/" + file_name +
                                                          " next to the executable (checked " + display + ")"));
    }

    // ④ 内置默认（一定要 [WARN]）
    result.profile = builtin_physics_profile();
    result.log.push_back(log_line(
        LogLevel::Warn,
        "unknown physics profile '" + name_or_path + "': no " + file_name +
            " found (checked the executable directory's ../profiles/ and MMDM_PROFILES_DIR); using the built-in "
            "default, NOT a named profile -- the results are then explained by the binary only, not by a file in the "
            "repo. Pass --profile <path/to/profile.json> or put " + file_name + " under profiles/."));
    return result;
}

std::string current_executable_dir() {
#ifdef _WIN32
    std::wstring buffer(4096, L'\0');
    const DWORD length = GetModuleFileNameW(nullptr, buffer.data(), static_cast<DWORD>(buffer.size()));
    if (length == 0 || length >= buffer.size()) return std::string();
    buffer.resize(length);
    const std::filesystem::path path(buffer);
    return path.parent_path().string();
#else
    std::error_code code;
    const std::filesystem::path path = std::filesystem::read_symlink("/proc/self/exe", code);
    if (code) return std::string();
    return path.parent_path().string();
#endif
}

PhysicsProfileLoad resolve_physics_profile(const std::string& name_or_path) {
    const char* env = std::getenv("MMDM_PROFILES_DIR");
    return resolve_physics_profile_from(name_or_path, current_executable_dir(), env == nullptr ? std::string() : env);
}

}  // namespace mmdm
