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

//     [0.95,0.99)（miku 帧 100 的 d/L = 0.960 在这一带）我们 21/21 帧 >0.05、真 MMD 6/21。
//   d/L(f) = 0.60 + 0.005·min(f, 60) + 0.001·max(f-60, 0)      （f = 0..120，共 121 帧）
//   ⇒ **两份之间（以及逐帧之间）唯一被扫的变量就是 d/L**：方向、键密度、留空全都相同。
//     结论从「照解 IK」翻成「遵守 IK-off」）⇒ 相机段会污染**任何**后续判断。
//   * **不带 IK 段**（0 键）：本份要判的是**模型自带 IK 的解算结果**，不是「MMD 理不理 IK 开关轨」。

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
    f.purpose =
        "近可及 IK 的**逐帧稠密目标扫描**（票 43 的 A）：在 single-leg-ik.pmx 上把自带 IK"
        "（左足ＩＫ → 左足首、链根 左足）的目标沿固定方向从 d/L=0.60 推到 0.96，把"
        "「近可及 ⇒ 我们的解算器步长够不够」采成分布；帧 0..120 每帧一条键（插值不参与）";
    f.notes.push_back(
        "判什么（票 43 的 A，仓库内资产、便宜的那条）：把 左足ＩＫ 的目标逐帧推远，d/L 从 0.60"
        "（第 0 帧 = 既有真值已经背过书的内部）走到 0.96（第 120 帧 = 票 42 里 miku 帧 100 所在的那"
        "一带）。判据在采集到手之后：从 MMD 自己的矩阵算 |左足首 − 左足ＩＫ| 与膝内角，与我们在"
        "**同一份动作**上的逐帧结果按 d/L 分箱比；比之前先按控制组对齐输入（目标骨 左足ＩＫ 与"
        "链根 左足 的世界位置）。");
    f.notes.push_back(
        "排程：d/L(f) = 0.60 + 0.005·min(f,60) + 0.001·max(f-60,0)（f = 0..120）—— 0..60 帧粗扫"
        "（0.005/帧，0.60→0.90，两边已经一致的内部）、61..120 帧细扫（0.001/帧，0.90→0.96，"
        "票 42 量到的争议带）。逐帧稠密键 ⇒ 插值完全不参与；目标方向 u = 模型空间里从 -Y 向 +Z "
        "倾 30°，x 分量恒为 0 ⇒ 目标与链根同处 YZ 平面（膝的单轴限位就是绕 X）。");
    f.notes.push_back(
        "**不带相机段**（cams=0）：模型动作里带相机帧违反 MMD 的用法约定，而且实测「非空相机段会"
        "让 MMD 读不到它后面的段」（plan §21.4）⇒ 相机段会污染后续判断。**不带 IK 段**（ik=0）："
        "本份判的是**模型自带 IK 的解算结果**，写 IK 段等于把票 16 那个未决问题（MMD 理不理 IK 开关"
        "轨）混进来；真实 MMD 的模型动作里也**不带 IK 记录**。⇒ 采集前**必须人工在表示枠里确认 "
        "左足ＩＫ 是开的**（动作里没有 IK 记录 ⇒ 决定权在模型自己的 IK 状态）。");
    f.notes.push_back(
        "只背书**机制**：它回答「近可及带里我们的步长够不够」，**不能**外推到 miku 的那一帧"
        "（那是 B 那份动作 + 那份模型要说的事，见 miku-leg-ik-near-reach.vmd）。");
    f.notes.push_back(
        "共用 single-leg-ik.pmx（has_pmx=false ⇒ 本仓库里没有同名 PMX）。L1 / L2 / 链根与 IK 骨"
        "原点**从那份 PMX 的骨原点读出来**（不另抄常量）：L1 = |左足→左ひざ| = 0.33、"
        "L2 = |左ひざ→左足首| = 0.34、L = 0.67，且 左足 与 左足ＩＫ 的静置原点重合（(0.5,0.75,0)）。");
    const LegChainGeometry chain = read_leg_chain(base.pmx, "hip", "knee", "ankle", "leg_ik");
    f.vmd = make_reach_sweep_motion(base.pmx.model_name, original_bone_name(base.pmx, "leg_ik"), chain, 120);
    return f;
}

