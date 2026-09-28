#include "io/vmd_reader.h"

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

// 64 字节插值块的**真实**布局（票 10）：4 个通道各占 16 字节，控制值在块内 stride 4 ——
// 通道 ch 的 (x1,y1,x2,y2) 在 16*ch + {0,4,8,12}。
//
// 为什么不能直接用 nanoem 给的曲线：nanoem 读完前 16 字节就跳过第 16..63 字节，并且把前 16 字节按
// stride 1 的**列**读成 4 条曲线。因为整块是「21 字节序列的 4 个滑动副本」，平移 X 与平移 Y 恰好被
// 摆对，而平移 Z 与旋转通道的 x1 永远读到那个固定为 0 的填充字节 —— 默认曲线看不出来，
// 任何非默认曲线就与真实 MMD 不同（实测样机 frame 5 的旋转：9.59° vs 应有 7.50°）。
// 骨键是定长记录，所以按偏移重走一遍原始字节即可，不必碰 vendored 的 nanoem。
struct BoneInterpolationBlock {
    std::string name;   // CP932 → UTF-8（与 nanoem 同一套解码，用来配对键）
    std::uint32_t frame = 0;
    std::array<std::uint8_t, 64> bytes{};
};

constexpr std::size_t kBoneKeyframeStride = 111;
constexpr std::size_t kBoneInterpolationOffset = 47;   // 15 名字 + 4 帧 + 12 平移 + 16 旋转

std::vector<BoneInterpolationBlock> collect_bone_interpolation_blocks(const std::vector<std::uint8_t>& bytes) {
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
        return blocks;   // 键数与字节数不符：check_fixed_names 已经报错，这里不重复
    }
    blocks.reserve(static_cast<std::size_t>(count));
    for (std::int32_t i = 0; i < count; i++) {
        const std::uint8_t* record = bytes.data() + base + static_cast<std::size_t>(i) * kBoneKeyframeStride;
        std::size_t used = 0;
        while (used < 15 && record[used] != 0) {
            used++;
        }
        BoneInterpolationBlock block;
        block.name = io::ansi_to_utf8(std::string(reinterpret_cast<const char*>(record), used));
        block.frame = static_cast<std::uint32_t>(read_le_int32(record + 15));
        std::memcpy(block.bytes.data(), record + kBoneInterpolationOffset, block.bytes.size());
        blocks.push_back(block);
    }
    return blocks;
}

InterpolationCurve curve_of_block(const std::array<std::uint8_t, 64>& block, std::size_t channel) {
    InterpolationCurve curve;
    curve.x1 = block[16 * channel];
    curve.y1 = block[16 * channel + 4];
    curve.x2 = block[16 * channel + 8];
    curve.y2 = block[16 * channel + 12];
    return curve;
}

// 相机键的原始 24 字节块（真实布局：每条曲线连续 4 字节，组内 (x1, x2, y1, y2)）。
//
// 为什么要重走原始字节：nanoem 按「列」读这 24 字节（nanoem.c::nanoemMotionCameraKeyframeParseVMD：
// 字节 6*i + j 进通道 j 的第 i 个参数），于是通道 j 拿到 b_j, b_{6+j}, b_{12+j}, b_{18+j} 四个互不
// 相邻的字节。默认块两种读法都得到恒等曲线、看不出来，任何非默认曲线就与真实 MMD 不同。
// 相机键也是定长记录（帧 4 + 距离 4 + 位置 12 + 旋转 12 + 插值 24 + 视野角 4 + 投影 1 = 61），
// 所以按偏移重走一遍即可，不必碰 vendored 的 nanoem。
constexpr std::size_t kMorphKeyframeStride = 23;
constexpr std::size_t kCameraKeyframeStride = 61;
constexpr std::size_t kCameraInterpolationOffset = 32;   // 4 帧 + 4 距离 + 12 位置 + 12 旋转

struct CameraInterpolationBlock {
    std::uint32_t frame = 0;
    std::array<std::uint8_t, 24> bytes{};
};

