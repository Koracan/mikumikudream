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

const char* const kPhysicsProfileSchema = "mmdm.physics.profile/2";

namespace {

constexpr const char* kNonComposableNote =
    "additional damping and the substep count N do not compose: the low-speed dead zone of "
    "btRigidBody::applyDamping multiplies the velocity by the factor once per step (not pow(factor, dt)), so "
    "the finer the substeps, the more often that dead zone is hit, and the deceleration of one frame changes "
    "with N; pure damping uses pow(1-d, dt), which does compose exactly.";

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
        p.version = "2.0.0";
        p.notes = std::string("built-in default (its values are the ones of profiles/stable.json; it is compiled "
                              "into the binary, used only when --profile cannot be resolved, and it always emits a "
                              "[WARN]). ") + kNonComposableNote;
        // 内置默认要与 profiles/stable.json 逐字等价（有一条判据按「同一份动作烘出的 VMD 逐位相同」钉着它）：
        // 包括 solver.split_impulse —— Bullet 2.76 的引擎默认是 true，而那份文件写的是 false。
        p.solver.split_impulse = false;
        p.origin = PhysicsProfile::Origin::BuiltinDefault;
        return p;
    }();
    return profile;
}

namespace {

void validate_profile(const PhysicsProfile& profile, std::vector<std::string>& errors) {
    // schema 不在这里判：它的相等比较在读的阶段做（见 load_from_text），否则旧文件的缺字段错误会先把它挡掉。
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
    // 两段长度都是**物理步数**，负值没有意义（0 是合法的：那一段就不跑）。
    if (profile.preroll.blend_steps < 0) errors.push_back("preroll.blend_steps must be >= 0");
    if (profile.preroll.hold_steps < 0) errors.push_back("preroll.hold_steps must be >= 0");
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
    // 格式升版是一次**声明的 breaking change**：schema 只做相等比较，没有迁移。
    // 这一条必须在读的阶段就报，不能留到最后的统一校验：旧版文件同时还缺新字段，缺字段的错误会把
    // 校验挡在门外，调用方看到的就不再是真正的死因（文件是旧版、这个构建要新版）。
    if (const pjson::Value* schema = root.find("schema");
        schema != nullptr && schema->is_string() && schema->text != kPhysicsProfileSchema) {
        result.errors.push_back("schema must be \"" + std::string(kPhysicsProfileSchema) + "\", got \"" +
                                schema->text + "\": that is an old profile version and this build wants the new "
                                "one; an old profile file is refused by name, and there is no migration");
    }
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

    if (const pjson::Value* preroll = require_object(root, "profile", "preroll", result.errors)) {
        read_int(*preroll, "profile.preroll", "blend_steps", p.preroll.blend_steps, result.errors);
        read_int(*preroll, "profile.preroll", "hold_steps", p.preroll.hold_steps, result.errors);
        report_unknown_keys(*preroll, "profile.preroll", {"blend_steps", "hold_steps"}, result.log);
    }

    report_unknown_keys(root, "profile",
                        {"schema", "name", "version", "notes", "frame_rate", "substeps", "gravity", "solver", "erp",
                         "erp2", "sleeping", "additional_damping", "joints", "preroll"},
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

    std::string name = name_or_path;
    if (has_json_suffix) name = name.substr(0, name.size() - 5);
    const std::string file_name = name + ".json";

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

    result.profile = builtin_physics_profile();
    if (is_documented_builtin_profile_name(name_or_path)) {
        // 文档化的拼写（stable / builtin / builtin-mmd）**就是**"用内置等价物"这句话：允许，但必须留一条
        // [WARN] 说清"结果是二进制解释的、不是仓库里某个文件解释的"。
        result.log.push_back(log_line(
            LogLevel::Warn,
            "unknown physics profile '" + name_or_path + "': no " + file_name +
                " found (checked the executable directory's ../profiles/ and MMDM_PROFILES_DIR); using the built-in "
                "default, NOT a named profile -- the results are then explained by the binary only, not by a file in the "
                "repo. Pass --profile <path/to/profile.json> or put " + file_name + " under profiles/."));
        return result;
    }
    // 'none' 在别处是一个**有意义的拼写**（会话与 dump_bones 的"不要物理"），它不是一个 profile 名：
    // 在只认 profile 的入口上它今天静默变成内置默认，那会让"不要物理"看起来像"跑了一个内置世界"。
    if (name_or_path == "none") {
        result.errors.push_back(
            "'none' is not a physics profile: it is the spelling for **no physics** in the session "
            "(mmdm_gui --profile none) and in dump_bones. This entry has its own switch for that (bake: "
            "--physics off); drop --profile to use the repository's named profile instead. There is no "
            "none.json to look for.");
        return result;
    }
    // 别的名字一律**点名拒绝**（T05）：静默退回内置默认会让「名字打错」看起来像「跑成功了」，而且产物里
    // 会记着一个从来没被读过的 profile 名 —— "用内置"必须是一句显式的话（就是上面那几个拼写）。
    result.errors.push_back(
        "unknown physics profile '" + name_or_path + "': no " + file_name +
        " found (checked the executable directory's ../profiles/ and MMDM_PROFILES_DIR) -- a name that is not found "
        "is refused by name, never silently replaced by the built-in default: the run would then be explained by "
        "the binary while its record names a profile that was never read. Pass --profile <path/to/profile.json>, "
        "put " + file_name + " under profiles/, or say 'builtin' (or 'stable' / 'builtin-mmd') to ask for the "
        "built-in equivalent on purpose.");
    return result;
}

// 两段之和的**实用上限**（不是引擎上限）：预滚是**建世界时同步跑掉**的物理步，实测最大的资产
//（206 根骨 / 90 颗刚体 / 69 个关节）约 0.25 ms 一步，十万步已经是 25 秒的纯步进 —— 再长的话一次
// 诊断调用与"卡死"在操作者眼里没有区别，而本仓库已记录的用法都不超过 250 步。超限**点名报错**，
// 不静默接受：静默接受正是这个旋钮唯一能挂住 CI 的方式。
constexpr int kMaxPracticalPrerollSteps = 100000;

bool parse_preroll_override(const std::string& text, int& blend_steps, int& hold_steps, std::string& error) {
    const auto bad = [&error, &text]() {
        error = "--preroll expects <blend_steps>,<hold_steps> (two non-negative integers, both counted in physics "
                "steps; 0 + 0 switches the pre-roll off), got '" +
                text + "'";
        return false;
    };
    const std::size_t comma = text.find(',');
    if (comma == std::string::npos) return bad();
    const auto parse_steps = [](const std::string& part, int& out) {
        if (part.empty()) return false;
        long long value = 0;
        for (char c : part) {
            if (c < '0' || c > '9') return false;   // 只收十进制非负整数：负数、空白、多余逗号都算写错
            value = value * 10 + (c - '0');
            if (value > 1000000000LL) return false;  // 上界只为不让累乘溢出：步数本身没有实际意义上的上限
        }
        out = static_cast<int>(value);
        return true;
    };
    int blend = 0;
    int hold = 0;
    if (!parse_steps(text.substr(0, comma), blend) || !parse_steps(text.substr(comma + 1), hold)) return bad();
    const long long total = static_cast<long long>(blend) + static_cast<long long>(hold);
    if (total > kMaxPracticalPrerollSteps) {
        error = "--preroll " + text + " asks for " + std::to_string(total) + " physics steps (" +
                std::to_string(blend) + " + " + std::to_string(hold) + "), beyond the practical limit of " +
                std::to_string(kMaxPracticalPrerollSteps) +
                " for one world build: the pre-roll is stepped synchronously while the world is built "
                "(measured ~0.25 ms per step on the largest asset in this repository, so the limit is already "
                "about 25 s of pure stepping) and no recorded use here exceeds 250. Lower the value.";
        return false;
    }
    blend_steps = blend;
    hold_steps = hold;
    return true;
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

// 内置默认那份 profile 的**规范文本**：字段全列、顺序固定，供"内置来源"的摘要用。
// （内置默认不是文件，没有字节可 hash；这样「profile 变了 sha 就变」仍然成立，日志里也说清了这一点。）
// 它只有这一份实现：会话（窗口）与烘焙各自算一次这个摘要，两处各写一遍就会漂。
std::string builtin_profile_canonical_text(const PhysicsProfile& profile) {
    char buffer[1024];
    std::snprintf(buffer, sizeof(buffer),
                  "mmdm.builtin.physics.profile/2\nname=%s\nversion=%s\nframe_rate=%.9g\nsubsteps.default=%d\n"
                  "gravity=%.9g,%.9g,%.9g\nsolver.iterations=%d\nsolver.split_impulse=%d\n"
                  "solver.split_impulse_penetration_threshold=%.9g\nerp=%.9g\nerp2=%.9g\n"
                  "sleeping.linear_threshold=%.9g\nsleeping.angular_threshold_deg=%.9g\n"
                  "sleeping.disable_deactivation=%d\nadditional_damping.enabled=%d\n"
                  "additional_damping.factor=%.9g\nadditional_damping.linear_threshold_sqr=%.9g\n"
                  "additional_damping.angular_threshold_sqr=%.9g\n"
                  "joints.disable_collisions_between_linked_bodies=%d\n"
                  "preroll.blend_steps=%d\npreroll.hold_steps=%d\n",
                  profile.name.c_str(), profile.version.c_str(), static_cast<double>(profile.frame_rate),
                  profile.substeps, static_cast<double>(profile.gravity.x), static_cast<double>(profile.gravity.y),
                  static_cast<double>(profile.gravity.z), profile.solver.iterations,
                  profile.solver.split_impulse ? 1 : 0,
                  static_cast<double>(profile.solver.split_impulse_penetration_threshold),
                  static_cast<double>(profile.erp), static_cast<double>(profile.erp2),
                  static_cast<double>(profile.sleeping.linear_threshold),
                  static_cast<double>(profile.sleeping.angular_threshold_deg),
                  profile.sleeping.disable_deactivation ? 1 : 0, profile.additional_damping.enabled ? 1 : 0,
                  static_cast<double>(profile.additional_damping.factor),
                  static_cast<double>(profile.additional_damping.linear_threshold_sqr),
                  static_cast<double>(profile.additional_damping.angular_threshold_sqr),
                  profile.joints.disable_collisions_between_linked_bodies ? 1 : 0,
                  profile.preroll.blend_steps, profile.preroll.hold_steps);
    return std::string(buffer);
}

// 文档化的"用内置等价物"拼写：名字查不到时**只有**这几个允许退回内置默认（命令行的 --profile 解析与
// 所有入口共用这一份名单 —— 名单分两处就会漂）。
bool is_documented_builtin_profile_name(const std::string& name_or_path) {
    return name_or_path == "stable" || name_or_path == "builtin" || name_or_path == "builtin-mmd";
}

PhysicsProfileLoad resolve_physics_profile(const std::string& name_or_path) {
    const char* env = std::getenv("MMDM_PROFILES_DIR");
    return resolve_physics_profile_from(name_or_path, current_executable_dir(), env == nullptr ? std::string() : env);
}

}  // namespace mmdm
