// PMX/PMD 读入（票 03，读侧）：文件字节 → 内部场景模型。
//
// 读用 vendored nanoem（MIT，commit 30acffaa）；它只负责「字节 → 它自己的 C 对象」，
// 这一层负责「nanoem 的 C 对象 → 场景模型」+ **我们自己的边界检查**。
// 为什么必须有自研检查：nanoem 的加载路径对畸形数据没有失败保护，会「成功 + 静默截断」
//（info_length != 8 时返回 status=0 却得到一个空模型；见 ADR-0002 修订与
//  .scratch/cli-bake-pipeline/recon/nanoem-recon.md）。
#pragma once

#include "core/scene.h"

#include <string>

namespace mmdm {

// 读一个模型文件的耗时分解（毫秒）。给 inspect 的日志用；不参与判定。
struct LoadStats {
    double read_ms = 0.0;
    double parse_ms = 0.0;     // 我们自己的头部校验 + nanoem 解析 + 消费字节数校验
    double convert_ms = 0.0;   // nanoem 的 C 对象 → 场景模型
    double total_ms() const { return read_ms + parse_ms + convert_ms; }
};

// 读一个模型文件（PMX 2.0/2.1，PMD 尽力而为）进内部场景模型。
// 返回 false 时 error 是给人读的一句话（调用方自己决定加 [FAIL] 前缀与退出码）。
// 成功时 out.source_bytes 是**读入时的原字节**（无损兼容的载体，ADR-0002 修订）。
bool load_model_file(const std::string& path, ModelInstance& out, std::string& error, LoadStats* stats = nullptr);

}  // namespace mmdm
