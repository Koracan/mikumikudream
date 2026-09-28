// collapse 算子（票 08 的「塌陷」，ADR-0011 的验收在这里落地）：
//
//   mmdm collapse --model <pmx> --motion <vmd> [--bindings <file.ikgraph>] --output <vmd>
//                 [--initial source|cleared]
//
// 语义（逐条对着票面写）：
//   * **未接管的帧：逐字节沿用源动作**。做法不是「尽量抄得像」，而是两条可判定的机制叠起来：
//       ① 先把**没有任何接管**的那份产物重新编码一遍，与**源文件的原始字节**逐字节比（`collapse.baseline`）；
//          不相等就**当场失败**（rc=1）并给出第一处不同的偏移 —— 与其交一份被你悄悄改了键序/插值块的文件，
//          不如拒绝（CONTEXT.md 的「无损兼容」只承诺未修改即写出时语义等价、不重排序；
//          本算子把「未接管的帧逐字节」**验证**成事实，而不是假设）；
//       ② 接管只动**指名道姓的那几个键记录**（逐帧的链节骨键），其余记录连插值块都不碰。
//      ⇒ 产物 = 基线 + 接管帧上的键差异（见 `collapse.diff`）。
//   * **已接管的帧**：以**该帧的源 FK 姿态**为初值跑 `solve_internal_ik`（票 07），把解出来的世界姿态
//     写回**动画旋转**（VMD 的键值语义，见下面的 write_back_rotation）。初值来自求值器对**源动作**在该帧
//     的求值结果 —— 不是静置姿态、不是单位状态。**这就是本票最承重的一条**：ADR-0011 的理由是
//     「FK→IK 有损」，而「以源姿态为初值」让这份损失**连续退化**而不是跳到另一个分支（spec 的 Further
//     Notes 里那条 35 度扭转歧义）。
//   * **--initial cleared 只清空「这条链」**（链节的子树回到静置）：链外的骨一律保持该帧的源姿态，
//     **快照目标点也照旧取源姿态里那个骨的世界位置**。⇒ source / cleared 两条路径是**同一个编辑**
//     （同一个目标点、同一份链外姿态）在**两种初值**下的解 —— 这才是反证开关要的那组可比数字
//     （票 09 的「有初值 / 无初值」）；把整副骨架都清掉的话，解算的答案会描述一个**任何文件都产生不出来
//     的姿态**（自检会正确地拒掉，而它点名的却是链外那根骨 —— 复核撞到的就是这个）。
//   * **模型自带 IK 的语义不被本算子改写**（票 07 的「两条路分开」）：本算子**不解算**模型自带 IK，
//     它只用求值器算出来的那一帧姿态（含模型自带 IK/付与的结果）当初值。但消费者重放时不区分两条路：
//     一个按纯 FK 播我们产物的 MMD/Blender 会照 PMX 把模型自带 IK 再解一遍、覆盖我们写下的键。
//     ⇒ **票 10：整段让位 + 整段折叠**（默认；`--pmx_ik_fold off` 是那条会失败的反证开关）：
//       ① **整段让位**：影响集与模型自带 IK 的链相交时，这些 IK 骨在 [0..max_frame] 上**一律 off**
//          （帧 0 一条 off + 源动作自己每个记录帧的 on 改成 off）⇒ 消费者在整段上都不会解算它们；
//       ② **整段折叠**：每个链节的**动画旋转**在整段 [0..max_frame] 上稠密写出来（模型自带 IK 的贡献
//          折进键里，重放时 ik_new = 单位）⇒ 重放侧**不需要任何 IK** 就能逐帧复现我们看到的姿态。
//     为什么必须**整段**（实测，single-leg-ik.pmx + single-leg-ik.vmd，只接管帧 12、模型自带 IK 关）：
//       稀疏动作里链节本来**一个键都没有** ⇒ 新写的键成了那条轨的**第一个键** ⇒ 帧 0..11 的采样值
//       变成「帧 12 的解」⇒ 姿势在整段上都变了（最差 左つま先 0.564432408 MMD 单位 / 94.6731228 度）。
//       票 08 只保证「**键记录**逐字节」，并把姿势的漂移如实登记成「或该帧段」；票 10 把承诺升级成
//       **姿势层面**的「没被碰过的帧逐位不变」：整段稠密重写之后，未接管帧的采样值 == 源姿态的值。
//       同一份实测也是反证开关的判据：`--pmx_ik_fold off`（票 08 的逐帧让位 + 不折叠）必须让
//       tests/test_10_whole_motion_fold.py 的那条比对**变红**并点名上面那根骨与那个数。
//   * **★ 票 31：折叠的前置条件（可判定 ⇒ 点名的拒绝）★**：上面两条只在「与影响集相交的**模型自带 IK**
//     的**关节集 ⊆ 我们的链节集**」时才是可复现的。模型自带 IK 旋转的骨若落在链节之外，那份旋转
//     **没有任何键承载**（键只写给链节）⇒ 消费者重放纯 FK 时复现不出源姿态。所以本算子在解算/写盘
//     **之前**先判这条，不满足就点名拒绝（哪个 IK 骨、转到哪些链外的骨、为什么、能怎么办），而不是把
//     两个数字（0.875 / 0.574）留给用户去猜。判据、数据来源、反证见下面 `FoldBoundaryViolation`
//     那一段注释；自检阈值与基线检查**一个字节都没动**。
//   * **自洽证据**（与 bake 同一条纪律）：写完之后把**盘上的那份文件**读回来，用我们自己的求值器重放每个
//     接管帧，与解算结果逐骨对账（位置 + 旋转）。超差 ⇒ rc=1。这条同时证明了「写回 FK 的那套换算
//     （动画旋转 → 世界姿态）真的能在消费者那一侧复现」。
//   * **落盘纪律**：产物先写成 `<output>.partial`，**自检通过之后才改名到 `--output`**；自检失败则把
//     .partial 删掉。⇒ rc=1 的运行在盘上**一份产物都不留**（否则「忽略 rc」的下游脚本会把它当交付物）。
//   * 本算子**不解算模型自带 IK**、不写 PMX、不写工程文件：产物只有一份纯 FK VMD（ADR-0010 的导出面）。
#include "eval/ik_cli_text.h"
#include "eval/ik_constraint_graph.h"
#include "eval/ik_pose.h"
#include "eval/internal_ik.h"
#include "eval/motion_sampler.h"
#include "eval/skeleton_evaluator.h"
#include "io/pmx_reader.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <iostream>
#include <map>
#include <set>
#include <string>
#include <system_error>
#include <vector>

namespace mmdm {
namespace {

// 自洽对账的容差（MMD 单位 / 弧度）。**实测**（single-leg-ik.pmx + single-leg-ik.vmd，6 根骨全量对账，
// 接管帧 12（模型自带 IK 关）与 20（开，走折叠那条路）各一份，见 tests/test_08b_fk_to_ik_snapshot.py
// 打印的 collapse.selfcheck 行）：
//   帧 12: max_position_error=3.45e-07  max_rotation_error=1.88e-07
//   帧 20: max_position_error=3.38e-07  max_rotation_error=2.38e-07
// 门槛取 1e-4，比实测高约 300 倍：留给「写回动画旋转 → 世界姿态」这条换算链的浮点余量，
// 而不是把门槛调到刚好过 —— 一旦写回换算写错（例如漏掉模型自带 IK 的折叠），误差是 1e-1 量级
// （实测把 IK 关的注入拿掉之后是 0.638 MMD 单位 / 1.926 弧度），1e-4 这条线抓得住。
constexpr float kSelfCheckPositionTolerance = 1.0e-4f;
constexpr float kSelfCheckRotationTolerance = 1.0e-4f;

OperatorResult fail(const std::string& message) {
    OperatorResult result;
    result.ok = false;
    const std::string line = log_line(LogLevel::Fail, message);
    result.log.push_back(line);
    std::cerr << line << std::endl;
    return result;
}

bool read_binary_file(const std::string& path, std::vector<std::uint8_t>& out, std::string& error) {
    std::ifstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary);
    if (!file) {
        error = "cannot open for reading: " + path;
        return false;
    }
    file.seekg(0, std::ios::end);
    const std::streamoff size = file.tellg();
    file.seekg(0, std::ios::beg);
    if (size < 0) {
        error = "cannot measure the size of " + path;
        return false;
    }
    out.resize(static_cast<std::size_t>(size));
    if (size > 0) file.read(reinterpret_cast<char*>(out.data()), size);
    if (!file) {
        error = "read failed: " + path;
        return false;
    }
    return true;
}

// 第一处不同的字节偏移（诊断用；完全相等时返回公共长度）。
std::size_t first_difference(const std::vector<std::uint8_t>& a, const std::vector<std::uint8_t>& b) {
    const std::size_t common = std::min(a.size(), b.size());
    for (std::size_t i = 0; i < common; i++) {
        if (a[i] != b[i]) return i;
    }
    return common;
}

// ---- 写侧的草稿：骨键**按轨道攒**（往一条轨道的中间插键、后面的轨道整体后移，一不小心就会把键插到
// 别的轨道里），但**写出去时按源文件里的扁平记录顺序摆**（票 25）。★ 这两件事必须分开 ★
//
// 为什么要按文件顺序摆：真实 MMD 动作把**不同骨名的记录交错**写（tok.vmd：2028 条骨记录 / 366 个骨名 /
// 1894 段），而内部动作模型是「按骨名分轨」的 —— 按轨道分组写出去必然与源文件不同，基线检查于是
// 正当地拒绝（票 23 登记的「交错」那条边界）。order 就是「摆回文件顺序」用的排序键。
struct DraftBoneKey {
    io::VmdBoneKey key;
    int file_record = -1;    // 源文件骨段里的记录下标（-1 = 本算子新插的键）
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

std::int64_t draft_order_for_insert(const std::vector<DraftBoneKey>& keys, FrameIndex frame) {
    std::int64_t previous = -1;
    FrameIndex previous_frame = 0;
    std::int64_t next = -1;
    FrameIndex next_frame = 0;
    for (const DraftBoneKey& entry : keys) {
        const FrameIndex at = static_cast<FrameIndex>(entry.key.frame);
        if (at < frame && (previous < 0 || at > previous_frame)) {
            previous = entry.order;
            previous_frame = at;
        } else if (at > frame && (next < 0 || at < next_frame)) {
            next = entry.order;
            next_frame = at;
        }
    }
    if (previous >= 0) return previous;
    if (next >= 0) return next - 1;
    return kAppendedOrder;
}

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