// 那份模型的几何常量是**冻住的**（见下）：生成器**不许**去读本机文件（同一输入 → 同一位，换机器
//   sha256 = 01ba8a3ce968fa14e9f9fa7958ca59264edf62bfc8d273e44166e44cdb685a47
// 那份模型**不进仓库**（法律原因，不是懒得放）：TDA 的条款 Prohibitions #1「不得再分发未处理的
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
    f.purpose =
        "近可及 IK 的**逐帧稠密目标扫描**（票 43 的 B）：为 .dsh/tda/miku.pmx（不入库、自行获取）"
        "准备的同一条排程（d/L 0.60→0.96、帧 0..120 每帧一条键），用来判票 42 那一帧"
        "（miku 帧 100，d/L=0.960）所在的带";
    f.notes.push_back(
        "判什么（票 43 的 B，要真值、需人操作）：在与票 42 的 miku 帧 100 **同一条 d/L 带**上采一份"
        " miku 的真值，量「近可及 ⇒ 我们的解算器步长够不够」（票 42 在**别的**资产上量到我们 21/21 "
        "帧差 >0.05、真 MMD 6/21，且真 MMD 自己也会停短）。判据：从 MMD 自己的矩阵算 "
        "|左足首 − 左足ＩＫ| 与膝内角，与我们在**同一份动作**上的逐帧结果按 d/L 分箱比；"
        "比之前先按控制组对齐输入。");
    f.notes.push_back(
        "这份动作**只对 .dsh/tda/miku.pmx 有意义**：排程与 A 那份逐帧一致，但几何（链根 / IK 骨"
        "静置原点 / L1 / L2）取自那份模型自己的骨原点 ⇒ 偏移量按它的尺度放大。常量是**冻住的**"
        "（生成器不读本机文件）：左足 (0.896440029, 11.3646402, -0.337760061)、"
        "左ひざ (0.972199976, 6.34978008, -0.0174900591)、"
        "左足首 (1.01300001, 0.795060158, 0.680529952)、左足ＩＫ (1.01300001, 0.795060039, "
        "0.680530012) ⇒ L1 = 5.025647666、L2 = 5.598554277、L = 10.624201943（票 42 从世界矩阵量到"
        " 5.025647822 / 5.598554333 / 10.624202155 —— 差 2e-7：float32 的世界矩阵 vs 静置原点，"
        "同一位量级）。");
    f.notes.push_back(
        "目标 = 链根 + d·u（u = 模型空间里从 -Y 向 +Z 倾 30°）；"
        "d/L(f) = 0.60 + 0.005·min(f,60) + 0.001·max(f-60,0)，f = 0..120。第 120 帧 "
        "末帧的 d/L 与票 42 那一帧同带（历史触发点；见证已按政策移除，数字不可再生、不再作为判据）"
        "——而且**不是**同一帧、方向也不同：本份的方向是我们自己选的）。");
    f.notes.push_back(
        "**不带相机段**（0 键）、**不带 IK 段**（0 键）：理由与 A 那份逐字相同（相机段会让 MMD "
        "读不到它后面的段；写 IK 段等于把票 16 的未决问题混进来）。⇒ 采集前**必须在 MMD 表示枠里"
        "确认相关 IK 全开**（左足ＩＫ / 左つま先ＩＫ）并写进 notes —— 动作里没有 IK 记录，决定权在"
        "模型自己的 IK 状态。");
    f.notes.push_back(
        "那份模型**不进仓库**（作者许可条項 #1：不得再分发未处理的原始模型；见 "
        "tests/ground_truth.py 的「必需但不可提交的资产」一节）；本份动作是我们的字节、可以入库，"
        "引用的只是数值事实（骨长）。");
    const LegChainGeometry chain = miku_leg_chain();
    f.vmd = make_reach_sweep_motion("Tda式ミク", "左足ＩＫ", chain, 120);
    return f;
}

//      而入库资产 A 上 theta=0 是**精确退化轴**（膝 bend = 0.000000000°、loop 40 与 200 逐字节
//      相同、且落在资产自己的限位盒外）⇒ A 的 theta=0 **没有资格**当判据（A 只用在 theta=10°）。
//     让采集给出的是**停点的稳定性**，而不是一帧的偶然值。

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