std::vector<CameraInterpolationBlock> collect_camera_interpolation_blocks(const std::vector<std::uint8_t>& bytes) {
    std::vector<CameraInterpolationBlock> blocks;
    if (bytes.size() < kVmdHeaderSize + 4) {
        return blocks;
    }
    const std::int32_t bone_count = read_le_int32(bytes.data() + kVmdHeaderSize);
    if (bone_count < 0) {
        return blocks;
    }
    // 骨段与形态段都是定长记录，直接走过去；任何一段的键数与剩余字节对不上就返回空表，
    // 调用方退回 nanoem 的列读法（并记一次缺块），绝不假装拿到的是真实曲线。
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

// 真实布局里通道 c 的 4 个参数 = 连续字节 4c + {0,1,2,3}，含义 (x1, x2, y1, y2)。
InterpolationCurve camera_curve_of_block(const std::array<std::uint8_t, 24>& block, std::size_t channel) {
    InterpolationCurve curve;
    curve.x1 = block[4 * channel + 0];
    curve.x2 = block[4 * channel + 1];
    curve.y1 = block[4 * channel + 2];
    curve.y2 = block[4 * channel + 3];
    return curve;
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

// ---- 原始出现顺序（票 23）----
//
// **缺陷**：nanoem 解析 VMD 时对每个键段做了一次**按帧号的全局非稳定 qsort**
// （third_party/nanoem/vendor/nanoem/nanoem.c:5322/5354/5384/5412/5444/5476；
// nanoemMotionCompareKeyframe 只比 frame_index，相等时先后由 qsort 定），
// 于是「文件里的第几条」在解析之后就没了 —— 两条轨道在同一帧各有键时（样机 pendulum-free /
// pendulum-tilt：2 条键、2 条轨道、都在帧 0，首差 byte 54）轨道的先后会被 qsort 打乱，
// 相机键的乱序（.dsh/ground/collect2/cam-authored.vmd：0,15,7,26,30）会被排成升序。
//
// **修法**：nanoem 在排序**之前**已经把文件序号记在每个对象上（nanoem.c 的
// `keyframe->base.index = (int) i`，i = 该记录在段里的下标），公开 API 是
// nanoemMotionKeyframeObjectGetIndex()。我们把它读回来当**定序依据**（不是接受 qsort 的结果），
// 并用**我们自己的字节走法**（io::VmdFile 那份快照，见 vmd_reader.h）逐条核对「第 i 条记录是不是这一帧」——
// 两个来源不一致就不用它，退回 nanoem 的顺序并记一次 warning（宁可不改顺序，也不假装知道）。
//
// 为什么这样够：VMD 每个键段的记录数、每条记录的帧号都是定长字段，我们的字节走法能独立数出来；
// 序号在段内是**全序**（一一对应），所以「按序号排」等价于「按文件里的字节顺序排」，与帧号大小无关 ——
// 这正是「不重排序」要的那件事（而「按帧号再排一次」是缺陷本身，不许用）。
template <typename T, typename BaseObject, typename FrameObject>
bool order_by_file_index(const std::vector<const T*>& objects, BaseObject base_object, FrameObject frame_object,
                         const std::vector<std::uint32_t>& file_frames, std::vector<const T*>& out) {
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
            out.clear();   // 同一序号出现两次：这份序号不是「文件里的第几条」
            return false;
        }
        if (verify && static_cast<std::uint32_t>(frame_object(objects[i])) != file_frames[at]) {
            out.clear();   // 序号对上了、帧号对不上：两个来源不一致，宁可不改顺序
            return false;
        }
        out[at] = objects[i];
    }
    return true;
}

// 我们自己的字节走法数出来的帧号序列（按文件顺序），用来核对 nanoem 记的序号。
// 快照不可用时返回空表 ⇒ order_by_file_index 只做「序号在范围内且不重复」这一半的检查。
template <typename Key>
std::vector<std::uint32_t> file_frame_sequence(const std::vector<Key>& keys, bool usable) {
    std::vector<std::uint32_t> frames;
    if (!usable) return frames;
    frames.reserve(keys.size());
    for (const Key& key : keys) frames.push_back(key.frame);
    return frames;
}

