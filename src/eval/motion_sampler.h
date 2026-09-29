// 动作采样（票 04）：把「动作」（时间轴上按骨骼名/形态名索引的关键帧）在某一整数帧上求成
// 动画用的骨骼 TRS 与形态权重。
//
// 语义来源（剥掉 saba 的 InvZ 镜像后照搬语义，见 plan §10）：
//   * 骨键的 4 组 8 位量化插值曲线（x1,y1,x2,y2）：x 用二分反解（`FindBezierX`，容差 1e-5），
//     再取 y；平移三轴各一条曲线，旋转一条（作用在 slerp 参数上）。**不在读入时采样**——采样是求值的事
//     （core/scene.h 的 InterpolationCurve 注释）。
//   * **插值曲线的归属（票 18）**：64 字节插值块里的 4 条曲线（X/Y/Z 平移 + 旋转）描述的是一段**区间**的形状，
//     而这段区间的曲线来自**右端点（目标键，帧号最小的 > 目标帧 的那个键）**，不是左端点。
//     证据（三条独立）：
//       (a) 真实 MMD 的逐帧 oracle（那份第三方模型见证 + 那份第三方动作见证，MMD v9.32 + MMDBridge 1.2.4）：把 右ひじ 的逐帧
//           世界矩阵反解成局部旋转后，用「右键曲线 + slerp」复现的误差**小到可忽略**，而「左键曲线 + slerp」
//           大出好几个数量级（右腕 / 上半身3 两处同形状、量级更小）。世界平移同样：右ひじ 子树那一格上，
//           左键的中位 / 最大都远大于右键，连 センター 也是。所以**平移三条曲线也一并归属右键**。
//           ★ 上面这些**读数**（角度与平移的中位 / 最大、以及那一格的规模）按政策移除：它们采自被移除
//             的那份见证（历史触发点；见证已按政策移除，数字不可再生、不再作为判据）。「右键归属」这个
//             结论由 (b)(c) 两条独立证据与库内回归用例（tests/test_18_interp_curve_attribution.py）继续判 ★
//       (b) mmd_tools core/vmd/importer.py：for k, ... in zip(keyFrames, ...) 里
//           interp = k.interp; __setInterpolation(interp[idx:idx+16:4], prev_kp, kp) —— 用**当前（目标）键**
//           的插值去设置 prev -> curr 这一段的把手。
//       (c) mmd_tools 同一处的注释：MMD 内部就是 "Quaternion + Slerp"（Blender 只支持 Quaternion+Nlerp
//           或 Euler+Slerp，所以 mmd_tools 才退而用 Nlerp）。这与 (a) 的 slerp 侧吻合。
//     **与票 10 的区别**：票 10 修的是 64 字节块内部的**布局**（通道 c 的四个参数在 16c+{0,4,8,12}）；
//     票 18 修的是**用哪个键的那条曲线**。两条都要对。
//   * 键的定位：取「帧号 <= 目标帧」里**帧号最大**的键做左端点，与「帧号最小的 > 目标帧 的键」插值；
//     目标帧早于全部键时用帧号最小的键、晚于全部键时用左端点的值（常数外推，同 saba 的 FindBoundKey）。
//     **不假定文件里的键按帧号升序**（票 12）：真实 那份第三方动作见证 的 `右ひじ` 的键在文件里**不是**
//     按帧号升序的（具体帧号与它提前停下的处数按政策移除）。轨道本来就升序时这一条与「扫到第一个
//     frame > 目标帧 就停」逐位等价。
//     目前读侧（nanoem 的 qsort）已经给升序，这里是防御性的：取样不依赖读侧的排序。
//   * 形态键是线性插值（VMD 的形态键没有曲线）。
//   * IK 开关键取「帧号 <= 目标帧」的最后一个键，早于第一个键时用第一个键的值。
//
// 骨名匹配**只按模型里的原名（Bone::name）**：VMD 是 CP932 的 15 字节定长名字，长骨名会被截断而匹配不上，
// 那是真实语义（票 02 的样机专门覆盖这个边界），本模块**不做**英语名回退。
#pragma once

#include "core/scene.h"
#include "eval/camera.h"
#include "eval/math.h"

#include <cstddef>
#include <vector>

namespace mmdm {

// VMD 的贝塞尔：控制点用 127 量化。
float vmd_bezier_eval_x(const InterpolationCurve& curve, float t);
float vmd_bezier_eval_y(const InterpolationCurve& curve, float t);
float vmd_bezier_find_x(const InterpolationCurve& curve, float time);
// 给定键区间内的归一化时间 time ∈ [0,1]，返回曲线上的 y（线性曲线时 y == time）。
float vmd_bezier_eval(const InterpolationCurve& curve, float time);

struct SampledBoneMotion {
    bool has_keys = false;
    Vec3 translate;   // 动画平移（VMD 原值，MMD 坐标与单位）
    Quat rotate;      // 动画旋转（VMD 原值）
};

struct SampledMotion {
    std::vector<SampledBoneMotion> bones;   // 与 skeleton.bones 对齐
    std::vector<float> morph_weights;       // 与 model.morphs 对齐，默认 0
    std::vector<char> ik_enabled;           // 与 skeleton.bones 对齐，默认 1