// loop 40 与 200 的产物**逐字节相同**），而且那份输出的膝 bend = 0.00° **落在资产自己的限位盒外**
// （PMX 的 左ひざ X 限位 [-180°, -0.5°] 要求 bend >= 0.5°）⇒ 自洽违规，那一格**没有资格**当判据。
Fixture make_single_leg_ik_near_reach_theta10() {
    const Fixture base = make_single_leg_ik();
    Fixture f;
    f.id = "single-leg-ik-near-reach-theta10";
    f.has_pmx = false;
    f.serves = "43b";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    f.purpose =
        "theta 悬崖的**入库资产对照点**（票 43b 的 A-theta10；名字里的 10 = 实测 10.00°）：在 single-leg-ik.pmx 上把自带 IK"
        "（左足ＩＫ -> 左足首、链根 左足）的目标沿**离腿轴 10°** 的方向从 d/L=0.60 推到 0.96，"
        "并在末段**保持同一个 d/L**（一段窗口）；用来在不需要那份第三方模型的资产上取同形状的对照";
    f.notes.push_back(
        "判什么：票 43b 量到 dispute 的变量不是 d/L 而是 theta（目标方向与腿自身静置轴线的夹角）。"
        "上面那份 single-leg-ik-near-reach.vmd 的 theta = 30°（真 MMD 与我们**都够到**）；"
        "本份把它搬到 10°（悬崖边上）。判据：从 MMD 自己的矩阵算 d/L（1e-5 内应等于排程）与 "
        "|左足首 − 左足ＩＫ|、膝 bend，与我们**同一份动作**上的逐帧结果按 d/L 分带比；"
        "比之前先按控制组对齐输入（目标骨 左足ＩＫ 与链根 左足 的世界位置）。");
    f.notes.push_back(
        "排程：d/L(f) = 0.60 + 0.005·min(f,60) + 0.001·max(f-60,0)（f = 0..110）、"
        "f = 111..120 **保持 0.960**。帧 0..110 与既有两份**逐帧同值**（单变量对照：只有方向不同）；"
        "111..120 是 10 帧的**窗口**（10 条键的目标**逐位相同**）—— 它同时是「停点稳不稳定」与"
        "「解算器有没有逐帧状态」的判据。");
    f.notes.push_back(
        "方向 u = 模型空间里从 -Y 向 +Z 倾 **10°**（x 分量恒为 0）⇒ 目标与链根同处 YZ 平面。"
        "本资产的静置腿轴**正好**是 -Y ⇒ 本份的 theta = 10°。");
    f.notes.push_back(
        "**不带相机段**（0 键）、**不带 IK 段**（0 键）：理由与既有两份逐字相同（相机段会让 MMD "
        "读不到它后面的段；写 IK 段等于把票 16 的未决问题混进来）。⇒ 采集前**必须在 MMD 表示枠里"
        "确认 左足ＩＫ 是开的**（动作里没有 IK 记录）。");
    f.notes.push_back(
        "共用 single-leg-ik.pmx（has_pmx=false）；L1 / L2 / 链根与 IK 骨原点**从那份 PMX 的骨原点"
        "读出来**：L1 = 0.33、L2 = 0.34、L = 0.67，且 左足 与 左足ＩＫ 的静置原点重合 (0.5, 0.75, 0)。");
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
    f.purpose =
        "票 42 帧 100 的**签名复现输入**（票 43b 的 B-theta3.75）：在 .dsh/tda/miku.pmx（不入库、"
        "自行获取）上把 左足ＩＫ 的目标沿**正下方**从 d/L=0.60 推到 0.96，并在 111..120 帧保持 0.960"
        "（10 帧窗口）；用来采「真 MMD 在这一格够不够到」——那是判 ①（原生）还是 ②（我们的缺陷）的唯一缺口";
    f.notes.push_back(
        "判什么（这一份是判 ① vs ② 的那一份）：票 43b 量到 dispute 的变量**不是 d/L** 而是 "
        "theta（目标方向与腿自身轴线的夹角）。上一轮那份 miku-leg-ik-near-reach.vmd 的 theta = 30°，"
        "在那个方向上真 MMD 与我们**都够到**（d/L 带 [0.95,1.0)：MMD 0.011、我们 0.013）；"
        "本份把方向搬到正下方 —— 我们自己的 dump 在这里是 res 0.32766 / 膝 bend 15.54°，"
        "**正好是票 42 帧 100 的签名**（0.32900 / 15.42°，那一帧的 theta = 9.3°）。");
    f.notes.push_back(
        "排程：d/L(f) = 0.60 + 0.005·min(f,60) + 0.001·max(f-60,0)（f = 0..110）、"
        "f = 111..120 **保持 0.960**。帧 0..110 与既有两份**逐帧同值**（单变量对照）；"
        "111..120 是 10 帧窗口（10 条键的目标**逐位相同**）—— 它同时是「停点稳不稳定」与"
        "「解算器有没有逐帧状态」的判据：若 MMD 的逐帧结果在这 10 帧里漂移，那就是状态性证据。");
    f.notes.push_back(
        "方向 u = (0, -1, 0)（正下方）。miku 的静置腿轴离 -Y 有 **3.755°**（左足 -> 左ひざ）"
        "⇒ 本份的 theta = **3.75°**（**不是**精确共线：我们的膝 bend 15.54° **在**资产限位盒内，"
        "与入库资产 A 上那个「精确退化轴」的格不是一回事 —— A 的 theta=0 是自洽违规、没有资格当判据）。");
    f.notes.push_back(
        "**不带相机段**（0 键）、**不带 IK 段**（0 键）：理由与既有两份逐字相同。⇒ 采集前**必须在 "
        "MMD 表示枠里确认相关 IK 全开**（左足ＩＫ / 左つま先ＩＫ）并写进 notes。");
    f.notes.push_back(
        "那份模型**不进仓库**（TDA 的 Prohibitions #1；见 tests/ground_truth.py 的「必需但不可"
        "提交的资产」一节）。几何常量**冻在生成器里**（生成器不读本机文件）：左足 "
        "(0.896440029, 11.3646402, -0.337760061)、左ひざ (0.972199976, 6.34978008, -0.0174900591)、"
        "左足首 (1.01300001, 0.795060158, 0.680529952)、左足ＩＫ (1.01300001, 0.795060039, "
        "0.680530012) ⇒ L1 = 5.025647666、L2 = 5.598554277、L = 10.624201943。");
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
    f.purpose =
        "theta 悬崖的第二格（票 43b 的 B-theta6.40）：miku 上把 左足ＩＫ 的目标沿**离腿轴 6.40°**"
        "（模型空间里从 -Y 倾 10°）的方向推到 d/L=0.96 并保持 111..120 帧；与 theta3p75 那一份一起"
        "把悬崖的真 MMD 侧画出来";
    f.notes.push_back(
        "判什么：与 theta3p75 那一份同一件事（theta 是变量），只是取在悬崖的**边上**："
        "我们自己的 dump 在第 120 帧是 res 0.10280 / 膝 bend 28.33°（上一轮 theta=30° 那份是 0.0171）。"
        "两个点 + 上一轮那个 30° 的点，才能看出「我们停短」发生在哪一段 theta 上、真 MMD 又在哪里跟上。");
    f.notes.push_back(
        "排程与 theta3p75 那份**逐帧相同**（含 111..120 的 0.960 保持窗口）：d/L 帧 0..110 与既有两份"
        "逐帧同值；本份与 theta3p75 那份的**唯一差别是方向**（单变量）。");
    f.notes.push_back(
        "方向 u = 模型空间里从 -Y 向 +Z 倾 **10°**（x 分量恒为 0）⇒ 目标与链根同处 YZ 平面；"
        "miku 的静置腿轴离 -Y 有 3.755° ⇒ 本份的 theta = 6.40°。");
    f.notes.push_back(
        "**不带相机段**（0 键）、**不带 IK 段**（0 键）；采集前**必须在 MMD 表示枠里确认相关 IK 全开**"
        "（左足ＩＫ / 左つま先ＩＫ）并写进 notes。几何常量与 theta3p75 那份同一组（冻在生成器里，"
        "来源见 miku_leg_chain 的注释；那份模型不入库、自行获取）。");
    const LegChainGeometry chain = miku_leg_chain();
    f.vmd = make_theta_reach_sweep_motion("Tda式ミク", "左足ＩＫ", chain, kTiltTenDegrees, 120);
    return f;
}
}  // namespace fixtures
}  // namespace mmdm
