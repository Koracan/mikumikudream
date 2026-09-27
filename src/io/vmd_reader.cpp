#include "io/vmd_reader.h"

#include "io/nanoem_support.h"

#include <chrono>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <vector>

namespace mmdm {
namespace {

using namespace mmdm::nanoem_support;

// VMD 头：30 字节魔数+版本（NUL 填充），后接 20 字节 CP932 模型名。
constexpr std::size_t kVmdHeaderSize = 30 + 20;
// 自己先看一眼头部：nanoem 对畸形数据没有失败保护（ADR-0002 修订）。
bool check_header(const std::vector<std::uint8_t>& bytes, std::string& error) {
    if (bytes.size() < kVmdHeaderSize) {
        error = "file is shorter than a VMD header (" + std::to_string(bytes.size()) + " bytes, need " +
                std::to_string(kVmdHeaderSize) + ")";
        return false;
    }
    if (std::memcmp(bytes.data(), "Vocaloid Motion Data", 20) != 0) {
        error = "not a VMD file: the 30 byte signature is not 'Vocaloid Motion Data ...'";
        return false;
    }
    return true;
}

// VMD 的定长名字字段是 CP932。**必须自己严格复检**：nanoem 用的 MultiByteToWideChar 不带
// MB_ERR_INVALID_CHARS，非法字节会被悄悄映射成合法字符（实测 hutao 样本：0x81 0x20 变成 '・'、
// 0xFF 0xFF 变成私用区 U+F8F3、0x80 变成 U+0080），解码之后完全看不出是坏字节。
bool is_valid_cp932(const std::uint8_t* data, std::size_t length) {
    if (length == 0) {
        return true;
    }
#if defined(_WIN32)
    const int required = MultiByteToWideChar(932, MB_ERR_INVALID_CHARS, reinterpret_cast<const char*>(data),
                                             static_cast<int>(length), nullptr, 0);
    return required > 0;
#else
    return true;   // 非 Windows 平台没有 CP932 表，这里不做判定（本项目的构建目标是 MSVC）
#endif
}

std::int32_t read_le_int32(const std::uint8_t* data) {
    return static_cast<std::int32_t>(static_cast<std::uint32_t>(data[0]) | (static_cast<std::uint32_t>(data[1]) << 8) |
                                     (static_cast<std::uint32_t>(data[2]) << 16) |
                                     (static_cast<std::uint32_t>(data[3]) << 24));
}

// 走一遍骨键段与形态键段（都是定长记录）：① 声明的键数必须真的放得下（「键数与字节数不符」在这里兜住）；
// ② 数一下有多少名字字段不是合法 CP932。
//
// 为什么非法名字不直接判整个文件失败：真实资产里就有（tok.vmd 的 2028 个骨键里有 4 个名字字段是坏的），
// 而 MMD 自己照样读它。所以策略是——**个别坏记录 → 警告；整段名字全坏 → 文件级失败**（那才是文件坏了）。
bool check_fixed_names(const std::vector<std::uint8_t>& bytes, std::size_t* invalid_bone_names,
                       std::size_t* invalid_morph_names, std::string& error) {
    const struct {
        const char* what;
        std::size_t stride;
        std::size_t name_offset;
        std::size_t name_length;
    } sections[2] = {{"bone", 111, 0, 15}, {"morph", 23, 0, 15}};
    std::size_t offset = kVmdHeaderSize;
    for (const auto& section : sections) {
        if (offset + 4 > bytes.size()) {
            error = "the file ends before the " + std::string(section.what) + " keyframe count";
            return false;
        }
        const std::int32_t count = read_le_int32(bytes.data() + offset);
        offset += 4;
        if (count < 0) {
            error = "the declared " + std::string(section.what) + " keyframe count is negative (" +
                    std::to_string(count) + ")";
            return false;
        }
        const std::size_t needed = static_cast<std::size_t>(count) * section.stride;
        if (needed > bytes.size() - offset) {
            error = "the file declares " + std::to_string(count) + " " + std::string(section.what) +
                    " keyframes (" + std::to_string(needed) + " bytes) but only " + std::to_string(bytes.size() - offset) +
                    " bytes are left: the keyframe count does not match the file size";
            return false;
        }
        std::size_t invalid = 0;
        for (std::int32_t i = 0; i < count; i++) {
            const std::uint8_t* record = bytes.data() + offset + static_cast<std::size_t>(i) * section.stride;
            const std::uint8_t* name = record + section.name_offset;
            std::size_t used = 0;
            while (used < section.name_length && name[used] != 0) {
                used++;
            }
            if (!is_valid_cp932(name, used)) {
                invalid++;
            }
        }
        if (count > 0 && invalid == static_cast<std::size_t>(count)) {
            error = "every one of the " + std::to_string(count) + " " + std::string(section.what) +
                    " keyframe name fields is invalid CP932: the fixed 15 byte name field cannot be decoded at all";
            return false;
        }
        if (std::strcmp(section.what, "bone") == 0) {
            *invalid_bone_names = invalid;
        } else {
            *invalid_morph_names = invalid;
        }
        offset += needed;
    }
    return true;
}

InterpolationCurve curve_of(const nanoem_u8_t* values) {
    InterpolationCurve curve;
    if (values != nullptr) {
        curve.x1 = values[0];
        curve.y1 = values[1];
        curve.x2 = values[2];
        curve.y2 = values[3];
    }
    return curve;
}

// 按**首次出现的顺序**建轨道：不重排序（CONTEXT.md 的「无损兼容」只承诺不重排文件里的东西，
// 但保持出现顺序同样是可预期性的来源）。返回该名字对应的轨道下标。
template <typename T, typename SetName>
std::size_t track_index(std::vector<T>& tracks, std::map<std::string, std::size_t>& index_of, const std::string& name,
                        SetName set_name) {
    const auto it = index_of.find(name);
    if (it != index_of.end()) {
        return it->second;
    }
    T track;
    set_name(track, name);
    const std::size_t index = tracks.size();
    tracks.push_back(track);
    index_of[name] = index;
    return index;
}

void set_bone_track_name(BoneTrack& track, const std::string& name) { track.bone_name = name; }
void set_morph_track_name(MorphTrack& track, const std::string& name) { track.morph_name = name; }
void set_ik_track_name(IkTrack& track, const std::string& name) { track.bone_name = name; }

}  // namespace

bool load_motion_file(const std::string& path, ModelInstance& model, mmdm::Motion& camera_out, std::string& error,
                      MotionLoadStats* stats) {
    using clock = std::chrono::steady_clock;
    const auto t_start = clock::now();

    std::vector<std::uint8_t> bytes;
    if (!read_binary_file(path, bytes, error)) {
        return false;
    }
    const auto t_read = clock::now();

    if (!check_header(bytes, error)) {
        return false;
    }
    std::size_t invalid_bone_names = 0;
    std::size_t invalid_morph_names = 0;
    if (!check_fixed_names(bytes, &invalid_bone_names, &invalid_morph_names, error)) {
        return false;
    }

    Factory factory;
    if (!factory.ok()) {
        error = factory.error();
        return false;
    }
    nanoem_support::Motion nanoem_motion(factory.get());
    if (!nanoem_motion.ok()) {
        error = "cannot create a nanoem motion object";
        return false;
    }

    nanoem_status_t status = NANOEM_STATUS_SUCCESS;
    {
        Buffer buffer(bytes.data(), bytes.size());
        if (!buffer.ok()) {
            error = buffer.error();
            return false;
        }
        const nanoem_bool_t loaded = nanoemMotionLoadFromBufferVMD(nanoem_motion.get(), buffer.get(), 0, &status);
        const std::size_t consumed = buffer.offset();
        const std::size_t total = buffer.length();
        if (!loaded || status != NANOEM_STATUS_SUCCESS) {
            error = "nanoem rejected the motion: " + status_text(status);
            return false;
        }
        if (consumed != total) {
            error = "nanoem consumed only " + std::to_string(consumed) + " of " + std::to_string(total) +
                    " bytes: the declared keyframe counts do not add up to the file size (the rest would be silently "
                    "dropped), so we refuse the file";
            return false;
        }
    }
    const auto t_parse = clock::now();

    // 不查 nanoemMotionGetFormatType()：nanoem 只在 NMD（protobuf-c，我们没编）那条路径上写 motion->type，
    // VMD 读进来它永远是 NANOEM_MOTION_FORMAT_TYPE_UNKNOWN。文件身份由上面的 "Vocaloid Motion Data" 头保证。

    mmdm::Motion& result = model.motion;
    result = mmdm::Motion();
    camera_out = mmdm::Motion();
    result.target_model_name = to_utf8(factory.get(), nanoemMotionGetTargetModelName(nanoem_motion.get()));
    result.preferred_fps = nanoemMotionGetPreferredFPS(nanoem_motion.get());
    result.max_frame = nanoemMotionGetMaxFrameIndex(nanoem_motion.get());
    camera_out.preferred_fps = result.preferred_fps;
    camera_out.max_frame = result.max_frame;
    camera_out.target_model_name = result.target_model_name;

    std::size_t empty_bone_names = 0;
    std::size_t empty_morph_names = 0;

    // ---- 骨骼键（含真实贝塞尔插值：X/Y/Z/旋转四条曲线各 4 组参数）----
    std::map<std::string, std::size_t> bone_index_of;
    nanoem_rsize_t count = 0;
    const auto* bone_keyframes = nanoemMotionGetAllBoneKeyframeObjects(nanoem_motion.get(), &count);
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_motion_bone_keyframe_t* source = bone_keyframes[i];
        const std::string name = to_utf8(factory.get(), nanoemMotionBoneKeyframeGetName(source));
        if (name.empty()) {
            // 名字字段全空的骨键是坏记录：MMD 也不会拿它去驱动骨骼。记数，最后一起警告（不因此拒绝整份文件）。
            empty_bone_names++;
            continue;
        }
        const std::size_t bone_at = track_index(result.bone_tracks, bone_index_of, name, set_bone_track_name);
        BoneKeyframe keyframe;
        keyframe.frame = static_cast<FrameIndex>(nanoemMotionKeyframeObjectGetFrameIndex(
            nanoemMotionBoneKeyframeGetKeyframeObject(source)));
        const nanoem_f32_t* translation = nanoemMotionBoneKeyframeGetTranslation(source);
        if (translation != nullptr) {
            keyframe.translation = Vec3{translation[0], translation[1], translation[2]};
        }
        const nanoem_f32_t* orientation = nanoemMotionBoneKeyframeGetOrientation(source);
        if (orientation != nullptr) {
            keyframe.rotation = Vec4{orientation[0], orientation[1], orientation[2], orientation[3]};
        }
        keyframe.ix = curve_of(nanoemMotionBoneKeyframeGetInterpolation(source, NANOEM_MOTION_BONE_KEYFRAME_INTERPOLATION_TYPE_TRANSLATION_X));
        keyframe.iy = curve_of(nanoemMotionBoneKeyframeGetInterpolation(source, NANOEM_MOTION_BONE_KEYFRAME_INTERPOLATION_TYPE_TRANSLATION_Y));
        keyframe.iz = curve_of(nanoemMotionBoneKeyframeGetInterpolation(source, NANOEM_MOTION_BONE_KEYFRAME_INTERPOLATION_TYPE_TRANSLATION_Z));
        keyframe.irotation = curve_of(nanoemMotionBoneKeyframeGetInterpolation(source, NANOEM_MOTION_BONE_KEYFRAME_INTERPOLATION_TYPE_ORIENTATION));
        keyframe.physics_simulation_enabled = nanoemMotionBoneKeyframeIsPhysicsSimulationEnabled(source) != 0;
        result.bone_tracks[bone_at].keyframes.push_back(keyframe);
    }

