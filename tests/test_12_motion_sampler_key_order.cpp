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
    for (const char* name : {"root", "B", "C", "L1", "E", "ik"}) {
        mmdm::Bone bone;
        bone.name = name;
        bone.index = static_cast<mmdm::BoneIndex>(model.skeleton.bones.size());
        bone.parent = 0;
        model.skeleton.bones.push_back(bone);
    }
    constexpr std::size_t kB = 1, kC = 2, kIk = 5;

    mmdm::BoneTrack track_b;
    track_b.bone_name = "B";
    track_b.keyframes = {bone_key(0, 0.0f), bone_key(20, 2.0f), bone_key(10, 10.0f)};

    mmdm::BoneTrack track_c;
    track_c.bone_name = "C";
    track_c.keyframes = {bone_key(20, 2.0f), bone_key(0, 7.0f)};

    mmdm::IkTrack track_ik;
    track_ik.bone_name = "ik";
    track_ik.keyframes = {ik_key(0, true), ik_key(20, false), ik_key(10, false)};

    model.motion.bone_tracks = {track_b, track_c};
    model.motion.ik_tracks = {track_ik};

    mmdm::MotionSampler sampler(model);
    mmdm::SampledMotion out;

    std::printf("票 12 单测：MotionSampler 不依赖上游（读侧）的键排序\n");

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

    if (failures == 0) {
        std::printf("[ ok ] 票 12 单测：6/6 检查通过\n");
        return 0;
    }
    std::printf("[FAIL] 票 12 单测：%d 个检查失败\n", failures);
    return 1;
}
