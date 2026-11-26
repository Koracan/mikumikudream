#include "io/vmd_reader.h"

#include "core/text_builder.h"
#include "io/vmd_camera.h"

#include "io/nanoem_support.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"

#include <array>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <vector>

namespace mmdm {
namespace {

using namespace mmdm::nanoem_support;

constexpr std::size_t kVmdHeaderSize = 30 + 20;
bool check_header(const std::vector<std::uint8_t> &bytes, std::string &error) {
    if (bytes.size() < kVmdHeaderSize) {
        error = TextBuilder()
                    .literal("file is shorter than a VMD header (")
                    .integer(static_cast<long long>(bytes.size()))
                    .literal(" bytes, need ")
                    .integer(static_cast<long long>(kVmdHeaderSize))
                    .literal(")")
                    .take();
        return false;
    }
    if (std::memcmp(bytes.data(), "Vocaloid Motion Data", 20) != 0) {
        error = "not a VMD file: the 30 byte signature is not 'Vocaloid Motion Data ...'";
        return false;
    }
    return true;
}

bool is_valid_cp932(const std::uint8_t *data, std::size_t length) {
    if (length == 0) {
        return true;
    }
#if defined(_WIN32)
    const int required = MultiByteToWideChar(932, MB_ERR_INVALID_CHARS, reinterpret_cast<const char *>(data),
                                             static_cast<int>(length), nullptr, 0);
    return required > 0;
#else
    return true;
#endif
}

std::int32_t read_le_int32(const std::uint8_t *data) {
    return static_cast<std::int32_t>(static_cast<std::uint32_t>(data[0]) | (static_cast<std::uint32_t>(data[1]) << 8) |
                                     (static_cast<std::uint32_t>(data[2]) << 16) |
                                     (static_cast<std::uint32_t>(data[3]) << 24));
}

bool check_fixed_names(const std::vector<std::uint8_t> &bytes, std::size_t *invalid_bone_names,
                       std::size_t *invalid_morph_names, std::string &error) {
    const struct {
        const char *what;
        std::size_t stride;
        std::size_t name_offset;
        std::size_t name_length;
    } sections[2] = {{"bone", 111, 0, 15}, {"morph", 23, 0, 15}};
    std::size_t offset = kVmdHeaderSize;
    for (const auto &section : sections) {
        if (offset + 4 > bytes.size()) {
            error = TextBuilder()
                        .literal("the file ends before the ")
                        .literal(section.what)
                        .literal(" keyframe count")
                        .take();
            return false;
        }
        const std::int32_t count = read_le_int32(bytes.data() + offset);
        offset += 4;
        if (count < 0) {
            error = TextBuilder()
                        .literal("the declared ")
                        .literal(section.what)
                        .literal(" keyframe count is negative (")
                        .integer(static_cast<long long>(count))
                        .literal(")")
                        .take();
            return false;
        }
        const std::size_t needed = static_cast<std::size_t>(count) * section.stride;
        if (needed > bytes.size() - offset) {
            error = TextBuilder()
                        .literal("the file declares ")
                        .integer(static_cast<long long>(count))
                        .literal(" ")
                        .literal(section.what)
                        .literal(" keyframes (")
                        .integer(static_cast<long long>(needed))
                        .literal(" bytes) but only ")
                        .integer(static_cast<long long>(bytes.size() - offset))
                        .literal(" bytes are left: the keyframe count does not match the file size")
                        .take();
            return false;
        }
        std::size_t invalid = 0;
        for (std::int32_t i = 0; i < count; i++) {
            const std::uint8_t *record = bytes.data() + offset + static_cast<std::size_t>(i) * section.stride;
            const std::uint8_t *name = record + section.name_offset;
            std::size_t used = 0;
            while (used < section.name_length && name[used] != 0) {
                used++;
            }
            if (!is_valid_cp932(name, used)) {
                invalid++;
            }
        }
        if (count > 0 && invalid == static_cast<std::size_t>(count)) {
            error = TextBuilder()
                        .literal("every one of the ")
                        .integer(static_cast<long long>(count))
                        .literal(" ")
                        .literal(section.what)
                        .literal(" keyframe name fields is invalid CP932: the fixed 15 byte name field cannot be "
                                 "decoded at all")
                        .take();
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

// nanoem 读完前 16 字节就跳过 16..63，且按 (x1,y1,x2,y2) 解释：曲线必须自己读。

struct BoneInterpolationBlock {
    std::string name;
    std::uint32_t frame = 0;
    std::array<std::uint8_t, 64> bytes{};
};

constexpr std::size_t kBoneKeyframeStride = 111;
constexpr std::size_t kBoneInterpolationOffset = 47;

std::vector<BoneInterpolationBlock> collect_bone_interpolation_blocks(const std::vector<std::uint8_t> &bytes) {
    std::vector<BoneInterpolationBlock> blocks;
    if (bytes.size() < kVmdHeaderSize + 4) {
        return blocks;
    }
    const std::int32_t count = read_le_int32(bytes.data() + kVmdHeaderSize);
    if (count < 0) {
        return blocks;
    }
    const std::size_t base = kVmdHeaderSize + 4;
    if (static_cast<std::size_t>(count) * kBoneKeyframeStride > bytes.size() - base) {
        return blocks;
    }
    blocks.reserve(static_cast<std::size_t>(count));
    for (std::int32_t i = 0; i < count; i++) {
        const std::uint8_t *record = bytes.data() + base + static_cast<std::size_t>(i) * kBoneKeyframeStride;
        std::size_t used = 0;
        while (used < 15 && record[used] != 0) {
            used++;
        }
        BoneInterpolationBlock block;
        block.name = io::ansi_to_utf8(std::string(reinterpret_cast<const char *>(record), used));
        block.frame = static_cast<std::uint32_t>(read_le_int32(record + 15));
        std::memcpy(block.bytes.data(), record + kBoneInterpolationOffset, block.bytes.size());
        blocks.push_back(block);
    }
    return blocks;
}

InterpolationCurve curve_of_block(const std::array<std::uint8_t, 64> &block, std::size_t channel) {
    InterpolationCurve curve;
    curve.x1 = block[16 * channel];
    curve.y1 = block[16 * channel + 4];
    curve.x2 = block[16 * channel + 8];
    curve.y2 = block[16 * channel + 12];
    return curve;
}

constexpr std::size_t kMorphKeyframeStride = 23;
constexpr std::size_t kCameraKeyframeStride = 61;
constexpr std::size_t kCameraInterpolationOffset = 32;

struct CameraInterpolationBlock {
    std::uint32_t frame = 0;
    std::array<std::uint8_t, 24> bytes{};
};

std::vector<CameraInterpolationBlock> collect_camera_interpolation_blocks(const std::vector<std::uint8_t> &bytes) {
    std::vector<CameraInterpolationBlock> blocks;
    if (bytes.size() < kVmdHeaderSize + 4) {
        return blocks;
    }
    const std::int32_t bone_count = read_le_int32(bytes.data() + kVmdHeaderSize);
    if (bone_count < 0) {
        return blocks;
    }
    std::size_t offset = kVmdHeaderSize + 4 + static_cast<std::size_t>(bone_count) * kBoneKeyframeStride;
    if (offset + 4 > bytes.size()) {
        return blocks;
    }
    const std::int32_t morph_count = read_le_int32(bytes.data() + offset);
    if (morph_count < 0) {
        return blocks;
    }
    offset += 4 + static_cast<std::size_t>(morph_count) * kMorphKeyframeStride;
    if (offset + 4 > bytes.size()) {
        return blocks;
    }
    const std::int32_t camera_count = read_le_int32(bytes.data() + offset);
    if (camera_count < 0) {
        return blocks;
    }
    offset += 4;
    if (static_cast<std::size_t>(camera_count) * kCameraKeyframeStride > bytes.size() - offset) {
        return blocks;
    }
    blocks.reserve(static_cast<std::size_t>(camera_count));
    for (std::int32_t i = 0; i < camera_count; i++) {
        CameraInterpolationBlock block;
        block.frame = static_cast<std::uint32_t>(read_le_int32(bytes.data() + offset));
        std::memcpy(block.bytes.data(), bytes.data() + offset + kCameraInterpolationOffset, block.bytes.size());
        blocks.push_back(block);
        offset += kCameraKeyframeStride;
    }
    return blocks;
}

InterpolationCurve camera_curve_of_block(const std::array<std::uint8_t, 24> &block, std::size_t channel) {
    InterpolationCurve curve;
    curve.x1 = block[4 * channel + 0];
    curve.x2 = block[4 * channel + 1];
    curve.y1 = block[4 * channel + 2];
    curve.y2 = block[4 * channel + 3];
    return curve;
}

InterpolationCurve curve_of(const nanoem_u8_t *values) {
    InterpolationCurve curve;
    if (values != nullptr) {
        curve.x1 = values[0];
        curve.y1 = values[1];
        curve.x2 = values[2];
        curve.y2 = values[3];
    }
    return curve;
}

template <typename T, typename SetName>
std::size_t track_index(std::vector<T> &tracks, std::map<std::string, std::size_t> &index_of, const std::string &name,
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

template <typename T, typename BaseObject, typename FrameObject>
bool order_by_file_index(const std::vector<const T *> &objects, BaseObject base_object, FrameObject frame_object,
                         const std::vector<std::uint32_t> &file_frames, std::vector<const T *> &out) {
    const std::size_t count = objects.size();
    out.clear();
    if (count == 0) {
        return true;
    }
    out.assign(count, nullptr);
    const bool verify = file_frames.size() == count;
    for (std::size_t i = 0; i < count; i++) {
        const int index = nanoemMotionKeyframeObjectGetIndex(base_object(objects[i]));
        if (index < 0 || static_cast<std::size_t>(index) >= count) {
            out.clear();
            return false;
        }
        const std::size_t at = static_cast<std::size_t>(index);
        if (out[at] != nullptr) {
            out.clear();
            return false;
        }
        if (verify && static_cast<std::uint32_t>(frame_object(objects[i])) != file_frames[at]) {
            out.clear();
            return false;
        }
        out[at] = objects[i];
    }
    return true;
}

template <typename Key> std::vector<std::uint32_t> file_frame_sequence(const std::vector<Key> &keys, bool usable) {
    std::vector<std::uint32_t> frames;
    if (!usable)
        return frames;
    frames.reserve(keys.size());
    for (const Key &key : keys)
        frames.push_back(key.frame);
    return frames;
}

constexpr std::size_t kRawNameFieldSize = 15;

std::vector<std::uint8_t> file_name_field(const std::vector<std::uint8_t> &raw, const std::string &decoded,
                                          std::size_t size) {
    if (!raw.empty())
        return raw;
    return io::canonical_fixed_text_field(decoded, size, size);
}

std::vector<std::uint8_t> kept_raw_name_field(const std::vector<std::uint8_t> &raw, const std::string &decoded,
                                              const std::string &name) {
    const std::vector<std::uint8_t> field = file_name_field(raw, decoded, kRawNameFieldSize);
    if (field.size() != kRawNameFieldSize)
        return {};
    if (field == io::canonical_fixed_text_field(name, kRawNameFieldSize, kRawNameFieldSize))
        return {};
    return field;
}

void carry_raw_bone_record(const io::VmdFile &snapshot, bool snapshot_ok, std::size_t at, const std::string &name,
                           BoneKeyframe &keyframe, std::size_t &mismatches) {
    if (!snapshot_ok || at >= snapshot.bone_keys.size())
        return;
    const io::VmdBoneKey &record = snapshot.bone_keys[at];
    if (record.frame != static_cast<std::uint32_t>(keyframe.frame)) {
        mismatches++;
        return;
    }
    const std::vector<std::uint8_t> kept = kept_raw_name_field(record.raw_name_field, record.bone_name, name);
    keyframe.raw_name_field.assign(kept);
    keyframe.raw_interpolation.assign(record.raw_interpolation);
}

void carry_raw_morph_record(const io::VmdFile &snapshot, bool snapshot_ok, std::size_t at, const std::string &name,
                            MorphKeyframe &keyframe, std::size_t &mismatches) {
    if (!snapshot_ok || at >= snapshot.morph_keys.size())
        return;
    const io::VmdMorphKey &record = snapshot.morph_keys[at];
    if (record.frame != static_cast<std::uint32_t>(keyframe.frame)) {
        mismatches++;
        return;
    }
    const std::vector<std::uint8_t> kept = kept_raw_name_field(record.raw_name_field, record.morph_name, name);
    if (!kept.empty())
        keyframe.raw_name_field = kept;
}

void set_bone_track_name(BoneTrack &track, const std::string &name) { track.bone_name = name; }
void set_morph_track_name(MorphTrack &track, const std::string &name) { track.morph_name = name; }
void set_ik_track_name(IkTrack &track, const std::string &name) { track.bone_name = name; }

template <class Key> bool a_key_before_zero(const std::vector<Key> &keys) {
    for (const Key &key : keys) {
        if (key.frame < 0)
            return true;
    }
    return false;
}

//   The one sentence a track whose keys hold a frame below zero is refused with: the file spells a frame as a 32-bit
//   index, so a frame past the top of the signed range reads as a negative one, and no track can place it.
std::string a_negative_frame_refused(const mmdm::Motion &motion, const mmdm::Motion &camera) {
    for (const BoneTrack &track : motion.bone_tracks) {
        if (a_key_before_zero(track.keyframes))
            return TextBuilder()
                .literal("bone track '")
                .literal(track.bone_name)
                .literal("' has a negative frame index")
                .take();
    }
    for (const MorphTrack &track : motion.morph_tracks) {
        if (a_key_before_zero(track.keyframes))
            return TextBuilder()
                .literal("morph track '")
                .literal(track.morph_name)
                .literal("' has a negative frame index")
                .take();
    }
    for (const IkTrack &track : motion.ik_tracks) {
        if (a_key_before_zero(track.keyframes))
            return TextBuilder()
                .literal("IK track '")
                .literal(track.bone_name)
                .literal("' has a negative frame index")
                .take();
    }
    if (a_key_before_zero(camera.camera_keyframes))
        return "the camera track has a negative frame index";
    return std::string();
}

}

bool load_motion_file(const std::string &path, const ModelAsset &asset, mmdm::Motion &motion_out,
                      mmdm::Motion &camera_out, std::vector<LoadWarning> *warnings, std::string &error,
                      MotionLoadStats *stats, io::VmdFile *file_out) {
    using clock = std::chrono::steady_clock;
    const auto t_start = clock::now();
    const auto warn = [warnings](const std::string &code, const std::string &message) {
        if (warnings != nullptr)
            warnings->push_back(LoadWarning{code, message});
    };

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

    io::VmdFile file_snapshot;
    std::string snapshot_error;
    const bool snapshot_ok = io::parse_vmd_bytes(bytes.data(), bytes.size(), file_snapshot, &snapshot_error, nullptr);
    if (file_out != nullptr) {
        *file_out = snapshot_ok ? file_snapshot : io::VmdFile();
    }
    std::size_t order_fallbacks = 0;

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
            error = TextBuilder().literal("nanoem rejected the motion: ").literal(status_text(status)).take();
            return false;
        }
        if (consumed != total) {
            error = TextBuilder()
                        .literal("nanoem consumed only ")
                        .integer(static_cast<long long>(consumed))
                        .literal(" of ")
                        .integer(static_cast<long long>(total))
                        .literal(" bytes: the declared keyframe counts do not add up to the file size (the rest "
                                 "would be silently dropped), so we refuse the file")
                        .take();
            return false;
        }
    }
    const auto t_parse = clock::now();

    mmdm::Motion &result = motion_out;
    result = mmdm::Motion();
    camera_out = mmdm::Motion();
    result.target_model_name = to_utf8(factory.get(), nanoemMotionGetTargetModelName(nanoem_motion.get()));
    result.max_frame = nanoemMotionGetMaxFrameIndex(nanoem_motion.get());
    camera_out.max_frame = result.max_frame;

    std::size_t empty_bone_names = 0;
    std::size_t empty_morph_names = 0;

    const std::vector<BoneInterpolationBlock> interpolation_blocks = collect_bone_interpolation_blocks(bytes);
    std::map<std::pair<std::string, std::uint32_t>, std::size_t> block_of;
    for (std::size_t i = 0; i < interpolation_blocks.size(); i++) {
        block_of.emplace(std::make_pair(interpolation_blocks[i].name, interpolation_blocks[i].frame), i);
    }
    std::size_t interpolation_block_misses = 0;
    std::size_t raw_record_mismatches = 0;

    const std::vector<CameraInterpolationBlock> camera_blocks = collect_camera_interpolation_blocks(bytes);
    std::map<std::uint32_t, std::size_t> camera_block_of;
    for (std::size_t i = 0; i < camera_blocks.size(); i++) {
        camera_block_of.emplace(camera_blocks[i].frame, i);
    }
    std::size_t camera_interpolation_block_misses = 0;

    std::map<std::string, std::size_t> bone_index_of;
    nanoem_rsize_t count = 0;
    const auto *bone_keyframes = nanoemMotionGetAllBoneKeyframeObjects(nanoem_motion.get(), &count);
    const std::vector<std::uint32_t> file_frames = file_frame_sequence(file_snapshot.bone_keys, snapshot_ok);
    const std::vector<const nanoem_motion_bone_keyframe_t *> bone_source_order(bone_keyframes, bone_keyframes + count);
    std::vector<const nanoem_motion_bone_keyframe_t *> bone_in_file_order;
    const bool bone_file_order = order_by_file_index(
        bone_source_order,
        [](const nanoem_motion_bone_keyframe_t *keyframe) {
            return nanoemMotionBoneKeyframeGetKeyframeObject(keyframe);
        },
        [](const nanoem_motion_bone_keyframe_t *keyframe) {
            return nanoemMotionKeyframeObjectGetFrameIndex(nanoemMotionBoneKeyframeGetKeyframeObject(keyframe));
        },
        file_frames, bone_in_file_order);
    if (!bone_file_order)
        order_fallbacks++;
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_motion_bone_keyframe_t *source =
            bone_file_order ? bone_in_file_order[static_cast<std::size_t>(i)] : bone_keyframes[i];
        const std::string name = to_utf8(factory.get(), nanoemMotionBoneKeyframeGetName(source));
        if (name.empty()) {
            empty_bone_names++;
            continue;
        }
        const std::size_t bone_at = track_index(result.bone_tracks, bone_index_of, name, set_bone_track_name);
        BoneKeyframe keyframe;
        keyframe.file_record = bone_file_order ? static_cast<int>(i) : -1;
        keyframe.frame = static_cast<FrameIndex>(
            nanoemMotionKeyframeObjectGetFrameIndex(nanoemMotionBoneKeyframeGetKeyframeObject(source)));
        if (keyframe.file_record >= 0) {
            carry_raw_bone_record(file_snapshot, snapshot_ok, static_cast<std::size_t>(i), name, keyframe,
                                  raw_record_mismatches);
        }
        const nanoem_f32_t *translation = nanoemMotionBoneKeyframeGetTranslation(source);
        if (translation != nullptr) {
            keyframe.translation = Vec3{translation[0], translation[1], translation[2]};
        }
        const nanoem_f32_t *orientation = nanoemMotionBoneKeyframeGetOrientation(source);
        if (orientation != nullptr) {
            keyframe.rotation = Vec4{orientation[0], orientation[1], orientation[2], orientation[3]};
        }
        const auto block_it = block_of.find(std::make_pair(name, static_cast<std::uint32_t>(keyframe.frame)));
        if (block_it != block_of.end()) {
            const std::array<std::uint8_t, 64> &block = interpolation_blocks[block_it->second].bytes;
            keyframe.ix = curve_of_block(block, 0);
            keyframe.iy = curve_of_block(block, 1);
            keyframe.iz = curve_of_block(block, 2);
            keyframe.irotation = curve_of_block(block, 3);
        } else {
            interpolation_block_misses++;
            keyframe.ix = curve_of(nanoemMotionBoneKeyframeGetInterpolation(
                source, NANOEM_MOTION_BONE_KEYFRAME_INTERPOLATION_TYPE_TRANSLATION_X));
            keyframe.iy = curve_of(nanoemMotionBoneKeyframeGetInterpolation(
                source, NANOEM_MOTION_BONE_KEYFRAME_INTERPOLATION_TYPE_TRANSLATION_Y));
            keyframe.iz = curve_of(nanoemMotionBoneKeyframeGetInterpolation(
                source, NANOEM_MOTION_BONE_KEYFRAME_INTERPOLATION_TYPE_TRANSLATION_Z));
            keyframe.irotation = curve_of(nanoemMotionBoneKeyframeGetInterpolation(
                source, NANOEM_MOTION_BONE_KEYFRAME_INTERPOLATION_TYPE_ORIENTATION));
        }
        keyframe.physics_simulation_enabled = nanoemMotionBoneKeyframeIsPhysicsSimulationEnabled(source) != 0;
        result.bone_tracks[bone_at].keyframes.push_back(keyframe);
    }

    std::map<std::string, std::size_t> morph_index_of;
    const auto *morph_keyframes = nanoemMotionGetAllMorphKeyframeObjects(nanoem_motion.get(), &count);
    const std::vector<std::uint32_t> morph_file_frames = file_frame_sequence(file_snapshot.morph_keys, snapshot_ok);
    const std::vector<const nanoem_motion_morph_keyframe_t *> morph_source_order(morph_keyframes,
                                                                                 morph_keyframes + count);
    std::vector<const nanoem_motion_morph_keyframe_t *> morph_in_file_order;
    const bool morph_file_order = order_by_file_index(
        morph_source_order,
        [](const nanoem_motion_morph_keyframe_t *keyframe) {
            return nanoemMotionMorphKeyframeGetKeyframeObject(keyframe);
        },
        [](const nanoem_motion_morph_keyframe_t *keyframe) {
            return nanoemMotionKeyframeObjectGetFrameIndex(nanoemMotionMorphKeyframeGetKeyframeObject(keyframe));
        },
        morph_file_frames, morph_in_file_order);
    if (!morph_file_order)
        order_fallbacks++;
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_motion_morph_keyframe_t *source =
            morph_file_order ? morph_in_file_order[static_cast<std::size_t>(i)] : morph_keyframes[i];
        const std::string name = to_utf8(factory.get(), nanoemMotionMorphKeyframeGetName(source));
        if (name.empty()) {
            empty_morph_names++;
            continue;
        }
        const std::size_t morph_at = track_index(result.morph_tracks, morph_index_of, name, set_morph_track_name);
        MorphKeyframe keyframe;
        keyframe.file_record = morph_file_order ? static_cast<int>(i) : -1;
        keyframe.frame = static_cast<FrameIndex>(
            nanoemMotionKeyframeObjectGetFrameIndex(nanoemMotionMorphKeyframeGetKeyframeObject(source)));
        keyframe.weight = nanoemMotionMorphKeyframeGetWeight(source);
        if (keyframe.file_record >= 0) {
            carry_raw_morph_record(file_snapshot, snapshot_ok, static_cast<std::size_t>(i), name, keyframe,
                                   raw_record_mismatches);
        }
        result.morph_tracks[morph_at].keyframes.push_back(keyframe);
    }

