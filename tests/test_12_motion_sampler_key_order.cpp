// 票 12 的 C++ 单测目标：**直接调 MotionSampler**（不经读侧），把「键按文件顺序乱着写」的动作塞给它。
//
// 为什么要它：取样器原来「按文件顺序扫、遇到第一个 frame > 目标帧 就 break」，这条依赖上游已经排好序。
// 而上游的排序是 **nanoem 的实现**（nanoem.c:5322 / 5354 / 5480 的 qsort），不是我们与它的契约 ——
// 我们既没写成断言也没记录。只用 CLI 测不出来：CLI 前面的读侧永远给升序，未修前那条断言也是绿的
// （tests/test_04_eval.py 的 KeyOrderTest 就是这种 canary）。这个目标绕开读侧，直接构造内存里的 Motion，
// 所以它在未修前**必红**：把 motion_sampler.cpp 的 locate_span 换回「文件顺序扫 + break」后，
//   * 骨轨 B（文件顺序 0, 20, 10）：帧 15 会得到 1.5（0→20 段），而不是 6.0（按帧号 10→20 段）；
//   * 骨轨 C（文件顺序 20, 0）：帧 -10 会得到 2.0（文件里第一个键）、帧 30 会得到 7.0（文件里最后一个键），
//     而不是 7.0（帧号最小的键）/ 2.0（帧号最大的键）；
//   * IK 开关轨（文件顺序 0=on, 20=off, 10=off）：帧 15 会得到「开」，而不是「关」。
// 上面四条我都用临时回退版实测过（见票 12 的 Comments）。
//
// 构建：src/eval/CMakeLists.txt 里的 motion_sampler_key_order_test 目标（源文件放 tests/，
// 目标声明放本模块，免得去动票 01 的顶层 CMakeLists）。驱动：tests/test_12_key_order.py。
// 退出码 0 = 全过；非 0 = 有检查失败。**故意不用 assert**：Release 构建会把它优化掉。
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

// ---- 「按文件顺序扫」的参考实现：只用来打印反证值（旧 motion_sampler 就是这么做的）----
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

    // 骨轨 B：文件顺序 0, 20, 10（故意乱）；值 0 / 2 / 10，曲线线性。
    mmdm::BoneTrack track_b;
    track_b.bone_name = "B";
    track_b.keyframes = {bone_key(0, 0.0f), bone_key(20, 2.0f), bone_key(10, 10.0f)};

    // 骨轨 C：文件顺序 20, 0（「帧号最小的键」不在文件首位）；值 2 / 7。
    mmdm::BoneTrack track_c;
    track_c.bone_name = "C";
    track_c.keyframes = {bone_key(20, 2.0f), bone_key(0, 7.0f)};

    // IK 开关轨：文件顺序 0=on, 20=off, 10=off。
    mmdm::IkTrack track_ik;
    track_ik.bone_name = "ik";
    track_ik.keyframes = {ik_key(0, true), ik_key(20, false), ik_key(10, false)};

    model.motion.bone_tracks = {track_b, track_c};
    model.motion.ik_tracks = {track_ik};

    mmdm::MotionSampler sampler(model);
    mmdm::SampledMotion out;

    std::printf("票 12 单测：MotionSampler 不依赖上游（读侧）的键排序\n");

    // (1) 目标帧落在两键之间：必须按帧号取 10→20 段。
    sampler.sample(15, out);
    const float b15 = out.bones[kB].translate.x;
    const float b15_file_order = file_order_translate_x(track_b.keyframes, 15);
    std::printf("帧 15：B.x = %.6f（按文件顺序的参考解 = %.6f）\n", static_cast<double>(b15),
                static_cast<double>(b15_file_order));
    check(std::fabs(b15 - 6.0f) < 1e-4f, "骨轨按帧号取段：帧 15 的 B.x == 6.0（10→20, t=0.5）");
    check(std::fabs(b15 - b15_file_order) > 1e-3f, "骨轨没有落到文件顺序那一段（1.5）");

    // (2) 目标帧早于全部键：用**帧号最小**的键（不是文件里的第一个）。
    sampler.sample(-10, out);
    const float c_pre = out.bones[kC].translate.x;
    std::printf("帧 -10：C.x = %.6f（按文件顺序的参考解 = %.6f）\n", static_cast<double>(c_pre),
                static_cast<double>(file_order_translate_x(track_c.keyframes, -10)));
    check(std::fabs(c_pre - 7.0f) < 1e-4f, "早于全部键时用帧号最小的键：C.x == 7.0（帧 0 的键）");

    // (3) 目标帧晚于全部键：用**帧号最大**的键（不是文件里的最后一个）。
    sampler.sample(30, out);
    const float c_post = out.bones[kC].translate.x;
    std::printf("帧 30：C.x = %.6f（按文件顺序的参考解 = %.6f）\n", static_cast<double>(c_post),
                static_cast<double>(file_order_translate_x(track_c.keyframes, 30)));
    check(std::fabs(c_post - 2.0f) < 1e-4f, "晚于全部键时用帧号最大的键：C.x == 2.0（帧 20 的键）");

    // (4) IK 开关轨同样按帧号：帧 5 取帧 0 的键（开），帧 15 取帧 10 的键（关）。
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
