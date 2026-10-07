// 故意不用 assert：Release 构建把它优化掉（判据改用 check() 累计失败数 + 退出码）。
#include "core/scene.h"
#include "eval/motion_sampler.h"

#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

namespace {

int failures = 0;

void check(bool ok, const std::string& what) {
    std::printf("[%s] %s\n", ok ? " ok " : "FAIL", what.c_str());
    if (!ok) failures++;
}

mmdm::BoneKeyframe bone_key(mmdm::FrameIndex frame, float x) {
    mmdm::BoneKeyframe key;
    key.frame = frame;
    key.translation = mmdm::Vec3{x, 0.0f, 0.0f};
    key.rotation = mmdm::Vec4{0.0f, 0.0f, 0.0f, 1.0f};
    // InterpolationCurve 默认就是 (20,20,107,107) = 线性，正好让期望值能手算。
    return key;
}

mmdm::MorphKeyframe morph_key(mmdm::FrameIndex frame, float weight) {
    mmdm::MorphKeyframe key;
    key.frame = frame;
    key.weight = weight;
    return key;
}

mmdm::IkKeyframe ik_key(mmdm::FrameIndex frame, bool enabled) {
    mmdm::IkKeyframe key;
    key.frame = frame;
    key.enabled = enabled;
    return key;
}

// 只用来打印「按文件顺序」的参考值：判据不用它。
float file_order_translate_x(const std::vector<mmdm::BoneKeyframe>& keys, mmdm::FrameIndex frame) {
    std::size_t last_le = keys.size();
    for (std::size_t i = 0; i < keys.size(); i++) {
        if (keys[i].frame <= frame) {
            last_le = i;
        } else {
            break;
        }
    }
    if (last_le == keys.size()) return keys.front().translation.x;
    if (last_le + 1 >= keys.size()) return keys[last_le].translation.x;
    const float t = static_cast<float>(frame - keys[last_le].frame) /
                    static_cast<float>(keys[last_le + 1].frame - keys[last_le].frame);
    return keys[last_le].translation.x +
           (keys[last_le + 1].translation.x - keys[last_le].translation.x) * t;
}

bool file_order_ik_enabled(const std::vector<mmdm::IkKeyframe>& keys, mmdm::FrameIndex frame) {
    std::size_t last_le = keys.size();
    for (std::size_t i = 0; i < keys.size(); i++) {
        if (keys[i].frame <= frame) {
            last_le = i;
        } else {
            break;
        }
    }
    return (last_le == keys.size()) ? keys.front().enabled : keys[last_le].enabled;
}

}  // namespace