    const auto *camera_keyframes = nanoemMotionGetAllCameraKeyframeObjects(nanoem_motion.get(), &count);
    const std::vector<std::uint32_t> camera_file_frames = file_frame_sequence(file_snapshot.camera_keys, snapshot_ok);
    const std::vector<const nanoem_motion_camera_keyframe_t *> camera_source_order(camera_keyframes,
                                                                                   camera_keyframes + count);
    std::vector<const nanoem_motion_camera_keyframe_t *> camera_in_file_order;
    const bool camera_file_order = order_by_file_index(
        camera_source_order,
        [](const nanoem_motion_camera_keyframe_t *keyframe) {
            return nanoemMotionCameraKeyframeGetKeyframeObject(keyframe);
        },
        [](const nanoem_motion_camera_keyframe_t *keyframe) {
            return nanoemMotionKeyframeObjectGetFrameIndex(nanoemMotionCameraKeyframeGetKeyframeObject(keyframe));
        },
        camera_file_frames, camera_in_file_order);
    if (!camera_file_order)
        order_fallbacks++;
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_motion_camera_keyframe_t *source =
            camera_file_order ? camera_in_file_order[static_cast<std::size_t>(i)] : camera_keyframes[i];
        CameraKeyframe keyframe;
        keyframe.frame = static_cast<FrameIndex>(
            nanoemMotionKeyframeObjectGetFrameIndex(nanoemMotionCameraKeyframeGetKeyframeObject(source)));
        const nanoem_f32_t *look_at = nanoemMotionCameraKeyframeGetLookAt(source);
        if (look_at != nullptr) {
            keyframe.look_at = Vec3{look_at[0], look_at[1], look_at[2]};
        }
        const float no_rotation[3] = {0.0f, 0.0f, 0.0f};
        const nanoem_f32_t *angle = nanoemMotionCameraKeyframeGetAngle(source);
        keyframe.rotation = io::vmd_camera_rotation(angle != nullptr ? angle : no_rotation);
        keyframe.distance = nanoemMotionCameraKeyframeGetDistance(source);
        keyframe.fov = nanoemMotionCameraKeyframeGetFov(source);
        keyframe.perspective = nanoemMotionCameraKeyframeIsPerspectiveView(source) != 0;
        const auto camera_block_it = camera_block_of.find(static_cast<std::uint32_t>(keyframe.frame));
        if (camera_block_it != camera_block_of.end()) {
            const std::array<std::uint8_t, 24> &block = camera_blocks[camera_block_it->second].bytes;
            keyframe.ix = camera_curve_of_block(block, 0);
            keyframe.iy = camera_curve_of_block(block, 1);
            keyframe.iz = camera_curve_of_block(block, 2);
            keyframe.irotation = camera_curve_of_block(block, 3);
            keyframe.idistance = camera_curve_of_block(block, 4);
            keyframe.ifov = camera_curve_of_block(block, 5);
        } else {
            camera_interpolation_block_misses++;
            keyframe.ix = curve_of(nanoemMotionCameraKeyframeGetInterpolation(
                source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_LOOKAT_X));
            keyframe.iy = curve_of(nanoemMotionCameraKeyframeGetInterpolation(
                source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_LOOKAT_Y));
            keyframe.iz = curve_of(nanoemMotionCameraKeyframeGetInterpolation(
                source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_LOOKAT_Z));
            keyframe.irotation = curve_of(nanoemMotionCameraKeyframeGetInterpolation(
                source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_ANGLE));
            keyframe.idistance = curve_of(nanoemMotionCameraKeyframeGetInterpolation(
                source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_DISTANCE));
            keyframe.ifov = curve_of(nanoemMotionCameraKeyframeGetInterpolation(
                source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_FOV));
        }
        camera_out.camera_keyframes.push_back(keyframe);
    }
    if (camera_interpolation_block_misses > 0) {
        warn("vmd.camera_interpolation_block_not_found",
             TextBuilder()
                 .integer(static_cast<long long>(camera_interpolation_block_misses))
                 .literal(" camera keyframes could not be paired with a raw 24 byte interpolation block (a file "
                          "that repeats the same camera frame does this); those keys fall back to nanoem's column "
                          "read, where one curve's four parameters are not the four bytes the file stores, so "
                          "their curves are not the real ones")
                 .take());
    }

