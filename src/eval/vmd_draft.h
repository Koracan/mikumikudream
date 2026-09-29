// VMD 写侧草稿（票 32：从 src/eval/collapse_operator.cpp 搬出来，供**两条**写路径共用）。
//
// 为什么搬（tech lead 裁决 D1 (B)）：票 32 的编辑算子（motion_set_key / motion_delete_key）也要把
// 「内部动作 → 文件级 VMD」写一遍，而这段逻辑（VmdDraft / draft_from_motion / draft_order_for_insert +
// 基线重编码）原来只活在 collapse_operator.cpp 的匿名命名空间里。两条写路径各留一份，迟早漂；
// 尤其「新插的键摆在哪」这条规则（票 25 的 draft_order_for_insert）一旦有两份，
// 下一个改折叠的人会以为其中一份是 bug。
//
// 契约（与搬走之前**逐字节相同**，判据是 build/t32verify 的 before/after 对比）：
//   * 键的**扁平记录顺序**由读侧给的 file_record 决定（core/scene.h 的 BoneKeyframe::file_record）；
//   * file_record < 0 的键（票 32 新插的键 / 读侧没给下标时的兜底）怎么摆，由 UnkeyedPlacement 选：
//       Grouped  —— 旧行为（票 23/25）：按轨道攒 + kGroupedOrderBase++。collapse 用它，**行为不变**；
//       Anchored —— 票 32 的编辑算子用它：按同轨「按帧号」的邻居槽位（draft_order_for_insert 那条规则，
//                   与 collapse 的 write_link_key 用的是**同一个函数**）。
//   * 写字节仍然只有一份：io::write_vmd / write_vmd_bytes（src/io/vmd_file.cpp）。
#pragma once

#include "core/scene.h"
#include "io/vmd_file.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <map>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

// ---- 写侧草稿 ----
//
// 骨键**按轨道攒**（往一条轨道的中间插键、后面的轨道整体后移，一不小心就会把键插到别的轨道里），
// 但**写出去时按源文件里的扁平记录顺序摆**（票 25）。★ 这两件事必须分开 ★
//
// 为什么要按文件顺序摆：真实 MMD 动作把**不同骨名的记录交错**写（那份第三方动作见证：（数量按政策移除）骨记录 / （数字按政策移除） 个骨名 /
// 1894 段），而内部动作模型是「按骨名分轨」的 —— 按轨道分组写出去必然与源文件不同，基线检查于是
// 正当地拒绝（票 23 登记的「交错」那条边界）。order 就是「摆回文件顺序」用的排序键。
struct DraftBoneKey {
    io::VmdBoneKey key;
    int file_record = -1;    // 源文件骨段里的记录下标（-1 = 本算子新插的键 / 读侧没给出）
    std::int64_t order = 0;  // 扁平顺序的排序键（to_vmd_file 按它 stable_sort）
};

struct BoneKeyGroup {
    std::string name;
    std::vector<DraftBoneKey> keys;
};

// 新插的键的 order：**继承同轨前一条邻居的 order**（没有前一条就用后一条的 order - 1；这条轨一个键都
// 没有就用 kAppendedOrder）。
// 为什么是「继承」而不是「折半」：整段折叠会在一条轨上插几百个新键，折半几十次之后就撞成同一个值、
// 反而要把顺序交给运气；继承则让「同一个邻域里的新键」全部相等，由 to_vmd_file 的 stable_sort 兜住
// —— 组内顺序 = 插入顺序 = 帧号顺序（这正是要的）。
// 为什么邻居用 order 而不是 file_record：读侧没给出记录下标时（vmd.file_order_unavailable）order 是
// 分组顺序（见 draft_from_motion 的兜底），继承同样把新键留在它那条轨的邻域里。
constexpr std::int64_t kAppendedOrder = std::int64_t(1) << 40;        // 这条轨一个源键都没有
constexpr std::int64_t kGroupedOrderBase = std::int64_t(1) << 41;     // 读侧没给出记录下标时的兜底顺序

std::int64_t draft_order_for_insert(const std::vector<DraftBoneKey>& keys, FrameIndex frame);

struct DraftMorphKey {
    io::VmdMorphKey key;
    int file_record = -1;
};

struct VmdDraft {
    std::string model_name;
    std::vector<std::uint8_t> raw_model_name_field;   // 票 25：模型名字段的原字节（NUL 之后的残串装不下）
    std::vector<BoneKeyGroup> bone_groups;
    std::vector<DraftMorphKey> morph_keys;
    std::vector<io::VmdCameraKey> camera_keys;
    std::map<FrameIndex, std::vector<std::pair<std::string, bool>>> ik_frames;   // 逐帧的 IK 开关实体

    io::VmdFile to_vmd_file() const;
};

io::VmdBezier to_vmd_curve(const InterpolationCurve& curve);

// ---- 票 35：新插入的键的 4 条插值曲线从哪来（★ 这条规则的**唯一**实现 ★）----
//
// 一条曲线的 4 个量化字节 (x1,y1,x2,y2)；4 条通道按 VMD 的顺序 X, Y, Z, R（与 io::VmdBoneChannel、
// core::BoneKeyframe 的 ix/iy/iz/irotation 是同一份约定）。为什么这里按**字节**而不是按某一侧的键类型走：
// 两个调用点的键类型不同（折叠用 io::VmdBoneKey，编辑用 core::BoneKeyframe），但曲线是同一份 4×4 字节 ——
// 把规则按字节写一次，两边就都只能走这一条路。
constexpr std::size_t kCurveChannelCount = 4;    // X, Y, Z, R
using KeyCurveBytes = std::array<std::uint8_t, 4>;
using KeyCurves = std::array<KeyCurveBytes, kCurveChannelCount>;

