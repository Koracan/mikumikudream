//      "随便挑一份" 的结果）。
//      上游记录的值比对。合成因此也是一个校验器：把两份互相矛盾的 manifest 合起来会当场露馅。
//      「从新 manifest 所在目录出发的相对路径」——于是 report --verify 在新目录里也能通过。
//      只留一条（哈希不同就是矛盾，报错）。
#pragma once

#include "report/manifest.h"

#include <string>
#include <vector>

namespace mmdm {

struct ComposeOptions {
    std::string output_path;                  // 合成结果写到哪（它的目录决定所有相对路径的基准）
    std::vector<std::string> sources;         // 上游 manifest.json（给目录则取目录里的 manifest.json）
    std::vector<ManifestEntry> extra_inputs;  // --inputs role=path（相对 cwd 解析）
    std::vector<ManifestEntry> extra_outputs;
    std::vector<std::string> extra_operators; // --operators 追加的算子名
    bool stamp = false;                       // true 时写 generated_at_utc（人看用；不参与确定性比较）
};

// 失败时**不写**任何文件。成功时 info 里带上每个来源与合并后的条目数。
bool compose_manifest(const ComposeOptions& options, std::string* err, std::string* info);

}  // namespace mmdm