    // ---- 形态键 ----
    std::map<std::string, std::size_t> morph_index_of;
    const auto* morph_keyframes = nanoemMotionGetAllMorphKeyframeObjects(nanoem_motion.get(), &count);
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_motion_morph_keyframe_t* source = morph_keyframes[i];
        const std::string name = to_utf8(factory.get(), nanoemMotionMorphKeyframeGetName(source));
        if (name.empty()) {
            empty_morph_names++;
            continue;
        }
        const std::size_t morph_at = track_index(result.morph_tracks, morph_index_of, name, set_morph_track_name);
        MorphKeyframe keyframe;
        keyframe.frame = static_cast<FrameIndex>(nanoemMotionKeyframeObjectGetFrameIndex(
            nanoemMotionMorphKeyframeGetKeyframeObject(source)));
        keyframe.weight = nanoemMotionMorphKeyframeGetWeight(source);
        result.morph_tracks[morph_at].keyframes.push_back(keyframe);
    }

    // ---- 相机键 ----
    const auto* camera_keyframes = nanoemMotionGetAllCameraKeyframeObjects(nanoem_motion.get(), &count);
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_motion_camera_keyframe_t* source = camera_keyframes[i];
        CameraKeyframe keyframe;
        keyframe.frame = static_cast<FrameIndex>(nanoemMotionKeyframeObjectGetFrameIndex(
            nanoemMotionCameraKeyframeGetKeyframeObject(source)));
        const nanoem_f32_t* look_at = nanoemMotionCameraKeyframeGetLookAt(source);
        if (look_at != nullptr) {
            keyframe.look_at = Vec3{look_at[0], look_at[1], look_at[2]};
        }
        const nanoem_f32_t* angle = nanoemMotionCameraKeyframeGetAngle(source);
        if (angle != nullptr) {
            keyframe.angle = Vec3{angle[0], angle[1], angle[2]};
        }
        keyframe.distance = nanoemMotionCameraKeyframeGetDistance(source);
        keyframe.fov = nanoemMotionCameraKeyframeGetFov(source);
        keyframe.perspective = nanoemMotionCameraKeyframeIsPerspectiveView(source) != 0;
        keyframe.ix = curve_of(nanoemMotionCameraKeyframeGetInterpolation(source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_LOOKAT_X));
        keyframe.iy = curve_of(nanoemMotionCameraKeyframeGetInterpolation(source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_LOOKAT_Y));
        keyframe.iz = curve_of(nanoemMotionCameraKeyframeGetInterpolation(source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_LOOKAT_Z));
        keyframe.irotation = curve_of(nanoemMotionCameraKeyframeGetInterpolation(source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_ANGLE));
        keyframe.idistance = curve_of(nanoemMotionCameraKeyframeGetInterpolation(source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_DISTANCE));
        keyframe.ifov = curve_of(nanoemMotionCameraKeyframeGetInterpolation(source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_FOV));
        camera_out.camera_keyframes.push_back(keyframe);
    }

    // ---- IK 开关：VMD 的「表示枠」段里逐骨记录的开/关（nanoem 把它叫 model keyframe 的约束状态）----
    std::map<std::string, std::size_t> ik_index_of;
    const auto* model_keyframes = nanoemMotionGetAllModelKeyframeObjects(nanoem_motion.get(), &count);
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_motion_model_keyframe_t* source = model_keyframes[i];
        const FrameIndex frame = static_cast<FrameIndex>(
            nanoemMotionKeyframeObjectGetFrameIndex(nanoemMotionModelKeyframeGetKeyframeObject(source)));
        nanoem_rsize_t num_states = 0;
        const auto* states = nanoemMotionModelKeyframeGetAllConstraintStateObjects(source, &num_states);
        for (nanoem_rsize_t k = 0; k < num_states; k++) {
            const std::string name = to_utf8(factory.get(), nanoemMotionModelKeyframeConstraintStateGetBoneName(states[k]));
            if (name.empty()) {
                continue;   // 解不到骨名（nanoem 用 20 字节定长字段解析）—— 跳过，不假装知道是哪根骨
            }
            const std::size_t ik_at = track_index(result.ik_tracks, ik_index_of, name, set_ik_track_name);
            IkKeyframe keyframe;
            keyframe.frame = frame;
            keyframe.enabled = nanoemMotionModelKeyframeConstraintStateIsEnabled(states[k]) != 0;
            result.ik_tracks[ik_at].keyframes.push_back(keyframe);
        }
    }

    const auto t_convert = clock::now();

    // ---- 结构与归属检查 ----
    if (result.bone_tracks.empty() && result.morph_tracks.empty() && camera_out.camera_keyframes.empty()) {
        error = "the motion has no bone, morph or camera tracks at all";
        return false;
    }
    for (const auto& track : result.bone_tracks) {
        for (const auto& keyframe : track.keyframes) {
            if (keyframe.frame < 0) {
                error = "bone track '" + track.bone_name + "' has a negative frame index";
                return false;
            }
        }
    }
    // VMD 骨键的「物理演算後」位在 nanoem 的解析里被跳过（见头文件说明），所以这里明确说一下，
    // 不然票 06 会以为拿到的 physics_simulation_enabled 真的来自文件。
    if (invalid_bone_names > 0) {
        model.warn("vmd.bone_name_not_cp932",
                   std::to_string(invalid_bone_names) +
                       " bone keyframe name fields are not valid CP932; the decoder maps them to private-use or "
                       "replacement characters (Windows CP932 never fails), so the tracks made of those keyframes can "
                       "never match a bone name and are inert for evaluation and baking (the rest of the file is used "
                       "normally)");
    }
    if (invalid_morph_names > 0) {
        model.warn("vmd.morph_name_not_cp932",
                   std::to_string(invalid_morph_names) +
                       " morph keyframe name fields are not valid CP932; the tracks made of them can never match a "
                       "morph name");
    }
    if (empty_bone_names > 0) {
        model.warn("vmd.bone_keyframe_without_name",
                   std::to_string(empty_bone_names) + " bone keyframes carry an empty name field and were skipped");
    }
    if (empty_morph_names > 0) {
        model.warn("vmd.morph_keyframe_without_name",
                   std::to_string(empty_morph_names) + " morph keyframes carry an empty name field and were skipped");
    }
    if (!result.bone_tracks.empty()) {
        model.warn("vmd.physics_flag_not_exposed",
                   "VMD stores a per-keyframe 'physics off' bit in byte 63 of the 64 byte interpolation block, but "
                   "nanoem skips bytes 16..63 while parsing (nanoem.c nanoemMotionBoneKeyframeParseVMD), so every bone "
                   "keyframe is reported with physics_simulation_enabled=true; a motion that disables physics per "
                   "keyframe will be evaluated and baked as if physics were on");
    }
    std::size_t unmatched_bones = 0;
    for (const auto& track : result.bone_tracks) {
        if (model.skeleton.find(track.bone_name) < 0) {
            unmatched_bones++;
        }
    }
    if (unmatched_bones > 0) {
        model.warn("vmd.bone_tracks_not_in_model",
                   std::to_string(unmatched_bones) + " of " + std::to_string(result.bone_tracks.size()) +
                       " bone tracks name a bone that this model instance does not have; those tracks are kept "
                       "(evaluation is name indexed) but they cannot affect this instance");
    }
    std::size_t unmatched_morphs = 0;
    for (const auto& track : result.morph_tracks) {
        bool found = false;
        for (const auto& morph : model.morphs) {
            if (morph.name == track.morph_name) {
                found = true;
                break;
            }
        }
        if (!found) {
            unmatched_morphs++;
        }
    }
    if (unmatched_morphs > 0) {
        model.warn("vmd.morph_tracks_not_in_model",
                   std::to_string(unmatched_morphs) + " morph tracks name a morph that this model instance does not have");
    }
    if (!result.target_model_name.empty() && !model.name.empty() && result.target_model_name != model.name) {
        model.warn("vmd.target_model_name_mismatch",
                   "the motion was recorded for model '" + result.target_model_name + "' but this instance is '" +
                       model.name + "'; tracks are matched by bone and morph name only");
    }
    if (!model.skeleton.bones.empty() && result.bone_tracks.empty() && !camera_out.camera_keyframes.empty()) {
        model.warn("vmd.camera_only", "this motion only carries camera keyframes; the model instance is unaffected");
    }

    if (stats != nullptr) {
        stats->read_ms = std::chrono::duration<double, std::milli>(t_read - t_start).count();
        stats->parse_ms = std::chrono::duration<double, std::milli>(t_parse - t_read).count();
        stats->convert_ms = std::chrono::duration<double, std::milli>(t_convert - t_parse).count();
    }
    return true;
}

}  // namespace mmdm
