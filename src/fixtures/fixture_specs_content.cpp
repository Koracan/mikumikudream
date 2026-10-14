#include "operators/registry.h"

#include "core/sha256.h"
#include "fixtures/probe.h"
#include "io/pmx_file.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "fixtures/fixture_specs.h"

#include "fixtures/fixture_specs.h"
#include "fixtures/fixture_specs_builders.h"
#include "fixtures/fixture_specs_makers.h"
#include "fixtures/fixture_specs_texts.h"

namespace mmdm {
namespace fixtures {

namespace {

// 我们的读侧必须处理 X：MMD 写出的块里只有 16 个字节是曲线参数，其余是滑动副本与固定 0，
// 原样带着（io::VmdBoneKey::raw_interpolation）。
// ⇒ 读侧解出来的 4 条曲线仍然是我给定的那 4 条，只有「原字节」这一档与规范块不同。
// 每个键只在下面这组「松弛位」里写脏一个字节，值由 salt 决定；集合里留着块的最后一个字节，
// 于是有一部分键在那一位上非 0：读侧不解它、只把整块原样交还，往返判据因此在那一字节上有一位
// 真实的载体（与「它是什么意思」无关）。
std::vector<std::uint8_t> non_canonical_block(const io::VmdBezier curve[4], unsigned salt) {
    const std::array<std::uint8_t, io::kVmdBoneInterpolationSize> block =
        io::canonical_bone_interpolation_block(curve);
    static const std::size_t kSlack[] = {2, 3, 15, 31, 46, 47, 61, 62, 63};
    std::vector<std::uint8_t> out(block.begin(), block.end());
    const std::size_t at = kSlack[salt % (sizeof(kSlack) / sizeof(kSlack[0]))];
    out[at] = static_cast<std::uint8_t>(1 + (salt * 37u) % 254u);
    return out;
}

io::VmdBoneKey content_key(const std::string& name, std::uint32_t frame, float x, float y, float z,
                           const io::VmdBezier curves[4], unsigned salt, bool non_canonical) {
    io::VmdBoneKey key;
    key.bone_name = name;
    key.frame = frame;
    key.position[0] = x;
    key.position[1] = y;
    key.position[2] = z;
    for (int c = 0; c < 4; ++c) key.curve[c] = curves[c];
    if (non_canonical) key.raw_interpolation = non_canonical_block(curves, salt);
    return key;
}

io::VmdBezier content_curves(unsigned salt, int channel) {
    io::VmdBezier c;
    c.x1 = static_cast<std::uint8_t>(12 + (salt * 7u + static_cast<unsigned>(channel) * 11u) % 100u);
    c.y1 = static_cast<std::uint8_t>(8 + (salt * 13u + static_cast<unsigned>(channel) * 5u) % 110u);
    c.x2 = static_cast<std::uint8_t>(100 + (salt * 3u + static_cast<unsigned>(channel) * 17u) % 27u);
    c.y2 = static_cast<std::uint8_t>(100 + (salt * 5u + static_cast<unsigned>(channel) * 3u) % 20u);
    return c;
}

std::vector<std::uint32_t> frames_step(std::uint32_t from, std::uint32_t to, std::uint32_t step) {
    std::vector<std::uint32_t> out;
    for (std::uint32_t f = from; f <= to; f += step) out.push_back(f);
    return out;
}

std::vector<std::uint32_t> frames_with_ends(const std::vector<std::uint32_t>& extra) {
    std::vector<std::uint32_t> out;
    out.push_back(0);
    out.insert(out.end(), extra.begin(), extra.end());
    out.push_back(620);
    return out;
}

//   * **稀疏 + 局部稠密**：センター 在 480..540 上逐 2 帧一条（局部稠密），頭 / 左足首 只有两个端点；
//     只落在 IK **关闭**的帧 0 / 620 上，免得与 IK 解出的姿态打架）。
struct ContentBoneSchedule {
    std::string name;   // PMX 的**原名**（VMD 按原名匹配）
    std::vector<std::uint32_t> frames;
};

}  // namespace

Fixture make_content_rich() {
    Fixture f;
    f.id = "content-rich";
    f.purpose =
        "内容丰富的**入库动作**样机：16 骨 / 帧域 0..620 / 稀疏与局部稠密并存 / 逐键非默认曲线 / "
        "一份动作里同时有付与子自己的键与 IK 链节骨自己的键（只落在 IK 关闭的帧上）/ 记录按帧号铺平"
        "（不同骨名交错在一个扁平骨段里）/ 其中一部分键的 64 字节插值块**不是规范块**"
        "（我们的读侧必须把原块原样带着）";
    f.serves = "17,18,20,23,25,32,33,35,36,37";
    io::PmxFile& m = f.pmx;
    m.model_name = "内容豊富";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.bone_index_size = 2;
    m.setting.vertex_index_size = 2;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("左足", "hip", 0, 0.5f, 0.75f, 0.0f));
    m.bones.push_back(make_bone("左ひざ", "knee", 1, 0.5f, 0.42f, 0.0f));
    m.bones.push_back(make_bone("左足首", "ankle", 2, 0.5f, 0.08f, 0.0f));
    m.bones.push_back(make_bone("左つま先", "toe", 3, 0.5f, 0.02f, 0.15f));
    io::PmxBone ik = make_bone("左足ＩＫ", "leg_ik", 0, 0.5f, 0.75f, 0.0f);
    ik.flags |= io::pmx_bone_flag::kIk;
    ik.ik_target_bone_index = 3;
    ik.ik_loop = 40;
    ik.ik_angle_limit = 2.0f;
    io::PmxIkLink knee_link;
    knee_link.bone_index = 2;
    knee_link.angle_limit = true;
    knee_link.limit_min[0] = -3.1415927f;
    knee_link.limit_min[1] = 0.0f;
    knee_link.limit_min[2] = 0.0f;
    knee_link.limit_max[0] = -0.0087f;
    knee_link.limit_max[1] = 0.0f;
    knee_link.limit_max[2] = 0.0f;
    ik.ik_links.push_back(knee_link);
    io::PmxIkLink hip_link;
    hip_link.bone_index = 1;
    hip_link.angle_limit = false;
    ik.ik_links.push_back(hip_link);
    m.bones.push_back(ik);
    m.bones.push_back(make_bone("親", "append_parent", 0, 0.0f, 0.5f, 0.0f));
    io::PmxBone rotate_child = make_bone("回転付与子", "rotate_child", 6, 0.0f, 1.0f, 0.0f);
    rotate_child.flags |= io::pmx_bone_flag::kAppendRotate;
    rotate_child.append_parent_index = 6;
    rotate_child.append_weight = 0.6f;
    m.bones.push_back(rotate_child);
    io::PmxBone move_child = make_bone("移動付与子", "move_child", 7, 0.0f, 1.5f, 0.0f);
    move_child.flags |= io::pmx_bone_flag::kAppendMove | io::pmx_bone_flag::kAppendRotate;
    move_child.append_parent_index = 7;
    move_child.append_weight = 0.35f;
    m.bones.push_back(move_child);
    m.bones.push_back(make_bone("センター", "center", 0, 0.0f, 0.9f, 0.0f));
    m.bones.push_back(make_bone("上半身", "upper", 9, 0.0f, 1.1f, 0.0f));
    m.bones.push_back(make_bone("首", "neck", 10, 0.0f, 1.4f, 0.0f));
    m.bones.push_back(make_bone("頭", "head", 11, 0.0f, 1.6f, 0.0f));
    m.bones.push_back(make_bone("左腕", "arm_l", 10, 0.4f, 1.3f, 0.0f));
    m.bones.push_back(make_bone("左ひじ", "elbow_l", 13, 0.8f, 1.2f, 0.0f));
    m.bones.push_back(make_bone("左手首", "wrist_l", 14, 1.2f, 1.1f, 0.0f));
    make_tube(m, 1, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    f.measures = VmdSegment::kNone;
    f.vmd_kind = VmdKind::kModelMotion;
    f.notes.push_back(
        "为什么存在（一句话）：我们的读侧与编辑侧必须能在**内容丰富的入库动作**上判事 —— "
        "任意骨/任意帧上可能有键、记录顺序是**按帧号铺平的扁平交错**（不是按骨名分组）、"
        "64 字节插值块可能**不是规范块**、帧域可能很大。这份样机把这些形状一次性摆在库里。"
        "（历史触发点；见证已按政策移除，数字不可再生、不再作为判据。）");
    f.notes.push_back(
        "记录顺序 ：骨段里的记录按**帧号**铺平（同一帧上有键的骨挨着出现）—— 这是真实 MMD 的写法，"
        "也是我们的读侧必须处理的那一档：读侧要按记录下标（file_record）还原每个键在文件里的槽位，"
        "只按「轨内文件顺序」重编码**回不去**原字节。");
    f.notes.push_back(
        "非规范插值块 ：一部分键的 64 字节块不是规范块（规范块里固定的那些零位被写脏；曲线字段一个"
        "都没动）。理由：真实产物就是这样（历史触发点；见证已按政策移除，数字不可再生、不再作为判据），"
        "只有把原块原样带着才能无损交还 ⇒ 编辑/往返判据有载体。byte 63 也在松弛位集合里：它是 VMD 的"
        "「物理演算後」位，读侧从 nanoem 拿不到它、只把整块原样带着，写脏它让往返判据在这一位上有一位"
        "真实的载体（不是替它解释语义）。");
    f.notes.push_back(
        "稀疏 + 局部稠密 ：センター 在 480..540 上逐 2 帧一条（稠密），頭 / 左足首 只有帧 0 与 620 "
        "两个端点（稀疏）。末帧（620）上**也有键**。");
    f.notes.push_back(
        "付与子与 IK 链节 ：回転付与子 / 移動付与子 有**自己的**键（付与率 0.6 / 0.35）；"
        "左ひざ / 左足首（IK 链节骨）自己的键只落在帧 0 与 620 —— 那段区间里 IK 是**关**的"
        "（IK 打开的关键帧在 300 上），所以键与 IK 解出的姿态不打架。");
    f.notes.push_back(
        "服务票：17（撤销）/ 18（关键帧循环）/ 20（工程文件往返）/ 23、25（记录顺序与原字节）/ "
        "32（动作编辑）/ 33（写回）/ 35（插入键的曲线规则）/ 36（会话诚实）/ 37（拒给 IK 链节写键）。");

    const std::vector<ContentBoneSchedule> schedule = {
        {original_bone_name(m, "leg_ik"), frames_with_ends({300})},
        {original_bone_name(m, "center"), frames_with_ends(frames_step(480, 540, 2))},
        {original_bone_name(m, "upper"), frames_with_ends(frames_step(20, 600, 20))},
        {original_bone_name(m, "head"), frames_with_ends({})},
        {original_bone_name(m, "arm_l"), frames_with_ends(frames_step(50, 550, 50))},
        {original_bone_name(m, "elbow_l"), frames_with_ends(frames_step(40, 600, 40))},
        {original_bone_name(m, "wrist_l"), frames_with_ends({100, 250, 380, 500})},
        {original_bone_name(m, "append_parent"), frames_with_ends({310})},
        {original_bone_name(m, "rotate_child"), frames_with_ends({310})},
        {original_bone_name(m, "move_child"), frames_with_ends({310})},
        {original_bone_name(m, "knee"), frames_with_ends({})},
        {original_bone_name(m, "ankle"), frames_with_ends({})},
    };
    struct Pending {
        std::size_t bone_slot = 0;
        std::uint32_t frame = 0;
        unsigned salt = 0;
    };
    std::vector<Pending> pending;
    unsigned salt = 0;
    for (std::size_t slot = 0; slot < schedule.size(); ++slot) {
        for (std::uint32_t frame : schedule[slot].frames) {
            Pending item;
            item.bone_slot = slot;
            item.frame = frame;
            item.salt = salt++;
            pending.push_back(item);
        }
    }
    // stable_sort：同一帧内保持骨表顺序（= 一份确定的交错），跨帧按帧号升序。
    std::stable_sort(pending.begin(), pending.end(), [](const Pending& a, const Pending& b) {
        if (a.frame != b.frame) return a.frame < b.frame;
        return a.bone_slot < b.bone_slot;
    });
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = m.model_name;
    for (const Pending& item : pending) {
        io::VmdBezier curves[4];
        for (int c = 0; c < 4; ++c) curves[c] = content_curves(item.salt, c);
        const float x = static_cast<float>(item.salt % 17) * 0.01f;
        const float y = static_cast<float>((item.salt * 3u) % 11) * 0.02f;
        const float z = static_cast<float>((item.salt * 5u) % 7) * 0.03f;
        // 帧 0 的键一律用**规范块**（同一份文件里两种块都在 ⇒ 判据能区分「原字节」与「规范重建」）。
        const bool non_canonical = item.frame != 0;
        vmd.bone_keys.push_back(content_key(schedule[item.bone_slot].name, item.frame, x, y, z, curves,
                                            item.salt, non_canonical));
    }
    io::VmdIkKey ik0;
    ik0.frame = 0;
    ik0.visible = true;
    io::VmdIkEnable enable0;
    enable0.bone_name = original_bone_name(m, "leg_ik");
    enable0.enabled = false;
    ik0.ik_enables.push_back(enable0);
    vmd.ik_keys.push_back(ik0);
    io::VmdIkKey ik1 = ik0;
    ik1.frame = 300;
    ik1.ik_enables[0].enabled = true;
    vmd.ik_keys.push_back(ik1);
    io::VmdIkKey ik2 = ik0;
    ik2.frame = 620;
    vmd.ik_keys.push_back(ik2);
    f.vmd = vmd;
    return f;
}

//   * **零厚度盒**（某轴半宽恰好 0）：接触必然退化、惯量在那一轴上是 0 —— 引擎照建不丢，但要说明后果；
//   * **持续穿透对**：两个刚体按构造长期互相穿透 ⇒ 「穿透不持续」这条判据对它们**不适用**，
//   * **夹取**：阻尼越过 [0,1] 时 Bullet 会夹（btRigidBody.cpp:149-153）⇒ 文件值与生效值不同，
//   * **合法但极端的值**（摩擦/弹性 = 0、合法高档阻尼 0.99..1.0、超大质量）原样透传，不许静默改写。
Fixture make_degenerate_clamp() {
    Fixture f;
    f.id = "degenerate-clamp";
    f.purpose =
        "退化形状 + 夹取样机：一根**零厚度盒**刚体与一个球**按构造**长期互相穿透（最长穿透对必须被点名）、"
        "越界阻尼被夹取并**逐根点名**、合法高档（0.99..1.0）**不许误报**、合法但极端的值（摩擦/弹性 0、"
        "超大质量）原样透传";
    f.serves = "05,08";
    io::PmxFile& m = f.pmx;
    m.model_name = "退化夾取";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("薄板", "plate", 0, 0.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("貫通球", "sphere", 0, 0.0f, 1.05f, 0.06f));
    m.bones.push_back(make_bone("角減衰", "angular_clamp", 0, 3.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("線減衰", "linear_clamp", 0, 5.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("合法高", "legal_high", 0, 7.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("摩擦零", "zero_friction", 0, 9.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("巨質量", "huge_mass", 0, 11.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("動作元", "motion_holder", 0, 0.0f, 2.0f, 0.0f));
    make_tube(m, 1, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    f.measures = VmdSegment::kNone;
    f.vmd_kind = VmdKind::kModelMotion;

    const auto add_body = [&m](const std::string& name, const std::string& name_en, std::int32_t bone,
                               io::PmxShape shape, float sx, float sy, float sz, float px, float py, float pz,
                               float mass, float move_damping, float rotation_damping, float restitution,
                               float friction, io::PmxPhysicsMode mode) {
        io::PmxRigidBody rb;
        rb.name = name;
        rb.name_en = name_en;
        rb.bone_index = bone;
        rb.group = 0;
        rb.mask = 0xffff;
        rb.shape = shape;
        rb.size[0] = sx;
        rb.size[1] = sy;
        rb.size[2] = sz;
        rb.position[0] = px;
        rb.position[1] = py;
        rb.position[2] = pz;
        rb.mass = mass;
        rb.move_damping = move_damping;
        rb.rotation_damping = rotation_damping;
        rb.restitution = restitution;
        rb.friction = friction;
        rb.mode = mode;
        m.rigid_bodies.push_back(rb);
    };
    //    ⇒ 几何穿透深度 = 半径 0.15 - 距离 0.06 = **0.09**（> 默认容差 0.05），而且接触法线是干净的
    add_body("薄板", "plate", 1, io::PmxShape::Box, 0.3f, 0.3f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 0.0f,
             0.0f, 0.5f, io::PmxPhysicsMode::Static);
    add_body("貫通球", "sphere", 2, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 0.0f, 1.05f, 0.06f, 0.0f, 0.0f,
             0.0f, 0.0f, 0.5f, io::PmxPhysicsMode::Static);
    add_body("角減衰", "angular_clamp", 3, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 3.0f, 0.5f, 0.0f, 1.0f,
             0.05f, 2.0f, 0.2f, 0.5f, io::PmxPhysicsMode::Dynamic);
    add_body("線減衰", "linear_clamp", 4, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 5.0f, 1.0f, 0.0f, 1.0f,
             1.5f, 0.05f, 0.2f, 0.5f, io::PmxPhysicsMode::Dynamic);
    // 3) 合法高档（反向对照）：线 0.9999 / 角 0.99 —— 都在 [0,1] 里 ⇒ **不许**报夹取。
    add_body("合法高", "legal_high", 5, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 7.0f, 1.0f, 0.0f, 1.0f,
             0.9999f, 0.99f, 0.2f, 0.5f, io::PmxPhysicsMode::Dynamic);
    add_body("摩擦零", "zero_friction", 6, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 9.0f, 1.0f, 0.0f, 1.0f,
             0.05f, 0.05f, 0.0f, 0.0f, io::PmxPhysicsMode::Dynamic);
    add_body("巨質量", "huge_mass", 7, io::PmxShape::Sphere, 0.15f, 0.0f, 0.0f, 11.0f, 1.0f, 0.0f, 1e30f,
             0.05f, 0.05f, 0.2f, 0.5f, io::PmxPhysicsMode::Dynamic);

    f.notes.push_back(
        "为什么存在（一句话）：我们的读侧必须处理**退化碰撞体**与**持续穿透**这两档 —— 零厚度盒"
        "（某轴半宽恰好 0）按构造必然长期重叠、「穿透不持续」这条判据对它们不适用，所以要**单独点名**"
        "而不是当成无害、也不许为它放宽阈值；同时必须能在**库内的字节**上判「越界阻尼被夹取、逐根点名、"
        "合法高档不误报」。（历史触发点；见证已按政策移除，数字不可再生、不再作为判据。）");
    f.notes.push_back(
        "零厚度盒 + 持续穿透对（点名）：薄板 的 z 半宽恰好 0（退化），貫通球 的球心在板面上方 0.05、"
        "沿 z 偏 0.06 ⇒ 几何穿透深度 0.09 > 默认容差 0.05；两者都是静态（模式 0）⇒ **每一帧**都互相"
        "穿透。判据必须点名这一对，并把「非退化口径」与「全口径」的最长持续穿透分开看。");
    f.notes.push_back(
        "夹取（逐根点名）：角減衰 的角阻尼 = 2.0、線減衰 的线阻尼 = 1.5 —— 都越过 [0,1]，Bullet "
        "夹到 1.0（btRigidBody.cpp:149-153），报告里 file != effective；线阻尼夹到 1.0 的直接物理后果是"
        "**每步线速度清零**（悬在空中不掉）。合法高（线 0.9999 / 角 0.99）是**反向对照**：在 [0,1] 里，"
        "**不许**被报成夹取。");
    f.notes.push_back(
        "合法但极端的值 ：摩擦零（摩擦 0 / 弹性 0）与 巨質量（质量 1e30）原样透传并在报告里点名；"
        "引擎对**合法**取值不夹取。");
    f.notes.push_back(
        "服务票：05（物理：夹取/极端值/退化形状的行为后果）/ 08（H1：退化形状与最长持续穿透对必须被点名）。");

    // 为什么要有动作：H1 从**产物**（bake 出来的 VMD）重算；纯平移让整机刚性移动，而上面那一对静态
    // 刚体的**相对**位置一点不变 ⇒ 退化对的持续穿透不受动作影响。同时它让「相对根骨」的口径有意义。
    const std::string holder = original_bone_name(m, "motion_holder");
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = m.model_name;
    io::VmdBoneKey k0 = bone_key(holder, 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c) k0.curve[c] = curve(20, 20, 107, 107);
    io::VmdBoneKey k1 = bone_key(holder, 30, 0.0f, -0.5f, 0.0f);
    for (int c = 0; c < 4; ++c) k1.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(k0);
    vmd.bone_keys.push_back(k1);
    io::VmdIkKey ik0;
    ik0.frame = 0;
    ik0.visible = true;
    io::VmdIkEnable enable0;
    enable0.bone_name = holder;
    enable0.enabled = false;
    ik0.ik_enables.push_back(enable0);
    vmd.ik_keys.push_back(ik0);
    io::VmdIkKey ik1 = ik0;
    ik1.frame = 30;
    ik1.ik_enables[0].enabled = true;
    vmd.ik_keys.push_back(ik1);
    f.vmd = vmd;
    return f;
}


// motion_source）⇒「两根键、块不同、旋转幅度大」这种动作只能在这里造。
// （它只判「我们按我们的规则算」）⇒ 本份的判据**只判结构**（键数 / 帧 / 骨名 / 两个块互不相同 /
//     驱动的腿骨旋转，采到的就不是「曲线的形状」而是「IK 求解的结果」，判据要看的东西会被冲掉。
//     旋转根骨则整模型的**世界矩阵**都随曲线走，观测量既干净又大。
//   * 帧 **0** 与 **30**；帧 30 上绕 +Y 转 **90°**（两种归属在帧 15 上差几十度，一眼可分），
Fixture make_two_key_attribution() {
    Fixture f;
    f.id = "two-key-attribution";
    f.has_pmx = false;
    f.serves = "18,55";
    f.purpose =
        "两根键的**曲线归属**采集材料：同一根骨（全ての親）在帧 0 与帧 30 上各一根键，帧 30 绕 +Y 转 90°"
        "（另加 2 单位纯 +Y 平移），两根键的 64 字节插值块**在四条通道上都不同**（一强「先慢后跳」、"
        "一强「先跳后慢」）⇒ 真 MMD 的逐帧产物能回答「区间由哪一根键的块管辖」；本份**只判结构**，"
        "归属等采集回来再判";
    f.measures = VmdSegment::kNone;
    f.vmd_kind = VmdKind::kModelMotion;
    f.notes.push_back(
        "存在的理由（一句话）：我们的读侧必须能判定「两个键之间的区间由**哪一根键**的 64 字节插值块"
        "管辖」—— 这条语义只能由真 MMD 的逐帧产物当锚点（自造动作 + 我们自己的解析解对两种归属都能"
        "变绿，见本份的判据只判结构）。本份就是那次采集的输入。");
    f.notes.push_back(
        "载体与骨 ：模型 = 単脚样机的 PMX（骨 0 = 全ての親，父骨 = -1，**不在任何 IK 链里**）。"
        "为什么不选腿上的骨：那份模型的腿链由 左足ＩＫ 驱动，IK 默认开 ⇒ MMD 会用 IK 的结果覆盖被驱动的"
        "腿骨旋转，采到的会是「IK 求解的结果」而不是「曲线的形状」。绕根骨旋转则整模型的世界矩阵都随"
        "曲线走。");
    f.notes.push_back(
        "关键帧与曲线 ：帧 0（单位姿态）与帧 30（绕 +Y 90°、平移到 (0, 2, 0)）；两根键的块在四条"
        "通道上都不同 —— 帧 0 的块是强「先慢后跳」（四个通道都是 x1=110, y1=10, x2=120, y2=120），"
        "帧 30 的块是强「先跳后慢」（四个通道都是 x1=10, y1=110, x2=20, y2=120）。两种归属在帧 15 上的"
        "差是几十度（旋转）/ 一个多单位（平移），所以一次采集就能分辨。");
    f.notes.push_back(
        "段 ：**只有骨键** —— 形态段 / IK 段 / 相机段 / 光照段全空（0 键）。所以采集时不必确认任何"
        " IK 开关；也不会有「非空相机段让它后面的段读不到」那一档。");
    f.notes.push_back(
        "判据在哪 ：本份的**结构事实**（键数 = 2 / 骨名 / 帧 0 与 30 / 两个块互不相同 / 三个可选段"
        "全空）由 tests/test_55_fixture_shape.py 从**字节**独立钉住，并带一条「把两个块改成相同 ⇒ 必须红」"
        "的反证。归属本身**不判**（等人工采集）。");
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = "左脚ＩＫ";   // = 复用那份模型的名字（VMD 的模型名字段只是说明性的）
    const io::VmdBezier slow_start[4] = {curve(110, 10, 120, 120), curve(110, 10, 120, 120),
                                         curve(110, 10, 120, 120), curve(110, 10, 120, 120)};
    const io::VmdBezier hard_start[4] = {curve(10, 110, 20, 120), curve(10, 110, 20, 120),
                                         curve(10, 110, 20, 120), curve(10, 110, 20, 120)};
    const std::string bone = "全ての親";
    io::VmdBoneKey k0 = bone_key(bone, 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c) k0.curve[c] = slow_start[c];
    io::VmdBoneKey k1 = bone_key(bone, 30, 0.0f, 2.0f, 0.0f);
    k1.rotation[1] = 0.70710678f;
    k1.rotation[3] = 0.70710678f;
    for (int c = 0; c < 4; ++c) k1.curve[c] = hard_start[c];
    vmd.bone_keys.push_back(k0);
    vmd.bone_keys.push_back(k1);
    f.vmd = vmd;
    return f;
}

//     true_max_key_frame 与 src/eval/motion_edit.cpp 的 stale_max_frame_warning）：末帧上的键被删掉
//     还有键，范围就被它们钉住，「收缩」根本无法被判定；
//   * 收缩之后新末帧落在**哪一类**键上也要能被判定（形态段必须计入活范围）：所以本份的形态键（615）
//   * 定长名字段**不是合法 CP932** 的记录：我们的读侧必须把那 15 个字节**原样带走**（解码成 UTF-8
Fixture make_shrinkable_tail() {
    Fixture f;
    f.id = "shrinkable-tail";
    f.has_pmx = false;
    f.serves = "17,20,33,36";
    f.purpose =
        "「活范围可收缩」样机：骨键铺到 620（记录按帧号铺平交错、一部分是非规范块）、IK 的关关键落在 "
        "**610**（不是末帧）、一条形态键在 **615**；末帧 620 上**只有两条骨键** ⇒ 删掉它们之后活范围真的"
        "从 620 掉到 615。另有两条名字段不是合法 CP932 的记录（原名字段必须原样带走）。";
    f.measures = VmdSegment::kNone;
    f.vmd_kind = VmdKind::kModelMotion;
    f.notes.push_back(
        "为什么存在（一句话）：我们的**活范围**（会话的时间轴末帧 / Motion::max_frame）是**派生量** —— "
        "从骨 / 形态 / IK / 相机四类键的最大帧算出来。所以「末帧上的键被删掉之后范围会变小」这件事，"
        "只有在**末帧上只剩骨键**时才判得出来：IK 段或形态段只要在末帧上还有键，范围就被它们钉住。"
        "本份把「可收缩」这件事摆在库里，并把它当判据钉住（见 tests/test_55_fixture_shape.py）。");
    f.notes.push_back(
        "IK 的关关键为什么在 610 ：IK 段的三条开关键放在 0（关）/ 300（开）/ 610（关）。"
        "**不放在末帧**是有意的：末帧 620 上只有骨键。链节骨（左ひざ / 左足首）自己的键只落在帧 0 上 —— "
        "IK 是**开**的那段区间里往链节骨写键会被算子点名拒绝（票 37），所以本份不给它们那一段区间里的键。");
    f.notes.push_back(
        "形态键为什么在 615 ：删掉末帧那两条骨键之后，剩下的骨键最高只到 600 ⇒ 活范围的新值"
        "**只能**由形态段（615）给出。这条把「活范围要算进形态段」变成一个可判定的数。");
    f.notes.push_back(
        "名字段不是合法 CP932 的记录 ：有两条记录的 15 字节名字段不是合法的 CP932 序列（读侧必须把"
        "原字节**原样带走**：解码成 UTF-8 再编码回去不是同一批字节）。它们落在帧 605 / 608 上，"
        "不在任何一条判据会点到的帧上。");
    f.notes.push_back(
        "服务票：17（撤销末帧的键 ⇒ 范围长回去）/ 20（工程文件里的编辑后动作 + 记录 vs 活值）/ "
        "33（范围重算 + 形态段必须计入）/ 36（活帧域收缩）。");
    const auto zero_then = [](std::vector<std::uint32_t> frames) {
        std::vector<std::uint32_t> out;
        out.push_back(0);
        out.insert(out.end(), frames.begin(), frames.end());
        return out;
    };
    const auto zero_then_end = [](std::vector<std::uint32_t> frames) {
        std::vector<std::uint32_t> out;
        out.push_back(0);
        out.insert(out.end(), frames.begin(), frames.end());
        out.push_back(620);              // 末帧上**也有键**（本份只有两条骨轨走到这里）
        return out;
    };
    const std::vector<ContentBoneSchedule> schedule = {
        {"左足ＩＫ", zero_then({300})},
        {"センター", zero_then_end(frames_step(480, 540, 2))},   // 局部稠密（逐 2 帧）
        {"上半身", zero_then(frames_step(20, 600, 20))},
        {"頭", zero_then_end({})},                               // 稀疏：只有两个端点，**其中一个就是末帧**
        {"左腕", zero_then(frames_step(50, 550, 50))},
        {"左ひじ", zero_then(frames_step(40, 600, 40))},
        {"左手首", zero_then({100, 250, 380, 500})},
        {"全ての親", zero_then({310})},
        {"左つま先", zero_then({310})},
        {"首", zero_then({310})},
        {"左ひざ", {0}},
        {"左足首", {0}},
    };
    const std::uint32_t kBadNameFrames[] = {605, 608};
    struct Pending {
        std::size_t bone_slot = 0;
        std::uint32_t frame = 0;
        unsigned salt = 0;
    };
    std::vector<Pending> pending;
    unsigned salt = 0;
    for (std::size_t slot = 0; slot < schedule.size(); ++slot) {
        for (std::uint32_t frame : schedule[slot].frames) {
            Pending item;
            item.bone_slot = slot;
            item.frame = frame;
            item.salt = salt++;
            pending.push_back(item);
        }
    }
    for (std::uint32_t frame : kBadNameFrames) {
        Pending item;
        item.bone_slot = schedule.size();    // = 「不是排程里的那 12 条轨」
        item.frame = frame;
        item.salt = salt++;
        pending.push_back(item);
    }
    std::stable_sort(pending.begin(), pending.end(), [](const Pending& a, const Pending& b) {
        if (a.frame != b.frame) return a.frame < b.frame;
        return a.bone_slot < b.bone_slot;
    });
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = "内容豊富";   // = 复用那份 PMX 的模型名（VMD 的模型名字段只是说明性的）
    for (const Pending& item : pending) {
        io::VmdBezier curves[4];
        for (int c = 0; c < 4; ++c) curves[c] = content_curves(item.salt, c);
        const float x = static_cast<float>(item.salt % 17) * 0.01f;
        const float y = static_cast<float>((item.salt * 3u) % 11) * 0.02f;
        const float z = static_cast<float>((item.salt * 5u) % 7) * 0.03f;
        const bool non_canonical = item.frame != 0;
        const std::string name = item.bone_slot < schedule.size() ? schedule[item.bone_slot].name : std::string();
        io::VmdBoneKey key = content_key(name, item.frame, x, y, z, curves, item.salt, non_canonical);
        if (item.bone_slot == schedule.size()) {
            static const std::uint8_t kBadName[io::kVmdNameFieldSize] = {0xeb, 0xff, 0, 0, 0, 0, 0, 0,
                                                                         0,    0,    0, 0, 0, 0, 0};
            key.raw_name_field.assign(kBadName, kBadName + io::kVmdNameFieldSize);
        }
        vmd.bone_keys.push_back(key);
    }
    // IK 开关键：帧 0 关 / 帧 300 开 / 帧 **610** 关（**不是**末帧 —— 末帧上只剩骨键，范围才收得小）。
    io::VmdIkKey ik0;
    ik0.frame = 0;
    ik0.visible = true;
    io::VmdIkEnable enable0;
    enable0.bone_name = "左足ＩＫ";
    enable0.enabled = false;
    ik0.ik_enables.push_back(enable0);
    vmd.ik_keys.push_back(ik0);
    io::VmdIkKey ik1 = ik0;
    ik1.frame = 300;
    ik1.ik_enables[0].enabled = true;
    vmd.ik_keys.push_back(ik1);
    io::VmdIkKey ik2 = ik0;
    ik2.frame = 610;
    vmd.ik_keys.push_back(ik2);
    io::VmdMorphKey morph;
    morph.morph_name = kFixtureMorphName;   // = 复用那份 PMX 的形态名
    morph.frame = 615;
    morph.weight = 1.0f;
    vmd.morph_keys.push_back(morph);
    f.vmd = vmd;
    return f;
}
}  // namespace fixtures
}  // namespace mmdm
