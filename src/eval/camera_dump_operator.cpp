// camera_dump 算子（票 04 的 CLI 出口）：
//
//   mmdm camera_dump --motion <camera.vmd> --output <file> [--format json|csv]
//                    [--start <f>] [--end <f>] [--aspect <w/h>] [--rewrite <out.vmd>]
//
// 产物：逐帧的 **MMD 语义相机参数**（帧号 / 距离 / 注视点 / 欧拉角 / 眼位置 / 视野角 / 透视开关），
// 一行一帧。语义与证据见 src/eval/camera.h 的文件头（eye = look_at + R(angle)*(0,0,distance)）。
//
//   --format json（默认）：JSONL，一行一帧：
//      {"frame":0,"distance":-51,"look_at":[x,y,z],"angle":[x,y,z],"eye":[x,y,z],"fov":30,"perspective":true}
//      JSONL 里的浮点用 json::number（%.9g），同一输入逐位可复现，所以测试可以直接比对整行。
//   --format csv          ：表头 + 每行同样的字段（一列一个分量）。
//
// --aspect <w/h>：**只在行尾追加**视图矩阵与投影矩阵（各 16 个数，行主序、平移在 3/7/11）。它不是
//   语义参数的一部分 —— 有它没它，前面那些字段**逐位相同**（tests/test_04c_camera.py 钉这一条：
//   改了 camera_view_projection 的投影约定，语义字段不许动）。
//
// --rewrite <out.vmd>：把这份动作里的**相机关键帧**原样写回一份 camera-only 的 VMD（读 -> 写往返；
//   插值块 6 条曲线逐字节带着走）。它的用途是让「语义参数与 VMD 相机轨往返逐字节一致」这条可被
//   命令行验证：测试拿真实 MMD 产物跑一遍再**整文件**逐字节比对。写回的是**关键帧**，不是采样值。
//
//   票 24：读侧改成**文件级**（io::read_vmd_file —— 唯一写侧 io::write_vmd 的读半边）。从前这条路径
//   从内部动作模型出发，于是丢掉内部模型装不下的东西：① 模型名字段里 NUL 之后的残串（真实产物是
//   「カメラ・照明」+ 0x00 + "on Data"）、② 灯光段（4 + 28 = 32 字节）、③ 自阴影段（4 + 9 = 13 字节）
//   —— 净少 37 字节。现在相机段仍然从**内部动作模型**改写（那正是本算子要验证的那条往返），其余段与
//   字节原样带过。相机段仍然从**内部动作模型**改写 —— 若连相机键也原样拷回，这个算子就只剩「复制文件」，
//   这条往返断言会退化成**恒真**（自证不算证据）。改写之后与「文件级模型自己重编码」逐字节比一次：不是恒等就
//   **rc=1 拒绝**并点名首差偏移（camera_dump.rewrite_camera_section_not_identity）—— 要么原样带过、要么点名
//   拒绝，不许静默改字节（判据与 collapse.source_not_reproducible 同一形状）。
//
//   输入里若还带骨/形态/IK 段则**拒绝**（rc=1）：MMD 的相机动作与模型动作本来就是两个文件
//   （.scratch/cli-bake-pipeline/issues/25 的用户裁决），混装的输入不在本算子的表达能力内。
//
// **没有相机键就是失败（rc=1）**，不是"跑完了、0 行"：rc 是判定，不是"跑完了"
// （core/flag_scope.h 纪律段的同一条：静默忽略等于没判过）。一份 0 相机键的动作让本算子空转成功，会被读成
// 「这份相机动作被解算过了」——那是个从没被做过的判定。所以这里点名报错。
//
// 日志约定照旧：进度/统计走 stdout 的 [INFO]/[WARN]/[OK]，失败行同时写 stderr。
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

// 语义字段（矩阵函数不参与）：JSON 与 CSV 的**同一个顺序**，两边都由这张表驱动，
// 这样"加了矩阵不许改前面"这条在两种格式里都成立。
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