int main() {
    mmdm::ModelInstance model;
    for (const char* name : {"root", "B", "C", "L1", "E", "ik", "TL", "TF", "TR", "TC", "ik2", "TS"}) {
        mmdm::Bone bone;
        bone.name = name;
        bone.index = static_cast<mmdm::BoneIndex>(model.skeleton.bones.size());
        bone.parent = 0;
        model.skeleton.bones.push_back(bone);
    }
    mmdm::Morph morph;
    morph.name = "MT";
    model.morphs.push_back(morph);
    constexpr std::size_t kB = 1, kC = 2, kIk = 5, kTL = 6, kTF = 7, kTR = 8, kTC = 9, kIk2 = 10, kTS = 11;

    mmdm::BoneTrack track_b;
    track_b.bone_name = "B";
    track_b.keyframes = {bone_key(0, 0.0f), bone_key(20, 2.0f), bone_key(10, 10.0f)};

    mmdm::BoneTrack track_c;
    track_c.bone_name = "C";
    track_c.keyframes = {bone_key(20, 2.0f), bone_key(0, 7.0f)};

    mmdm::IkTrack track_ik;
    track_ik.bone_name = "ik";
    track_ik.keyframes = {ik_key(0, true), ik_key(20, false), ik_key(10, false)};

    // ---- 同帧重复键的取舍（左侧取靠后、右侧与首键取靠前）----
    // 为什么把这四条单独钉住：这条取舍原本只有「全扫一遍」那一段代码能看见，而键索引把它换成了一处
    // 排序/二分 —— 写错时取到的是**同一个帧号上的另一条键**：帧号对得上、值不一样，这是产物里最难
    // 认出来的一类错。判据先立在这里（此时被测的是全扫那一段），索引换上去之后同一批判据必须仍然绿。
    mmdm::BoneTrack track_tl;   // 左端：帧 15 必须取靠后的那一个（下标 1，x = 3）
    track_tl.bone_name = "TL";
    track_tl.keyframes = {bone_key(10, 1.0f), bone_key(10, 3.0f), bone_key(20, 5.0f)};

    mmdm::BoneTrack track_tf;   // 首键：帧 10 早于全部键，常数外推取靠前的那一个（下标 0，x = 5）
    track_tf.bone_name = "TF";
    track_tf.keyframes = {bone_key(20, 5.0f), bone_key(20, 9.0f), bone_key(30, 13.0f)};

    mmdm::BoneTrack track_tr;   // 右端：帧 5 必须取靠前的那一个（下标 1，x = 10）
    track_tr.bone_name = "TR";
    track_tr.keyframes = {bone_key(0, 0.0f), bone_key(10, 10.0f), bone_key(10, 30.0f)};

    // 曲线归**右**键：两条键的曲线不同，这一帧的值只可能来自右键那条曲线（手算不了，就用曲线求值器当尺子）。
    mmdm::BoneTrack track_tc;
    track_tc.bone_name = "TC";
    mmdm::BoneKeyframe tc0 = bone_key(0, 0.0f);
    mmdm::BoneKeyframe tc1 = bone_key(10, 10.0f);
    tc1.ix.x1 = 0;   // x(t) = t^3（左右两条曲线在 t = 0.5 上给出不同的 y，见下面那条「有分辨力」）
    tc1.ix.y1 = 0;
    tc1.ix.x2 = 0;
    tc1.ix.y2 = 127;
    track_tc.keyframes = {tc0, tc1};

    // 取段：目标落在**中间某一段**里时，两端必须是它左右的邻居，而不是这条轨的头尾两条键。
    // 为什么单独钉它：一条只有两条键的轨（大多数夹具）对这类错**没有分辨力** —— 目标要么落在
    // 那唯一一段里（取谁都一样），要么在两端（常数外推）。这也正是「值对不对」这类判据在
    // 真实产物上的盲区：真资产得靠世界矩阵/关节盒那几条才看得见，夹具得先把轨做得长一点。
    mmdm::BoneTrack track_ts;
    track_ts.bone_name = "TS";
    track_ts.keyframes = {bone_key(0, 0.0f), bone_key(10, 10.0f), bone_key(20, 100.0f)};

    mmdm::MorphTrack track_mt;  // 形态轨：同一条索引、同一套取舍，但走的是形态那条路（线性插值，没有曲线）
    track_mt.morph_name = "MT";
    track_mt.keyframes = {morph_key(10, 0.25f), morph_key(10, 0.75f), morph_key(20, 0.25f)};

    mmdm::IkTrack track_ik2;    // IK 轨：布尔阶跃 + 同一套取舍（帧 15 取靠后那个键 = 关）
    track_ik2.bone_name = "ik2";
    track_ik2.keyframes = {ik_key(10, true), ik_key(10, false), ik_key(20, true)};

    model.motion.bone_tracks = {track_b, track_c, track_tl, track_tf, track_tr, track_tc, track_ts};
    model.motion.morph_tracks = {track_mt};
    model.motion.ik_tracks = {track_ik, track_ik2};

    mmdm::MotionSampler sampler(model);
    mmdm::SampledMotion out;

    std::printf("票 12 单测：MotionSampler 不依赖上游（读侧）的键排序，同帧重复键的取舍也不依赖它\n");

    sampler.sample(15, out);
    const float b15 = out.bones[kB].translate.x;
    const float b15_file_order = file_order_translate_x(track_b.keyframes, 15);
    std::printf("帧 15：B.x = %.6f（按文件顺序的参考解 = %.6f）\n", static_cast<double>(b15),
                static_cast<double>(b15_file_order));
    check(std::fabs(b15 - 6.0f) < 1e-4f, "骨轨按帧号取段：帧 15 的 B.x == 6.0（10→20, t=0.5）");
    check(std::fabs(b15 - b15_file_order) > 1e-3f, "骨轨没有落到文件顺序那一段（1.5）");

    sampler.sample(-10, out);
    const float c_pre = out.bones[kC].translate.x;
    std::printf("帧 -10：C.x = %.6f（按文件顺序的参考解 = %.6f）\n", static_cast<double>(c_pre),
                static_cast<double>(file_order_translate_x(track_c.keyframes, -10)));
    check(std::fabs(c_pre - 7.0f) < 1e-4f, "早于全部键时用帧号最小的键：C.x == 7.0（帧 0 的键）");

    sampler.sample(30, out);
    const float c_post = out.bones[kC].translate.x;
    std::printf("帧 30：C.x = %.6f（按文件顺序的参考解 = %.6f）\n", static_cast<double>(c_post),
                static_cast<double>(file_order_translate_x(track_c.keyframes, 30)));
    check(std::fabs(c_post - 2.0f) < 1e-4f, "晚于全部键时用帧号最大的键：C.x == 2.0（帧 20 的键）");

    sampler.sample(5, out);
    const bool ik5 = out.ik_enabled[kIk] != 0;
    sampler.sample(15, out);
    const bool ik15 = out.ik_enabled[kIk] != 0;
    std::printf("帧 5 / 15：IK = %s / %s（按文件顺序的参考解 = %s / %s）\n", ik5 ? "开" : "关",
                ik15 ? "开" : "关", file_order_ik_enabled(track_ik.keyframes, 5) ? "开" : "关",
                file_order_ik_enabled(track_ik.keyframes, 15) ? "开" : "关");
    check(ik5, "IK 开关轨：帧 5 取帧 0 的键（开）");
    check(!ik15, "IK 开关轨：帧 15 取帧 10 的键（关），不是文件顺序给的帧 0（开）");

    sampler.sample(15, out);
    const float tl15 = out.bones[kTL].translate.x;
    std::printf("帧 15：TL.x = %.6f（两侧同帧：左端这里有两条键，1.0 与 3.0）\n", static_cast<double>(tl15));
    check(std::fabs(tl15 - 4.0f) < 1e-4f,
          "同帧重复键（左端）：帧 15 的 TL.x == 4.0 —— 取**靠后**那条（帧 10 上的 3.0），不是靠前的 1.0");

    sampler.sample(10, out);
    const float tf10 = out.bones[kTF].translate.x;
    std::printf("帧 10：TF.x = %.6f（早于全部键，首帧上有两条键，5.0 与 9.0）\n", static_cast<double>(tf10));
    check(std::fabs(tf10 - 5.0f) < 1e-4f,
          "同帧重复键（首键）：帧 10 早于全部键，TF.x == 5.0 —— 首键取**靠前**那条（帧 20 上的 5.0），不是 9.0");

    sampler.sample(5, out);
    const float tr5 = out.bones[kTR].translate.x;
    std::printf("帧 5：TR.x = %.6f（右端这里有两条同帧键，10.0 与 30.0）\n", static_cast<double>(tr5));
    check(std::fabs(tr5 - 5.0f) < 1e-4f,
          "同帧重复键（右端）：帧 5 的 TR.x == 5.0 —— 右端取**靠前**那条（帧 10 上的 10.0），不是 30.0");

    sampler.sample(5, out);
    const float tc5 = out.bones[kTC].translate.x;
    const float tc_right = mmdm::vmd_bezier_eval(track_tc.keyframes[1].ix, 0.5f);
    const float tc_left = mmdm::vmd_bezier_eval(track_tc.keyframes[0].ix, 0.5f);
    std::printf("帧 5：TC.x = %.6f（右键曲线给 %.6f，左键曲线给 %.6f）\n", static_cast<double>(tc5),
                static_cast<double>(tc_right), static_cast<double>(tc_left));
    check(std::fabs(tc_right - tc_left) > 1e-3f,
          "这条曲线判据有分辨力：左键与右键的曲线在同一时刻给出**不同**的值（否则它抓不住换错曲线）");
    check(std::fabs(tc5 - (0.0f + 10.0f * tc_right)) < 1e-6f,
          "插值曲线归右键：帧 5 的 TC.x 用的是**右**键（帧 10 那条）的曲线");

    sampler.sample(5, out);
    const float ts5 = out.bones[kTS].translate.x;
    std::printf("帧 5：TS.x = %.6f（键 0 / 10 / 20，目标落在第一段里）\n", static_cast<double>(ts5));
    check(std::fabs(ts5 - 5.0f) < 1e-4f,
          "取段（第一段）：帧 5 的 TS.x == 5.0 —— 右端是帧 10 那条键（x = 10），不是这条轨的最后一条（帧 20, x = 100）");

    sampler.sample(15, out);
    const float ts15 = out.bones[kTS].translate.x;
    std::printf("帧 15：TS.x = %.6f（目标落在最后一段里）\n", static_cast<double>(ts15));
    check(std::fabs(ts15 - 55.0f) < 1e-4f,
          "取段（最后一段）：帧 15 的 TS.x == 55.0 —— 左端是帧 10 那条键（x = 10），不是这条轨的第一条（帧 0, x = 0）");

    sampler.sample(15, out);
    const float mt15 = out.morph_weights[0];
    std::printf("帧 15：MT 权重 = %.6f（左端两条同帧键，0.25 与 0.75）\n", static_cast<double>(mt15));
    check(std::fabs(mt15 - 0.5f) < 1e-4f,
          "同帧重复键（形态轨）：帧 15 的 MT 权重 == 0.5 —— 左端取靠后的 0.75，不是 0.25");

    sampler.sample(15, out);
    std::printf("帧 15：ik2 = %s（左端两条同帧键，开与关）\n", out.ik_enabled[kIk2] != 0 ? "开" : "关");
    check(out.ik_enabled[kIk2] == 0,
          "同帧重复键（IK 开关轨）：帧 15 的 ik2 == 关 —— 左端取靠后那条，且 IK 是阶跃不是插值");

    if (failures == 0) {
        std::printf("[ ok ] 票 12 单测：15/15 检查通过\n");
        return 0;
    }
    std::printf("[FAIL] 票 12 单测：%d 个检查失败\n", failures);
    return 1;
}