    io::VmdFile to_vmd_file() const {
        io::VmdFile file;
        file.version = 2;
        file.model_name = model_name;
        file.raw_model_name_field = raw_model_name_field;
        // ★ 票 25 的承重一条：骨键按**源文件里的扁平记录顺序**摆回去（不是按轨道分组）★
        // stable_sort：order 相同的键保持「组↔组内」的顺序（同一个邻域里的新键于是按帧号排）。
        std::vector<const DraftBoneKey*> flat;
        flat.reserve(bone_groups.size() * 4);
        for (const BoneKeyGroup& group : bone_groups) {
            for (const DraftBoneKey& key : group.keys) flat.push_back(&key);
        }
        std::stable_sort(flat.begin(), flat.end(), [](const DraftBoneKey* a, const DraftBoneKey* b) {
            return a->order < b->order;
        });
        file.bone_keys.reserve(flat.size());
        for (const DraftBoneKey* entry : flat) file.bone_keys.push_back(entry->key);
        // 形态键：本算子不插形态键，所以就是一个「按源文件记录下标排」的稳定排序
        // （读侧没给出下标时 file_record 全是 -1 ⇒ 保持原顺序 = 旧行为）。
        std::vector<const DraftMorphKey*> morphs;
        morphs.reserve(morph_keys.size());
        for (const DraftMorphKey& key : morph_keys) morphs.push_back(&key);
        std::stable_sort(morphs.begin(), morphs.end(), [](const DraftMorphKey* a, const DraftMorphKey* b) {
            return a->file_record < b->file_record;
        });
        file.morph_keys.reserve(morphs.size());
        for (const DraftMorphKey* entry : morphs) file.morph_keys.push_back(entry->key);
        file.camera_keys = camera_keys;
        // 表示枠段：本算子按帧重组（内部表示是「逐骨一条轨」），下面这几行没有变 —— 也正因为如此，
        // IK 段**不是**逐记录交还的（源文件的 IK 记录顺序 / 非 0/1 的 visible 都装不进内部表示），
        // 这类源文件仍然会被基线的逐字节比对正当地拒绝（见 tests/test_25_interleaved_tracks.py）。
        for (const auto& entry : ik_frames) {
            io::VmdIkKey frame;
            frame.frame = static_cast<std::uint32_t>(entry.first);
            frame.visible = true;
            for (const std::pair<std::string, bool>& state : entry.second) {
                io::VmdIkEnable enable;
                enable.bone_name = state.first;
                enable.enabled = state.second;
                frame.ik_enables.push_back(enable);
            }
            file.ik_keys.push_back(frame);
        }
        return file;
    }
};

io::VmdBezier to_vmd_curve(const InterpolationCurve& curve) {
    io::VmdBezier out;
    out.x1 = curve.x1;
    out.y1 = curve.y1;
    out.x2 = curve.x2;
    out.y2 = curve.y2;
    return out;
}

// 动作（读进来的内部形态）+ 相机轨 → 写侧草稿。
// 键的**记录顺序**由读侧给的 file_record 决定（票 25）：没接管的那份产物于是与源文件逐字节相同
// （由 collapse.baseline 当场验证），**交错轨道**的源文件也一样。
VmdDraft draft_from_motion(const ModelInstance& model, const Motion& camera_motion) {
    VmdDraft draft;
    draft.model_name = model.motion.target_model_name.empty() ? model.name : model.motion.target_model_name;
    draft.raw_model_name_field = model.motion.raw_model_name_field;
    // 兜底：读侧没给出记录下标时（vmd.file_order_unavailable：nanoem 记的文件序号与我们自己的字节扫描
    // 对不上），按「轨道分组 + 组内文件顺序」摆 —— 那就是票 23 的行为，写出来的东西与源文件不同，
    // 但读侧已经点名报过（不静默降级），基线检查也会如实拒绝。
    std::int64_t grouped_order = kGroupedOrderBase;
    for (const BoneTrack& track : model.motion.bone_tracks) {
        BoneKeyGroup group;
        group.name = track.bone_name;
        group.keys.reserve(track.keyframes.size());
        for (const BoneKeyframe& keyframe : track.keyframes) {
            DraftBoneKey entry;
            io::VmdBoneKey& key = entry.key;
            key.bone_name = track.bone_name;
            key.frame = static_cast<std::uint32_t>(keyframe.frame);
            key.position[0] = keyframe.translation.x;
            key.position[1] = keyframe.translation.y;
            key.position[2] = keyframe.translation.z;
            key.rotation[0] = keyframe.rotation.x;
            key.rotation[1] = keyframe.rotation.y;
            key.rotation[2] = keyframe.rotation.z;
            key.rotation[3] = keyframe.rotation.w;
            key.curve[0] = to_vmd_curve(keyframe.ix);
            key.curve[1] = to_vmd_curve(keyframe.iy);
            key.curve[2] = to_vmd_curve(keyframe.iz);
            key.curve[3] = to_vmd_curve(keyframe.irotation);
            // 票 25：重建不出来的原字节（非法 CP932 的名字段 / 非规范的 64 字节插值块）原样带出去。
            key.raw_name_field = keyframe.raw_name_field;
            key.raw_interpolation = keyframe.raw_interpolation;
            entry.file_record = keyframe.file_record;
            entry.order = keyframe.file_record >= 0 ? static_cast<std::int64_t>(keyframe.file_record) : grouped_order++;
            group.keys.push_back(entry);
        }
        draft.bone_groups.push_back(std::move(group));
    }
    for (const MorphTrack& track : model.motion.morph_tracks) {
        for (const MorphKeyframe& keyframe : track.keyframes) {
            DraftMorphKey entry;
            entry.key.morph_name = track.morph_name;
            entry.key.frame = static_cast<std::uint32_t>(keyframe.frame);
            entry.key.weight = keyframe.weight;
            entry.key.raw_name_field = keyframe.raw_name_field;
            entry.file_record = keyframe.file_record;
            draft.morph_keys.push_back(std::move(entry));
        }
    }
    for (const CameraKeyframe& keyframe : camera_motion.camera_keyframes) {
        io::VmdCameraKey key;
        key.frame = static_cast<std::uint32_t>(keyframe.frame);
        key.distance = keyframe.distance;
        key.position[0] = keyframe.look_at.x;
        key.position[1] = keyframe.look_at.y;
        key.position[2] = keyframe.look_at.z;
        key.rotation[0] = keyframe.angle.x;
        key.rotation[1] = keyframe.angle.y;
        key.rotation[2] = keyframe.angle.z;
        key.curve[0] = to_vmd_curve(keyframe.ix);
        key.curve[1] = to_vmd_curve(keyframe.iy);
        key.curve[2] = to_vmd_curve(keyframe.iz);
        key.curve[3] = to_vmd_curve(keyframe.irotation);
        key.curve[4] = to_vmd_curve(keyframe.idistance);
        key.curve[5] = to_vmd_curve(keyframe.ifov);
        key.fov_degrees = keyframe.fov;
        // VMD 的那一字节是「平行投影」位（0 = パース有り）：内部字段是 perspective，所以要取反
        // （与 camera_dump_operator.cpp 的 --rewrite 同一条换算）。
        key.projection = keyframe.perspective ? 0 : 1;
        draft.camera_keys.push_back(key);
    }
    // IK 开关：内部形态是「逐骨一条轨」，VMD 是「逐帧一张状态表」—— 这里按帧重组。
    // 读侧没有拿到 visible 字节（nanoem 不解析它），所以写回去永远是 1；源文件里不是 1 时
    // collapse.baseline 会当场红（宁可不写，也不悄悄改键）。
    for (const IkTrack& track : model.motion.ik_tracks) {
        for (const IkKeyframe& keyframe : track.keyframes) {
            draft.ik_frames[keyframe.frame].push_back(std::make_pair(track.bone_name, keyframe.enabled));
        }
    }
    return draft;
}

bool same_key(const io::VmdBoneKey& a, const io::VmdBoneKey& b) {
    if (a.bone_name != b.bone_name || a.frame != b.frame) return false;
    for (int i = 0; i < 3; i++) {
        if (a.position[i] != b.position[i]) return false;
    }
    for (int i = 0; i < 4; i++) {
        if (a.rotation[i] != b.rotation[i]) return false;
    }
    for (int channel = 0; channel < 4; channel++) {
        if (a.curve[channel].x1 != b.curve[channel].x1 || a.curve[channel].y1 != b.curve[channel].y1 ||
            a.curve[channel].x2 != b.curve[channel].x2 || a.curve[channel].y2 != b.curve[channel].y2) {
            return false;
        }
    }
    return true;
}

struct BoneKeyChange {
    std::string bone;
    FrameIndex frame = 0;
    const char* kind = "changed";   // "added" / "changed" / "removed"
};

// 逐键比较（按骨名 + 帧号配对）：塌陷只应该在本算子**指名**的那些帧上产生差异。
std::vector<BoneKeyChange> diff_bone_keys(const std::vector<BoneKeyGroup>& before,
                                          const std::vector<BoneKeyGroup>& after) {
    std::map<std::pair<std::string, FrameIndex>, const io::VmdBoneKey*> old_keys;
    std::map<std::pair<std::string, FrameIndex>, const io::VmdBoneKey*> new_keys;
    for (const BoneKeyGroup& group : before) {
        for (const DraftBoneKey& entry : group.keys) {
            old_keys[std::make_pair(group.name, static_cast<FrameIndex>(entry.key.frame))] = &entry.key;
        }
    }
    for (const BoneKeyGroup& group : after) {
        for (const DraftBoneKey& entry : group.keys) {
            new_keys[std::make_pair(group.name, static_cast<FrameIndex>(entry.key.frame))] = &entry.key;
        }
    }
    std::vector<BoneKeyChange> changes;
    for (const auto& entry : new_keys) {
        const auto old = old_keys.find(entry.first);
        if (old == old_keys.end()) {
            changes.push_back(BoneKeyChange{entry.first.first, entry.first.second, "added"});
        } else if (!same_key(*old->second, *entry.second)) {
            changes.push_back(BoneKeyChange{entry.first.first, entry.first.second, "changed"});
        }
    }
    for (const auto& entry : old_keys) {
        if (new_keys.count(entry.first) == 0) {
            changes.push_back(BoneKeyChange{entry.first.first, entry.first.second, "removed"});
        }
    }
    std::sort(changes.begin(), changes.end(), [](const BoneKeyChange& a, const BoneKeyChange& b) {
        if (a.frame != b.frame) return a.frame < b.frame;
        return a.bone < b.bone;
    });
    return changes;
}

BoneKeyGroup* find_group(VmdDraft& draft, const std::string& name) {
    for (BoneKeyGroup& group : draft.bone_groups) {
        if (group.name == name) return &group;
    }
    return nullptr;
}

// 这条轨在帧号 frame 处**本来就有键**吗（票 10 的整段折叠）：有键、且折叠是恒等变换时**一个字节都不动**
// —— 稠密动作的「其余帧逐字节相同」靠的就是这一条；只有真的要写新值 / 插新键时才碰这条轨。
bool has_key_at(const BoneKeyGroup& group, FrameIndex frame) {
    for (const DraftBoneKey& entry : group.keys) {
        if (static_cast<FrameIndex>(entry.key.frame) == frame) return true;
    }
    return false;
}

// 单位四元数的**逐位**判定（票 10 的折叠用）：求值器把「没参与 IK」的 ik_rotate 写成 Quat{}()
// （prepare_frame 与 solve_ik_for 里的重置都是这一个值），所以「逐位等于 Quat{}()」== 「模型自带 IK
// 对这一节什么都没做」。这种帧上折叠是恒等变换 ⇒ 源动作自己的键值就是答案，一个 bit 都不改。
bool is_unit_quat(const Quat& q) {
    return q.x == 0.0f && q.y == 0.0f && q.z == 0.0f && q.w == 1.0f;
}

// 在组里写下 frame 处的键：**只换旋转**（平移与 64 字节插值块原样保留 —— 源动作里那些字节没有理由被我们动）；
// 该帧本来没有键就插一个（平移取该帧的**采样值**，插值曲线取**右邻键**的那条 —— motion_sampler.h 的
// 「插值曲线归属」说清了一件事：VMD 的曲线属于区间的**右端点**，所以新键要带的是「从 f 到下一个键」那一段）。
// 返回 true = 新插了一个键，false = 改的是已有的键。
bool write_link_key(BoneKeyGroup& group, FrameIndex frame, const Quat& rotation, const Vec3& sampled_translate) {
    for (DraftBoneKey& entry : group.keys) {
        if (static_cast<FrameIndex>(entry.key.frame) != frame) continue;
        // 改的是**已经存在**的那条记录：只换旋转，名字段 / 64 字节插值块（含票 25 的原字节）一个字节都不碰。
        entry.key.rotation[0] = rotation.x;
        entry.key.rotation[1] = rotation.y;
        entry.key.rotation[2] = rotation.z;
        entry.key.rotation[3] = rotation.w;
        return false;
    }
    DraftBoneKey entry;
    entry.file_record = -1;                                    // 新插的键在源文件里没有记录下标
    entry.order = draft_order_for_insert(group.keys, frame);    // 票 25：它落在这条轨的邻域里
    io::VmdBoneKey& key = entry.key;
    key.bone_name = group.name;
    key.frame = static_cast<std::uint32_t>(frame);
    key.position[0] = sampled_translate.x;
    key.position[1] = sampled_translate.y;
    key.position[2] = sampled_translate.z;
    key.rotation[0] = rotation.x;
    key.rotation[1] = rotation.y;
    key.rotation[2] = rotation.z;
    key.rotation[3] = rotation.w;
    // 曲线：右邻（帧号 > f 里最小的）优先，其次左邻（帧号 < f 里最大的），都没有就用默认曲线。
    const io::VmdBoneKey* source = nullptr;
    for (const DraftBoneKey& candidate : group.keys) {
        if (static_cast<FrameIndex>(candidate.key.frame) > frame &&
            (source == nullptr || candidate.key.frame < source->frame)) {
            source = &candidate.key;
        }
    }
    if (source == nullptr) {
        for (const DraftBoneKey& candidate : group.keys) {
            if (static_cast<FrameIndex>(candidate.key.frame) < frame &&
                (source == nullptr || candidate.key.frame > source->frame)) {
                source = &candidate.key;
            }
        }
    }
    for (int channel = 0; channel < 4; channel++) {
        key.curve[channel] = source != nullptr ? source->curve[channel] : io::VmdBezier{};
    }
    std::size_t at = group.keys.size();
    for (std::size_t i = 0; i < group.keys.size(); i++) {
        if (static_cast<FrameIndex>(group.keys[i].key.frame) > frame) {
            at = i;
            break;
        }
    }
    group.keys.insert(group.keys.begin() + static_cast<std::ptrdiff_t>(at), entry);
    return true;
}

// 把解算出来的世界姿态写回**动画旋转**（VMD 的键值语义，不是总局部旋转）。
//
// 求值器的合成（skeleton_evaluator.cpp 的 recompute_local）：
//     local = ik_rotate * (anim_rotate * base_rotate) * append_rotate
// 其中 base_rotate 是**骨骼形态**（Morph::Bone）攒出来的基础旋转，没有单独暴露出来。
//
// ★ 关键的一步是**把模型自带 IK 的贡献折进动画旋转**（ik_new = 单位四元数）★
// 被接管的帧在消费者重放时模型自带 IK 是**关**的（见上面的 collapse.pmx_ik：影响集与模型自带 IK
// 的链相交时我们在那一帧写下 IK 关，并在 f+1 还原源状态）。于是重放侧的合成退化成
//     local_new = anim_new * base_old * append_old
// 而我们希望重放出来的世界姿态就是解算结果，所以：
//     anim_new = local_new * conj(append_old) * conj(base_old)
// base_old 由**同一帧的源姿态**反解出来（都来自求值器，不是我们自己猜的）：
//     C_old    = conj(ik_old) * local_old * conj(append_old)   // == anim_old * base_old
//     base_old = conj(anim_old) * C_old
// 为什么 ik_old 出现在 **C_old** 里而不是 anim_new 里：源姿态在「模型自带 IK 开着」的帧上，链节的
// local 里混着 MMD 解出来的那一份旋转；折叠（把它写进动画键、重放时 IK 关）正是「把求值结果固化为
// 纯 FK 关键帧」这句话的字面意思 —— 模型自带 IK 的**无状态语义**没有被改写，只是它的后果变成了键。
// 实测（本样机，无骨骼形态）：base_old 与单位四元数差 1e-7 量级，写回后的自洽误差见 collapse.selfcheck
// （帧 20 的模型自带 IK 开着那条路径同样落在 1e-6 以下，见 tests/test_08b_fk_to_ik_snapshot.py）。
// ★ 本算子**只动动画旋转**：CCD 绕链节原点刚性旋转整棵子树，链节自己的世界位置是旋转的支点（不动），
//   子树里其他骨的世界变化由父链的旋转带出来 —— 所以平移（= 静止偏移 + 动画平移 + 付与平移）不必改。
//   这是「以源 FK 姿态为初值」在写回侧的直接后果（自洽对账会逐骨验证这一点）。
Quat write_back_rotation(const BonePose& source_pose, const Quat& local_new) {
    const Quat ik_old = quat_normalize(source_pose.ik_rotate);
    const Quat append_old = quat_normalize(source_pose.append_rotate);
    const Quat anim_old = quat_normalize(source_pose.anim_rotate);
    const Quat local_old = quat_normalize(source_pose.rotate);
    const Quat c_old =
        quat_normalize(quat_mul(quat_conjugate(ik_old), quat_mul(local_old, quat_conjugate(append_old))));
    const Quat base_old = quat_normalize(quat_mul(quat_conjugate(anim_old), c_old));
    return quat_normalize(
        quat_mul(local_new, quat_mul(quat_conjugate(append_old), quat_conjugate(base_old))));
}

// ---- 票 31：折叠正确性的**前置条件**（可判定 ⇒ 点名的拒绝）--------------------------------------
//
// **怎么判**：对每一根**模型自带 IK**（`Bone::ik`，`ik.enabled == true`），
//   * `joints(b)` = `b.ik.joint_limits[*].bone` —— 这是求值器 `solve_link` **真正旋转**的那些骨
//     （`skeleton_evaluator.cpp` 的 `chain.links` 就是这一份；**不是**它自己的 target）；
//   * `affected` = `ik_constraint_affected_bones(skeleton, graph.constraints)` = 链节的子树；
//   * **相交** = `b.ik.target ∈ affected` 或 `∃ j ∈ joints(b): j ∈ affected` —— 与下面 `conflicting_ik`
//     用的是**同一个判定**（collapse 正是为这些 IK 整段让位：把它们在 [0..max_frame] 上关掉）；
//   * **真的相交** = 这份动作里 `b` 至少在一帧上开着（`MotionSampler` 的 `ik_enabled`；VMD 表示枠里
//     没有记录的骨默认 1 = 开）。整段关着的 `b` 一个骨都没转过（关掉它、不折它都不改变任何姿态），
//     不是这条前提要拒的形状 —— 拒了会把本来能逐帧复现的产物弄红。
// **判据**：`joints(b) ⊆ 链节集`。不满足 ⇒ **点名拒绝**（在解算 / 写盘之前，一个字节都不写）。
//
// **判据来自哪份数据**（都是别人造的，不是本算子自己算的期望值）：
//   * 模型自带 IK 的关节集 / 末端骨 —— PMX 的 IK 定义，经 `io/pmx_reader` 读进 `core/scene.h` 的
//     `BoneIk`（`ik.target` / `ik.joint_limits` / `ik.enabled`）；
//   * 我们的影响集 —— `ik_constraint_affected_bones`（链节子树的**唯一**实现）；
//   * 这一帧模型自带 IK 开着吗 —— VMD 表示枠的 IK 开关，经 `motion_sampler.h` 的
//     `SampledMotion::ik_enabled`（默认 1 = 开）。
//
// **为什么必须是前提**：`collapse` 会让这些 IK 在整段 `[0..max_frame]` 上让位（off），并把它对链节的
// 贡献折进**动画键**；而键**只写给链节**。`b` 旋转的骨若不在链节集里，那份旋转就没有任何键承载 ⇒
// 消费者重放纯 FK 时复现不出源姿态（票 25 的实测：hutao + `左足,左ひざ / end 左足首`，
// `左つま先ＩＫ` 旋转链外的 `左足首`，自检 0.875 MMD 单位 / 0.574 rad，全部落在
// `左足首` / `左つま先` / `左足首D` / `左足先EX`）。
// **判据本身一个字都没放宽**：自检阈值（1e-4 / 1e-4）与基线检查（重编码 vs 源文件原始字节）都没动，
// 这里做的只是把「一个数字」换成「谁、转到谁、为什么、怎么办」。
struct FoldBoundaryViolation {
    BoneIndex ik_bone = -1;
    std::vector<BoneIndex> rotates_outside;   // joints(b) \ 链节集：这些骨各自的旋转没有键承载
    std::vector<BoneIndex> cannot_reproduce;  // 上面这些骨的子树（含自己）+ 付与闭包：重放时对不上的骨
};

// 名单最长列几个（超出的给 +N，免得一个全身骨架的 IK 把日志埋掉）。
constexpr std::size_t kFoldBoundaryNameCap = 16;

// 一根骨（含自己）的子树 —— 复用**唯一一份**子树实现（ik_constraint_affected_bones）：
// 把它当成一条「只有一个链节」的约束传进去，不在本文件里再写一份父子遍历。
std::vector<BoneIndex> subtree_including(const DeformSkeleton& skeleton, BoneIndex root) {
    IkConstraint probe;
    IkConstraintLink link;
    link.bone = root;
    probe.links.push_back(link);
    const std::vector<IkConstraint> constraints{probe};
    return ik_constraint_affected_bones(skeleton, constraints);
}

std::string bone_name_list(const DeformSkeleton& skeleton, const std::vector<BoneIndex>& bones, std::size_t cap) {
    std::string text;
    for (std::size_t i = 0; i < bones.size(); i++) {
        if (i == cap) {
            text += ",...(+";
            text += std::to_string(bones.size() - cap);
            text += " more)";
            break;
        }
        if (!text.empty()) text += ",";
        text += ik_bone_label(skeleton, bones[i]);
    }
    return text;
}

// 点名的拒绝文本：**谁**（哪个 IK 骨）、**转到谁**（链外的骨名 + 复现不出的骨名）、**为什么**、**能怎么办**。
// 少任何一条，用户就只剩票 25 报的那两个数字（0.875 / 0.574），不知道该改什么。
std::string fold_boundary_message(const DeformSkeleton& skeleton, const std::string& chain_labels,
                                  const std::vector<FoldBoundaryViolation>& violations, FrameIndex max_frame) {
    std::string text =
        "collapse.fold_boundary: the model's own IK drives bones OUTSIDE the chain this graph folds, so a PURE FK "
        "product cannot reproduce the source pose. ";
    text += std::to_string(violations.size());
    text += " IK bone(s) intersect the chain but rotate bones the fold never writes: ";
    for (std::size_t i = 0; i < violations.size(); i++) {
        const FoldBoundaryViolation& violation = violations[i];
        if (i != 0) text += "; ";
        text += ik_bone_label(skeleton, violation.ik_bone);
        text += " rotates outside the chain [";
        text += bone_name_list(skeleton, violation.rotates_outside, kFoldBoundaryNameCap);
        text += "] and drags [";
        text += bone_name_list(skeleton, violation.cannot_reproduce, kFoldBoundaryNameCap);
        text += "] which no key can carry";
    }
    text += ". WHY: collapse folds the model's own IK away by switching it OFF over the whole motion [0..";
    text += std::to_string(max_frame);
    text += "] and writing each chain link's anim rotation, but keys are written ONLY for the chain links [";
    text += chain_labels;
    text += "] -- the rotation those IK bones applied to the bones named above lands in NO key a pure FK consumer "
            "can read, so a consumer replaying this file drifts exactly there (that is the deviation the self check "
            "used to report as bare numbers). WHAT TO DO: (1) fold those bones too -- add every bone in the "
            "rotates-outside-the-chain list to --chain (root to tip), move --end to a descendant of the last link, "
            "re-run fk_to_ik so the graph matches the model, then collapse again; (2) pick a chain the model's own IK does not drive outside of (the arm "
            "chain of a model with no arm IK is the common case); (3) there is deliberately NO 'accept the "
            "difference' switch: a product that cannot reproduce the source pose is not handed out, and the self "
            "check would refuse it anyway (its tolerance is not a knob).";
    return text;
}

}  // namespace