// 相机键 -> io 的 VMD 键（写回用）。六条曲线的通道顺序就是 io 的 VmdCameraChannel。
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
    // VMD 的投影字节：0 = パース有り（透视，MMD 默认），1 = 平行投影（io/vmd_file.h 的 VmdCameraKey）。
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

        // ---- 读动作（相机轨属场景：读侧把它交到 camera_out，不需要 --model）----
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
            // 不做"0 行、rc=0"：那样 rc 会被读成"这份相机动作解算过了"，而从没解算过（见文件头）。
            return fail("camera_dump: '" + motion_param->second +
                        "' carries 0 camera keyframes, so there is nothing to evaluate; refusing to exit 0 on "
                        "an evaluation that never happened (pass a camera motion, e.g. one saved with MMD's "
                        "'カメラ・照明・セルフ影を保存')");
        }

        // ---- 帧范围 ----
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

        // ---- --rewrite：写回一份 camera-only 的 VMD ----
        std::string rewrite_path;
        io::VmdFile rewrite_source;   // 文件级读入的结果（票 24：写侧唯一实现的读半边）
        io::VmdFile rewrite_output;   // 改写后的产物：相机段来自内部求值模型，其余段与字节原样带过
        if (const auto it = params.find("rewrite"); it != params.end() && !it->second.empty()) {
            rewrite_path = it->second;
            // 票 24：从**文件级**读入起手。为什么不直接从内部动作模型拼一份 VmdFile：内部动作模型
            // （core/scene.h 的 Motion）装不下 ① 模型名字段里 NUL 之后的残串、② 灯光段、③ 自阴影段
            // —— 真实 MMD 产物三样都有（从前 --rewrite 因此少写 37 字节）。文件级读入拿到整份文件的
            // 每一段，相机段改写只动相机键，其余段与字节原样带过（见下面构建 rewrite_output 的地方）。
            std::string read_error;
            std::vector<std::string> read_warnings;
            // 这条失败分支**今天从 CLI 走不到**（如实登记，不是"被覆盖过的路"）：VMD 0001 与「尾部有多余
            // 字节 / 段计数与文件大小对不上」这两类，在上一步 load_motion_file（nanoem 的解析 + 消费字节数
            // 校验）就已经被点名拒绝了 —— 票 24 的实测：NANOEM_STATUS_ERROR_INVALID_SIGNATURE (100)、
            // "nanoem consumed only N of M bytes"。留着它是防守性的：文件级读入失败绝不静默退回内部动作
            // 模型那条路。
            if (!io::read_vmd_file(motion_param->second, rewrite_source, &read_error, &read_warnings)) {
                return fail("cannot read motion '" + motion_param->second + "' at the file level: " + read_error);
            }
            for (const std::string& warning : read_warnings) {
                result.log.push_back(log_line(LogLevel::Warn, warning));
            }
            // 骨/形态/IK 段落进**模型实例的**动作（读侧按骨名索引，见 io/vmd_reader.h），相机段落进
            // camera_motion —— 两处都要看：只看 camera_motion 会让这条守卫永远不触发（实测过）。
            // 票 24 之后还要看**文件级**的三个段：那份视图才是「原样带过」的东西（内部模型漏掉的段在
            // 文件里仍然在），所以文件级为空的判断比内部模型更靠近真值。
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
            // 相机段按**内部求值模型**重写（那正是本算子要验证的往返；若连相机键也原样拷回，这个算子就只剩
            // 「复制文件」，这条往返断言会退化成恒真 —— 自证不算证据）；其余段与字节原样带过：模型名字段
            // （含 NUL 之后的残串）、灯光段、自阴影段、表示枠段、版本都来自文件级读入。
            rewrite_output = rewrite_source;
            rewrite_output.camera_keys.clear();
            rewrite_output.camera_keys.reserve(keys.size());
            for (const CameraKeyframe& key : keys) {
                rewrite_output.camera_keys.push_back(to_vmd_camera_key(key));
            }
            // 「这次改写是不是恒等」要**验证**出来，不许假设（与 src/io 读侧自检、collapse 基线同一条纪律）：
            // 把文件级模型自己重编码一遍，与改写后的重编码逐字节比。不一致 ⇒ **拒绝**（rc=1 + 点名首差偏移）：
            // 要么原样带过、要么点名拒绝，不许静默改字节。会红的路：投影字节不是 0/1（内部模型那边是 bool）、
            // 或同一帧两个相机键。判据放在这里 ⇒ 在写出**任何**产物之前就返回（不留半截产物）。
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

        // ---- 逐帧采样 ----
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
            // 相机段与其余段的构建、以及「这次改写是不是恒等」的判据都在上面做过了 —— 在写出**任何**产物之前。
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
