#include "physics/physics_profile_load.h"
#include "core/env.h"
#include "core/log_line.h"
#include "core/text_builder.h"

#include "io/json_reader.h"

#include <charconv>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <sstream>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#endif

namespace mmdm {

namespace {

const char *kind_name(const json::Value &value) {
    switch (value.kind) {
    case json::Value::Kind::Null:
        return "null";
    case json::Value::Kind::Bool:
        return "bool";
    case json::Value::Kind::Number:
        return "number";
    case json::Value::Kind::String:
        return "string";
    case json::Value::Kind::Array:
        return "array";
    case json::Value::Kind::Object:
        return "object";
    }
    return "?";
}

bool read_text_file(const std::string &path, std::string &out) {
    std::ifstream input(std::filesystem::path(path), std::ios::binary);
    if (!input)
        return false;
    std::ostringstream buffer;
    buffer << input.rdbuf();
    out = buffer.str();
    return true;
}

bool file_exists(const std::string &path) {
    std::error_code code;
    return std::filesystem::is_regular_file(std::filesystem::path(path), code);
}

//  The one line that says a value was not a whole number spells it with six decimals, the way it has always been
//  spelled: a profile's load errors are quoted and compared as they are, and the plain number spelling would print
//  1.5 where the sentence's point is that the value is not an integer.
TextBuilder &a_fixed_point(TextBuilder &line, double value) {
    char buffer[400];
    const std::to_chars_result written =
        std::to_chars(buffer, buffer + sizeof(buffer), value, std::chars_format::fixed, 6);
    if (written.ec != std::errc())
        return line.literal("0.000000");
    return line.append(buffer, static_cast<std::size_t>(written.ptr - buffer));
}

TextBuilder &a_field_path(TextBuilder &line, const std::string &path, const char *key) {
    return line.literal(path).literal(".").literal(key);
}

const json::Value *require_member(const json::Value &object, const std::string &path, const char *key,
                                  std::vector<std::string> &errors) {
    const json::Value *value = object.find(key);
    if (value == nullptr) {
        TextBuilder why;
        a_field_path(why, path, key)
            .literal(" is missing: every profile field must be explicit (the loader does "
                     "not fall back to Bullet's engine defaults)");
        errors.push_back(why.take());
    }
    return value;
}

bool read_number(const json::Value &object, const std::string &path, const char *key, double &out,
                 std::vector<std::string> &errors) {
    const json::Value *value = require_member(object, path, key, errors);
    if (value == nullptr)
        return false;
    if (!value->is_number()) {
        TextBuilder why;
        a_field_path(why, path, key).literal(": expected a number, got ").literal(kind_name(*value));
        errors.push_back(why.take());
        return false;
    }
    out = value->number;
    return true;
}

bool read_int(const json::Value &object, const std::string &path, const char *key, int &out,
              std::vector<std::string> &errors) {
    double value = 0.0;
    if (!read_number(object, path, key, value, errors))
        return false;
    if (value != static_cast<double>(static_cast<long long>(value))) {
        TextBuilder why;
        a_field_path(why, path, key).literal(": expected an integer, got ");
        a_fixed_point(why, value);
        errors.push_back(why.take());
        return false;
    }
    out = static_cast<int>(value);
    return true;
}

bool read_bool(const json::Value &object, const std::string &path, const char *key, bool &out,
               std::vector<std::string> &errors) {
    const json::Value *value = require_member(object, path, key, errors);
    if (value == nullptr)
        return false;
    if (!value->is_bool()) {
        TextBuilder why;
        a_field_path(why, path, key).literal(": expected true/false, got ").literal(kind_name(*value));
        errors.push_back(why.take());
        return false;
    }
    out = value->boolean;
    return true;
}

bool read_string(const json::Value &object, const std::string &path, const char *key, std::string &out,
                 std::vector<std::string> &errors) {
    const json::Value *value = require_member(object, path, key, errors);
    if (value == nullptr)
        return false;
    if (!value->is_string()) {
        TextBuilder why;
        a_field_path(why, path, key).literal(": expected a string, got ").literal(kind_name(*value));
        errors.push_back(why.take());
        return false;
    }
    out = value->text;
    return true;
}

bool read_vec3(const json::Value &object, const std::string &path, const char *key, Vec3 &out,
               std::vector<std::string> &errors) {
    const json::Value *value = require_member(object, path, key, errors);
    if (value == nullptr)
        return false;
    if (!value->is_array() || value->array.size() != 3) {
        TextBuilder why;
        a_field_path(why, path, key).literal(": expected an array of 3 numbers, got ").literal(kind_name(*value));
        errors.push_back(why.take());
        return false;
    }
    float values[3] = {0.0f, 0.0f, 0.0f};
    for (int i = 0; i < 3; ++i) {
        if (!value->array[static_cast<std::size_t>(i)].is_number()) {
            TextBuilder why;
            a_field_path(why, path, key).literal("[").integer(i).literal("]: expected a number");
            errors.push_back(why.take());
            return false;
        }
        values[i] = static_cast<float>(value->array[static_cast<std::size_t>(i)].number);
    }
    out = Vec3{values[0], values[1], values[2]};
    return true;
}

//   The four numbers of a curve, each under the field name that names it and beside the cell it lands in: one table, so
//   the reader and the list of names the loader accepts cannot drift apart.
struct CurveField {
    const char *name;
    std::uint8_t InterpolationCurve::*cell;
};

constexpr CurveField kPrerollCurveFields[4] = {
    {"curve_x1", &InterpolationCurve::x1},
    {"curve_y1", &InterpolationCurve::y1},
    {"curve_x2", &InterpolationCurve::x2},
    {"curve_y2", &InterpolationCurve::y2},
};

bool read_curve(const json::Value &object, const std::string &path, InterpolationCurve &out,
                std::vector<std::string> &errors) {
    bool read = true;
    for (const CurveField &field : kPrerollCurveFields) {
        int value = 0;
        if (!read_int(object, path, field.name, value, errors)) {
            read = false;
            continue;
        }
        if (value < 0 || value > kCurveByteMaximum) {
            errors.push_back(TextBuilder()
                                 .literal(path)
                                 .literal(".")
                                 .literal(field.name)
                                 .literal(": expected an integer in [0, ")
                                 .integer(kCurveByteMaximum)
                                 .literal("], got ")
                                 .integer(value)
                                 .take());
            read = false;
            continue;
        }
        out.*field.cell = static_cast<std::uint8_t>(value);
    }
    return read;
}

//   The start is one name out of the closed set the profile layer spells: a name outside it, and a name that is not a
//   string, are both refused by the whole set rather than read as a fourth start.
bool read_seed(const json::Value &object, const std::string &path, PrerollSeed &out, std::vector<std::string> &errors) {
    const json::Value *value = require_member(object, path, "seed", errors);
    if (value == nullptr)
        return false;
    if (!value->is_string()) {
        TextBuilder why;
        a_field_path(why, path, "seed")
            .literal(": expected one of ")
            .literal(preroll_seed_names_text())
            .literal(", got ")
            .literal(kind_name(*value));
        errors.push_back(why.take());
        return false;
    }
    if (!preroll_seed_named(value->text, &out)) {
        TextBuilder why;
        a_field_path(why, path, "seed")
            .literal(": expected one of ")
            .literal(preroll_seed_names_text())
            .literal(", got '")
            .literal(value->text)
            .literal("'");
        errors.push_back(why.take());
        return false;
    }
    return true;
}

const json::Value *require_object(const json::Value &object, const std::string &path, const char *key,
                                  std::vector<std::string> &errors) {
    const json::Value *value = require_member(object, path, key, errors);
    if (value == nullptr)
        return nullptr;
    if (!value->is_object()) {
        TextBuilder why;
        a_field_path(why, path, key).literal(": expected an object, got ").literal(kind_name(*value));
        errors.push_back(why.take());
        return nullptr;
    }
    return value;
}

void report_unknown_keys(const json::Value &object, const std::string &path, const std::vector<std::string> &known,
                         std::vector<std::string> &log) {
    for (const auto &member : object.object) {
        bool is_known = false;
        for (const auto &key : known) {
            if (member.first == key) {
                is_known = true;
                break;
            }
        }
        if (!is_known) {
            TextBuilder line;
            log_line(line, LogLevel::Warn)
                .literal(path)
                .literal(".")
                .literal(member.first)
                .literal(" is not a known profile field and is ignored (typo?)");
            log.push_back(line.take());
        }
    }
}

}

namespace {

void validate_profile(const PhysicsProfile &profile, std::vector<std::string> &errors) {
    if (profile.name.empty())
        errors.push_back("name must not be empty");
    if (!(profile.frame_rate > 0.0f))
        errors.push_back("frame_rate must be > 0");
    if (profile.allowed_substeps.empty()) {
        errors.push_back("substeps.allowed must not be empty");
    }
    for (std::size_t i = 0; i < profile.allowed_substeps.size(); ++i) {
        if (profile.allowed_substeps[i] < 1) {
            errors.push_back(TextBuilder()
                                 .literal("substeps.allowed[")
                                 .integer(static_cast<long long>(i))
                                 .literal("] must be >= 1")
                                 .take());
        }
    }
    if (!profile.allows_substeps(profile.substeps)) {
        errors.push_back(TextBuilder()
                             .literal("substeps.default (")
                             .integer(profile.substeps)
                             .literal(") must be one of substeps.allowed ")
                             .literal(profile.allowed_substeps_text())
                             .take());
    }
    if (profile.solver.iterations < 1)
        errors.push_back("solver.iterations must be >= 1");
    if (!(profile.erp > 0.0f && profile.erp <= 1.0f))
        errors.push_back("erp must be in (0, 1]");
    if (!(profile.erp2 >= 0.0f && profile.erp2 <= 1.0f))
        errors.push_back("erp2 must be in [0, 1]");
    if (profile.sleeping.linear_threshold < 0.0f)
        errors.push_back("sleeping.linear_threshold must be >= 0");
    if (profile.sleeping.angular_threshold_deg < 0.0f)
        errors.push_back("sleeping.angular_threshold_deg must be >= 0");
    if (!(profile.additional_damping.factor > 0.0f && profile.additional_damping.factor <= 1.0f)) {
        errors.push_back("additional_damping.factor must be in (0, 1]");
    }
    if (profile.additional_damping.linear_threshold_sqr < 0.0f) {
        errors.push_back("additional_damping.linear_threshold_sqr must be >= 0");
    }
    if (profile.additional_damping.angular_threshold_sqr < 0.0f) {
        errors.push_back("additional_damping.angular_threshold_sqr must be >= 0");
    }
    if (profile.preroll.blend_steps < 0)
        errors.push_back("preroll.blend_steps must be >= 0");
    if (profile.preroll.hold_steps < 0)
        errors.push_back("preroll.hold_steps must be >= 0");
}

PhysicsProfileLoad load_from_text(const std::string &text, const std::string &display_path,
                                  PhysicsProfile::Origin origin) {
    PhysicsProfileLoad result;
    json::Value root;
    std::string error;
    if (!json::parse(text, &root, &error)) {
        result.errors.push_back(TextBuilder().literal(display_path).literal(": invalid JSON: ").literal(error).take());
        return result;
    }
    if (!root.is_object()) {
        result.errors.push_back(
            TextBuilder().literal(display_path).literal(": the top level must be a JSON object").take());
        return result;
    }

    PhysicsProfile &p = result.profile;
    p.origin = origin;
    p.source_path = origin == PhysicsProfile::Origin::BuiltinDefault ? std::string() : display_path;

    read_string(root, "profile", "name", p.name, result.errors);

    double frame_rate = 0.0;
    if (read_number(root, "profile", "frame_rate", frame_rate, result.errors))
        p.frame_rate = static_cast<float>(frame_rate);

    if (const json::Value *substeps = require_object(root, "profile", "substeps", result.errors)) {
        int default_substeps = 0;
        if (read_int(*substeps, "profile.substeps", "default", default_substeps, result.errors)) {
            p.substeps = default_substeps;
        }
        if (const json::Value *allowed = require_member(*substeps, "profile.substeps", "allowed", result.errors)) {
            if (!allowed->is_array()) {
                result.errors.push_back(TextBuilder()
                                            .literal("profile.substeps.allowed: expected an array of integers, got ")
                                            .literal(kind_name(*allowed))
                                            .take());
            } else {
                p.allowed_substeps.clear();
                for (std::size_t i = 0; i < allowed->array.size(); ++i) {
                    const json::Value &item = allowed->array[i];
                    if (!item.is_number()) {
                        result.errors.push_back(TextBuilder()
                                                    .literal("profile.substeps.allowed[")
                                                    .integer(static_cast<long long>(i))
                                                    .literal("]: expected a number")
                                                    .take());
                        continue;
                    }
                    p.allowed_substeps.push_back(static_cast<int>(item.number));
                }
            }
        }
        report_unknown_keys(*substeps, "profile.substeps", {"default", "allowed"}, result.log);
    }

    if (root.find("gravity") != nullptr) {
        result.declares_gravity = true;
        read_vec3(root, "profile", "gravity", result.gravity, result.errors);
    }

    if (const json::Value *solver = require_object(root, "profile", "solver", result.errors)) {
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
    if (read_number(root, "profile", "erp", erp, result.errors))
        p.erp = static_cast<float>(erp);
    double erp2 = 0.0;
    if (read_number(root, "profile", "erp2", erp2, result.errors))
        p.erp2 = static_cast<float>(erp2);

    if (const json::Value *sleeping = require_object(root, "profile", "sleeping", result.errors)) {
        double linear = 0.0;
        if (read_number(*sleeping, "profile.sleeping", "linear_threshold", linear, result.errors)) {
            p.sleeping.linear_threshold = static_cast<float>(linear);
        }
        double angular = 0.0;
        if (read_number(*sleeping, "profile.sleeping", "angular_threshold_deg", angular, result.errors)) {
            p.sleeping.angular_threshold_deg = static_cast<float>(angular);
        }
        read_bool(*sleeping, "profile.sleeping", "disable_deactivation", p.sleeping.disable_deactivation,
                  result.errors);
        report_unknown_keys(*sleeping, "profile.sleeping",
                            {"linear_threshold", "angular_threshold_deg", "disable_deactivation"}, result.log);
    }

    if (const json::Value *damping = require_object(root, "profile", "additional_damping", result.errors)) {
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

    if (const json::Value *joints = require_object(root, "profile", "joints", result.errors)) {
        read_bool(*joints, "profile.joints", "disable_collisions_between_linked_bodies",
                  p.joints.disable_collisions_between_linked_bodies, result.errors);
        report_unknown_keys(*joints, "profile.joints", {"disable_collisions_between_linked_bodies"}, result.log);
    }

    if (const json::Value *preroll = require_object(root, "profile", "preroll", result.errors)) {
        read_seed(*preroll, "profile.preroll", p.preroll.seed, result.errors);
        read_int(*preroll, "profile.preroll", "blend_steps", p.preroll.blend_steps, result.errors);
        read_int(*preroll, "profile.preroll", "hold_steps", p.preroll.hold_steps, result.errors);
        read_curve(*preroll, "profile.preroll", p.preroll.curve, result.errors);
        std::vector<std::string> known = {"seed", "blend_steps", "hold_steps"};
        for (const CurveField &field : kPrerollCurveFields)
            known.push_back(field.name);
        report_unknown_keys(*preroll, "profile.preroll", known, result.log);
    }

    report_unknown_keys(root, "profile",
                        {"name", "frame_rate", "substeps", "gravity", "solver", "erp", "erp2", "sleeping",
                         "additional_damping", "joints", "preroll"},
                        result.log);

    if (result.errors.empty())
        validate_profile(p, result.errors);
    return result;
}

}

PhysicsProfileLoad load_physics_profile_file(const std::string &path) {
    PhysicsProfileLoad result;
    std::string text;
    if (!read_text_file(path, text)) {
        result.errors.push_back(TextBuilder().literal("cannot read physics profile file: ").literal(path).take());
        return result;
    }
    result = load_from_text(text, path, PhysicsProfile::Origin::FilePath);
    if (result.errors.empty()) {
        TextBuilder line;
        log_line(line, LogLevel::Info)
            .literal("physics profile: ")
            .literal(path)
            .literal(" (name '")
            .literal(result.profile.name)
            .literal("', substeps default ")
            .integer(result.profile.substeps)
            .literal(" allowed ")
            .literal(result.profile.allowed_substeps_text())
            .literal(")");
        result.log.insert(result.log.begin(), line.take());
    }
    return result;
}

PhysicsProfileLoad resolve_physics_profile_from(const std::string &name_or_path, const std::string &exe_dir,
                                                const std::string &env_profiles_dir) {
    PhysicsProfileLoad result;

    if (name_or_path.empty()) {
        result.errors.push_back(
            "--profile must not be empty (give a profile name like 'stable', or a path to a .json)");
        return result;
    }

    const bool looks_like_path =
        name_or_path.find('/') != std::string::npos || name_or_path.find('\\') != std::string::npos;
    const bool has_json_suffix =
        name_or_path.size() > 5 && name_or_path.compare(name_or_path.size() - 5, 5, ".json") == 0;

    if (looks_like_path) {
        if (!file_exists(name_or_path)) {
            result.errors.push_back(TextBuilder()
                                        .literal("physics profile path does not exist: ")
                                        .literal(name_or_path)
                                        .literal(" (a value with a path separator is treated as a path: a typo must "
                                                 "not silently fall back to the built-in default)")
                                        .take());
            return result;
        }
        PhysicsProfileLoad loaded = load_physics_profile_file(name_or_path);
        loaded.profile.origin = PhysicsProfile::Origin::FilePath;
        return loaded;
    }

    std::string name = name_or_path;
    if (has_json_suffix)
        name = name.substr(0, name.size() - 5);
    const std::string file_name = TextBuilder().literal(name).literal(".json").take();

    if (!env_profiles_dir.empty()) {
        const std::string candidate = (std::filesystem::path(env_profiles_dir) / file_name).string();
        if (file_exists(candidate)) {
            PhysicsProfileLoad loaded = load_physics_profile_file(candidate);
            loaded.profile.origin = PhysicsProfile::Origin::EnvProfilesDir;
            return loaded;
        }
        TextBuilder line;
        log_line(line, LogLevel::Warn)
            .literal("MMDM_PROFILES_DIR is set to '")
            .literal(env_profiles_dir)
            .literal("' but ")
            .literal(candidate)
            .literal(" does not exist; continuing with the next lookup step");
        result.log.push_back(line.take());
    }

    if (!exe_dir.empty()) {
        std::error_code code;
        std::filesystem::path candidate = std::filesystem::path(exe_dir) / ".." / "profiles" / file_name;
        const std::string display = candidate.lexically_normal().string();
        candidate = std::filesystem::weakly_canonical(candidate, code);
        const std::string resolved = code ? display : candidate.string();
        if (!code && file_exists(resolved)) {
            PhysicsProfileLoad loaded = load_physics_profile_file(resolved);
            loaded.profile.origin = PhysicsProfile::Origin::ExeRelativeProfilesDir;
            return loaded;
        }
        TextBuilder line;
        log_line(line, LogLevel::Info)
            .literal("physics profile '")
            .literal(name)
            .literal("': no profiles/")
            .literal(file_name)
            .literal(" next to the executable (checked ")
            .literal(display)
            .literal(")");
        result.log.push_back(line.take());
    }

    result.profile = builtin_physics_profile();
    if (is_documented_builtin_profile_name(name_or_path)) {
        TextBuilder line;
        log_line(line, LogLevel::Warn)
            .literal("unknown physics profile '")
            .literal(name_or_path)
            .literal("': no ")
            .literal(file_name)
            .literal(" found (checked the executable directory's ../profiles/ and MMDM_PROFILES_DIR); using the "
                     "built-in default, NOT a named profile -- the results are then explained by the binary only, not "
                     "by a file in the repo. Pass --profile <path/to/profile.json> or put ")
            .literal(file_name)
            .literal(" under profiles/.");
        result.log.push_back(line.take());
        return result;
    }
    if (name_or_path == "none") {
        result.errors.push_back(
            "'none' is not a physics profile: it is the spelling for **no physics** in the session "
            "(mmdm_gui --profile none) and in dump_bones. To run this session without physics, turn it off in"
            " the session itself (the _switch_physics entry); drop --profile to use the repository's named"
            " profile instead. There is no none.json to look for.");
        return result;
    }
    result.errors.push_back(
        TextBuilder()
            .literal("unknown physics profile '")
            .literal(name_or_path)
            .literal("': no ")
            .literal(file_name)
            .literal(" found (checked the executable directory's ../profiles/ and MMDM_PROFILES_DIR) -- a name that is "
                     "not found is refused by name, never silently replaced by the built-in default: the run would "
                     "then be explained by the binary while its record names a profile that was never read. Pass "
                     "--profile <path/to/profile.json>, put ")
            .literal(file_name)
            .literal(" under profiles/, or say 'builtin' (or 'stable' / 'builtin-mmd') to ask for the built-in "
                     "equivalent on purpose.")
            .take());
    return result;
}

std::string current_executable_dir() {
#ifdef _WIN32
    std::wstring buffer(4096, L'\0');
    const DWORD length = GetModuleFileNameW(nullptr, buffer.data(), static_cast<DWORD>(buffer.size()));
    if (length == 0 || length >= buffer.size())
        return std::string();
    buffer.resize(length);
    const std::filesystem::path path(buffer);
    return path.parent_path().string();
#else
    std::error_code code;
    const std::filesystem::path path = std::filesystem::read_symlink("/proc/self/exe", code);
    if (code)
        return std::string();
    return path.parent_path().string();
#endif
}

PhysicsProfileLoad resolve_physics_profile(const std::string &name_or_path) {
    const char *env = mmdm::environment("MMDM_PROFILES_DIR");
    return resolve_physics_profile_from(name_or_path, current_executable_dir(), env == nullptr ? std::string() : env);
}

}
