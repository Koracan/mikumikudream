// VMD 读入（票 03，B 段）：交换格式的字节 → 内部动作。
//
// VMD 只是**交换格式**（CONTEXT.md）：8 位量化插值曲线、15 字节 CP932 骨名、整数帧 —— 它的表达能力
// 低于内部数据，所以内部不把它当格式用。这里做的就是把它的表达能力**完整**搬进来（插值曲线保留 4 组
// 控制参数，不在读入时采样）。
#pragma once

#include "core/scene.h"
#include "io/vmd_file.h"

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
// file_out（可选，票 23）：同时把**整份文件**按文件里的字节顺序读进 io::VmdFile。
//
// 为什么需要这个出口：内部动作模型装不下 VMD 的灯光段、自阴影段、模型名字段里 NUL 之后的残串、
// 表示枠每条记录的 visible 字节 —— 而「无损兼容」（CONTEXT.md）承诺「载入后未加修改即写出」
// 逐字节可复现 + 「未识别字段原样保留」。那条承诺只能在**文件级**兑现：
// load_motion_file(..., &file) 之后 io::write_vmd(out, file) 必须与源文件逐字节相同。
// 快照读不出来时它保持为空（不假装成功）；逐字节是否真的相同由 io::parse_vmd_bytes 的自检把它说清楚
// （known limits 见 vmd_file.cpp：64 字节骨插值块只有 16 个字节被建模、非法 CP932 名字、非 0/1 的开关字节）。
//
// **顺序**（本票的主修）：骨 / 形态 / 相机 / IK 四类都按**文件里的原始出现顺序**进内部动作模型
// （含同一条轨道内不与帧号顺序一致的那些键）。依据与自检见 vmd_reader.cpp 的 order_by_file_index。
bool load_motion_file(const std::string& path, ModelInstance& model, Motion& camera_out, std::string& error,
                      MotionLoadStats* stats = nullptr, io::VmdFile* file_out = nullptr);

}  // namespace mmdm