    std::map<std::string, std::size_t> ik_index_of;
    const auto *model_keyframes = nanoemMotionGetAllModelKeyframeObjects(nanoem_motion.get(), &count);
    const std::vector<std::uint32_t> ik_file_frames = file_frame_sequence(file_snapshot.ik_keys, snapshot_ok);
    const std::vector<const nanoem_motion_model_keyframe_t *> ik_source_order(model_keyframes, model_keyframes + count);
    std::vector<const nanoem_motion_model_keyframe_t *> ik_in_file_order;
    const bool ik_file_order = order_by_file_index(
        ik_source_order,
        [](const nanoem_motion_model_keyframe_t *keyframe) {
            return nanoemMotionModelKeyframeGetKeyframeObject(keyframe);
        },
        [](const nanoem_motion_model_keyframe_t *keyframe) {
            return nanoemMotionKeyframeObjectGetFrameIndex(nanoemMotionModelKeyframeGetKeyframeObject(keyframe));
        },
        ik_file_frames, ik_in_file_order);
    if (!ik_file_order)
        order_fallbacks++;
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_motion_model_keyframe_t *source =
            ik_file_order ? ik_in_file_order[static_cast<std::size_t>(i)] : model_keyframes[i];
        const FrameIndex frame = static_cast<FrameIndex>(
            nanoemMotionKeyframeObjectGetFrameIndex(nanoemMotionModelKeyframeGetKeyframeObject(source)));
        nanoem_rsize_t num_states = 0;
        const auto *states = nanoemMotionModelKeyframeGetAllConstraintStateObjects(source, &num_states);
        for (nanoem_rsize_t k = 0; k < num_states; k++) {
            const std::string name =
                to_utf8(factory.get(), nanoemMotionModelKeyframeConstraintStateGetBoneName(states[k]));
            if (name.empty()) {
                continue;
            }
            const std::size_t ik_at = track_index(result.ik_tracks, ik_index_of, name, set_ik_track_name);
            IkKeyframe keyframe;
            keyframe.frame = frame;
            keyframe.enabled = nanoemMotionModelKeyframeConstraintStateIsEnabled(states[k]) != 0;
            result.ik_tracks[ik_at].keyframes.push_back(keyframe);
        }
    }

    if (order_fallbacks > 0) {
        warn("vmd.file_order_unavailable",
             TextBuilder()
                 .integer(static_cast<long long>(order_fallbacks))
                 .literal(" of the four keyframe classes could not be put back into the source file's order: "
                          "nanoem's recorded file index disagrees with the records our own byte scan of the same "
                          "file saw (or that scan failed). Those keys keep nanoem's order, which sorts every "
                          "track's keys by frame index and may therefore reorder keys that share a frame or are "
                          "not ascending in the file")
                 .take());
    }

    if (raw_record_mismatches > 0) {
        warn("vmd.raw_record_not_carried",
             TextBuilder()
                 .integer(static_cast<long long>(raw_record_mismatches))
                 .literal(" keyframe record(s) could not be paired with their raw record in the same file (the "
                          "record index our byte scan and nanoem's file index agreed on points at a different "
                          "frame): those keys keep the rebuilt name field / interpolation block, so 'load then "
                          "write' is not byte for byte for them")
                 .take());
    }

    const auto t_convert = clock::now();

    if (result.bone_tracks.empty() && result.morph_tracks.empty() && camera_out.camera_keyframes.empty()) {
        error = "the motion has no bone, morph or camera tracks at all";
        return false;
    }
    if (std::string refused = a_negative_frame_refused(result, camera_out); !refused.empty()) {
        error = std::move(refused);
        return false;
    }
    if (invalid_bone_names > 0) {
        warn("vmd.bone_name_not_cp932",
             TextBuilder()
                 .integer(static_cast<long long>(invalid_bone_names))
                 .literal(" bone keyframe name fields are not valid CP932; the decoder maps them to private-use "
                          "or replacement characters (Windows CP932 never fails), so the tracks made of those "
                          "keyframes can never match a bone name and are inert for evaluation and baking (the "
                          "rest of the file is used normally)")
                 .take());
    }
    if (invalid_morph_names > 0) {
        warn("vmd.morph_name_not_cp932",
             TextBuilder()
                 .integer(static_cast<long long>(invalid_morph_names))
                 .literal(" morph keyframe name fields are not valid CP932; the tracks made of them can never "
                          "match a morph name")
                 .take());
    }
    if (empty_bone_names > 0) {
        warn("vmd.bone_keyframe_without_name",
             TextBuilder()
                 .integer(static_cast<long long>(empty_bone_names))
                 .literal(" bone keyframes carry an empty name field and were skipped")
                 .take());
    }
    if (empty_morph_names > 0) {
        warn("vmd.morph_keyframe_without_name",
             TextBuilder()
                 .integer(static_cast<long long>(empty_morph_names))
                 .literal(" morph keyframes carry an empty name field and were skipped")
                 .take());
    }
    if (interpolation_block_misses > 0) {
        warn("vmd.interpolation_block_not_found",
             TextBuilder()
                 .integer(static_cast<long long>(interpolation_block_misses))
                 .literal(" bone keyframes could not be paired with a raw 64 byte interpolation block (a file "
                          "that repeats the same bone name and frame does this); those keys fall back to the "
                          "first 16 bytes, where the Z translation and rotation x1 are not stored, so their "
                          "curves are not the real ones")
                 .take());
    }
    std::size_t unmatched_bones = 0;
    for (const auto &track : result.bone_tracks) {
        if (asset.skeleton.find(track.bone_name) < 0) {
            unmatched_bones++;
        }
    }
    if (unmatched_bones > 0) {
        warn("vmd.bone_tracks_not_in_model",
             TextBuilder()
                 .integer(static_cast<long long>(unmatched_bones))
                 .literal(" of ")
                 .integer(static_cast<long long>(result.bone_tracks.size()))
                 .literal(" bone tracks name a bone that this model instance does not have; those tracks are "
                          "kept (evaluation is name indexed) but they cannot affect this instance")
                 .take());
    }
    std::size_t unmatched_morphs = 0;
    for (const auto &track : result.morph_tracks) {
        bool found = false;
        for (const auto &morph : asset.morphs) {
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
        warn("vmd.morph_tracks_not_in_model",
             TextBuilder()
                 .integer(static_cast<long long>(unmatched_morphs))
                 .literal(" morph tracks name a morph that this model instance does not have")
                 .take());
    }
    if (!result.target_model_name.empty() && !asset.name.empty() && result.target_model_name != asset.name) {
        warn("vmd.target_model_name_mismatch", TextBuilder()
                                                   .literal("the motion was recorded for model '")
                                                   .literal(result.target_model_name)
                                                   .literal("' but this instance is '")
                                                   .literal(asset.name)
                                                   .literal("'; tracks are matched by bone and morph name only")
                                                   .take());
    }
    if (!asset.skeleton.bones.empty() && result.bone_tracks.empty() && !camera_out.camera_keyframes.empty()) {
        warn("vmd.camera_only", "this motion only carries camera keyframes; the model instance is unaffected");
    }

    if (stats != nullptr) {
        stats->read_ms = std::chrono::duration<double, std::milli>(t_read - t_start).count();
        stats->parse_ms = std::chrono::duration<double, std::milli>(t_parse - t_read).count();
        stats->convert_ms = std::chrono::duration<double, std::milli>(t_convert - t_parse).count();
    }
    return true;
}

}
