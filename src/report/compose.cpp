#include "report/compose.h"
#include "report/paths.h"

#include <algorithm>
#include <cstdio>
#include <filesystem>
#include <set>

namespace mmdm {
namespace {

std::string jstr(const std::string& value) { return "\"" + value + "\""; }

std::string number_text(double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.17g", value);
    return buffer;
}

std::string cwd_text() {
    std::error_code ec;
    const std::filesystem::path cwd = std::filesystem::current_path(ec);
    if (ec) return std::string(".");
    return path_normalize(cwd.generic_string());
}

bool same_manifest_header(const Manifest& a, const Manifest& b, std::string* err) {
    const auto fail = [&](const std::string& field, const std::string& left, const std::string& right) {
        *err = "compose: the source manifests disagree on " + field + ": " + jstr(left) + " vs " + jstr(right) +
               " -- they do not describe one run, so merging them would produce a manifest that is false about "
               "at least one of them. Re-run the pipeline from a single set of inputs instead.";
        return false;
    };
    if (a.tool.name != b.tool.name) return fail("tool.name", a.tool.name, b.tool.name);
    if (a.tool.version != b.tool.version) return fail("tool.version", a.tool.version, b.tool.version);
    if (a.tool.build_kind != b.tool.build_kind) return fail("tool.build_kind", a.tool.build_kind, b.tool.build_kind);
    if (a.bullet.version != b.bullet.version) return fail("bullet.version", a.bullet.version, b.bullet.version);
    if (a.bullet.bt_bullet_version != b.bullet.bt_bullet_version) {
        return fail("bullet.bt_bullet_version", std::to_string(a.bullet.bt_bullet_version),
                    std::to_string(b.bullet.bt_bullet_version));
    }
    if (a.conventions.coordinate_system != b.conventions.coordinate_system) {
        return fail("conventions.coordinate_system", a.conventions.coordinate_system, b.conventions.coordinate_system);
    }
    if (a.conventions.handedness != b.conventions.handedness) {
        return fail("conventions.handedness", a.conventions.handedness, b.conventions.handedness);
    }
    if (a.conventions.up_axis != b.conventions.up_axis) return fail("conventions.up_axis", a.conventions.up_axis,
                                                                   b.conventions.up_axis);
    if (a.conventions.unit != b.conventions.unit) return fail("conventions.unit", a.conventions.unit, b.conventions.unit);
    if (a.conventions.fps != b.conventions.fps) {
        return fail("conventions.fps", number_text(a.conventions.fps), number_text(b.conventions.fps));
    }
    if (a.timeline.fps != b.timeline.fps) {
        return fail("timeline.fps", number_text(a.timeline.fps), number_text(b.timeline.fps));
    }
    if (a.timeline.start != b.timeline.start) {
        return fail("timeline.start", std::to_string(a.timeline.start), std::to_string(b.timeline.start));
    }
    if (a.timeline.end != b.timeline.end) {
        return fail("timeline.end", std::to_string(a.timeline.end), std::to_string(b.timeline.end));
    }
    if (a.timeline.frames != b.timeline.frames) {
        return fail("timeline.frames", std::to_string(a.timeline.frames), std::to_string(b.timeline.frames));
    }
    if (a.physics.profile_name != b.physics.profile_name) {
        return fail("physics.profile_name", a.physics.profile_name, b.physics.profile_name);
    }
    if (a.physics.profile_version != b.physics.profile_version) {
        return fail("physics.profile_version", std::to_string(a.physics.profile_version),
                    std::to_string(b.physics.profile_version));
    }
    if (a.physics.profile_sha256 != b.physics.profile_sha256) {
        return fail("physics.profile_sha256", a.physics.profile_sha256, b.physics.profile_sha256);
    }
    if (a.physics.substeps != b.physics.substeps) {
        return fail("physics.substeps", std::to_string(a.physics.substeps), std::to_string(b.physics.substeps));
    }
    for (int i = 0; i < 3; ++i) {
        if (a.physics.gravity[i] != b.physics.gravity[i]) {
            return fail("physics.gravity", number_text(a.physics.gravity[i]), number_text(b.physics.gravity[i]));
        }
    }
    // 起始帧是**每一次调用的输入**，所以它也是"这两份是不是同一次运行"的一部分。两边都记了就必须
    // 一致；只有一边记了不算矛盾 —— 不记 = 没声称（export_abc 的 manifest 就不记它，理由在 manifest.h：
    // 让不认识的写入方写个 0 才是把"没记过"伪装成"起始帧是 0"）。
    if (a.physics.has_start_frame && b.physics.has_start_frame &&
        a.physics.start_frame != b.physics.start_frame) {
        return fail("physics.start_frame", std::to_string(a.physics.start_frame),
                    std::to_string(b.physics.start_frame));
    }
    // **完整有效输入集**逐项比较：只在预滚长度上（或只在任何一项上）不同的两份产物不是同一份产物。
    // 同样只比两边都记过的那一份：没记过的 manifest 没声称过这些值。
    if (a.physics_inputs.recorded && b.physics_inputs.recorded) {
        const ManifestPhysicsInputs& left = a.physics_inputs;
        const ManifestPhysicsInputs& right = b.physics_inputs;
        if (left.profile_name != right.profile_name) {
            return fail("physics_inputs.profile_name", left.profile_name, right.profile_name);
        }
        if (left.profile_version != right.profile_version) {
            return fail("physics_inputs.profile_version", std::to_string(left.profile_version),
                        std::to_string(right.profile_version));
        }
        if (left.profile_sha256 != right.profile_sha256) {
            return fail("physics_inputs.profile_sha256", left.profile_sha256, right.profile_sha256);
        }
        if (left.profile_origin != right.profile_origin) {
            return fail("physics_inputs.profile_origin", left.profile_origin, right.profile_origin);
        }
        if (left.profile_source != right.profile_source) {
            return fail("physics_inputs.profile_source", left.profile_source, right.profile_source);
        }
        if (left.substeps != right.substeps) {
            return fail("physics_inputs.substeps", std::to_string(left.substeps), std::to_string(right.substeps));
        }
        if (left.substeps_source != right.substeps_source) {
            return fail("physics_inputs.substeps_source", left.substeps_source, right.substeps_source);
        }
        for (int i = 0; i < 3; ++i) {
            if (left.gravity[i] != right.gravity[i]) {
                return fail("physics_inputs.gravity", number_text(left.gravity[i]), number_text(right.gravity[i]));
            }
        }
        if (left.gravity_source != right.gravity_source) {
            return fail("physics_inputs.gravity_source", left.gravity_source, right.gravity_source);
        }
        if (left.start_frame != right.start_frame) {
            return fail("physics_inputs.start_frame", std::to_string(left.start_frame),
                        std::to_string(right.start_frame));
        }
        if (left.start_frame_source != right.start_frame_source) {
            return fail("physics_inputs.start_frame_source", left.start_frame_source, right.start_frame_source);
        }
        if (left.preroll_blend_steps != right.preroll_blend_steps) {
            return fail("physics_inputs.preroll_blend_steps", std::to_string(left.preroll_blend_steps),
                        std::to_string(right.preroll_blend_steps));
        }
        if (left.preroll_hold_steps != right.preroll_hold_steps) {
            return fail("physics_inputs.preroll_hold_steps", std::to_string(left.preroll_hold_steps),
                        std::to_string(right.preroll_hold_steps));
        }
        if (left.preroll_source != right.preroll_source) {
            return fail("physics_inputs.preroll_source", left.preroll_source, right.preroll_source);
        }
    }
    return true;
}

struct MergeState {
    std::string base_dir;                              // 新 manifest 所在目录 = 相对路径的基准
    std::vector<ManifestEntry> inputs;
    std::vector<ManifestEntry> outputs;
    std::set<std::string> seen;                        // "inputs\0role\0abs"
    std::vector<std::string> provenance;               // "role path <- source manifest"
};

bool rebase_entry(const std::string& source_manifest, const ManifestEntry& entry, bool is_input, MergeState* state,
                  std::string* err) {
    const std::string resolved = resolve_manifest_path(source_manifest, entry.path);
    ManifestEntry fresh;
    std::string entry_error;
    if (!make_entry(entry.role, resolved, &fresh, &entry_error)) {
        *err = "compose: cannot re-hash " + std::string(is_input ? "inputs" : "outputs") + " entry role=" +
               entry.role + " path=" + entry.path + " (from " + source_manifest + "): " + entry_error;
        return false;
    }
    if (fresh.sha256 != entry.sha256 || fresh.bytes != entry.bytes) {
        *err = "compose: " + std::string(is_input ? "inputs" : "outputs") + " entry role=" + entry.role +
               " path=" + entry.path + " (from " + source_manifest +
               ") does not match the bytes on disk: recorded sha256=" + entry.sha256 + " bytes=" +
               std::to_string(entry.bytes) + ", actual sha256=" + fresh.sha256 + " bytes=" +
               std::to_string(fresh.bytes) + " -- one of the upstream manifests is stale or the file changed";
        return false;
    }
    const std::string absolute = path_absolute(cwd_text(), resolved);
    const std::string key = (is_input ? "in|" : "out|") + entry.role + "|" + absolute;
    if (state->seen.count(key) != 0) return true;   // 同一份输入被上游重复记录：留下第一条
    state->seen.insert(key);

    ManifestEntry out_entry = fresh;
    out_entry.path = path_relative(state->base_dir, absolute);
    if (is_input) {
        state->inputs.push_back(out_entry);
    } else {
        state->outputs.push_back(out_entry);
    }
    state->provenance.push_back(std::string(is_input ? "in  " : "out ") + out_entry.role + " " + out_entry.path +
                                "  <- " + source_manifest);
    return true;
}

bool add_extra(const std::string& base_dir, const ManifestEntry& entry, bool is_input, MergeState* state,
               std::string* err) {
    const std::string absolute = path_absolute(cwd_text(), entry.path);
    ManifestEntry fresh;
    std::string entry_error;
    if (!make_entry(entry.role, absolute, &fresh, &entry_error)) {
        *err = "compose: cannot hash --" + std::string(is_input ? "inputs" : "outputs") + " entry role=" + entry.role +
               " path=" + entry.path + ": " + entry_error;
        return false;
    }
    const std::string key = (is_input ? "in|" : "out|") + entry.role + "|" + absolute;
    if (state->seen.count(key) != 0) return true;
    state->seen.insert(key);
    ManifestEntry out_entry = fresh;
    out_entry.path = path_relative(base_dir, absolute);
    if (is_input) {
        state->inputs.push_back(out_entry);
    } else {
        state->outputs.push_back(out_entry);
    }
    state->provenance.push_back(std::string(is_input ? "in  " : "out ") + out_entry.role + " " + out_entry.path +
                                "  <- --" + (is_input ? "inputs" : "outputs"));
    return true;
}

}  // namespace

bool compose_manifest(const ComposeOptions& options, std::string* err, std::string* info) {
    if (options.sources.empty()) {
        *err = "compose needs at least one source manifest (--from <a.json[,b.json...]> or a directory)";
        return false;
    }
    const std::string output_path = path_normalize(options.output_path);
    const std::string base_dir = path_parent(path_absolute(cwd_text(), output_path));

    MergeState state;
    state.base_dir = base_dir;

    Manifest merged;
    bool have_header = false;
    std::vector<std::string> source_list;

    for (const std::string& raw_source : options.sources) {
        std::string source = path_normalize(raw_source);
        std::error_code ec;
        if (std::filesystem::is_directory(std::filesystem::u8path(source), ec)) {
            source = path_join_text(source, kManifestFileName);
        }
        Manifest manifest;
        std::string read_error;
        if (!read_manifest(source, &manifest, &read_error)) {
            *err = "compose: cannot read source manifest '" + source + "': " + read_error;
            return false;
        }
        source_list.push_back(source);
        if (!have_header) {
            merged = manifest;                 // tool/bullet/conventions/timeline/physics 以第一份为准
            merged.inputs.clear();             // 条目在下面统一重定位后重建，不从任何一份原样照抄
            merged.outputs.clear();
            merged.operators.clear();
            merged.generated_at_utc.clear();
            have_header = true;
        } else if (!same_manifest_header(merged, manifest, err)) {
            return false;
        }
        for (const ManifestEntry& entry : manifest.inputs) {
            if (!rebase_entry(source, entry, true, &state, err)) return false;
        }
        for (const ManifestEntry& entry : manifest.outputs) {
            if (!rebase_entry(source, entry, false, &state, err)) return false;
        }
        for (const ManifestOperator& op : manifest.operators) {
            merged.operators.push_back(op);
        }
    }

    for (const ManifestEntry& entry : options.extra_inputs) {
        if (!add_extra(base_dir, entry, true, &state, err)) return false;
    }
    for (const ManifestEntry& entry : options.extra_outputs) {
        if (!add_extra(base_dir, entry, false, &state, err)) return false;
    }
    for (const std::string& name : options.extra_operators) {
        ManifestOperator op;
        op.name = name;
        merged.operators.push_back(op);
    }

    if (state.inputs.empty()) {
        *err = "compose: the sources carry no inputs at all -- a manifest that cannot name its inputs is not "
               "traceable, so this is rejected instead of written";
        return false;
    }
    if (state.outputs.empty()) {
        *err = "compose: the sources carry no outputs at all -- nothing was produced, so there is nothing to "
               "describe; rejected instead of written";
        return false;
    }

    merged.inputs = state.inputs;
    merged.outputs = state.outputs;
    // 合成的时间戳由调用方决定：这里绝不自己塞墙钟（确定性）。
    merged.generated_at_utc.clear();

    std::string write_error;
    if (options.stamp) merged.generated_at_utc = utc_now_iso8601();
    if (!write_manifest(output_path, merged, options.stamp, &write_error)) {
        *err = "compose: cannot write '" + output_path + "': " + write_error;
        return false;
    }

    if (info != nullptr) {
        std::string text = "compose: merged " + std::to_string(source_list.size()) + " source manifest(s) into " +
                           output_path + " (inputs " + std::to_string(merged.inputs.size()) + ", outputs " +
                           std::to_string(merged.outputs.size()) + ", operators " +
                           std::to_string(merged.operators.size()) + ")";
        for (const std::string& line : state.provenance) text += "\n  " + line;
        *info = text;
    }
    return true;
}

}  // namespace mmdm