// MMD 新建关键帧时写的**线性**默认曲线（20,20,107,107）—— 这条规则里「没有邻居」那一档。
// 为什么不直接靠 io::VmdBezier{} / InterpolationCurve{} 的成员初值：那两个初值是**类型**的默认值
// （解析缺曲线的键时也要用），而「新插入的键的默认曲线」是**规则**的一部分 —— 只写一份，
// 「改默认曲线」这件事才只有一个地方要改（票 35 的牙口就是它）。
constexpr KeyCurves kDefaultInsertedKeyCurves = {{
    {20, 20, 107, 107}, {20, 20, 107, 107}, {20, 20, 107, 107}, {20, 20, 107, 107}}};

// 「没有邻居」的哨兵下标。
constexpr std::size_t kNoInsertedCurveSource = static_cast<std::size_t>(-1);

// ★ 新插入的键的 4 条插值曲线：**右邻优先** → 左邻 → kDefaultInsertedKeyCurves ★
//
// 右邻 = 帧号**大于** frame 的记录里帧号最小的那条；左邻 = 帧号**小于** frame 的记录里帧号最大的那条。
// 为什么右邻优先：eval/motion_sampler.h 的「插值曲线归属」—— VMD 的插值曲线属于区间的**右端点**，
// 所以新键要带的是「从 frame 到下一个键」那一段的曲线。
// frame_at(i) / curves_at(i) 是「第 i 条已存在的记录」的最小视图（i < count）。
// ★ 要改这条规则就在这个函数里改 ★ —— 两个调用点（collapse_operator.cpp 的 write_link_key、
//   motion_edit.cpp 的 fill_inserted_curves）都只调它，改完**两边各自的用例都必须跟着红**。
template <typename FrameAt, typename CurvesAt>
KeyCurves inserted_key_curves(std::size_t count, FrameIndex frame, FrameAt frame_at, CurvesAt curves_at) {
    std::size_t source = kNoInsertedCurveSource;
    for (std::size_t i = 0; i < count; i++) {
        const FrameIndex at = frame_at(i);
        if (at > frame && (source == kNoInsertedCurveSource || at < frame_at(source))) source = i;
    }
    if (source == kNoInsertedCurveSource) {
        for (std::size_t i = 0; i < count; i++) {
            const FrameIndex at = frame_at(i);
            if (at < frame && (source == kNoInsertedCurveSource || at > frame_at(source))) source = i;
        }
    }
    if (source == kNoInsertedCurveSource) return kDefaultInsertedKeyCurves;
    return curves_at(source);
}

// 类型胶水（**不是规则**）：把两个键类型的 4 条曲线读成/写成上面那份字节。
KeyCurves curves_of_key(const io::VmdBoneKey& key);
void set_curves(io::VmdBoneKey& key, const KeyCurves& curves);
KeyCurves curves_of_key(const BoneKeyframe& key);
void set_curves(BoneKeyframe& key, const KeyCurves& curves);

// file_record < 0 的键怎么摆（只影响 draft_from_motion）。默认 = Grouped（= 搬走之前的旧行为）。
enum class UnkeyedPlacement {
    Grouped,    // 票 23/25 的旧行为：按轨道分组 + kGroupedOrderBase++（collapse 用它）
    Anchored,   // 票 32 的编辑算子：file_record < 0 的键按同轨「按帧号」的邻居槽位摆
};

VmdDraft draft_from_motion(const ModelInstance& model, const Motion& camera_motion,
                           UnkeyedPlacement unkeyed = UnkeyedPlacement::Grouped);

// ---- 基线重编码（票 25 的 collapse.baseline 判定；票 32 起两条写路径共用这一份）----
//
// 判据只有一条：「把刚读进来的内部动作重新编码，与源文件的**原始字节**逐字节比」。
// 不相等就由调用方**点名拒绝**（各自的文本不同：collapse.source_not_reproducible /
// motion_edit.source_not_reproducible），绝不「照常写、悄悄改键序或丢段」。
struct MotionReproduction {
    bool ok = false;                          // 编码本身成功了吗（false 时 error 非空）
    std::string error;
    std::vector<std::string> warnings;        // io::write_vmd_bytes 的警告（调用方自己加前缀）
    std::vector<std::uint8_t> bytes;          // 重编码的产物
    bool matches_source = false;              // bytes == source_bytes
    std::size_t first_difference = 0;         // 与 source_bytes 的第一处不同（相等时 = 公共长度）
};

MotionReproduction reproduce_motion(const ModelInstance& model, const Motion& camera_motion,
                                    const std::vector<std::uint8_t>& source_bytes,
                                    UnkeyedPlacement unkeyed = UnkeyedPlacement::Grouped);
// 同一件事，给「已经有一份草稿」的调用方（collapse 的基线要用这份草稿本身，别重算两遍）。
MotionReproduction reproduce_motion(const VmdDraft& draft, const std::vector<std::uint8_t>& source_bytes);

// 第一处不同的字节偏移（诊断用；完全相等时返回公共长度）。
std::size_t first_difference(const std::vector<std::uint8_t>& a, const std::vector<std::uint8_t>& b);

}  // namespace mmdm