Operator make_collapse_operator() {
    Operator op;
    op.name = "collapse";
    op.summary =
        "ticket 08 + 10 collapse (ADR-0011/ADR-0010's acceptance): turn a model + motion + constraint graph into a "
        "PURE FK VMD. With no takeover the output IS the source motion byte for byte (verified against the source "
        "file's own bytes). With a takeover the link bones are re-keyed DENSELY over the whole motion (untouched "
        "frames keep the source pose -- at the POSE level, not just at the key level -- verified by re-reading the "
        "file on disk), and when the model's own IK drives a taken over chain it is switched OFF over the whole "
        "motion with its contribution folded into the FK keys, so a consumer that only plays FK reproduces every frame";
    op.params = {
        {"model", true, true, "PMX/PMD file to read (one model instance per run)"},
        {"motion", true, true,
         "the source VMD motion to collapse; its raw bytes are the reference that the untouched frames are verified "
         "against byte for byte"},
        {"bindings", false, true,
         "the constraint graph (constraint set + per frame dirty mark) written by fk_to_ik / ik_takeover. OPTIONAL: "
         "without it nothing is taken over and the output IS the source motion byte for byte (that is also how "
         "'deleting the graph does not change the deliverable' is checked)"},
        {"output", true, true,
         "write the collapsed pure FK VMD here (through io::write_vmd, the single VMD writer). It is written as "
         "'<output>.partial' first and only renamed onto <output> AFTER the self check passed, so a run that is "
         "refused (rc=1) leaves NO product behind -- not even a partial one"},
        {"initial", false, true,
         "'source' (default) = the solver starts from THAT frame's source FK pose, which is what ADR-0011 requires "
         "(otherwise a drag would jump to a solution unrelated to the pose the author keyed). 'cleared' is the "
         "COUNTER PROOF knob: it clears the state of THE CHAIN (the links' subtrees go to their rest pose) and "
         "NOTHING ELSE -- the goal still comes from the frame's source pose and every bone outside the chain keeps "
         "its source pose, so the two runs are the SAME edit solved from two different initial values. That is what "
         "makes the 35 degree twist ambiguity test comparable: with the chain's initial cleared the twist is gone "
         "from the solution and the test MUST go red. rc can be 1 in either mode when the self check refuses the "
         "result (see --output)"},
        {"pmx_ik_fold", false, true,
         "'on' (default, ticket 10) = the model's own IK is folded away over the WHOLE motion: if the constraint "
         "graph's chains intersect a chain that the model's own IK drives, that IK bone is switched OFF over the "
         "whole motion (an off record at frame 0 plus every ON of the source's own record frames overridden to off) "
         "and each link's ANIM ROTATION carries the model's own IK contribution over the whole motion, written "
                  "densely so that every frame's sampled value is the intended value. "
         "'off' is the ticket 08 path (an off record at every TAKEN OVER frame plus a restore at f+1, nothing "
         "folded). IT IS ONLY A COUNTER PROOF WHEN THE GRAPH DOES NOT TAKE OVER THE WHOLE MOTION: with a few "
         "taken over frames the product leans on the consumer's own IK re-solving from the very keys this "
         "operator just re-keyed and the untouched frames drift (measured on single-leg-ik.pmx + "
         "single-leg-ik.vmd: 0.564432408 MMD units / 94.6731237 degrees at frame 0 under our own replay, and "
         "on Blender + mmd_tools 60 of 155 samples over tolerance with the worst at 1.336e+00). With --frames "
         "all the SAME flag is INERT -- every frame is a taken over frame, so the whole motion concession "
         "happens through the per frame off/restore path anyway and a consumer sees the same numbers as with "
         "'on' (measured: Blender + mmd_tools worst deformation 4.467e-07, 0 samples over tolerance, rc=0; "
         "that configuration cannot fail, so it is not evidence). REGRESSION RECIPE: take over a FEW frames "
         "(e.g. --frame 12), never an '--frames all' graph. "
         "tests/test_10_whole_motion_fold.py pins both configurations (the sparse one MUST go red, the whole "
         "motion one MUST stay green)"},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        OperatorResult result;
        const auto param = [&params](const char* name) -> std::string {
            const auto it = params.find(name);
            return it == params.end() ? std::string() : it->second;
        };
        const auto info = [&result](const std::string& text) { result.log.push_back(log_line(LogLevel::Info, text)); };
        const auto warn = [&result](const std::string& text) { result.log.push_back(log_line(LogLevel::Warn, text)); };
        // 失败路径也要把**已经攒下来的日志**一起交出去：自检失败时值钱的正是前面那些数字
        // （collapse.solve / collapse.key / collapse.selfcheck）。bake 的 fail() 是独立的一份结果，
        // 这里刻意不用它。
        const auto fail_with = [&result](const std::string& message) {
            result.ok = false;
            const std::string line = log_line(LogLevel::Fail, message);
            result.log.push_back(line);
            std::cerr << line << std::endl;
            return result;
        };

        const std::string model_path = param("model");
        if (model_path.empty()) return fail_with("collapse requires --model <pmx>");
        const std::string motion_path = param("motion");
        if (motion_path.empty()) return fail_with("collapse requires --motion <vmd>");
        const std::string output_path = param("output");
        if (output_path.empty()) return fail_with("collapse requires --output <vmd>");
        std::string initial_source = ik_trim(param("initial"));
        if (initial_source.empty()) initial_source = "source";
        if (initial_source != "source" && initial_source != "cleared") {
            return fail_with("--initial must be 'source' or 'cleared', got '" + initial_source + "'");
        }
        std::string pmx_ik_fold = ik_trim(param("pmx_ik_fold"));
        if (pmx_ik_fold.empty()) pmx_ik_fold = "on";
        if (pmx_ik_fold != "on" && pmx_ik_fold != "off") {
            return fail_with("--pmx_ik_fold must be 'on' or 'off', got '" + pmx_ik_fold + "'");
        }
        // 整段折叠（票 10）的总开关：见文件头与 --pmx_ik_fold 的说明。off = 票 08 的逐帧让位 + 不折叠。
        const bool fold_pmx_ik = pmx_ik_fold == "on";

        // ---- 模型 + 源动作（只读）----
        ModelInstance model;
        std::string error;
        LoadStats load_stats;
        if (!load_model_file(model_path, model, error, &load_stats)) {
            return fail_with("cannot read model '" + model_path + "': " + error);
        }
        const DeformSkeleton& skeleton = model.skeleton;
        if (skeleton.bones.empty()) return fail_with("model '" + model_path + "' has no bones");
        std::vector<std::uint8_t> source_bytes;
        if (!read_binary_file(motion_path, source_bytes, error)) {
            return fail_with("cannot read the source motion '" + motion_path + "': " + error);
        }
        Motion camera_motion;
        MotionLoadStats motion_stats;
        if (!load_motion_file(motion_path, model, camera_motion, error, &motion_stats)) {
            return fail_with("cannot read motion '" + motion_path + "': " + error);
        }
        for (const SceneWarning& warning : model.warnings) {
            warn(warning.code + ": " + warning.message);
        }
        const FrameIndex max_frame = model.motion.max_frame;

        char buffer[1024];
        std::snprintf(buffer, sizeof(buffer),
                      "collapse: model='%s' (%zu bones) motion='%s' (%zu bytes, max_frame=%d, %zu bone keys) "
                      "bindings='%s' initial_source=%s",
                      model.name.c_str(), skeleton.bones.size(), motion_path.c_str(), source_bytes.size(), max_frame,
                      model.motion.bone_keyframe_count(),
                      param("bindings").empty() ? "(none)" : param("bindings").c_str(), initial_source.c_str());
        info(buffer);

        // ---- 基线：没有任何接管的产物必须与源文件**逐字节**相同（ADR-0011 的支点）----
        const VmdDraft baseline = draft_from_motion(model, camera_motion);
        std::vector<std::uint8_t> baseline_bytes;
        {
            std::string write_error;
            std::vector<std::string> write_warnings;
            if (!io::write_vmd_bytes(baseline.to_vmd_file(), baseline_bytes, &write_error, &write_warnings)) {
                return fail_with("cannot re-encode the source motion: " + write_error);
            }
            for (const std::string& text : write_warnings) warn("vmd: " + text);
        }
        if (baseline_bytes != source_bytes) {
            const std::size_t at = first_difference(baseline_bytes, source_bytes);
            std::snprintf(buffer, sizeof(buffer),
                          "collapse.source_not_reproducible: re-encoding the source motion WITHOUT any takeover gives "
                          "%zu bytes against the source file's %zu, and the first difference is at byte %zu. The "
                          "untouched frames are promised to be handed back BYTE FOR BYTE (ADR-0011), so this operator "
                          "refuses instead of reordering keys or rewriting interpolation blocks behind your back. "
                          "Typical causes: keys of DIFFERENT tracks interleaved in the file (the internal motion "
                          "groups one bone's keys into one track; ticket 23 fixed the track ORDER, not interleaving), "
                          "a non zero self shadow or light section, or an IK section whose 'visible' byte is not 1",
                          baseline_bytes.size(), source_bytes.size(), at);
            return fail_with(buffer);
        }
        std::snprintf(buffer, sizeof(buffer),
                      "collapse.baseline: re_encoded=%zu bytes source=%zu bytes identical=true (the untouched frames "
                      "are the source file's own bytes -- verified, not assumed)",
                      baseline_bytes.size(), source_bytes.size());
        info(buffer);

        // ---- 约束图（可选）----
        IkConstraintGraph graph;
        const std::string bindings_path = param("bindings");
        if (!bindings_path.empty()) {
            std::ifstream file(std::filesystem::path(io::utf8_to_wide(bindings_path)), std::ios::binary);
            if (!file) return fail_with("cannot open the constraint graph '" + bindings_path + "' for reading");
            std::ostringstream stream;
            stream << file.rdbuf();
            if (!ik_constraint_graph_from_text(stream.str(), graph, error)) {
                return fail_with("cannot read the constraint graph '" + bindings_path + "': " + error);
            }
            if (!ik_constraint_graph_matches_model(graph, model, error)) {
                return fail_with("the constraint graph '" + bindings_path + "' does not match '" + model_path +
                            "': " + error);
            }
        }
        if (!graph.takeover.empty() && graph.constraints.empty()) {
            return fail_with("the constraint graph '" + bindings_path + "' marks " + std::to_string(graph.takeover.size()) +
                        " frame(s) as taken over but carries no constraint: there is nothing to solve for them");
        }

        VmdDraft output = baseline;
        // 每个「要对账的帧」的**意图姿态**：接管帧 = 解算器的答案；整段折叠模式下其余帧 = 该帧的源姿态。
        // 产物写完读回来之后**每一帧**都要与它对账 —— 票 10 把自检从「接管帧」扩到「整段」。
        std::map<FrameIndex, std::vector<IkBoneTransform>> intended_poses;
        std::size_t solves = 0;

        if (!graph.takeover.empty()) {
            MotionSampler sampler(model);
            std::map<FrameIndex, SampledMotion> samples;
            const auto sample_at = [&](FrameIndex frame) -> const SampledMotion& {
                const auto it = samples.find(frame);
                if (it != samples.end()) return it->second;
                SampledMotion sampled;
                sampler.sample(frame, sampled);
                return samples.emplace(frame, sampled).first->second;
            };

            // 被约束影响到（可能被解算移动）的骨集合：链节的子树。
            const std::vector<BoneIndex> affected = ik_constraint_affected_bones(skeleton, graph.constraints);
            // 与影响集相交的模型自带 IK：**消费者重放时它会把我们写下的键覆盖掉**，所以要让位。
            // 票 10 默认是**整段**让位（collapse.pmx_ik.whole_motion）；`--pmx_ik_fold off` 退回票 08 的
            // 逐帧让位（off@f + f+1 还原），那条路上未接管帧的姿势会漂（见文件头的实测数字）。
            std::vector<BoneIndex> conflicting_ik;
            for (std::size_t b = 0; b < skeleton.bones.size(); b++) {
                const BoneIk& ik = skeleton.bones[b].ik;
                if (!ik.enabled) continue;
                bool intersects = std::find(affected.begin(), affected.end(), ik.target) != affected.end();
                for (const IkJointLimit& limit : ik.joint_limits) {
                    if (std::find(affected.begin(), affected.end(), limit.bone) != affected.end()) intersects = true;
                }
                if (intersects) conflicting_ik.push_back(static_cast<BoneIndex>(b));
            }

            // ★ 票 31：折叠正确性的**前置条件**（可判定）——不满足就在解算/写盘**之前**点名拒绝 ★
            // 判据 / 数据来源 / 为什么见文件头与函数上方那一大段注释：
            //   模型自带 IK 的关节集（PMX 的 ik.joint_limits）是否 ⊆ 链节集。
            // 只在真的有接管要折叠时判（没有 takeover 时本算子就是「读进来 + 写出去」，没有折叠这回事）。
            {
                std::set<BoneIndex> chain_links;
                for (const IkConstraint& constraint : graph.constraints) {
                    for (const IkConstraintLink& link : constraint.links) {
                        if (link.bone < 0 || static_cast<std::size_t>(link.bone) >= skeleton.bones.size()) continue;
                        chain_links.insert(link.bone);
                    }
                }
                std::string chain_labels;
                for (BoneIndex link : chain_links) {
                    chain_labels += (chain_labels.empty() ? "" : ",") + ik_bone_label(skeleton, link);
                }
                std::vector<FoldBoundaryViolation> violations;
                for (BoneIndex ik_bone : conflicting_ik) {
                    const BoneIk& ik = skeleton.bones[static_cast<std::size_t>(ik_bone)].ik;
                    FoldBoundaryViolation violation;
                    violation.ik_bone = ik_bone;
                    for (const IkJointLimit& limit : ik.joint_limits) {
                        const BoneIndex joint = limit.bone;
                        if (joint < 0 || static_cast<std::size_t>(joint) >= skeleton.bones.size()) continue;
                        if (chain_links.count(joint) != 0) continue;   // 这一节会被折叠（键写给链节）⇒ 没问题
                        if (std::find(violation.rotates_outside.begin(), violation.rotates_outside.end(), joint) ==
                            violation.rotates_outside.end()) {
                            violation.rotates_outside.push_back(joint);
                        }
                    }
                    if (violation.rotates_outside.empty()) continue;   // joints(b) ⊆ 链节集 ⇒ 前提满足
                    // 「相交」还必须是**真的**：这份动作整段都没开过这根 IK 时它一个骨都没转过。
                    bool live = false;
                    for (FrameIndex frame = 0; frame <= max_frame && !live; frame++) {
                        live = sample_at(frame).ik_enabled[static_cast<std::size_t>(ik_bone)] != 0;
                    }
                    if (!live) {
                        info("collapse.fold_boundary.skip: bone=" + ik_bone_label(skeleton, ik_bone) +
                             " is never switched on anywhere in this motion, so it rotates no bone at all: the fold "
                             "neither needs its contribution nor loses it, and this chain does not have to contain "
                             "its joints for THIS motion");
                        continue;
                    }
                    const auto remember = [&violation](BoneIndex bone) {
                        if (std::find(violation.cannot_reproduce.begin(), violation.cannot_reproduce.end(), bone) ==
                            violation.cannot_reproduce.end()) {
                            violation.cannot_reproduce.push_back(bone);
                        }
                    };
                    for (BoneIndex joint : violation.rotates_outside) {
                        for (BoneIndex dragged : subtree_including(skeleton, joint)) remember(dragged);
                    }
                    // 骨架子树之外还有一类骨会被拖进同一份漂移：**付与子**（付与 = 从付与親复制旋转/平移，
                    // 没有开关，ADR-0004 的原话）。hutao 的 左足首D 就是例子（append_parent = 左足首(98)，
                    // 付与率 1）：它不在 98 的骨架子树上，但消费者重放时同样对不上；它的子树（左足先EX）
                    // 也跟着对不上。这份闭包让「复现不出的骨」与实测漂移面同一批名字（票 25 的四个）。
                    bool grew = true;
                    while (grew) {
                        grew = false;
                        for (std::size_t b = 0; b < skeleton.bones.size(); b++) {
                            const BoneAppend& append = skeleton.bones[b].append;
                            if (append.external || append.parent < 0) continue;
                            if (!append.orientation && !append.translation) continue;
                            if (std::find(violation.cannot_reproduce.begin(), violation.cannot_reproduce.end(),
                                          append.parent) == violation.cannot_reproduce.end()) {
                                continue;
                            }
                            const std::size_t before = violation.cannot_reproduce.size();
                            for (BoneIndex dragged : subtree_including(skeleton, static_cast<BoneIndex>(b))) {
                                remember(dragged);
                            }
                            if (violation.cannot_reproduce.size() != before) grew = true;
                        }
                    }
                    std::sort(violation.rotates_outside.begin(), violation.rotates_outside.end());
                    std::sort(violation.cannot_reproduce.begin(), violation.cannot_reproduce.end());
                    warn("collapse.fold_boundary.ik: bone=" + ik_bone_label(skeleton, ik_bone) +
                         " target=" + ik_bone_label(skeleton, ik.target) + " rotates_outside_the_chain=[" +
                         bone_name_list(skeleton, violation.rotates_outside, kFoldBoundaryNameCap) +
                         "] cannot_reproduce=[" +
                         bone_name_list(skeleton, violation.cannot_reproduce, kFoldBoundaryNameCap) +
                         "] -- the fold switches this IK off over the whole motion but writes keys only for the "
                         "chain links");
                    violations.push_back(std::move(violation));
                }
                if (!violations.empty()) {
                    return fail_with(fold_boundary_message(skeleton, chain_labels, violations, max_frame));
                }
            }

            Scene scene;
            scene.timeline.start = 0;
            scene.timeline.end = max_frame;
            scene.timeline.fps = kTimelineFPS;
            scene.models.push_back(model);   // 求值器吃 Scene；这里拷一份，源数据在函数后面还要用
            SkeletonEvaluator evaluator(nullptr, 1, std::string());
            const std::vector<IkBoneTransform> rest_pose = ik_rest_world_pose(skeleton);
            // 求值器自己的警告**必须**打出来（第一条就是 eval.physics_not_advanced）：本算子在没有物理步进
            // 的世界里求值，所以「链上有物理驱动的骨」这类资产在本算子这里看到的是动画姿态 —— 让物理结果
            // 参与塌陷是票 06/10 的事。不说出来就等于假装链上物理不存在。
            bool evaluator_warnings_logged = false;
            // 同一条求解器警告在多个接管帧上重复时只打第一条 + 计数（SkeletonEvaluator::add_warning 的先例）：
            // 静置姿态的膝角 0 度天然落在 PMX 的 [-180,-0.5] 盒外，逐帧重复同一条 WARN 会把每帧的数字埋掉。
            struct SolveWarningSeen {
                FrameIndex first_frame;
                std::size_t count;
                std::string code;
            };
            std::map<std::string, SolveWarningSeen> solve_warning_seen;

            // ---- 帧表（票 10）----
            // 折叠模式：走**整段** [0..max_frame]（外加越过末帧的接管帧），因为要让每一帧的采样值都是
            // 「意图值」而不是某个新键的外推；不折叠（反证开关 off）：只走接管帧（票 08 的行为）。
            std::set<FrameIndex> scheduled;
            for (const IkTakeoverFrame& takeover_entry : graph.takeover) scheduled.insert(takeover_entry.frame);
            if (fold_pmx_ik) {
                for (FrameIndex frame = 0; frame <= max_frame; frame++) scheduled.insert(frame);
            }
            // 折叠的逐骨统计（日志用：写了多少键、其中新插了多少、其中真的折进了 IK 的有多少帧）。
            struct FoldStats {
                std::size_t written = 0;
                std::size_t inserted = 0;
                std::size_t folded = 0;
            };
            std::map<BoneIndex, FoldStats> fold_stats;

            for (FrameIndex frame : scheduled) {
                const IkTakeoverFrame* entry = graph.takeover_of(frame);
                if (frame > max_frame) {
                    warn("collapse.takeover_beyond_the_motion: frame " + std::to_string(frame) +
                         " is beyond the motion's last frame (" + std::to_string(max_frame) +
                         "); the source pose there is the sampler's constant extrapolation of the nearest key");
                }
                evaluator.evaluate(scene, frame);
                if (evaluator.results().empty() || evaluator.results().front().bones.size() != skeleton.bones.size()) {
                    return fail_with("the evaluator did not produce one world transform per bone for frame " +
                                std::to_string(frame) + " of '" + motion_path + "'");
                }
                const std::vector<BonePose>& source_bones = evaluator.results().front().bones;
                if (!evaluator_warnings_logged) {
                    evaluator_warnings_logged = true;
                    for (const EvalWarning& warning : evaluator.warnings()) {
                        warn("evaluate: " + warning.code + ": " + warning.message);
                    }
                }
                const std::vector<IkBoneTransform> source_pose = ik_world_pose_from_evaluation(source_bones);

                if (entry == nullptr) {
                    // ---- 未接管的帧：整段折叠（票 10）----
                    // 把这一帧源姿态里**模型自带 IK 对链节的贡献**折进动画旋转（重放时 ik_new = 单位 ⇒
                    // 局部姿态还原成我们看到的那个）。ik_rotate 是单位四元数时折叠是**恒等变换**：那条轨
                    // 上本来就有键的话就**一个字节都不碰**（稠密动作的「其余帧逐字节相同」靠这一条）。
                    // 没有键就插一个（值 = 该帧的采样值/折叠值）—— 这样**每一帧的采样值都是意图值**，
                    // 不会出现「新键成了那条轨的第一个键 ⇒ 整段被它牵着走」。
                    for (const IkConstraint& constraint : graph.constraints) {
                        for (std::size_t k = 0; k < constraint.links.size(); k++) {
                            const BoneIndex bone = constraint.links[k].bone;
                            const std::size_t index = static_cast<std::size_t>(bone);
                            if (index >= source_bones.size()) continue;
                            const BonePose& source_bone = source_bones[index];
                            const bool identity_fold = is_unit_quat(source_bone.ik_rotate);
                            BoneKeyGroup* group = find_group(output, skeleton.bones[index].name);
                            if (identity_fold && group != nullptr && has_key_at(*group, frame)) continue;
                            if (group == nullptr) {
                                BoneKeyGroup created;
                                created.name = skeleton.bones[index].name;
                                output.bone_groups.push_back(created);
                                group = &output.bone_groups.back();
                                info("collapse.track: created a key track for " + ik_bone_label(skeleton, bone) +
                                     " (the source motion carries no key for it at all; the folded FK value needs one)");
                            }
                            const Quat anim_new =
                                identity_fold ? source_bone.anim_rotate
                                              : write_back_rotation(source_bone, quat_normalize(source_bone.rotate));
                            const SampledBoneMotion& sampled_bone = sample_at(frame).bones[index];
                            const Vec3 sampled_translate = sampled_bone.has_keys ? sampled_bone.translate : Vec3{};
                            const bool inserted = write_link_key(*group, frame, anim_new, sampled_translate);
                            FoldStats& stats = fold_stats[bone];
                            stats.written++;
                            if (inserted) stats.inserted++;
                            if (!identity_fold) stats.folded++;
                        }
                    }
                    intended_poses.emplace(frame, source_pose);
                    continue;
                }

                // ★ 初值 = 该帧的**源 FK 姿态**（ADR-0011 的承重决定）。
                //   --initial cleared 是反证开关，它**只清空这条链**（链节的子树回到静置）：链外的骨在产物里
                //   仍然由源动作驱动（写回的只有链节的键），把它们一起清掉就会让「解算的答案」描述一个任何文件
                //   都产生不出来的姿态，自检于是（正确地）拒绝 —— 而它点名的是链外那根骨（复核撞到的就是这个：
                //   single-leg-ik 的 左足ＩＫ 的位置误差与它 |pos - 静置| 逐帧同值到 8 位）。
                std::vector<IkBoneTransform> pose = source_pose;
                if (initial_source == "cleared") {
                    for (BoneIndex bone : affected) {
                        const std::size_t index = static_cast<std::size_t>(bone);
                        if (index < pose.size() && index < rest_pose.size()) pose[index] = rest_pose[index];
                    }
                }

                for (const IkConstraint& base_constraint : graph.constraints) {
                    IkConstraint constraint = base_constraint;
                    if (entry->has_goal) {
                        // 用户动过这一帧的目标：显式点优先（goal_bone 必须是 -1，否则求解器会用骨的位置）。
                        constraint.goal_bone = -1;
                        constraint.goal_position = entry->goal;
                    } else {
                        // 快照语义（ADR-0011 的「把 IK 目标放在末端当前位置」）。目标点**一律**取该帧**源姿态**里
                        // 那个骨的世界位置：--initial cleared 要变的只有初值，目标点必须与 source 那条完全一样，
                        // 否则两组数字比的不是同一件事（票 09 的「有初值 / 无初值」= 同一个编辑、两种初值）。
                        const BoneIndex goal_bone =
                            constraint.has_goal_bone() ? constraint.goal_bone : constraint.end_bone;
                        if (goal_bone < 0 || static_cast<std::size_t>(goal_bone) >= source_pose.size()) {
                            return fail_with("collapse: frame " + std::to_string(frame) +
                                        " has no usable goal bone (" + std::to_string(goal_bone) +
                                        ") for a snapshot goal of the constraint '" + constraint.name + "'");
                        }
                        constraint.goal_bone = -1;
                        constraint.goal_position = source_pose[static_cast<std::size_t>(goal_bone)].position;
                    }
                    IkSolveResult solved;
                    if (!solve_internal_ik(skeleton, constraint, pose, solved)) {
                        std::string detail;
                        for (const IkSolveWarning& warning : solved.warnings) {
                            detail += (detail.empty() ? "" : "; ") + warning.code + ": " + warning.message;
                        }
                        return fail_with("collapse: the constraint '" + constraint.name + "' cannot be solved for frame " +
                                    std::to_string(frame) + " (" + detail + ")");
                    }
                    solves++;
                    std::snprintf(buffer, sizeof(buffer),
                                  "collapse.solve: frame=%d constraint=%s outcome=%s residual=%.9g iterations=%d "
                                  "moved=%s zero_displacement=%s chain_length=%.9g root_to_goal=%.9g goal=%s",
                                  frame, constraint.name.c_str(), ik_solve_outcome_name(solved.outcome),
                                  static_cast<double>(solved.residual), solved.iterations_used,
                                  solved.moved ? "true" : "false", solved.zero_displacement ? "true" : "false",
                                  static_cast<double>(solved.chain_length), static_cast<double>(solved.root_to_goal),
                                  entry->has_goal ? "explicit" : "snapshot(end_effector)");
                    info(buffer);
                    for (const IkSolveWarning& warning : solved.warnings) {
                        const std::string key = warning.code + "|" + warning.message;
                        auto seen = solve_warning_seen.find(key);
                        if (seen == solve_warning_seen.end()) {
                            solve_warning_seen.emplace(key, SolveWarningSeen{frame, 1, warning.code});
                            warn("frame " + std::to_string(frame) + ": " + warning.code + ": " + warning.message);
                        } else {
                            seen->second.count++;
                        }
                    }
                    // 链式：下一条约束以这一条的**解**为初值（约束集是「一套」，不是各自独立的一堆）。
                    pose = solved.bones;

                    // ---- 写回：只动链节骨的**动画旋转** ----
                    for (std::size_t k = 0; k < constraint.links.size(); k++) {
                        const BoneIndex bone = constraint.links[k].bone;
                        const std::size_t index = static_cast<std::size_t>(bone);
                        const BoneIndex parent = skeleton.bones[index].parent;
                        const Quat parent_world =
                            parent >= 0 && static_cast<std::size_t>(parent) < pose.size()
                                ? pose[static_cast<std::size_t>(parent)].rotation
                                : Quat{};
                        const Quat local_new =
                            quat_normalize(quat_mul(quat_conjugate(parent_world), pose[index].rotation));
                        const Quat anim_new = write_back_rotation(source_bones[index], local_new);
                        const SampledBoneMotion& sampled_bone = sample_at(frame).bones[index];
                        const Vec3 sampled_translate = sampled_bone.has_keys ? sampled_bone.translate : Vec3{};
                        BoneKeyGroup* group = find_group(output, skeleton.bones[index].name);
                        if (group == nullptr) {
                            BoneKeyGroup created;
                            created.name = skeleton.bones[index].name;
                            output.bone_groups.push_back(created);
                            group = &output.bone_groups.back();
                            info("collapse.track: created a key track for " + ik_bone_label(skeleton, bone) +
                                 " (the source motion carries no key for it at all; the solved FK value needs one)");
                        }
                        const bool inserted = write_link_key(*group, frame, anim_new, sampled_translate);
                        std::snprintf(buffer, sizeof(buffer),
                                      "collapse.key: frame=%d bone=%s kind=%s anim_rotation=(%.9g,%.9g,%.9g,%.9g) "
                                      "anim_translate=(%.9g,%.9g,%.9g)",
                                      frame, ik_bone_label(skeleton, bone).c_str(), inserted ? "added" : "changed",
                                      static_cast<double>(anim_new.x), static_cast<double>(anim_new.y),
                                      static_cast<double>(anim_new.z), static_cast<double>(anim_new.w),
                                      static_cast<double>(sampled_translate.x),
                                      static_cast<double>(sampled_translate.y),
                                      static_cast<double>(sampled_translate.z));
                        info(buffer);
                    }
                }
                intended_poses.emplace(frame, pose);

                if (!fold_pmx_ik) {
                    // ---- 票 08 的逐帧让位（反证开关 --pmx_ik_fold off 时才走）----
                    // 接管帧如果被模型自带 IK 驱动就让它在这一帧关掉，并在 f+1 还回源动作的状态。
                    for (BoneIndex ik_bone : conflicting_ik) {
                        const std::string name = skeleton.bones[static_cast<std::size_t>(ik_bone)].name;
                        const bool enabled_at_frame = sample_at(frame).ik_enabled[static_cast<std::size_t>(ik_bone)] != 0;
                        if (!enabled_at_frame) {
                            std::snprintf(buffer, sizeof(buffer),
                                          "collapse.pmx_ik: frame=%d bone=%s state=off_in_the_source (nothing written: the "
                                          "consumer's replay will not solve this chain on this frame)",
                                          frame, ik_bone_label(skeleton, ik_bone).c_str());
                            info(buffer);
                            continue;
                        }
                        const FrameIndex restore_frame = frame + 1;
                        const bool restore_state =
                            sample_at(restore_frame).ik_enabled[static_cast<std::size_t>(ik_bone)] != 0;
                        std::vector<std::pair<std::string, bool>>& at_frame = output.ik_frames[frame];
                        std::vector<std::pair<std::string, bool>>& at_restore = output.ik_frames[restore_frame];
                        const auto set_state = [&name](std::vector<std::pair<std::string, bool>>& list, bool value) {
                            for (std::pair<std::string, bool>& state : list) {
                                if (state.first == name) {
                                    state.second = value;
                                    return;
                                }
                            }
                            list.push_back(std::make_pair(name, value));
                        };
                        set_state(at_frame, false);
                        set_state(at_restore, restore_state);
                        std::snprintf(buffer, sizeof(buffer),
                                      "collapse.pmx_ik: frame=%d bone=%s state=on_in_the_source -> wrote off@%d and restored "
                                      "the source state (%s)@%d, so ONLY this frame's semantics change: the model's own IK "
                                      "would otherwise re-solve this chain when a consumer replays the file and overwrite "
                                      "the FK keys we just wrote",
                                      frame, ik_bone_label(skeleton, ik_bone).c_str(), frame,
                                      restore_state ? "on" : "off", restore_frame);
                        info(buffer);
                    }
                }
            }

            // ---- 整段让位（票 10 的 ①）----
            // 影响集与模型自带 IK 相交时，这些 IK 骨在**整段** [0..max_frame] 上一律 off：
            //   * 源动作自己那条 IK 轨的每个记录帧，状态里 ON 的一律改成 OFF（不改别的记录、不改顺序）；
            //   * 帧 0 必须有一条 off：采样在第一个键之前取**第一个键**的值，所以「帧 0 = off」就保证
            //     整段（含源动作一个记录都没有的那种动作）都不会解算它。
            // 代价（票 08 Q2 已经把这件事登记过，票 10 把它从「只动接管帧」扩到「整段」）如实写在日志里。
            if (fold_pmx_ik && !conflicting_ik.empty()) {
                for (BoneIndex ik_bone : conflicting_ik) {
                    const std::string name = skeleton.bones[static_cast<std::size_t>(ik_bone)].name;
                    std::vector<FrameIndex> overridden;
                    for (auto& record : output.ik_frames) {
                        for (std::pair<std::string, bool>& state : record.second) {
                            if (state.first != name || !state.second) continue;
                            state.second = false;
                            overridden.push_back(record.first);
                        }
                    }
                    std::vector<std::pair<std::string, bool>>& at_zero = output.ik_frames[0];
                    bool had_at_zero = false;
                    for (std::pair<std::string, bool>& state : at_zero) {
                        if (state.first != name) continue;
                        had_at_zero = true;
                        state.second = false;
                    }
                    if (!had_at_zero) at_zero.push_back(std::make_pair(name, false));
                    std::string frame_list;
                    for (FrameIndex f : overridden) {
                        frame_list += (frame_list.empty() ? "" : ",") + std::to_string(f);
                    }
                    std::snprintf(buffer, sizeof(buffer),
                                  "collapse.pmx_ik.whole_motion: bone=%s is OFF over the whole motion "
                                  "[0..%d] (an off record at frame 0%s); the source motion's own IK state was ON at %zu "
                                  "record frame(s) [%s] and those were overridden to off, so a consumer replaying this "
                                  "file NEVER solves this chain -- the model's own IK contribution lives in the FK keys "
                                  "instead (collapse.fold). --pmx_ik_fold off is the counter proof knob: it leaves the "
                                  "model's IK live and the untouched frames drift",
                                  ik_bone_label(skeleton, ik_bone).c_str(), max_frame,
                                  had_at_zero ? "" : ", added", overridden.size(), frame_list.c_str());
                    info(buffer);
                }
            }
            // ---- 折叠汇总（逐骨一行，别把 31 帧的键逐条刷出来埋掉数字）----
            for (const auto& fold_entry : fold_stats) {
                const BoneIndex bone = fold_entry.first;
                std::snprintf(buffer, sizeof(buffer),
                              "collapse.fold: bone=%s keys_written=%zu inserted=%zu "
                              "ik_contribution_frames=%zu -- the model's own IK contribution is folded into this bone's "
                              "anim rotation over the WHOLE motion [0..%d]; the keys are dense so that every frame's "
                              "sampled value IS the intended value (no extrapolation of a newly inserted key)",
                              ik_bone_label(skeleton, bone).c_str(), fold_entry.second.written,
                              fold_entry.second.inserted, fold_entry.second.folded, max_frame);
                info(buffer);
            }
            for (const auto& repeated : solve_warning_seen) {
                if (repeated.second.count <= 1) continue;
                std::snprintf(buffer, sizeof(buffer),
                              "collapse.solve_warning_repeat: %s fired on %zu frame(s) (first at frame %d); the line above "
                              "with that code carries the detail, this is the same warning on the other frames",
                              repeated.second.code.c_str(), repeated.second.count,
                              static_cast<int>(repeated.second.first_frame));
                warn(buffer);
            }
        }

        // ---- 差异报告：只应该在本算子指名的那些帧上不同 ----
        const std::vector<BoneKeyChange> changes = diff_bone_keys(baseline.bone_groups, output.bone_groups);
        std::set<FrameIndex> changed_frames;
        std::size_t added = 0, modified = 0, removed = 0;
        for (const BoneKeyChange& change : changes) {
            changed_frames.insert(change.frame);
            if (std::string(change.kind) == "added") {
                added++;
            } else if (std::string(change.kind) == "changed") {
                modified++;
            } else {
                removed++;
            }
        }
        std::set<FrameIndex> expected_frames;
        for (const IkTakeoverFrame& entry : graph.takeover) expected_frames.insert(entry.frame);
        // 允许变的帧（票 10）：接管帧本身，以及整段折叠模式下 [0..max_frame] 上的**链节骨键**。
        // 折叠只动链节（值 = 该帧的源姿态 / 解算结果）：别的骨、别的段的记录一个字节都不许变。
        std::set<FrameIndex> allowed_frames = expected_frames;
        if (fold_pmx_ik && !expected_frames.empty()) {
            for (FrameIndex frame = 0; frame <= max_frame; frame++) allowed_frames.insert(frame);
        }
        for (FrameIndex frame : changed_frames) {
            if (allowed_frames.count(frame) != 0) continue;
            return fail_with("internal error: the collapse changed " + std::to_string(changed_frames.size()) +
                        " frame(s) but frame " + std::to_string(frame) +
                        " was neither taken over nor a frame of the whole motion fold -- 'the untouched frames keep "
                        "the source's own values' would be false");
        }
        {
            std::string frame_list;
            for (FrameIndex frame : changed_frames) {
                frame_list += (frame_list.empty() ? "" : ",") + std::to_string(frame);
            }
            std::snprintf(buffer, sizeof(buffer),
                          "collapse.diff: added=%zu changed=%zu removed=%zu frames=[%s] (baseline=%zu bone keys, "
                          "output=%zu bone keys)",
                          added, modified, removed, frame_list.c_str(),
                          baseline.to_vmd_file().bone_keys.size(), output.to_vmd_file().bone_keys.size());
            info(buffer);
        }
        if (!expected_frames.empty()) {
            std::string frame_list;
            for (FrameIndex frame : expected_frames) {
                frame_list += (frame_list.empty() ? "" : ",") + std::to_string(frame);
            }
            std::snprintf(buffer, sizeof(buffer), "collapse.takeover: frames=%zu [%s] solves=%zu initial_source=%s",
                          expected_frames.size(), frame_list.c_str(), solves, initial_source.c_str());
            info(buffer);
        } else {
            info("collapse.takeover: frames=0 | nothing was taken over, so the output is the source motion's own "
                 "bytes (that is what 'convert then collapse is byte identical' means, ADR-0011)");
        }

        // ---- 写盘（唯一的 VMD 写盘实现：src/io/vmd_file.cpp）----
        // **落盘纪律**：自检通过之前，盘上不会出现这份产物。先写 <output>.partial（同一目录 ⇒ 同一个卷上的
        // 原子改名），自检通过之后才改名到 --output；自检失败就把 .partial 删掉。理由：rc=1 的产物是我们
        // **没验证过**的一份文件，留在盘上会被「忽略 rc」的下游脚本当成交付物。
        const std::string partial_path = output_path + ".partial";
        {
            std::string write_error;
            std::vector<std::string> write_warnings;
            if (!io::write_vmd(partial_path, output.to_vmd_file(), &write_error, &write_warnings)) {
                return fail_with("cannot write '" + partial_path + "': " + write_error);
            }
            for (const std::string& text : write_warnings) warn("vmd: " + text);
        }
        std::vector<std::uint8_t> output_bytes;
        if (!read_binary_file(partial_path, output_bytes, error)) {
            return fail_with("cannot read back the collapsed file '" + partial_path + "': " + error);
        }

        // ---- 自洽证据：把**盘上的那份文件**读回来，重放**每个要对账的帧**（接管帧 + 整段折叠模式下的整段），
        //      与「意图姿态」逐骨对账 —— 接管帧 = 解算器的答案，其余帧 = 该帧的源姿态。超差 ⇒ rc=1。
        //      票 10 把这里从「只对账接管帧」扩到「整段」：只对账接管帧的话，「未接管帧的姿势漂了」这件事
        //      在自检里**看不见**（票 08 就是那样：实测帧 0 差 0.564 单位，自检照样绿）。
        float worst_position = 0.0f;
        float worst_rotation = 0.0f;
        std::size_t compared = 0;
        {
            ModelInstance replay = model;
            replay.motion = Motion();
            replay.warnings.clear();
            Motion replay_camera;
            if (!load_motion_file(partial_path, replay, replay_camera, error)) {
                return fail_with("cannot re-read the collapsed motion '" + partial_path + "': " + error);
            }
            Scene replay_scene;
            replay_scene.models.push_back(std::move(replay));
            replay_scene.timeline.start = 0;
            replay_scene.timeline.end = max_frame;
            replay_scene.timeline.fps = kTimelineFPS;
            SkeletonEvaluator replay_evaluator(nullptr, 1, std::string());
            for (const auto& entry : intended_poses) {
                replay_evaluator.evaluate(replay_scene, entry.first);
                if (replay_evaluator.results().empty() ||
                    replay_evaluator.results().front().bones.size() != skeleton.bones.size()) {
                    return fail_with("the replay of '" + partial_path +
                                "' did not produce one world transform per bone for frame " +
                                std::to_string(entry.first));
                }
                const std::vector<IkBoneTransform> replayed =
                    ik_world_pose_from_evaluation(replay_evaluator.results().front().bones);
                for (std::size_t i = 0; i < replayed.size() && i < entry.second.size(); i++) {
                    const float position_error = length(replayed[i].position - entry.second[i].position);
                    const float rotation_error = ik_rotation_angle(replayed[i].rotation, entry.second[i].rotation);
                    compared++;
                    if (position_error > kSelfCheckPositionTolerance ||
                        rotation_error > kSelfCheckRotationTolerance) {
                        std::snprintf(buffer, sizeof(buffer),
                                      "collapse.selfcheck.bone: frame=%d bone=%s position_error=%.9g "
                                      "rotation_error=%.9g",
                                      entry.first, ik_bone_label(skeleton, static_cast<BoneIndex>(i)).c_str(),
                                      static_cast<double>(position_error), static_cast<double>(rotation_error));
                        warn(buffer);
                    }
                    worst_position = std::fmax(worst_position, position_error);
                    worst_rotation = std::fmax(worst_rotation, rotation_error);
                }
            }
        }
        std::snprintf(buffer, sizeof(buffer),
                      "collapse.selfcheck: frames=%zu samples=%zu max_position_error=%.9g max_rotation_error=%.9g "
                      "(the file ON DISK replayed through our own evaluator vs the INTENDED pose: the solver's answer "
                      "on the taken over frames and the source pose everywhere else; tolerance %.9g / %.9g)",
                      intended_poses.size(), compared, static_cast<double>(worst_position),
                      static_cast<double>(worst_rotation), static_cast<double>(kSelfCheckPositionTolerance),
                      static_cast<double>(kSelfCheckRotationTolerance));
        info(buffer);
        if (worst_position > kSelfCheckPositionTolerance || worst_rotation > kSelfCheckRotationTolerance) {
            std::error_code remove_error;
            std::filesystem::remove(partial_path, remove_error);
            return fail_with("collapse.selfcheck_failed: replaying the collapsed file deviates from the intended pose by "
                        "up to " + ik_text_number(worst_position) + " MMD units / " +
                        ik_text_number(worst_rotation) + " rad, above the tolerance " +
                        ik_text_number(kSelfCheckPositionTolerance) + " / " +
                        ik_text_number(kSelfCheckRotationTolerance) +
                        ": the written back FK keys do not reproduce the solve, so this file is NOT handed out and the "
                        "unverified '" + partial_path + "' was removed (nothing was left at '" + output_path + "')");
        }
        // 自检过了，才让它出现在 --output 这个名字上。
        {
            std::error_code rename_error;
            std::filesystem::rename(partial_path, output_path, rename_error);
            if (rename_error) {
                std::error_code cleanup_error;
                std::filesystem::remove(partial_path, cleanup_error);
                return fail_with("cannot move '" + partial_path + "' onto '" + output_path + "': " +
                            rename_error.message());
            }
        }

        std::snprintf(buffer, sizeof(buffer),
                      "collapse.output: path=%s bytes=%zu (source=%zu bytes, difference=%+lld) bone_keys=%zu "
                      "morph_keys=%zu camera_keys=%zu ik_frames=%zu pmx_ik_fold=%s",
                      output_path.c_str(), output_bytes.size(), source_bytes.size(),
                      static_cast<long long>(output_bytes.size()) - static_cast<long long>(source_bytes.size()),
                      output.to_vmd_file().bone_keys.size(), output.morph_keys.size(), output.camera_keys.size(),
                      output.ik_frames.size(), pmx_ik_fold.c_str());
        info(buffer);
        std::snprintf(buffer, sizeof(buffer),
                      "collapse: %zu frame(s) taken over, %zu solve(s), %zu bone key change(s), pmx_ik_fold=%s; the "
                      "frames that were never taken over keep the source pose (dense link keys, and the model's own "
                      "IK off over the whole motion when it drives a taken over chain)",
                      graph.takeover.size(), solves, changes.size(), pmx_ik_fold.c_str());
        result.log.push_back(log_line(LogLevel::Ok, buffer));
        return result;
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_collapse_registered = mmdm::add_operator(mmdm::make_collapse_operator());
}  // namespace
