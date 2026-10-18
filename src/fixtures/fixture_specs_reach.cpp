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

//   近可及 IK 的逐帧稠密目标扫描：把 IK 骨的目标沿一个固定方向按排程推远
//   d/L(f) = 0.60 + 0.005·min(f, 60) + 0.001·max(f-60, 0)（f = 0..，逐帧一条键 ⇒ 插值不参与）。
//   几份之间（以及逐帧之间）唯一被扫的变量是 d/L 或方向，键密度与留空全都相同；都不带相机段、
//   不带 IK 段 —— 要判的是**模型自带 IK 的解算结果**，不是「MMD 理不理 IK 开关轨」。

namespace {

const double kReachTiltDegrees = 30.0;

double reach_d_over_l(std::uint32_t frame) {
    const double coarse = 0.005 * double(frame < 60 ? frame : 60);
    const double fine = frame > 60 ? 0.001 * double(frame - 60) : 0.0;
    return 0.60 + coarse + fine;
}

void reach_direction(double out[3]) {
    const double tilt = kReachTiltDegrees * 3.14159265358979323846 / 180.0;
    out[0] = 0.0;
    out[1] = -std::cos(tilt);
    out[2] = std::sin(tilt);
}

struct LegChainGeometry {
    double hip[3] = {0.0, 0.0, 0.0};   // 链根：IK 的 links 里最靠上的那根骨（= d 的起点）
    double ik[3] = {0.0, 0.0, 0.0};    // 自带 IK 的目标骨（IK 骨）自己的静置原点
    double l1 = 0.0;                   // |链根 → 膝|
    double l2 = 0.0;                   // |膝 → 足首|
};

double reach_distance3(const float a[3], const float b[3]) {
    const double dx = double(a[0]) - double(b[0]);
    const double dy = double(a[1]) - double(b[1]);
    const double dz = double(a[2]) - double(b[2]);
    return std::sqrt(dx * dx + dy * dy + dz * dz);
}

// d/L 判据当场红：这是我们选的失败模式，**不静默**）。
const io::PmxBone* find_bone_by_name_en(const io::PmxFile& model, const char* name_en) {
    for (const io::PmxBone& bone : model.bones)
        if (bone.name_en == name_en) return &bone;
    return nullptr;
}

void copy_origin(const io::PmxBone* bone, double out[3]) {
    if (bone == nullptr) return;   // 保持 0；由 tests/test_43 的判据抓（见上）
    out[0] = double(bone->position[0]);
    out[1] = double(bone->position[1]);
    out[2] = double(bone->position[2]);
}

// 从 PMX 自己的骨原点读几何（**不另抄一份常量**：样机怎么摆，扫描就跟着怎么摆）。
LegChainGeometry read_leg_chain(const io::PmxFile& model, const char* hip_en, const char* knee_en,
                                const char* ankle_en, const char* ik_en) {
    LegChainGeometry chain;
    const io::PmxBone* hip = find_bone_by_name_en(model, hip_en);
    const io::PmxBone* knee = find_bone_by_name_en(model, knee_en);
    const io::PmxBone* ankle = find_bone_by_name_en(model, ankle_en);
    const io::PmxBone* ik = find_bone_by_name_en(model, ik_en);
    copy_origin(hip, chain.hip);
    copy_origin(ik, chain.ik);
    if (hip != nullptr && knee != nullptr) chain.l1 = reach_distance3(hip->position, knee->position);
    if (knee != nullptr && ankle != nullptr) chain.l2 = reach_distance3(knee->position, ankle->position);
    return chain;
}

// `目标 − IK 骨静置原点`。旋转全程单位四元数（我们扫的是**位置**，不是姿态）。
io::VmdFile make_reach_sweep_motion(const std::string& model_name, const std::string& ik_bone,
                                    const LegChainGeometry& chain, std::uint32_t last_frame) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    double u[3];
    reach_direction(u);
    const double length = chain.l1 + chain.l2;
    for (std::uint32_t frame = 0; frame <= last_frame; ++frame) {
        const double d = reach_d_over_l(frame) * length;
        const double target[3] = {chain.hip[0] + d * u[0], chain.hip[1] + d * u[1],
                                  chain.hip[2] + d * u[2]};
        io::VmdBoneKey key = bone_key(ik_bone, frame, float(target[0] - chain.ik[0]),
                                      float(target[1] - chain.ik[1]),
                                      float(target[2] - chain.ik[2]));
        for (int c = 0; c < 4; ++c) key.curve[c] = curve(20, 20, 107, 107);
        vmd.bone_keys.push_back(key);
    }
    return vmd;
}

}  // namespace

Fixture make_single_leg_ik_near_reach() {
    const Fixture base = make_single_leg_ik();
    Fixture f;
    f.id = "single-leg-ik-near-reach";
    f.has_pmx = false;
    f.serves = "43";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    const LegChainGeometry chain = read_leg_chain(base.pmx, "hip", "knee", "ankle", "leg_ik");
    f.vmd = make_reach_sweep_motion(base.pmx.model_name, original_bone_name(base.pmx, "leg_ik"), chain, 120);
    return f;
}