// ---- 票 25：扁平记录顺序 + 语义字段装不下的原字节 ----
//
// 内部动作模型是「按骨名分轨」的，而真实 MMD 动作把**不同骨名的记录交错**写（tok.vmd：2028 条记录 /
// 366 个骨名 / 1894 段）。所以每条键都要带上它在源文件段里的**记录下标**（file_record），写侧才能把
// 记录摆回文件顺序（collapse 的 VmdDraft::to_vmd_file 就按它排）。
//
// 另外两处「装不下」的原字节也在这里搬过来：定长名字段（非法 CP932 时解码→编码回不去原字节）与
// 64 字节插值块（48 个非参数位置上有非规范字节时规范块重建不出来）。原字节的**判定**只有一份实现
// （io::parse_vmd_bytes，它按「原字节 vs 规范字节」决定留不留），这里只做搬运。
//
// 对齐方式：记录下标 at + 帧号核对。为什么可信：order_by_file_index 已经用**我们自己的字节扫描**
// （file_frame_sequence）逐条核对过「第 i 条记录是不是这一帧」；这里再核一次帧号，对不上就不搬、只计数
// （宁可不搬 + 警告，也不假装知道是哪条记录）。
constexpr std::size_t kRawNameFieldSize = 15;
constexpr std::size_t kRawModelNameFieldSize = 20;

// 文件级快照里那条记录的**名字段原字节**：快照已经判过「规范编码能不能回到原字节」（不能才留 raw），
// 所以 raw 空的时候，规范编码出来的就是文件里的那 15 个字节。
std::vector<std::uint8_t> file_name_field(const std::vector<std::uint8_t>& raw, const std::string& decoded,
                                          std::size_t size) {
    if (!raw.empty()) return raw;
    return io::canonical_fixed_text_field(decoded, size, size);
}

// 名字段要不要留原字节：判据是「**内部**名字（来自 nanoem 的解码）重建出来的 15 个字节」能不能回到源文件
// 那 15 个字节。为什么不能只看快照留没留：快照的名字来自**我们自己的**解码（整段 15 字节，含 NUL 之后的
// 残串），而内部名字来自 nanoem 的解码（到 NUL 为止）—— 两套解码对同一段字节可以给出不同的 UTF-8，
// 于是「文件级能逐字节」不等于「内部表示能逐字节」（tok-baked-hutao.vmd 的模型名残串就是这一形状：
// 文件级早就绿了，内部那条路在 byte 46 上还差一个字节）。
void keep_raw_name_field(const std::vector<std::uint8_t>& raw, const std::string& decoded, const std::string& name,
                         std::vector<std::uint8_t>& out) {
    const std::vector<std::uint8_t> field = file_name_field(raw, decoded, kRawNameFieldSize);
    if (field.size() != kRawNameFieldSize) return;
    if (field == io::canonical_fixed_text_field(name, kRawNameFieldSize, kRawNameFieldSize)) return;
    out = field;
}

void carry_raw_bone_record(const io::VmdFile& snapshot, bool snapshot_ok, std::size_t at, const std::string& name,
                           BoneKeyframe& keyframe, std::size_t& mismatches) {
    if (!snapshot_ok || at >= snapshot.bone_keys.size()) return;
    const io::VmdBoneKey& record = snapshot.bone_keys[at];
    if (record.frame != static_cast<std::uint32_t>(keyframe.frame)) {
        mismatches++;
        return;
    }
    keep_raw_name_field(record.raw_name_field, record.bone_name, name, keyframe.raw_name_field);
    keyframe.raw_interpolation = record.raw_interpolation;
}

void carry_raw_morph_record(const io::VmdFile& snapshot, bool snapshot_ok, std::size_t at, const std::string& name,
                            MorphKeyframe& keyframe, std::size_t& mismatches) {
    if (!snapshot_ok || at >= snapshot.morph_keys.size()) return;
    const io::VmdMorphKey& record = snapshot.morph_keys[at];
    if (record.frame != static_cast<std::uint32_t>(keyframe.frame)) {
        mismatches++;
        return;
    }
    keep_raw_name_field(record.raw_name_field, record.morph_name, name, keyframe.raw_name_field);
}

void set_bone_track_name(BoneTrack& track, const std::string& name) { track.bone_name = name; }
void set_morph_track_name(MorphTrack& track, const std::string& name) { track.morph_name = name; }
void set_ik_track_name(IkTrack& track, const std::string& name) { track.bone_name = name; }

}  // namespace

