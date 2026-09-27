// VMD 读入（票 03，B 段）：交换格式的字节 → 内部动作。
//
// VMD 只是**交换格式**（CONTEXT.md）：8 位量化插值曲线、15 字节 CP932 骨名、整数帧 —— 它的表达能力
// 低于内部数据，所以内部不把它当格式用。这里做的就是把它的表达能力**完整**搬进来（插值曲线保留 4 组
// 控制参数，不在读入时采样）。
#pragma once

#include "core/scene.h"

#include <string>

namespace mmdm {

// 读动作文件的耗时分解（毫秒）。
struct MotionLoadStats {
    double read_ms = 0.0;
    double parse_ms = 0.0;     // 头部校验 + nanoem 解析 + 消费字节数校验
    double convert_ms = 0.0;   // nanoem 的 C 对象 → 内部动作
    double total_ms() const { return read_ms + parse_ms + convert_ms; }
};

// VMD → 动作。骨骼 / 形态 / IK 三类轨道落进 model.motion（动作按骨骼名与形态名索引，所以需要
// model 来做「这条轨道是否作用于本实例」的归属检查）；**相机轨道落进 camera_out**
// ——相机属场景，不属模型实例（CONTEXT.md「场景」）。
//
// 返回 false 时 error 是给人读的一句话（调用方自己决定加 [FAIL] 前缀与退出码）。
//
// 已知的信息损失（实测，见票 03 的 Comments）：VMD 骨键的 64 字节插值块里，MMD 用最后那个字节的一位
// 表示「物理演算後」，而 nanoem 的 VMD 解析跳过第 16..63 字节（nanoem.c 的 nanoemMotionBoneKeyframeParseVMD），
// 所以读回来永远是「物理开」——我们会就此发一条 warning，而不是假装有数据。
bool load_motion_file(const std::string& path, ModelInstance& model, Motion& camera_out, std::string& error,
                      MotionLoadStats* stats = nullptr);

}  // namespace mmdm
