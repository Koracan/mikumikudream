// 为什么必须有自研检查：nanoem 的加载路径对畸形数据没有失败保护，会「成功 + 静默截断」
#pragma once

#include "core/scene.h"

#include <string>

namespace mmdm {

struct LoadStats {
    double read_ms = 0.0;
    double parse_ms = 0.0;     // 我们自己的头部校验 + nanoem 解析 + 消费字节数校验
    double convert_ms = 0.0;   // nanoem 的 C 对象 → 场景模型
    double total_ms() const { return read_ms + parse_ms + convert_ms; }
};

bool load_model_file(const std::string& path, ModelInstance& out, std::string& error, LoadStats* stats = nullptr);

}  // namespace mmdm
