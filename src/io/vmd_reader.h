// 低于内部数据，所以内部不把它当格式用。这里做的就是把它的表达能力**完整**搬进来（插值曲线保留 4 组
// 控制参数，不在读入时采样）。
#pragma once

#include "core/scene.h"
#include "io/vmd_file.h"

#include <string>

namespace mmdm {

struct MotionLoadStats {
    double read_ms = 0.0;
    double parse_ms = 0.0;     // 头部校验 + nanoem 解析 + 消费字节数校验
    double convert_ms = 0.0;   // nanoem 的 C 对象 → 内部动作
    double total_ms() const { return read_ms + parse_ms + convert_ms; }
};

// ——相机属场景，不属模型实例（CONTEXT.md「场景」）。
// 所以读回来永远是「物理开」——我们会就此发一条 warning，而不是假装有数据。
// 逐字节可复现 + 「未识别字段原样保留」。那条承诺只能在**文件级**兑现：
// load_motion_file(..., &file) 之后 io::write_vmd(out, file) 必须与源文件逐字节相同。
// （含同一条轨道内不与帧号顺序一致的那些键）。依据与自检见 vmd_reader.cpp 的 order_by_file_index。
bool load_motion_file(const std::string& path, ModelInstance& model, Motion& camera_out, std::string& error,
                      MotionLoadStats* stats = nullptr, io::VmdFile* file_out = nullptr);

}  // namespace mmdm