    void resize(const ModelInstance& model) {
        bones.assign(model.skeleton.bones.size(), SampledBoneMotion{});
        morph_weights.assign(model.morphs.size(), 0.0f);
        ik_enabled.assign(model.skeleton.bones.size(), 1);
    }
};

// ★ 该帧这条**模型自带 IK** 是否使能 ★ —— 票 37 的判据「谁被 IK 转到 / 该帧 IK 是否使能」的
// 「使能」那一半的**唯一**实现（ADR-0010）。票 40 把它从 motion_edit.cpp 的匿名 namespace 里**导出**：
// 「抓 IK 骨」的交互入口也要问同一个问题，各写一份必然漂（一处写 `!= 0`、另一处写 `> 0`、
// 第三处忘了 `ik_bone < 0` 就越界）。数据仍然只有一处：VMD 表示枠的 IK 开关经
// SampledMotion::ik_enabled 采样（**没有记录的骨默认 1 = 开**，见 MotionSampler::sample）。
// 越界下标 = false（调用方不该拿越界的骨来问，但这里也不许越界读）。
bool ik_switch_on(const SampledMotion& sampled, BoneIndex ik_bone);

// 动作轨道的归属统计（写进日志：有多少轨道其实没作用于本模型）。
struct MotionMatchStats {
    std::size_t bone_tracks = 0;
    std::size_t bone_tracks_unmatched = 0;
    std::size_t ik_tracks = 0;
    std::size_t ik_tracks_unmatched = 0;
    std::size_t morph_tracks = 0;
    std::size_t morph_tracks_unmatched = 0;
    std::size_t driven_bones = 0;   // 真正会被动画键驱动的骨骼数
};

// 把「动作」预先解析成「哪条轨道作用于哪根骨 / 哪个形态」，避免逐帧按名线性查找。
class MotionSampler {
public:
    explicit MotionSampler(const ModelInstance& model);

    void sample(FrameIndex frame, SampledMotion& out) const;

    const MotionMatchStats& stats() const { return stats_; }
    const ModelInstance& model() const { return model_; }

private:
    const ModelInstance& model_;
    // 与 model_.motion.*_tracks 对齐；-1 = 本模型没有这个名字（轨道保留但作用于空气）。
    std::vector<int> bone_track_bone_;
    std::vector<int> morph_track_morph_;
    std::vector<int> ik_track_bone_;
    MotionMatchStats stats_;
};


// ---- 相机键的采样（票 04 追加；相机轨属**场景**，不属模型实例，所以这里是自由函数而不是 MotionSampler 的成员）----
//
// 语义与骨骼采样**同一套**（见本文件头「插值曲线的归属」）：控制点 = (x/127, y/127)、y 不反转、
// 插值曲线取**右端点（目标键）**的那条、区间外的帧做常数外推、键的定位不假定文件里按帧号升序
// （locate_span）。下面这份实现复用 motion_sampler.cpp 里的同一批函数，不另发明一套读法。
//
// 与骨骼的两处**有意不同**，各有证据：
//   1. 欧拉角按分量**线性**插值（VMD 只有一个「旋转」通道：io::kVmdCameraRotation），不是 slerp
//      —— 相机角度在 MMD 里就是一个 vec3（saba MMDCamera.cpp: m_camera.m_rotate = glm::mix(key0, key1, rotate_y)；
//      mmd_tools importer.py:705 也把 rx/rz/ry 三个分量用同一条曲线插值）。
//   2. 透视开关**不插值**（它是开关）：区间内取**左端点**的值，与 mmd_tools 把 persp 设为
//      CONSTANT 插值一致（core/vmd/importer.py:710 persp.interpolation = "CONSTANT"）。
//      这与「曲线取右端点」不冲突：那条说的是**曲线**的归属，这条说的是没有曲线的开关怎么取值。
//
// fov 是浮点：VMD 的键值是整数度（io::VmdCameraKey::fov_degrees），采样在 float 上插值
// （saba: m_camera.m_fov = glm::mix(...)），所以「帧恰好落在键上」时逐位等于键值，键之间可以有小数。
// 写回 VMD 走的是**关键帧**（int），不是采样值 —— 那是 io 的往返（camera_dump --rewrite），不是这条路径。
struct SampledCamera {
    bool has_keys = false;        // false = 这份动作里一个相机键都没有（调用方必须自己处理，别当成默认相机）
    CameraParameters camera;      // 逐帧的 MMD 语义参数（含派生的 eye）
};

// 按时间轴帧号采样相机轨。keys 为空时 has_keys = false，camera 是默认值但 frame 已填成入参帧号。
SampledCamera sample_camera(const std::vector<CameraKeyframe>& keys, FrameIndex frame);

}  // namespace mmdm
