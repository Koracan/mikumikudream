//   这条往返断言会退化成**恒真**（自证不算证据）。改写之后与「文件级模型自己重编码」逐字节比一次：不是恒等就
//   拒绝，不许静默改字节（判据与 collapse.source_not_reproducible 同一形状）。
// （core/flag_scope.h 纪律段的同一条：静默忽略等于没判过）。一份 0 相机键的动作让本算子空转成功，会被读成
#include "eval/camera.h"
#include "eval/motion_sampler.h"

#include "io/json_writer.h"
#include "io/vmd_file.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"

#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

namespace mmdm {
namespace {

OperatorResult fail(const std::string& message) {
    OperatorResult result;
    result.ok = false;
    const std::string line = log_line(LogLevel::Fail, message);
    result.log.push_back(line);
    std::cerr << line << std::endl;
    return result;
}

bool parse_int(const std::string& text, long long& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

bool parse_float(const std::string& text, float& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == nullptr || *end != '\0') return false;
    out = static_cast<float>(value);
    return true;
}

std::string jvec3(const Vec3& v) {
    return std::string("[") + json::number(v.x) + "," + json::number(v.y) + "," + json::number(v.z) + "]";
}

std::string jmatrix(const Mat4& m) {
    std::string out = "[";
    for (int i = 0; i < 16; i++) {
        if (i != 0) out += ",";
        out += json::number(m.m[i]);
    }
    out += "]";
    return out;
}

void append_semantic_json(std::string& out, const CameraParameters& camera, long long frame) {
    out += "{\"frame\":";
    out += json::integer(frame);
    out += ",\"distance\":";
    out += json::number(camera.distance);
    out += ",\"look_at\":";
    out += jvec3(camera.look_at);
    out += ",\"angle\":";
    out += jvec3(camera.angle);
    out += ",\"eye\":";
    out += jvec3(camera.eye);
    out += ",\"fov\":";
    out += json::number(camera.fov_degrees);
    out += ",\"perspective\":";
    out += (camera.perspective ? "true" : "false");
}

std::string csv_semantic_header() {
    return "frame,distance,look_at_x,look_at_y,look_at_z,angle_x,angle_y,angle_z,"
           "eye_x,eye_y,eye_z,fov,perspective";
}

std::string csv_semantic_row(const CameraParameters& camera, long long frame) {
    std::string out = json::integer(frame);
    out += ",";
    out += json::number(camera.distance);
    out += ",";
    out += json::number(camera.look_at.x);
    out += ",";
    out += json::number(camera.look_at.y);
    out += ",";
    out += json::number(camera.look_at.z);
    out += ",";
    out += json::number(camera.angle.x);
    out += ",";
    out += json::number(camera.angle.y);
    out += ",";
    out += json::number(camera.angle.z);
    out += ",";
    out += json::number(camera.eye.x);
    out += ",";
    out += json::number(camera.eye.y);
    out += ",";
    out += json::number(camera.eye.z);
    out += ",";
    out += json::number(camera.fov_degrees);
    out += ",";
    out += (camera.perspective ? "true" : "false");
    return out;
}

std::string csv_matrix_header() {
    std::string out;
    for (int i = 0; i < 16; i++) {
        char buffer[16];
        std::snprintf(buffer, sizeof(buffer), ",view%02d", i);
        out += buffer;
    }
    for (int i = 0; i < 16; i++) {
        char buffer[16];
        std::snprintf(buffer, sizeof(buffer), ",proj%02d", i);
        out += buffer;
    }
    return out;
}

std::string csv_matrix_columns(const CameraViewProjection& vp) {
    std::string out;
    for (int i = 0; i < 16; i++) {
        out += ",";
        out += json::number(vp.view.m[i]);
    }
    for (int i = 0; i < 16; i++) {
        out += ",";
        out += json::number(vp.projection.m[i]);
    }
    return out;
}

io::VmdCameraKey to_vmd_camera_key(const CameraKeyframe& source) {
    io::VmdCameraKey key;
    key.frame = static_cast<std::uint32_t>(source.frame);
    key.distance = source.distance;
    key.position[0] = source.look_at.x;
    key.position[1] = source.look_at.y;
    key.position[2] = source.look_at.z;
    key.rotation[0] = source.angle.x;
    key.rotation[1] = source.angle.y;
    key.rotation[2] = source.angle.z;
    const InterpolationCurve* curves[6] = {&source.ix, &source.iy,      &source.iz,
                                          &source.irotation, &source.idistance, &source.ifov};
    for (int c = 0; c < 6; c++) {
        key.curve[c].x1 = curves[c]->x1;
        key.curve[c].y1 = curves[c]->y1;
        key.curve[c].x2 = curves[c]->x2;
        key.curve[c].y2 = curves[c]->y2;
    }
    key.fov_degrees = static_cast<std::int32_t>(source.fov);
    key.projection = source.perspective ? 0 : 1;
    return key;
}

}  // namespace

Operator make_camera_dump_operator() {
    Operator op;
    op.name = "camera_dump";
    op.summary = "evaluate a camera motion and dump per-frame MMD-semantic camera parameters (JSONL or CSV)";
    op.params = {
        {"motion", true, true,
         "camera motion (VMD) to read; it must carry at least one camera keyframe (zero camera keys is a "
         "failure, not an empty dump)"},
        {"output", true, true, "output file (JSONL for --format json, CSV for --format csv)"},
        {"format", false, true, "json (default) or csv"},
        {"start", false, true, "first frame to dump (default 0); frames before the first camera key hold that key's value"},
        {"end", false, true, "last frame to dump (default: the last camera keyframe's frame)"},
        {"aspect", false, true,
         "width/height; when given, each row also carries the view and projection matrices. It only ADDS "
         "fields at the end: the semantic fields before them are byte-identical with and without it"},
        {"rewrite", false, true,
         "also write the camera keyframes back out as a camera-only VMD (the read -> write round trip, read at "
         "the file level, with its 24 byte interpolation blocks; the model name field, the light and the "
         "self-shadow sections are handed through byte for byte). Inputs that also carry bone/morph/IK keys are "
         "refused: an MMD camera action is camera-only"},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;

        const auto motion_param = params.find("motion");
        if (motion_param == params.end() || motion_param->second.empty()) {
            return fail("camera_dump requires --motion <vmd>");
        }
        const auto output_param = params.find("output");
        if (output_param == params.end() || output_param->second.empty()) {
            return fail("camera_dump requires --output <file>");
        }
        std::string format = "json";
        if (const auto it = params.find("format"); it != params.end() && !it->second.empty()) format = it->second;
        if (format != "json" && format != "csv") {
            return fail("unknown --format '" + format + "': expected json or csv");
        }
        bool have_aspect = false;
        float aspect = 0.0f;
        if (const auto it = params.find("aspect"); it != params.end() && !it->second.empty()) {
            if (!parse_float(it->second, aspect) || !(aspect > 0.0f)) {
                return fail("--aspect must be a positive number (width/height), got '" + it->second + "'");
            }
            have_aspect = true;
        }

        ModelInstance model;
        Motion camera_motion;
        std::string error;
        MotionLoadStats load_stats;
        if (!load_motion_file(motion_param->second, model, camera_motion, error, &load_stats)) {
            return fail("cannot read motion '" + motion_param->second + "': " + error);
        }
        for (const SceneWarning& warning : model.warnings) {
            result.log.push_back(log_line(LogLevel::Warn, warning.code + ": " + warning.message));
        }

        const std::vector<CameraKeyframe>& keys = camera_motion.camera_keyframes;
        if (keys.empty()) {
            return fail("camera_dump: '" + motion_param->second +
                        "' carries 0 camera keyframes, so there is nothing to evaluate; refusing to exit 0 on "
                        "an evaluation that never happened (pass a camera motion, e.g. one saved with MMD's "
                        "'カメラ・照明・セルフ影を保存')");
        }

        FrameIndex last_key_frame = keys[0].frame;
        for (const CameraKeyframe& key : keys) {
            if (key.frame > last_key_frame) last_key_frame = key.frame;
        }
        long long start = 0;
        long long end = static_cast<long long>(last_key_frame);
        if (const auto it = params.find("start"); it != params.end() && !it->second.empty()) {
            if (!parse_int(it->second, start)) return fail("--start must be an integer, got '" + it->second + "'");
        }
        if (const auto it = params.find("end"); it != params.end() && !it->second.empty()) {
            if (!parse_int(it->second, end)) return fail("--end must be an integer, got '" + it->second + "'");
        }
        if (start < 0 || end < 0) return fail("--start/--end must not be negative");
        if (end < start) {
            return fail("--end (" + std::to_string(end) + ") is before --start (" + std::to_string(start) + ")");
        }

        std::string rewrite_path;
        io::VmdFile rewrite_source;   // 文件级读入的结果（票 24：写侧唯一实现的读半边）
        io::VmdFile rewrite_output;   // 改写后的产物：相机段来自内部求值模型，其余段与字节原样带过
        if (const auto it = params.find("rewrite"); it != params.end() && !it->second.empty()) {
            rewrite_path = it->second;
            std::string read_error;
            std::vector<std::string> read_warnings;
            if (!io::read_vmd_file(motion_param->second, rewrite_source, &read_error, &read_warnings)) {
                return fail("cannot read motion '" + motion_param->second + "' at the file level: " + read_error);
            }
            for (const std::string& warning : read_warnings) {
                result.log.push_back(log_line(LogLevel::Warn, warning));
            }
            if (!rewrite_source.bone_keys.empty() || !rewrite_source.morph_keys.empty() ||
                !rewrite_source.ik_keys.empty() || !model.motion.bone_tracks.empty() ||
                !model.motion.morph_tracks.empty() || !model.motion.ik_tracks.empty() ||
                !camera_motion.bone_tracks.empty() || !camera_motion.morph_tracks.empty() ||
                !camera_motion.ik_tracks.empty()) {
                return fail("--rewrite refuses '" + motion_param->second +
                            "': it also carries bone/morph/IK tracks, and this operator only writes the camera "
                            "section (an MMD camera action is camera-only: see "
                            ".scratch/cli-bake-pipeline/issues/25). Split the file first");
            }
            rewrite_output = rewrite_source;
            rewrite_output.camera_keys.clear();
            rewrite_output.camera_keys.reserve(keys.size());
            for (const CameraKeyframe& key : keys) {
                rewrite_output.camera_keys.push_back(to_vmd_camera_key(key));
            }
            // 要么原样带过、要么点名拒绝，不许静默改字节。会红的路：投影字节不是 0/1（内部模型那边是 bool）、
            std::vector<std::uint8_t> as_read_bytes;
            std::vector<std::uint8_t> rewritten_bytes;
            std::string encode_error;
            if (io::write_vmd_bytes(rewrite_source, as_read_bytes, &encode_error, nullptr) &&
                io::write_vmd_bytes(rewrite_output, rewritten_bytes, &encode_error, nullptr) &&
                as_read_bytes != rewritten_bytes) {
                const std::size_t common = as_read_bytes.size() < rewritten_bytes.size()
                                               ? as_read_bytes.size()
                                               : rewritten_bytes.size();
                std::size_t at = 0;
                while (at < common && as_read_bytes[at] == rewritten_bytes[at]) at++;
                char refusal[1024];
                std::snprintf(refusal, sizeof(refusal),
                              "camera_dump.rewrite_camera_section_not_identity: rewriting the camera keys gives "
                              "%zu bytes against the file's own %zu, and the first difference is at byte %zu. "
                              "--rewrite promises the camera section back BYTE FOR BYTE, so this operator refuses "
                              "instead of writing a file whose camera bytes differ from the source. Typical causes: "
                              "a projection byte other than 0/1 (the internal motion model's switch is a bool), or "
                              "two camera keys on the same frame (their 24 byte interpolation blocks cannot be "
                              "paired)",
                              rewritten_bytes.size(), as_read_bytes.size(), at);
                return fail(refusal);
            }
        }

        char summary[768];
        std::snprintf(summary, sizeof(summary),
                      "camera motion '%s' parsed in %.1f ms | %zu camera keyframes (frames:", motion_param->second.c_str(),
                      load_stats.total_ms(), keys.size());
        std::string frame_list = summary;
        for (std::size_t i = 0; i < keys.size(); i++) {
            frame_list += " " + std::to_string(keys[i].frame);
        }
        frame_list += ")";
        result.log.push_back(log_line(LogLevel::Info, frame_list));

        const long long frame_count = end - start + 1;
        std::string buffer;
        buffer.reserve(static_cast<std::size_t>(frame_count) * 256);
        if (format == "csv") {
            buffer += csv_semantic_header();
            if (have_aspect) buffer += csv_matrix_header();
            buffer += "\n";
        }
        for (long long frame = start; frame <= end; frame++) {
            const SampledCamera sampled = sample_camera(keys, static_cast<FrameIndex>(frame));
            const CameraParameters& camera = sampled.camera;
            if (format == "json") {
                append_semantic_json(buffer, camera, frame);
                if (have_aspect) {
                    const CameraViewProjection vp = camera_view_projection(camera, aspect);
                    buffer += ",\"view\":";
                    buffer += jmatrix(vp.view);
                    buffer += ",\"projection\":";
                    buffer += jmatrix(vp.projection);
                }
                buffer += "}\n";
            } else {
                buffer += csv_semantic_row(camera, frame);
                if (have_aspect) buffer += csv_matrix_columns(camera_view_projection(camera, aspect));
                buffer += "\n";
            }
        }

        {
            std::ofstream out(output_param->second, std::ios::binary | std::ios::trunc);
            if (!out) return fail("cannot open output file '" + output_param->second + "' for writing");
            out.write(buffer.data(), static_cast<std::streamsize>(buffer.size()));
            out.flush();
            if (!out) return fail("failed to write output file '" + output_param->second + "'");
        }
        std::snprintf(summary, sizeof(summary), "wrote %lld frames to %s as %s (%zu bytes)%s", frame_count,
                      output_param->second.c_str(), format.c_str(), buffer.size(),
                      have_aspect ? " including view/projection matrices" : "");
        result.log.push_back(log_line(LogLevel::Info, summary));

        if (!rewrite_path.empty()) {
            std::vector<std::string> warnings;
            std::string write_error;
            if (!io::write_vmd(rewrite_path, rewrite_output, &write_error, &warnings)) {
                return fail("cannot write '" + rewrite_path + "': " + write_error);
            }
            for (const std::string& warning : warnings) {
                result.log.push_back(log_line(LogLevel::Warn, warning));
            }
            std::snprintf(summary, sizeof(summary),
                          "rewrote %zu camera keyframes to %s (read at the file level; only the camera section was "
                          "rewritten, the model name field and the %zu light / %zu self shadow / %zu IK / %zu bone "
                          "/ %zu morph key(s) were handed through byte for byte; the 24 byte interpolation blocks "
                          "are carried through)",
                          rewrite_output.camera_keys.size(), rewrite_path.c_str(),
                          rewrite_output.light_keys.size(), rewrite_output.self_shadow_keys.size(),
                          rewrite_output.ik_keys.size(), rewrite_output.bone_keys.size(),
                          rewrite_output.morph_keys.size());
            result.log.push_back(log_line(LogLevel::Info, summary));
        }

        std::snprintf(summary, sizeof(summary), "camera_dump (%lld frames, %zu keys)", frame_count, keys.size());
        result.log.push_back(log_line(LogLevel::Ok, summary));
        result.ok = true;
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_camera_dump_registered = mmdm::add_operator(mmdm::make_camera_dump_operator());
}  // namespace