bool load_motion_file(const std::string& path, ModelInstance& model, mmdm::Motion& camera_out, std::string& error,
                      MotionLoadStats* stats, io::VmdFile* file_out) {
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

    // ---- 文件级快照（票 23）----
    // 两个用途：① 给下面四类记录定序，并用**我们自己的字节走法**独立核对 nanoem 记的序号；
    // ② 交给调用方（可选）—— 内部动作模型装不下 VMD 的灯光段、自阴影段、模型名字段里 NUL 之后的残串、
    // 表示枠每条记录的 visible 字节，所以「载入后未加修改即写出逐字节可复现」这条承诺（CONTEXT.md 的
    // 无损兼容）由 io::write_vmd(这份快照) 在**文件级**兑现（见 vmd_reader.h 与 vmd_file.h）。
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
    // 票 25：头里 20 字节模型名字段的原字节。判据与骨名同一条：**内部**模型名（nanoem 解出来的，
    // NUL 之后的残串不在里面）重建不出源文件那 20 个字节时，才把源字节留着
    // （tok-baked-hutao.vmd 的 byte 46 = 0x05 就是这条残串，内部那条路原先正是在 byte 46 被拒）。
    if (snapshot_ok) {
        const std::vector<std::uint8_t> field =
            file_name_field(file_snapshot.raw_model_name_field, file_snapshot.model_name, kRawModelNameFieldSize);
        const std::vector<std::uint8_t> rebuilt =
            io::canonical_fixed_text_field(result.target_model_name, kRawModelNameFieldSize, kRawModelNameFieldSize);
        if (field.size() == kRawModelNameFieldSize && field != rebuilt) result.raw_model_name_field = field;
    }
    result.preferred_fps = nanoemMotionGetPreferredFPS(nanoem_motion.get());
    result.max_frame = nanoemMotionGetMaxFrameIndex(nanoem_motion.get());
    camera_out.preferred_fps = result.preferred_fps;
    camera_out.max_frame = result.max_frame;
    camera_out.target_model_name = result.target_model_name;

    std::size_t empty_bone_names = 0;
    std::size_t empty_morph_names = 0;

    // 原始插值块按 (骨名, 帧号) 配对（nanoem 的对象顺序是「按轨道」而不是文件顺序，不能按下标配对）。
    const std::vector<BoneInterpolationBlock> interpolation_blocks = collect_bone_interpolation_blocks(bytes);
    std::map<std::pair<std::string, std::uint32_t>, std::size_t> block_of;
    for (std::size_t i = 0; i < interpolation_blocks.size(); i++) {
        block_of.emplace(std::make_pair(interpolation_blocks[i].name, interpolation_blocks[i].frame), i);
    }
    std::size_t interpolation_block_misses = 0;
    // 票 25：原字节「该搬却没搬成」的计数（帧号核对失败/快照不可用）。不静默 —— 最后一起警告。
    std::size_t raw_record_mismatches = 0;

    // 相机键的原始 24 字节块按**帧号**配对（相机键没有名字；nanoem 的对象顺序是按帧排的，
    // 文件里却可能不是）。同一帧出现两个相机键时第一个赢，第二个记一次缺块。
    const std::vector<CameraInterpolationBlock> camera_blocks = collect_camera_interpolation_blocks(bytes);
    std::map<std::uint32_t, std::size_t> camera_block_of;
    for (std::size_t i = 0; i < camera_blocks.size(); i++) {
        camera_block_of.emplace(camera_blocks[i].frame, i);
    }
    std::size_t camera_interpolation_block_misses = 0;

    // ---- 骨骼键（含真实贝塞尔插值：X/Y/Z/旋转四条曲线各 4 组参数）----
    std::map<std::string, std::size_t> bone_index_of;
    nanoem_rsize_t count = 0;
    const auto* bone_keyframes = nanoemMotionGetAllBoneKeyframeObjects(nanoem_motion.get(), &count);
    // 按**文件里的出现顺序**（不是 nanoem 那次 qsort 的结果）遍历；见 order_by_file_index 的说明。
    const std::vector<std::uint32_t> file_frames = file_frame_sequence(file_snapshot.bone_keys, snapshot_ok);
    const std::vector<const nanoem_motion_bone_keyframe_t*> bone_source_order(bone_keyframes, bone_keyframes + count);
    std::vector<const nanoem_motion_bone_keyframe_t*> bone_in_file_order;
    const bool bone_file_order = order_by_file_index(
        bone_source_order,
        [](const nanoem_motion_bone_keyframe_t* keyframe) {
            return nanoemMotionBoneKeyframeGetKeyframeObject(keyframe);
        },
        [](const nanoem_motion_bone_keyframe_t* keyframe) {
            return nanoemMotionKeyframeObjectGetFrameIndex(nanoemMotionBoneKeyframeGetKeyframeObject(keyframe));
        },
        file_frames, bone_in_file_order);
    if (!bone_file_order) order_fallbacks++;
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_motion_bone_keyframe_t* source =
            bone_file_order ? bone_in_file_order[static_cast<std::size_t>(i)] : bone_keyframes[i];
        const std::string name = to_utf8(factory.get(), nanoemMotionBoneKeyframeGetName(source));
        if (name.empty()) {
            // 名字字段全空的骨键是坏记录：MMD 也不会拿它去驱动骨骼。记数，最后一起警告（不因此拒绝整份文件）。
            empty_bone_names++;
            continue;
        }
        const std::size_t bone_at = track_index(result.bone_tracks, bone_index_of, name, set_bone_track_name);
        BoneKeyframe keyframe;
        // 票 25：文件里的扁平记录顺序。只有真的按文件顺序遍历时才知道下标（退回 nanoem 的顺序时是 -1，
        // 那种情形写侧会退回「按轨道分组」的旧行为，且 vmd.file_order_unavailable 已经报过）。
        keyframe.file_record = bone_file_order ? static_cast<int>(i) : -1;
        keyframe.frame = static_cast<FrameIndex>(nanoemMotionKeyframeObjectGetFrameIndex(
            nanoemMotionBoneKeyframeGetKeyframeObject(source)));
        if (keyframe.file_record >= 0) {
            carry_raw_bone_record(file_snapshot, snapshot_ok, static_cast<std::size_t>(i), name, keyframe,
                                  raw_record_mismatches);
        }
        const nanoem_f32_t* translation = nanoemMotionBoneKeyframeGetTranslation(source);
        if (translation != nullptr) {
            keyframe.translation = Vec3{translation[0], translation[1], translation[2]};
        }
        const nanoem_f32_t* orientation = nanoemMotionBoneKeyframeGetOrientation(source);
        if (orientation != nullptr) {
            keyframe.rotation = Vec4{orientation[0], orientation[1], orientation[2], orientation[3]};
        }
        const auto block_it = block_of.find(std::make_pair(name, static_cast<std::uint32_t>(keyframe.frame)));
        if (block_it != block_of.end()) {
            // 真实布局：4 个通道块（起点 0/16/32/48），块内 stride 4。
            const std::array<std::uint8_t, 64>& block = interpolation_blocks[block_it->second].bytes;
            keyframe.ix = curve_of_block(block, 0);          // 平移 X
            keyframe.iy = curve_of_block(block, 1);          // 平移 Y
            keyframe.iz = curve_of_block(block, 2);          // 平移 Z
            keyframe.irotation = curve_of_block(block, 3);   // 旋转
        } else {
            // 理论上不该发生（同一根骨同一帧出现两次才会）：退回 nanoem 的前 16 字节读法并记一次缺块，绝不假装。
            interpolation_block_misses++;
            keyframe.ix = curve_of(nanoemMotionBoneKeyframeGetInterpolation(source, NANOEM_MOTION_BONE_KEYFRAME_INTERPOLATION_TYPE_TRANSLATION_X));
            keyframe.iy = curve_of(nanoemMotionBoneKeyframeGetInterpolation(source, NANOEM_MOTION_BONE_KEYFRAME_INTERPOLATION_TYPE_TRANSLATION_Y));
            keyframe.iz = curve_of(nanoemMotionBoneKeyframeGetInterpolation(source, NANOEM_MOTION_BONE_KEYFRAME_INTERPOLATION_TYPE_TRANSLATION_Z));
            keyframe.irotation = curve_of(nanoemMotionBoneKeyframeGetInterpolation(source, NANOEM_MOTION_BONE_KEYFRAME_INTERPOLATION_TYPE_ORIENTATION));
        }
        keyframe.physics_simulation_enabled = nanoemMotionBoneKeyframeIsPhysicsSimulationEnabled(source) != 0;
        result.bone_tracks[bone_at].keyframes.push_back(keyframe);
    }

    // ---- 形态键 ----
    std::map<std::string, std::size_t> morph_index_of;
    const auto* morph_keyframes = nanoemMotionGetAllMorphKeyframeObjects(nanoem_motion.get(), &count);
    const std::vector<std::uint32_t> morph_file_frames = file_frame_sequence(file_snapshot.morph_keys, snapshot_ok);
    const std::vector<const nanoem_motion_morph_keyframe_t*> morph_source_order(morph_keyframes, morph_keyframes + count);
    std::vector<const nanoem_motion_morph_keyframe_t*> morph_in_file_order;
    const bool morph_file_order = order_by_file_index(
        morph_source_order,
        [](const nanoem_motion_morph_keyframe_t* keyframe) {
            return nanoemMotionMorphKeyframeGetKeyframeObject(keyframe);
        },
        [](const nanoem_motion_morph_keyframe_t* keyframe) {
            return nanoemMotionKeyframeObjectGetFrameIndex(nanoemMotionMorphKeyframeGetKeyframeObject(keyframe));
        },
        morph_file_frames, morph_in_file_order);
    if (!morph_file_order) order_fallbacks++;
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_motion_morph_keyframe_t* source =
            morph_file_order ? morph_in_file_order[static_cast<std::size_t>(i)] : morph_keyframes[i];
        const std::string name = to_utf8(factory.get(), nanoemMotionMorphKeyframeGetName(source));
        if (name.empty()) {
            empty_morph_names++;
            continue;
        }
        const std::size_t morph_at = track_index(result.morph_tracks, morph_index_of, name, set_morph_track_name);
        MorphKeyframe keyframe;
        keyframe.file_record = morph_file_order ? static_cast<int>(i) : -1;
        keyframe.frame = static_cast<FrameIndex>(nanoemMotionKeyframeObjectGetFrameIndex(
            nanoemMotionMorphKeyframeGetKeyframeObject(source)));
        keyframe.weight = nanoemMotionMorphKeyframeGetWeight(source);
        if (keyframe.file_record >= 0) {
            carry_raw_morph_record(file_snapshot, snapshot_ok, static_cast<std::size_t>(i), name, keyframe,
                                   raw_record_mismatches);
        }
        result.morph_tracks[morph_at].keyframes.push_back(keyframe);
    }

    // ---- 相机键 ----
    const auto* camera_keyframes = nanoemMotionGetAllCameraKeyframeObjects(nanoem_motion.get(), &count);
    // 相机轨是**场景**的（CONTEXT.md），内部形态是一个扁平 vector：这里同样按文件顺序排，
    // 于是 .dsh/ground/collect2/cam-authored.vmd 的 0,15,7,26,30 原样保留（不再是升序）。
    // 采样侧不依赖这个顺序（src/eval/motion_sampler.h 的 locate_span 不假定升序），所以求值逐位不变。
    const std::vector<std::uint32_t> camera_file_frames = file_frame_sequence(file_snapshot.camera_keys, snapshot_ok);
    const std::vector<const nanoem_motion_camera_keyframe_t*> camera_source_order(camera_keyframes,
                                                                                camera_keyframes + count);
    std::vector<const nanoem_motion_camera_keyframe_t*> camera_in_file_order;
    const bool camera_file_order = order_by_file_index(
        camera_source_order,
        [](const nanoem_motion_camera_keyframe_t* keyframe) {
            return nanoemMotionCameraKeyframeGetKeyframeObject(keyframe);
        },
        [](const nanoem_motion_camera_keyframe_t* keyframe) {
            return nanoemMotionKeyframeObjectGetFrameIndex(nanoemMotionCameraKeyframeGetKeyframeObject(keyframe));
        },
        camera_file_frames, camera_in_file_order);
    if (!camera_file_order) order_fallbacks++;
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_motion_camera_keyframe_t* source =
            camera_file_order ? camera_in_file_order[static_cast<std::size_t>(i)] : camera_keyframes[i];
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
        const auto camera_block_it = camera_block_of.find(static_cast<std::uint32_t>(keyframe.frame));
        if (camera_block_it != camera_block_of.end()) {
            // 真实布局：通道 c = 连续字节 4c + {0,1,2,3}，组内 (x1, x2, y1, y2)——与写侧 put_camera_interpolation 互为逆。
            const std::array<std::uint8_t, 24>& block = camera_blocks[camera_block_it->second].bytes;
            keyframe.ix = camera_curve_of_block(block, 0);          // 位置 X
            keyframe.iy = camera_curve_of_block(block, 1);          // 位置 Y
            keyframe.iz = camera_curve_of_block(block, 2);          // 位置 Z
            keyframe.irotation = camera_curve_of_block(block, 3);   // 旋转
            keyframe.idistance = camera_curve_of_block(block, 4);   // 距离
            keyframe.ifov = camera_curve_of_block(block, 5);        // 视野角
        } else {
            // 理论上不该发生（同一帧出现两个相机键才会）：退回 nanoem 的列读法并记一次缺块，绝不假装。
            camera_interpolation_block_misses++;
            keyframe.ix = curve_of(nanoemMotionCameraKeyframeGetInterpolation(source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_LOOKAT_X));
            keyframe.iy = curve_of(nanoemMotionCameraKeyframeGetInterpolation(source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_LOOKAT_Y));
            keyframe.iz = curve_of(nanoemMotionCameraKeyframeGetInterpolation(source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_LOOKAT_Z));
            keyframe.irotation = curve_of(nanoemMotionCameraKeyframeGetInterpolation(source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_ANGLE));
            keyframe.idistance = curve_of(nanoemMotionCameraKeyframeGetInterpolation(source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_DISTANCE));
            keyframe.ifov = curve_of(nanoemMotionCameraKeyframeGetInterpolation(source, NANOEM_MOTION_CAMERA_KEYFRAME_INTERPOLATION_TYPE_FOV));
        }
        camera_out.camera_keyframes.push_back(keyframe);
    }
    if (camera_interpolation_block_misses > 0) {
        model.warn("vmd.camera_interpolation_block_not_found",
                   std::to_string(camera_interpolation_block_misses) +
                       " camera keyframes could not be paired with a raw 24 byte interpolation block (a file that "
                       "repeats the same camera frame does this); those keys fall back to nanoem's column read, where "
                       "one curve's four parameters are not the four bytes the file stores, so their curves are not "
                       "the real ones");
    }

    // ---- IK 开关：VMD 的「表示枠」段里逐骨记录的开/关（nanoem 把它叫 model keyframe 的约束状态）----
    std::map<std::string, std::size_t> ik_index_of;
    const auto* model_keyframes = nanoemMotionGetAllModelKeyframeObjects(nanoem_motion.get(), &count);
    const std::vector<std::uint32_t> ik_file_frames = file_frame_sequence(file_snapshot.ik_keys, snapshot_ok);
    const std::vector<const nanoem_motion_model_keyframe_t*> ik_source_order(model_keyframes, model_keyframes + count);
    std::vector<const nanoem_motion_model_keyframe_t*> ik_in_file_order;
    const bool ik_file_order = order_by_file_index(
        ik_source_order,
        [](const nanoem_motion_model_keyframe_t* keyframe) {
            return nanoemMotionModelKeyframeGetKeyframeObject(keyframe);
        },
        [](const nanoem_motion_model_keyframe_t* keyframe) {
            return nanoemMotionKeyframeObjectGetFrameIndex(nanoemMotionModelKeyframeGetKeyframeObject(keyframe));
        },
        ik_file_frames, ik_in_file_order);
    if (!ik_file_order) order_fallbacks++;
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_motion_model_keyframe_t* source =
            ik_file_order ? ik_in_file_order[static_cast<std::size_t>(i)] : model_keyframes[i];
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

    // 序号用不上时只可能有一条路：nanoem 记的「文件里的第几条」与我们自己扫出来的字节对不上
    // （或者快照没能读出来）。这时退回 nanoem 的顺序 —— 但要说出来，别让「顺序没保住」静默发生。
    if (order_fallbacks > 0) {
        model.warn("vmd.file_order_unavailable",
                   std::to_string(order_fallbacks) +
                       " of the four keyframe classes could not be put back into the source file's order: nanoem's "
                       "recorded file index disagrees with the records our own byte scan of the same file saw (or "
                       "that scan failed). Those keys keep nanoem's order, which sorts every track's keys by frame "
                       "index and may therefore reorder keys that share a frame or are not ascending in the file");
    }

    if (raw_record_mismatches > 0) {
        model.warn("vmd.raw_record_not_carried",
                   std::to_string(raw_record_mismatches) +
                       " keyframe record(s) could not be paired with their raw record in the same file (the record "
                       "index our byte scan and nanoem's file index agreed on points at a different frame): those "
                       "keys keep the rebuilt name field / interpolation block, so 'load then write' is not byte for "
                       "byte for them");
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
    if (interpolation_block_misses > 0) {
        model.warn("vmd.interpolation_block_not_found",
                   std::to_string(interpolation_block_misses) +
                       " bone keyframes could not be paired with a raw 64 byte interpolation block (a file that "
                       "repeats the same bone name and frame does this); those keys fall back to the first 16 bytes, "
                       "where the Z translation and rotation x1 are not stored, so their curves are not the real ones");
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