//   第三方模型 Tda式ミク 的腿链静置原点**冻在这里**：生成器不许去读本机文件（同一输入 → 逐位相同
//   的字节，换机器也一样）。那份模型**不进仓库**（TDA 的 Prohibitions #1：不得再分发未处理的原始
//   模型），这里引用的只是数值事实（骨长），动作本身是我们的字节、可以入库。
LegChainGeometry miku_leg_chain() {
    const double kHip[3] = {0.896440029, 11.3646402, -0.337760061};
    const double kKnee[3] = {0.972199976, 6.34978008, -0.0174900591};
    const double kAnkle[3] = {1.01300001, 0.795060158, 0.680529952};
    const double kIk[3] = {1.01300001, 0.795060039, 0.680530012};
    LegChainGeometry chain;
    for (int i = 0; i < 3; ++i) {
        chain.hip[i] = kHip[i];
        chain.ik[i] = kIk[i];
    }
    const auto distance = [](const double a[3], const double b[3]) {
        const double dx = a[0] - b[0], dy = a[1] - b[1], dz = a[2] - b[2];
        return std::sqrt(dx * dx + dy * dy + dz * dz);
    };
    chain.l1 = distance(kHip, kKnee);
    chain.l2 = distance(kKnee, kAnkle);
    return chain;
}

Fixture make_miku_leg_ik_near_reach() {
    Fixture f;
    f.id = "miku-leg-ik-near-reach";
    f.has_pmx = false;
    f.serves = "43";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    const LegChainGeometry chain = miku_leg_chain();
    f.vmd = make_reach_sweep_motion("Tda式ミク", "左足ＩＫ", chain, 120);
    return f;
}

//   每份的末段都有 111..120 那 10 帧的**保持窗口**（10 条键的目标逐位相同）：它同时是「停点稳不稳」
//   与「解算器有没有逐帧状态」的判据，采到的因此是停点的稳定性，而不是一帧的偶然值。

namespace {

// （那条腿静止时正好沿 -Y：链根与 IK 骨都在 (0.5, 0.75, 0)）；在 miku 上腿轴自己离 -Y 有 **3.755°**
void theta_reach_direction(double tilt_degrees, double out[3]) {
    const double tilt = tilt_degrees * 3.14159265358979323846 / 180.0;
    out[0] = 0.0;
    out[1] = -std::cos(tilt);
    out[2] = std::sin(tilt);
}

double theta_reach_d_over_l(std::uint32_t frame) {
    if (frame > 110) return 0.96;
    const double coarse = 0.005 * double(frame < 60 ? frame : 60);
    const double fine = frame > 60 ? 0.001 * double(frame - 60) : 0.0;
    return 0.60 + coarse + fine;
}

io::VmdFile make_theta_reach_sweep_motion(const std::string& model_name, const std::string& ik_bone,
                                          const LegChainGeometry& chain, double tilt_degrees,
                                          std::uint32_t last_frame) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    double u[3];
    theta_reach_direction(tilt_degrees, u);
    const double length = chain.l1 + chain.l2;
    for (std::uint32_t frame = 0; frame <= last_frame; ++frame) {
        const double d = theta_reach_d_over_l(frame) * length;
        const double target[3] = {chain.hip[0] + d * u[0], chain.hip[1] + d * u[1],
                                  chain.hip[2] + d * u[2]};
        io::VmdBoneKey key = bone_key(ik_bone, frame, float(target[0] - chain.ik[0]),
                                      float(target[1] - chain.ik[1]),
                                      float(target[2] - chain.ik[2]));
        for (int c = 0; c < 4; ++c) key.curve[c] = curve(20, 20, 107, 107);
        vmd.bone_keys.push_back(key);
    }
    return vmd;
}

const double kTiltZeroDegrees = 0.0;    // u = (0, -1, 0)：正下方（miku 上 theta = 3.75°）
// 名字按**倾角**取、不按 theta：theta 是**测出来的**（A 的腿轴正好是 -Y ⇒ 两者相等；miku 差 3.755°）。
const double kTiltTenDegrees = 10.0;    // u = (0, -cos10°, +sin10°)（miku 上 theta = 6.40°）

}  // namespace

//   入库资产上 theta=0 是**精确退化轴**：膝 bend = 0.000000000°（loop 40 与 200 的产物逐字节相同），
//   而 PMX 的 左ひざ X 限位 [-180°, -0.5°] 要求 bend >= 0.5° ⇒ 那一格是自洽违规，没有资格当判据
//   （所以这份资产只用 theta = 10°）。
Fixture make_single_leg_ik_near_reach_theta10() {
    const Fixture base = make_single_leg_ik();
    Fixture f;
    f.id = "single-leg-ik-near-reach-theta10";
    f.has_pmx = false;
    f.serves = "43b";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    const LegChainGeometry chain = read_leg_chain(base.pmx, "hip", "knee", "ankle", "leg_ik");
    f.vmd = make_theta_reach_sweep_motion(base.pmx.model_name, original_bone_name(base.pmx, "leg_ik"),
                                          chain, kTiltTenDegrees, 120);
    return f;
}

Fixture make_miku_leg_ik_near_reach_theta3p75() {
    Fixture f;
    f.id = "miku-leg-ik-near-reach-theta3p75";
    f.has_pmx = false;
    f.serves = "43b";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    const LegChainGeometry chain = miku_leg_chain();
    f.vmd = make_theta_reach_sweep_motion("Tda式ミク", "左足ＩＫ", chain, kTiltZeroDegrees, 120);
    return f;
}

Fixture make_miku_leg_ik_near_reach_theta6p40() {
    Fixture f;
    f.id = "miku-leg-ik-near-reach-theta6p40";
    f.has_pmx = false;
    f.serves = "43b";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    const LegChainGeometry chain = miku_leg_chain();
    f.vmd = make_theta_reach_sweep_motion("Tda式ミク", "左足ＩＫ", chain, kTiltTenDegrees, 120);
    return f;
}
}  // namespace fixtures
}  // namespace mmdm
